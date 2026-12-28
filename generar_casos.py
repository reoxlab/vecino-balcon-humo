#!/usr/bin/env python3
"""Genera los casos OpenFOAM 2D vecino-balcon-humo (serie Aire en casa en invierno).

Sección vertical de una fachada con dos balcones: el vecino fuma de pie en el
balcón de abajo (piso a 2.8 m) y arriba está tu cuarto cálido (21 °C) con la
ventana abierta entre 6.1 y 7.6 m. El exterior está a 5 °C. La fuente de humo
es un parche pequeño a la altura de la boca (4.25 m) que exhala aire tibio con
trazador normalizado humo = 1. Contraste con la misma escala y malla:
viento de 1.5 m/s hacia la fachada (a favor) contra viento de 1.5 m/s
alejándose de la fachada (en contra). Malla estructurada de 5 cm con celdas
sólidas (edificio, losas, persona) escrita como polyMesh a mano.
"""
import os
import shutil
import sys

DX = 0.05                     # tamaño de celda en metros
X0, X1 = -4.0, 7.0            # dominio en x: cuarto a la izquierda, calle a la derecha
Y0, Y1 = 0.0, 9.6             # dominio en y: calle abajo, cielo arriba
NX = int(round((X1 - X0) / DX))
NY = int(round((Y1 - Y0) / DX))
LZ = 0.1                      # profundidad de la sección 2D en metros


def es_solido(x, y):
    """Dice si el centro de celda (x, y) cae dentro de un sólido.

    Parámetros: x, y en metros. Devuelve True si es edificio, losa o persona.
    Sólidos: interior del edificio bajo tu piso, muro de fachada con la
    ventana abierta (6.1 a 7.6 m), techo de tu cuarto, losas de ambos
    balcones (1.7 m de vuelo) y el cuerpo del vecino de pie en su balcón.
    """
    if -3.4 <= x < 0.0 and y < 5.6:
        return True                       # pisos de abajo (interior no modelado)
    if -0.25 <= x < 0.0 and not (6.1 <= y < 7.6):
        return True                       # muro de fachada, ventana abierta
    if -3.4 <= x < 0.0 and y >= 8.4:
        return True                       # techo de tu cuarto / piso de arriba
    if 0.0 <= x < 1.7 and 2.6 <= y < 2.8:
        return True                       # losa del balcón del vecino
    if 0.0 <= x < 1.7 and 5.4 <= y < 5.6:
        return True                       # losa de tu balcón
    if 1.05 <= x < 1.35 and 2.8 <= y < 4.2:
        return True                       # cuerpo del vecino (de pie, 1.4 m al hombro)
    return False


def celdas_activas():
    """Devuelve el mapa (i, j) -> índice de celda para las celdas de aire.

    Sin parámetros. Devuelve: dict con clave (i, j) de la retícula y valor
    el índice de celda en la malla polyMesh.
    """
    mapa = {}
    for j in range(NY):
        for i in range(NX):
            x = X0 + (i + 0.5) * DX
            y = Y0 + (j + 0.5) * DX
            if not es_solido(x, y):
                mapa[(i, j)] = len(mapa)
    return mapa


def parche_frontera(i, j, di, dj):
    """Clasifica una cara de frontera según su posición y dirección.

    Parámetros: i, j celda propietaria; di, dj dirección de la normal.
    Devuelve: nombre del parche (fuente, viento, cielo, suelo o pared).
    La fuente es la cara superior del cuerpo del vecino a la altura de la
    boca; viento es el borde derecho del dominio; cielo el borde superior;
    suelo la calle; todo lo demás es pared sólida.
    """
    x = X0 + (i + 0.5) * DX
    y = Y0 + (j + 0.5) * DX
    if di == 1 and i == NX - 1:
        return "viento"
    if di == -1 and i == 0 and y >= 8.4:
        return "vientoIzq"
    if dj == 1 and j == NY - 1:
        return "cielo"
    if dj == -1 and j == 0:
        return "suelo"
    if dj == -1 and 1.05 <= x < 1.35 and abs(y - 4.25) < DX:
        return "fuente"
    return "pared"


