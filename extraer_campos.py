#!/usr/bin/env python3
"""Extrae campos y cifras de los casos vecino-balcon-humo ya reconstruidos.

Lee humo, U y T de cada tiempo escrito (cada 2 s hasta 120 s), los pasa a la
retícula regular de 5 cm (NaN en sólidos) y calcula las cifras del vídeo:
concentración media del trazador en tu cuarto y junto a la almohada, en ppm
del trazador de la fuente (fuente = 1 = 1 000 000 ppm), y el instante en que
el humo llega a la ventana. Uso: extraer_campos.py <carpeta-base>
"""
import json
import os
import re
import sys

import numpy as np

DX = 0.05
X0, X1, Y0, Y1 = -4.0, 7.0, 0.0, 9.6
NX = int(round((X1 - X0) / DX))
NY = int(round((Y1 - Y0) / DX))


def es_solido(x, y):
    """Dice si el centro (x, y) es sólido; misma geometría que generar_casos."""
    if -3.4 <= x < 0.0 and y < 5.6:
        return True
    if -0.25 <= x < 0.0 and not (6.1 <= y < 7.6):
        return True
    if -3.4 <= x < 0.0 and y >= 8.4:
        return True
    if 0.0 <= x < 1.7 and 2.6 <= y < 2.8:
        return True
    if 0.0 <= x < 1.7 and 5.4 <= y < 5.6:
        return True
    if 1.05 <= x < 1.35 and 2.8 <= y < 4.2:
        return True
    return False


def mapa_celdas():
    """Devuelve lista de (i, j) por índice de celda, en orden de la malla."""
    celdas = []
    for j in range(NY):
        for i in range(NX):
            if not es_solido(X0 + (i + 0.5) * DX, Y0 + (j + 0.5) * DX):
                celdas.append((i, j))
    return celdas


def leer_campo(ruta, vector=False):
    """Lee el internalField de un campo OpenFOAM en ascii.

    Parámetros: ruta del archivo; vector=True si es volVectorField.
    Devuelve: array (n,) escalar o (n, 3) vectorial.
    """
    texto = open(ruta).read()
    m = re.search(r"internalField\s+nonuniform[^;]*?\(\s*(.*?)\s*\)\s*;",
                  texto, re.S)
    if m is None:
        m2 = re.search(r"internalField\s+uniform\s+(\([^)]*\)|[\d.eE+-]+)\s*;", texto)
        valor = m2.group(1)
        if vector:
            return np.tile(np.fromstring(valor.strip("()"), sep=" "), (1, 1))
        return np.array([float(valor)])
    cuerpo = m.group(1)
    if vector:
        filas = re.findall(r"\(([^)]*)\)", cuerpo)
        return np.array([[float(v) for v in f.split()] for f in filas])
    return np.fromstring(cuerpo, sep=" ")


def a_reticula(valores, celdas, componentes=1):
    """Pasa valores por celda a la retícula (NY, NX) o (comp, NY, NX) con NaN."""
    if componentes == 1:
        rejilla = np.full((NY, NX), np.nan, dtype=np.float32)
        for (i, j), v in zip(celdas, valores):
            rejilla[j, i] = v
        return rejilla
    rejilla = np.full((componentes, NY, NX), np.nan, dtype=np.float32)
    for (i, j), v in zip(celdas, valores):
        rejilla[:, j, i] = v[:componentes]
    return rejilla


def media_caja(campo, x_min, x_max, y_min, y_max):
    """Media de un campo en una caja en metros, ignorando sólidos (NaN)."""
    i0, i1 = int((x_min - X0) / DX), int((x_max - X0) / DX)
    j0, j1 = int((y_min - Y0) / DX), int((y_max - Y0) / DX)
    return float(np.nanmean(campo[j0:j1, i0:i1]))


def procesar_caso(base, nombre, celdas):
    """Extrae un caso: guarda campos_<nombre>.npz y devuelve sus cifras.

    Parámetros: base (carpeta con caso-favor/caso-contra), nombre corto
    ('favor' o 'contra') y celdas de mapa_celdas(). Devuelve: dict de cifras
    con series temporales en ppm de trazador.
    """
    carpeta = os.path.join(base, "caso-" + nombre)
    tiempos = sorted(float(d) for d in os.listdir(carpeta)
                     if re.fullmatch(r"\d+(\.\d+)?", d) and float(d) > 0)
    humos, velocidades, temperaturas = [], [], []
    for t in tiempos:
        carpeta_t = os.path.join(carpeta, ("%g" % t))
        humos.append(a_reticula(leer_campo(os.path.join(carpeta_t, "humo")), celdas))
        velocidades.append(a_reticula(
            leer_campo(os.path.join(carpeta_t, "U"), vector=True), celdas, 2))
        temperaturas.append(a_reticula(
            leer_campo(os.path.join(carpeta_t, "T")), celdas))
    humo = np.stack(humos)
    np.savez_compressed(
        os.path.join(base, "campos_%s.npz" % nombre),
        tiempos=np.array(tiempos), humo=humo,
        velocidad=np.stack(velocidades), temperatura=np.stack(temperaturas))
    cuarto = [media_caja(h, -3.3, -0.3, 5.65, 8.35) * 1e6 for h in humo]
    almohada = [media_caja(h, -2.8, -2.2, 6.0, 6.6) * 1e6 for h in humo]
    ventana = [media_caja(h, -0.25, 0.3, 6.1, 7.6) * 1e6 for h in humo]
    llegada = next((t for t, v in zip(tiempos, ventana) if v > 100.0), None)
    cifras = {
        "tiempos": tiempos, "cuarto_ppm": cuarto, "almohada_ppm": almohada,
        "ventana_ppm": ventana, "llegada_ventana_s": llegada,
        "cuarto_final_ppm": cuarto[-1], "almohada_final_ppm": almohada[-1],
        "cuarto_max_ppm": max(cuarto), "almohada_max_ppm": max(almohada),
    }
    print(nombre, "cuarto final %.1f ppm, almohada %.1f ppm, llegada ventana %s s"
          % (cuarto[-1], almohada[-1], llegada))
    return cifras


def main():
    """Punto de entrada: procesa ambos casos y escribe numeros.json."""
    base = sys.argv[1]
    celdas = mapa_celdas()
    numeros = {nombre: procesar_caso(base, nombre, celdas)
               for nombre in ("favor", "contra")}
    with open(os.path.join(base, "numeros.json"), "w") as f:
        json.dump(numeros, f, indent=1)
    print("numeros.json listo")


if __name__ == "__main__":
    main()