def generar_malla(destino, mapa):
    """Escribe constant/polyMesh de la malla estructurada con sólidos.

    Parámetros: destino, carpeta del caso; mapa, salida de celdas_activas().
    Devuelve: nada. Caras internas primero y frontera agrupada por parche,
    como exige OpenFOAM; normales saliendo de la celda propietaria.
    """
    puntos = []
    for j in range(NY + 1):
        for i in range(NX + 1):
            for z in (0.0, LZ):
                puntos.append((X0 + i * DX, Y0 + j * DX, z))

    def pid(i, j, k):
        """Índice del punto de la retícula (i, j, k=0/1 en z)."""
        return (j * (NX + 1) + i) * 2 + k

    caras, duenos, vecinos = [], [], []
    parches = {n: [] for n in ("fuente", "viento", "vientoIzq", "cielo", "suelo", "pared",
                               "frente", "fondo")}
    for (i, j), cid in sorted(mapa.items(), key=lambda kv: kv[1]):
        # Cara derecha (+x): vecina activa o frontera.
        if (i + 1, j) in mapa:
            caras.append((pid(i + 1, j, 0), pid(i + 1, j + 1, 0),
                          pid(i + 1, j + 1, 1), pid(i + 1, j, 1)))
            duenos.append(cid)
            vecinos.append(mapa[(i + 1, j)])
        else:
            parches[parche_frontera(i, j, 1, 0)].append(
                ((pid(i + 1, j, 0), pid(i + 1, j + 1, 0),
                  pid(i + 1, j + 1, 1), pid(i + 1, j, 1)), cid))
        # Cara superior (+y).
        if (i, j + 1) in mapa:
            caras.append((pid(i, j + 1, 0), pid(i, j + 1, 1),
                          pid(i + 1, j + 1, 1), pid(i + 1, j + 1, 0)))
            duenos.append(cid)
            vecinos.append(mapa[(i, j + 1)])
        else:
            parches[parche_frontera(i, j, 0, 1)].append(
                ((pid(i, j + 1, 0), pid(i, j + 1, 1),
                  pid(i + 1, j + 1, 1), pid(i + 1, j + 1, 0)), cid))
        # Cara izquierda (-x): solo frontera (la interna la crea la vecina).
        if (i - 1, j) not in mapa:
            parches[parche_frontera(i, j, -1, 0)].append(
                ((pid(i, j, 0), pid(i, j, 1), pid(i, j + 1, 1), pid(i, j + 1, 0)), cid))
        # Cara inferior (-y): solo frontera.
        if (i, j - 1) not in mapa:
            parches[parche_frontera(i, j, 0, -1)].append(
                ((pid(i, j, 0), pid(i + 1, j, 0), pid(i + 1, j, 1), pid(i, j, 1)), cid))
        # Caras vacías 2D en z.
        parches["frente"].append(
            ((pid(i, j, 0), pid(i, j + 1, 0), pid(i + 1, j + 1, 0), pid(i + 1, j, 0)), cid))
        parches["fondo"].append(
            ((pid(i, j, 1), pid(i + 1, j, 1), pid(i + 1, j + 1, 1), pid(i, j + 1, 1)), cid))

    # OpenFOAM exige caras internas primero: se reordenan dueño/vecino juntos.
    n_internas = len(vecinos)
    orden = ["fuente", "viento", "vientoIzq", "cielo", "suelo", "pared", "frente", "fondo"]
    inicios = {}
    for nombre in orden:
        inicios[nombre] = len(caras)
        for cara, dueno in parches[nombre]:
            caras.append(cara)
            duenos.append(dueno)

    carpeta = os.path.join(destino, "constant", "polyMesh")
    os.makedirs(carpeta, exist_ok=True)

    def escribir(nombre, clase, cuerpo):
        """Escribe un archivo de la malla con su cabecera FoamFile."""
        with open(os.path.join(carpeta, nombre), "w") as f:
            f.write("FoamFile { version 2.0; format ascii; class %s; "
                    "location \"constant/polyMesh\"; object %s; }\n%s"
                    % (clase, nombre, cuerpo))

    escribir("points", "vectorField",
             "%d\n(\n%s\n)\n" % (len(puntos),
                                 "\n".join("(%.6f %.6f %.6f)" % p for p in puntos)))
    escribir("faces", "faceList",
             "%d\n(\n%s\n)\n" % (len(caras),
                                 "\n".join("4(%d %d %d %d)" % c for c in caras)))
    escribir("owner", "labelList",
             "%d\n(\n%s\n)\n" % (len(duenos), "\n".join(str(d) for d in duenos)))
    escribir("neighbour", "labelList",
             "%d\n(\n%s\n)\n" % (len(vecinos), "\n".join(str(v) for v in vecinos)))
    tipos = {"frente": "empty", "fondo": "empty", "fuente": "patch",
             "viento": "patch", "vientoIzq": "patch", "cielo": "patch"}
    cuerpo = "%d\n(\n" % len(orden)
    for nombre in orden:
        cuerpo += ("    %s { type %s; nFaces %d; startFace %d; }\n"
                   % (nombre, tipos.get(nombre, "wall"), len(parches[nombre]),
                      inicios[nombre]))
    cuerpo += ")\n"
    escribir("boundary", "polyBoundaryMesh", cuerpo)
    print("malla: %d celdas, %d caras (%d internas), fuente=%d caras"
          % (len(mapa), len(caras), n_internas, len(parches["fuente"])))


def escribir_archivo(ruta, contenido):
    """Escribe un archivo de texto creando las carpetas que falten."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w") as f:
        f.write(contenido)


def cabecera(clase, objeto):
    """Devuelve la cabecera FoamFile de un diccionario o campo."""
    return ("FoamFile { version 2.0; format ascii; class %s; object %s; }\n"
            % (clase, objeto))


def generar_constantes(destino):
    """Escribe constant/: aire Boussinesq, gravedad y turbulencia k-omega SST.

    Parámetros: destino, carpeta del caso. Devuelve: nada.
    """
    escribir_archivo(os.path.join(destino, "constant/physicalProperties"),
                     cabecera("dictionary", "physicalProperties") + """
thermoType { type heRhoThermo; mixture pureMixture; transport const;
    thermo eConst; equationOfState Boussinesq; specie specie;
    energy sensibleInternalEnergy; }
mixture {
    specie { molWeight 28.96; }
    equationOfState { rho0 1.2; T0 288.15; beta 3.47e-03; }
    thermodynamics { Cv 718; Hf 0; }
    transport { mu 1.82e-05; Pr 0.71; }
}
""")
    escribir_archivo(os.path.join(destino, "constant/g"),
                     cabecera("uniformDimensionedVectorField", "g")
                     + "dimensions [0 1 -2 0 0 0 0]; value (0 -9.81 0);\n")
    escribir_archivo(os.path.join(destino, "constant/momentumTransport"),
                     cabecera("dictionary", "momentumTransport")
                     + "simulationType RAS;\nRAS { model kOmegaSST; turbulence on; }\n")
    escribir_archivo(os.path.join(destino, "constant/pRef"),
                     cabecera("uniformDimensionedScalarField", "pRef")
                     + "dimensions [1 -1 -2 0 0 0 0]; value 0;\n")
    escribir_archivo(os.path.join(destino, "constant/fvModels"),
                     cabecera("dictionary", "fvModels") + "// Sin modelos extra.\n")


def generar_sistema(destino, fin, intervalo):
    """Escribe system/: controlDict con transporte de humo, esquemas y solver.

    Parámetros: destino (carpeta), fin (tiempo final en s), intervalo de
    escritura en s. Devuelve: nada. El humo se resuelve con la función
    scalarTransport de OpenFOAM (difusividad molecular + turbulenta,
    Schmidt turbulento 0.85), como en el tutorial stackPlume.
    """
    escribir_archivo(os.path.join(destino, "system/controlDict"),
                     cabecera("dictionary", "controlDict") + """
solver fluid;
startFrom startTime;
startTime 0;
stopAt endTime;
endTime %s;
deltaT 0.001;
adjustTimeStep yes;
maxCo 5;
maxDeltaT 0.1;
writeControl adjustableRunTime;
writeInterval %s;
purgeWrite 0;
writeFormat ascii;
writePrecision 6;
writeCompression off;
timeFormat general;
timePrecision 6;
runTimeModifiable false;
functions
{
    humoTransporte
    {
        type scalarTransport;
        libs ("libsolverFunctionObjects.so");
        field humo;
        schemesField k;
        solverField k;
        diffusivity viscosity;
        alphal 1;
        alphat 1.18;
        writeControl writeTime;
    }
}
""" % (fin, intervalo))
    escribir_archivo(os.path.join(destino, "system/fvSchemes"),
                     cabecera("dictionary", "fvSchemes") + """
ddtSchemes { default Euler; }
gradSchemes { default Gauss linear; }
divSchemes
{
    default none;
    div(phi,U) Gauss limitedLinearV 1;
    div(phi,h) Gauss limitedLinear 1;
    div(phi,e) Gauss limitedLinear 1;
    div(phi,K) Gauss linear;
    div(phi,(p|rho)) Gauss linear;
    div(phi,Ekp) Gauss linear;
    div(phi,k) Gauss limitedLinear 1;
    div(phi,omega) Gauss limitedLinear 1;
    div(((rho*nuEff)*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes { default corrected; }
wallDist { method meshWave; }
""")
    escribir_archivo(os.path.join(destino, "system/fvSolution"),
                     cabecera("dictionary", "fvSolution") + """
solvers
{
    "rho.*" { solver PCG; preconditioner DIC; tolerance 0; relTol 0; }
    p_rgh { solver GAMG; smoother GaussSeidel; tolerance 1e-7; relTol 0.05; nPreSweeps 1; nPostSweeps 2; cacheAgglomeration true; agglomerator faceAreaPair; mergeLevels 1; }
    p_rghFinal { $p_rgh; relTol 0; }
    "(U|h|e|k|omega)" { solver PBiCGStab; preconditioner DILU; tolerance 1e-7; relTol 0.1; }
    "(U|h|e|k|omega)Final" { solver PBiCGStab; preconditioner DILU; tolerance 1e-7; relTol 0; }
}
PIMPLE
{
    momentumPredictor yes;
    nOuterCorrectors 1;
    nCorrectors 2;
    nNonOrthogonalCorrectors 0;
    pRefCell 0;
    pRefValue 0;
}
relaxationFactors { equations { ".*" 1; } }
""")
    escribir_archivo(os.path.join(destino, "system/decomposeParDict"),
                     cabecera("dictionary", "decomposeParDict") + """
numberOfSubdomains 4;
method simple;
simpleCoeffs { n (2 2 1); delta 0.001; }
""")


PARCHES = ["fuente", "viento", "vientoIzq", "cielo", "suelo", "pared"]


def bloque_parches(entradas):
    """Arma el boundaryField desde un dict parche -> cuerpo.

    Parámetros: entradas, dict con el cuerpo de cada parche no vacío.
    Devuelve: texto del boundaryField con frente/fondo como empty.
    """
    texto = "boundaryField\n{\n"
    for nombre in PARCHES:
        texto += "    %s { %s }\n" % (nombre, entradas[nombre])
    texto += "    frente { type empty; }\n    fondo { type empty; }\n}\n"
    return texto


def campo_inicial(mapa, funcion):
    """Devuelve el internalField no uniforme evaluando funcion(x, y) por celda.

    Parámetros: mapa de celdas activas; funcion(x, y) devuelve texto del valor.
    Devuelve: texto «nonuniform List<...> N (...)» listo para el archivo 0/.
    """
    valores = [None] * len(mapa)
    for (i, j), cid in mapa.items():
        valores[cid] = funcion(X0 + (i + 0.5) * DX, Y0 + (j + 0.5) * DX)
    return "nonuniform List<scalar> %d\n(\n%s\n)" % (len(valores), "\n".join(valores))


def generar_campos(destino, mapa, viento_x):
    """Escribe los campos 0/ para un signo de viento dado.

    Parámetros: destino (carpeta), mapa de celdas, viento_x (+1.5 alejándose
    de la fachada, -1.5 hacia la fachada, en m/s). Devuelve: nada.
    Exterior a 5 °C con el viento ya establecido; tu cuarto a 21 °C en calma;
    la fuente exhala a 0.3 m/s hacia arriba, a 40 °C y con humo = 1.
    """
    def temp_inicial(x, y):
        """Temperatura inicial: 21 °C en tu cuarto, 5 °C en el exterior."""
        return "294.15" if (-3.4 <= x < 0.0 and y >= 5.6) else "278.15"

    def viento_inicial(x, y):
        """Velocidad inicial: viento establecido fuera, calma en tu cuarto."""
        if -3.4 <= x < 0.0 and y >= 5.6:
            return "(0 0 0)"          # tu cuarto en calma
        if x < -3.4 and y < 8.4:
            return "(0 0 0)"          # franja trasera cerrada, sin chorro
        return "(%s 0 0)" % viento_x

    valores_u = [None] * len(mapa)
    for (i, j), cid in mapa.items():
        valores_u[cid] = viento_inicial(X0 + (i + 0.5) * DX, Y0 + (j + 0.5) * DX)
    u_inicial = ("nonuniform List<vector> %d\n(\n%s\n)"
                 % (len(valores_u), "\n".join(valores_u)))

    # El borde de barlovento impone el viento; el de sotavento es salida libre.
    u_viento = ("type fixedValue; value uniform (%s 0 0);" % viento_x
                if viento_x < 0 else
                "type pressureInletOutletVelocity; inletValue uniform (%s 0 0);"
                " value uniform (%s 0 0);" % (viento_x, viento_x))
    u_viento_izq = ("type fixedValue; value uniform (%s 0 0);" % viento_x
                    if viento_x > 0 else
                    "type pressureInletOutletVelocity; inletValue uniform (%s 0 0);"
                    " value uniform (%s 0 0);" % (viento_x, viento_x))
    p_viento = ("type fixedFluxPressure; value uniform 0;" if viento_x < 0
                else "type fixedValue; value uniform 0;")
    p_viento_izq = ("type fixedFluxPressure; value uniform 0;" if viento_x > 0
                    else "type fixedValue; value uniform 0;")

    campos = {}
    campos["U"] = ("volVectorField", "[0 1 -1 0 0 0 0]", u_inicial, {
        "fuente": "type fixedValue; value uniform (0 0.3 0);",
        "viento": u_viento,
        "vientoIzq": u_viento_izq,
        "cielo": ("type pressureInletOutletVelocity; value uniform (%s 0 0);"
                  % viento_x),
        "suelo": "type noSlip;",
        "pared": "type noSlip;"})
    campos["T"] = ("volScalarField", "[0 0 0 1 0 0 0]",
                   campo_inicial(mapa, temp_inicial), {
        "fuente": "type fixedValue; value uniform 313.15;",
        "viento": "type inletOutlet; inletValue uniform 278.15; value uniform 278.15;",
        "vientoIzq": "type inletOutlet; inletValue uniform 278.15; value uniform 278.15;",
        "cielo": "type inletOutlet; inletValue uniform 278.15; value uniform 278.15;",
        "suelo": "type zeroGradient;",
        "pared": "type zeroGradient;"})
    campos["humo"] = ("volScalarField", "[0 0 0 0 0 0 0]", "uniform 0", {
        "fuente": "type fixedValue; value uniform 1;",
        "viento": "type inletOutlet; inletValue uniform 0; value uniform 0;",
        "vientoIzq": "type inletOutlet; inletValue uniform 0; value uniform 0;",
        "cielo": "type inletOutlet; inletValue uniform 0; value uniform 0;",
        "suelo": "type zeroGradient;",
        "pared": "type zeroGradient;"})
    for nombre in ("p", "p_rgh"):
        campos[nombre] = ("volScalarField", "[1 -1 -2 0 0 0 0]", "uniform 0", {
            "fuente": "type fixedFluxPressure; value uniform 0;",
            "viento": p_viento,
            "vientoIzq": p_viento_izq,
            "cielo": "type fixedValue; value uniform 0;",
            "suelo": "type fixedFluxPressure; value uniform 0;",
            "pared": "type fixedFluxPressure; value uniform 0;"})
    campos["k"] = ("volScalarField", "[0 2 -2 0 0 0 0]", "uniform 0.01", {
        "fuente": "type inletOutlet; inletValue uniform 0.001; value uniform 0.001;",
        "viento": "type inletOutlet; inletValue uniform 0.03; value uniform 0.03;",
        "vientoIzq": "type inletOutlet; inletValue uniform 0.03; value uniform 0.03;",
        "cielo": "type inletOutlet; inletValue uniform 0.03; value uniform 0.03;",
        "suelo": "type kLowReWallFunction; value uniform 1e-4;",
        "pared": "type kLowReWallFunction; value uniform 1e-4;"})
    campos["omega"] = ("volScalarField", "[0 0 -1 0 0 0 0]", "uniform 5", {
        "fuente": "type inletOutlet; inletValue uniform 5; value uniform 5;",
        "viento": "type inletOutlet; inletValue uniform 5; value uniform 5;",
        "vientoIzq": "type inletOutlet; inletValue uniform 5; value uniform 5;",
        "cielo": "type inletOutlet; inletValue uniform 5; value uniform 5;",
        "suelo": "type omegaWallFunction; value uniform 1;",
        "pared": "type omegaWallFunction; value uniform 1;"})
    campos["alphat"] = ("volScalarField", "[1 -1 -1 0 0 0 0]", "uniform 0", {
        "fuente": "type calculated; value uniform 0;",
        "viento": "type calculated; value uniform 0;",
        "vientoIzq": "type calculated; value uniform 0;",
        "cielo": "type calculated; value uniform 0;",
        "suelo": "type compressible::alphatJayatillekeWallFunction; Prt 0.85; value uniform 0;",
        "pared": "type compressible::alphatJayatillekeWallFunction; Prt 0.85; value uniform 0;"})
    campos["nut"] = ("volScalarField", "[0 2 -1 0 0 0 0]", "uniform 0", {
        "fuente": "type calculated; value uniform 0;",
        "viento": "type calculated; value uniform 0;",
        "vientoIzq": "type calculated; value uniform 0;",
        "cielo": "type calculated; value uniform 0;",
        "suelo": "type nutkWallFunction; value uniform 0;",
        "pared": "type nutkWallFunction; value uniform 0;"})
    for nombre, (clase, dims, interno, parches) in campos.items():
        escribir_archivo(os.path.join(destino, "0", nombre),
                         cabecera(clase, nombre)
                         + "dimensions %s;\ninternalField %s;\n" % (dims, interno)
                         + bloque_parches(parches))


def main():
    """Punto de entrada: genera caso-favor y caso-contra en la carpeta dada."""
    base = sys.argv[1]
    fin = float(sys.argv[2]) if len(sys.argv) > 2 else 120
    mapa = celdas_activas()
    for nombre, viento in (("caso-favor", -1.5), ("caso-contra", 1.5)):
        destino = os.path.join(base, nombre)
        if os.path.exists(destino):
            shutil.rmtree(destino)
        os.makedirs(destino)
        generar_malla(destino, mapa)
        generar_constantes(destino)
        generar_sistema(destino, fin, 2)
        generar_campos(destino, mapa, viento)
        print("caso listo:", destino, "viento_x =", viento)


if __name__ == "__main__":
    main()
