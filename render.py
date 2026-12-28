#!/usr/bin/env python3
"""Render del vídeo Reox Lab «vecino-balcon-humo» (1080x1920, 30 fps, 45 s).

Serie Aire en casa en invierno. Compone los campos OpenFOAM de
campos_favor.npz / campos_contra.npz en una fachada detallada con dos
balcones: gancho con la pluma subiendo, mecanismo anotado, contraste
viento a favor contra viento en contra con la misma escala de humo y
gráfica en vivo, fragmento de código, veredicto, leyenda BALCON y la
tarjeta oficial exacta al cierre. Partículas trazadoras advectadas con
la velocidad simulada. Uso: render.py <dir-build> <salida.mp4>
"""
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS, DUR = 1080, 1920, 30, 45.0
FONDO = (16, 12, 18)
VINO = (92, 24, 40)
DORADO = (212, 164, 55)
CREMA = (245, 238, 226)
GRIS = (178, 170, 162)
TEAL = (64, 196, 190)
ROJO = (232, 92, 76)
FUENTE = "/home/rixuko/.fonts/Montserrat-Variable.ttf"
FUENTE_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
DX = 0.05
X0, Y0 = -4.0, 0.0


def fuente(tam, peso="Bold"):
    """Devuelve la fuente Montserrat del tamaño y peso pedidos."""
    f = ImageFont.truetype(FUENTE, tam)
    try:
        f.set_variation_by_name(peso)
    except Exception:
        pass
    return f


def texto(d, xy, s, tam, color=CREMA, peso="Bold", ancla="la", espaciado=8):
    """Dibuja texto (multilínea) y devuelve la y inferior de su caja."""
    f = fuente(tam, peso)
    d.multiline_text(xy, s, font=f, fill=color, anchor=ancla, spacing=espaciado,
                     align="center" if ancla[0] == "m" else "left")
    return d.multiline_textbbox(xy, s, font=f, anchor=ancla, spacing=espaciado)[3]


def lut_humo():
    """Tabla de color del humo: violeta oscuro a crema brillante.

    La luminancia crece con la concentración para leerse sin depender
    solo del tono; la misma tabla y escala sirven en ambos casos.
    """
    paradas = [(0.0, (42, 40, 62)), (0.3, (96, 88, 114)),
               (0.55, (152, 140, 152)), (0.8, (208, 194, 182)),
               (1.0, (252, 244, 228))]
    lut = np.zeros((256, 4), dtype=np.uint8)
    for i in range(256):
        v = i / 255.0
        for (v0, c0), (v1, c1) in zip(paradas, paradas[1:]):
            if v0 <= v <= v1:
                f = (v - v0) / (v1 - v0)
                lut[i, :3] = [c0[k] + f * (c1[k] - c0[k]) for k in range(3)]
                break
        lut[i, 3] = int(215 * min(1.0, v * 1.5))
    lut[0, 3] = 0
    return lut


LUT = lut_humo()


class Datos:
    """Campos simulados y series de ambos casos, con interpolación."""

    def __init__(self, base):
        """Carga campos_favor/contra.npz y numeros.json desde ``base``."""
        self.casos = {}
        for caso in ("favor", "contra"):
            d = np.load(Path(base) / ("campos_%s.npz" % caso))
            self.casos[caso] = {k: d[k] for k in d.files}
        self.numeros = json.loads((Path(base) / "numeros.json").read_text())
        self.logo = Image.open(Path(base) / "logo-v2.png").convert("RGB")
        self.tarjeta = Image.open(
            Path(base) / "tarjeta-suscripcion-oficial.png").convert("RGB")

    def campo(self, caso, t):
        """Devuelve (humo, velocidad) interpolados en el tiempo t en segundos."""
        d = self.casos[caso]
        tiempos = d["tiempos"]
        i = int(np.clip(np.searchsorted(tiempos, t) - 1, 0, len(tiempos) - 2))
        f = float(np.clip((t - tiempos[i]) / (tiempos[i + 1] - tiempos[i]), 0, 1))
        humo = np.nan_to_num(d["humo"][i] * (1 - f) + d["humo"][i + 1] * f)
        vel = np.nan_to_num(d["velocidad"][i] * (1 - f) + d["velocidad"][i + 1] * f)
        return humo, vel

    def ppm(self, caso, t, serie="cuarto_ppm"):
        """Devuelve los ppm de trazador de una serie al tiempo t."""
        n = self.numeros[caso]
        return float(np.interp(t, n["tiempos"], n[serie]))


def trayectorias(datos, caso, n=240, semilla=11):
    """Advecta partículas desde la boca del vecino con la velocidad simulada.

    Cada partícula nace junto a la fuente en un instante escalonado y se
    integra con pasos de 0.5 s de simulación hasta 90 s; al salir del
    dominio o cumplir 45 s renace en la fuente. Devuelve (181, n, 2) en
    metros, con NaN donde la partícula aún no nace.
    """
    rng = np.random.default_rng(semilla)
    pasos = 181
    pos = np.full((n, 2), np.nan)
    edad = rng.uniform(0, 45, n)
    salida = np.full((pasos, n, 2), np.nan)
    for s in range(pasos):
        t = s * 0.5
        _, vel = datos.campo(caso, min(t, 90.0))
        for p in range(n):
            edad[p] += 0.5
            if np.isnan(pos[p, 0]) or edad[p] > 45:
                pos[p] = [1.2 + rng.normal(0, 0.05), 4.3 + rng.normal(0, 0.04)]
                edad[p] = rng.uniform(0, 2)
            i = int((pos[p, 0] - X0) / DX)
            j = int((pos[p, 1] - Y0) / DX)
            if 0 <= i < vel.shape[2] and 0 <= j < vel.shape[1]:
                pos[p, 0] += vel[0, j, i] * 0.5 + rng.normal(0, 0.012)
                pos[p, 1] += vel[1, j, i] * 0.5 + rng.normal(0, 0.012)
            if not (-3.9 < pos[p, 0] < 6.9 and 0.1 < pos[p, 1] < 9.5):
                pos[p] = [np.nan, np.nan]
            salida[s, p] = pos[p]
    return salida


class Vista:
    """Transformación mundo (metros) -> píxeles para un rectángulo dado."""

    def __init__(self, rect, mundo):
        """rect=(x0,y0,x1,y1) px; mundo=(xmin,ymin,xmax,ymax) en metros."""
        self.rect = rect
        self.mundo = mundo
        self.sx = (rect[2] - rect[0]) / (mundo[2] - mundo[0])
        self.sy = (rect[3] - rect[1]) / (mundo[3] - mundo[1])

    def px(self, x, y):
        """Convierte un punto en metros a píxeles (y crece hacia abajo)."""
        return (self.rect[0] + (x - self.mundo[0]) * self.sx,
                self.rect[3] - (y - self.mundo[1]) * self.sy)

    def caja(self, x0, y0, x1, y1):
        """Convierte una caja en metros a caja PIL en píxeles."""
        a = self.px(x0, y1)
        b = self.px(x1, y0)
        return [a[0], a[1], b[0], b[1]]


def capa_humo(humo, vista):
    """Rasteriza el campo de humo en el rectángulo de la vista.

    Escala logarítmica fija: 10 ppm de trazador apenas se ve y
    50 000 ppm satura; idéntica en ambos casos y en todo el vídeo.
    """
    xmin, ymin, xmax, ymax = vista.mundo
    i0, i1 = int((xmin - X0) / DX), int((xmax - X0) / DX)
    j0, j1 = int((ymin - Y0) / DX), int((ymax - Y0) / DX)
    recorte = humo[j0:j1, i0:i1]
    ppm = np.maximum(recorte, 0) * 1e6
    v = np.clip((np.log10(ppm + 1.0) - 1.0) / (5.0 - 1.0), 0, 1)
    idx = (v * 255).astype(np.uint8)
    rgba = LUT[idx]
    img = Image.fromarray(np.flipud(rgba), "RGBA")
    ancho = int(vista.rect[2] - vista.rect[0])
    alto = int(vista.rect[3] - vista.rect[1])
    return img.resize((ancho, alto), Image.BICUBIC).filter(
        ImageFilter.GaussianBlur(2))


def dibujar_escena(img, vista, humo, particulas, t_video, detalle=True):
    """Dibuja la fachada completa con el humo y las partículas encima.

    Parámetros: imagen destino, vista, campo de humo, posiciones de
    partículas en metros (o None), tiempo del vídeo para el brasa del
    cigarro y detalle (mobiliario fino solo en la vista grande).
    """
    capa = Image.new("RGBA", img.size, (0, 0, 0, 0))
    img_original = img
    img = capa
    d = ImageDraw.Draw(img, "RGBA")
    r = vista.rect
    # Cielo nocturno de invierno con degradado y estrellas fijas.
    for k in range(24):
        f = k / 23
        color = (int(14 + 22 * f), int(18 + 20 * f), int(38 + 26 * f))
        d.rectangle([r[0], r[1] + f * (r[3] - r[1]), r[2],
                     r[1] + (k + 1) / 24 * (r[3] - r[1])], fill=color)
    rng = np.random.default_rng(5)
    for sx, sy in zip(rng.uniform(0.2, 2.8, 40), rng.uniform(6.4, 8.9, 40)):
        x, y = vista.px(sx, sy)
        d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(220, 226, 240, 160))
    luna = vista.px(2.55, 8.45)
    d.ellipse([luna[0] - 26, luna[1] - 26, luna[0] + 26, luna[1] + 26],
              fill=(238, 232, 205))
    d.ellipse([luna[0] - 6, luna[1] - 30, luna[0] + 34, luna[1] + 18],
              fill=(30, 36, 62))
    # Edificio: bloque, interiores cálidos y muro de fachada.
    d.rectangle(vista.caja(-3.4, 1.6, 0.0, 8.4), fill=(58, 44, 48))
    d.rectangle(vista.caja(-3.4, 5.6, -0.25, 8.4), fill=(96, 62, 44))   # tu cuarto
    d.rectangle(vista.caja(-3.4, 2.8, -0.25, 5.4), fill=(70, 54, 52))   # piso vecino
    d.rectangle(vista.caja(-0.25, 1.6, 0.0, 8.4), fill=(122, 88, 70))   # fachada
    for y in np.arange(1.8, 8.4, 0.28):                                  # hiladas
        a, b = vista.px(-0.25, y), vista.px(0.0, y)
        d.line([a, b], fill=(96, 68, 54), width=2)
    d.rectangle(vista.caja(-3.4, 8.4, 0.35, 8.62), fill=(44, 36, 42))   # cornisa
    d.rectangle(vista.caja(-3.4, 5.4, -0.25, 5.6), fill=(80, 58, 46))   # tu piso
    # Tu cuarto: cama con almohada, lámpara, cuadro, radiador, tapete.
    d.rectangle(vista.caja(-3.25, 5.6, -1.35, 5.95), fill=(70, 52, 78))
    d.rectangle(vista.caja(-3.25, 5.95, -2.15, 6.22), fill=(150, 64, 72))
    d.rectangle(vista.caja(-3.2, 6.05, -2.62, 6.38), fill=(245, 238, 226))
    d.rectangle(vista.caja(-3.3, 5.6, -3.18, 6.55), fill=(52, 38, 44))
    d.rectangle(vista.caja(-1.15, 5.6, -0.35, 6.05), fill=(200, 196, 188))
    for x in np.arange(-1.1, -0.4, 0.12):
        a, b = vista.px(x, 5.62), vista.px(x, 6.03)
        d.line([a, b], fill=(150, 146, 140), width=3)
    d.rectangle(vista.caja(-2.9, 7.35, -2.1, 8.05), outline=DORADO, width=4)
    d.rectangle(vista.caja(-2.82, 7.43, -2.18, 7.97), fill=(52, 74, 96))
    lam = vista.px(-1.55, 6.55)
    d.polygon([(lam[0] - 26, lam[1]), (lam[0] + 26, lam[1]),
               (lam[0] + 15, lam[1] - 38), (lam[0] - 15, lam[1] - 38)],
              fill=(246, 205, 120))
    d.line([lam, vista.px(-1.55, 5.6)], fill=(40, 32, 36), width=5)
    if detalle:
        d.rectangle(vista.caja(-2.6, 5.6, -0.7, 5.68), fill=(120, 52, 60))
    # Piso del vecino: sofá, tele encendida y puerta del balcón cerrada.
    d.rectangle(vista.caja(-3.2, 2.8, -1.9, 3.35), fill=(56, 66, 84))
    d.rectangle(vista.caja(-3.2, 3.35, -1.9, 3.75), fill=(66, 78, 98))
    d.rectangle(vista.caja(-1.55, 3.35, -0.85, 4.15), fill=(120, 180, 205))
    d.rectangle(vista.caja(-1.55, 3.35, -0.85, 4.15), outline=(30, 28, 34), width=4)
    # Balcones: losas, barandales, macetas y silla.
    for piso in (2.8, 5.6):
        d.rectangle(vista.caja(0.0, piso - 0.2, 1.7, piso), fill=(140, 128, 118))
        d.rectangle(vista.caja(0.0, piso - 0.2, 1.7, piso - 0.12),
                    fill=(104, 94, 88))
        for x in np.arange(0.08, 1.7, 0.16):
            a, b = vista.px(x, piso), vista.px(x, piso + 1.05)
            d.line([a, b], fill=(196, 178, 150), width=3)
        a, b = vista.px(0.0, piso + 1.05), vista.px(1.7, piso + 1.05)
        d.line([a, b], fill=(220, 198, 164), width=6)
        a, b = vista.px(1.7, piso), vista.px(1.7, piso + 1.05)
        d.line([a, b], fill=(220, 198, 164), width=5)
    for x, piso in ((0.35, 5.6), (0.3, 2.8)):
        d.rectangle(vista.caja(x - 0.14, piso, x + 0.14, piso + 0.26),
                    fill=(150, 80, 52))
        for dx, dy in ((-0.12, 0.42), (0, 0.55), (0.12, 0.42)):
            c = vista.px(x + dx, piso + dy)
            d.ellipse([c[0] - 17, c[1] - 17, c[0] + 17, c[1] + 17],
                      fill=(62, 116, 72))
    # Calle, farola y árbol sin hojas.
    d.rectangle(vista.caja(-3.6, 1.6, 3.0, 2.05), fill=(38, 38, 46))
    far = vista.px(2.45, 2.05)
    d.line([far, vista.px(2.45, 4.6)], fill=(70, 72, 80), width=7)
    foco = vista.px(2.45, 4.68)
    d.ellipse([foco[0] - 15, foco[1] - 15, foco[0] + 15, foco[1] + 15],
              fill=(250, 214, 130))
    d.ellipse([foco[0] - 55, foco[1] - 55, foco[0] + 55, foco[1] + 55],
              fill=(250, 214, 130, 36))
    tronco = vista.px(2.05, 2.05)
    d.line([tronco, vista.px(2.05, 3.5)], fill=(58, 44, 38), width=9)
    for fin in ((1.65, 4.15), (2.05, 4.45), (2.42, 4.1)):
        d.line([vista.px(2.05, 3.5), vista.px(*fin)], fill=(58, 44, 38), width=5)
    # Capa de humo simulada sobre la escena.
    img.alpha_composite(capa_humo(humo, vista), (int(r[0]), int(r[1])))
    d = ImageDraw.Draw(img, "RGBA")
    # Ventana abierta: marco y hoja entreabierta hacia afuera.
    d.rectangle(vista.caja(-0.25, 6.1, 0.0, 7.6), outline=(232, 224, 210), width=6)
    a, b = vista.px(0.0, 7.6), vista.px(0.62, 7.32)
    c, e = vista.px(0.62, 5.95), vista.px(0.0, 6.1)
    d.polygon([a, b, c, e], fill=(150, 200, 220, 90), outline=(232, 224, 210))
    d.line([vista.px(-0.25, 6.85), vista.px(0.0, 6.85)], fill=(232, 224, 210), width=4)
    # El vecino de pie fumando: cuerpo, cabeza, brazo y brasa pulsante.
    base = vista.px(1.2, 2.8)
    cadera = vista.px(1.2, 3.72)
    hombro = vista.px(1.2, 4.32)
    cabeza = vista.px(1.2, 4.58)
    d.line([vista.px(1.1, 2.8), cadera], fill=(44, 46, 64), width=17)
    d.line([vista.px(1.32, 2.8), cadera], fill=(52, 54, 74), width=17)
    d.line([cadera, hombro], fill=(128, 52, 58), width=30)
    d.ellipse([cabeza[0] - 17, cabeza[1] - 19, cabeza[0] + 17, cabeza[1] + 19],
              fill=(222, 178, 148))
    d.arc([cabeza[0] - 17, cabeza[1] - 21, cabeza[0] + 17, cabeza[1] + 12],
          180, 360, fill=(46, 36, 34), width=9)
    mano = vista.px(1.08, 4.42)
    d.line([hombro, vista.px(1.34, 3.95), mano], fill=(128, 52, 58), width=13)
    brasa = 5 + 3 * math.sin(t_video * 5.0)
    d.ellipse([mano[0] - brasa, mano[1] - brasa, mano[0] + brasa, mano[1] + brasa],
              fill=(255, 120, 40))
    d.ellipse([mano[0] - brasa * 2.4, mano[1] - brasa * 2.4,
               mano[0] + brasa * 2.4, mano[1] + brasa * 2.4],
              fill=(255, 120, 40, 60))
    # Partículas trazadoras advectadas con la velocidad simulada.
    if particulas is not None:
        for x, y in particulas:
            if np.isnan(x):
                continue
            px, py = vista.px(x, y)
            if r[0] < px < r[2] and r[1] < py < r[3]:
                d.ellipse([px - 3, py - 3, px + 3, py + 3],
                          fill=(255, 240, 205, 190))
    d.rectangle(r, outline=(70, 58, 66), width=3)
    recorte = capa.crop((int(r[0]), int(r[1]), int(r[2]), int(r[3])))
    img_original.alpha_composite(recorte, (int(r[0]), int(r[1])))


def cabecera(img, datos, titulo):
    """Dibuja logo v2, REOX LAB, serie y título del acto en la parte alta."""
    d = ImageDraw.Draw(img, "RGBA")
    logo = datos.logo.resize((92, 92), Image.LANCZOS)
    mascara = Image.new("L", (92, 92), 0)
    ImageDraw.Draw(mascara).rounded_rectangle([0, 0, 92, 92], 20, fill=255)
    img.paste(logo, (36, 34), mascara)
    texto(d, (146, 42), "REOX LAB", 44, DORADO)
    texto(d, (146, 96), "Aire en casa en invierno", 30, GRIS, "SemiBold")
    texto(d, (540, 168), titulo, 47, CREMA, "ExtraBold", "ma")
    # Pastilla de crédito de la herramienta, visible en todo el vídeo.
    d.rounded_rectangle([716, 44, 1044, 104], 30, fill=(30, 22, 30),
                        outline=DORADO, width=2)
    texto(d, (880, 58), "Modelado con OpenFOAM", 27, CREMA, "SemiBold", "ma")


def flecha(d, a, b, color, ancho=7):
    """Dibuja una flecha recta de a a b en píxeles."""
    d.line([a, b], fill=color, width=ancho)
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    for da in (2.65, -2.65):
        d.line([b, (b[0] + 26 * math.cos(ang + da),
                    b[1] + 26 * math.sin(ang + da))], fill=color, width=ancho)


def formato_ppm(v):
    """Formatea ppm con decimales con punto y sin ceros innecesarios."""
    if v < 10:
        return "%.1f" % v
    if v < 100:
        return "%.0f" % v
    return "{:,.0f}".format(v).replace(",", " ")


def grafica(img, datos, t_sim, rect=(60, 1120, 1020, 1420)):
    """Gráfica en vivo de ppm en tu cuarto, ambos casos, misma escala."""
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle(rect, 18, fill=(24, 18, 26), outline=(70, 58, 66), width=2)
    texto(d, (rect[0] + 26, rect[1] + 16),
          "Humo en tu cuarto (ppm del trazador)", 29, CREMA, "SemiBold")
    gx0, gy0, gx1, gy1 = rect[0] + 90, rect[1] + 78, rect[2] - 30, rect[3] - 52
    ymax = max(datos.numeros["favor"]["cuarto_max_ppm"],
               datos.numeros["contra"]["cuarto_max_ppm"]) * 1.12
    for f in (0, 0.5, 1.0):
        y = gy1 - f * (gy1 - gy0)
        d.line([(gx0, y), (gx1, y)], fill=(62, 52, 62), width=2)
        texto(d, (gx0 - 12, y - 15), formato_ppm(ymax * f), 24, GRIS,
              "SemiBold", "ra")
    for caso, color, etiqueta in (("favor", ROJO, "viento a favor"),
                                  ("contra", TEAL, "viento en contra")):
        n = datos.numeros[caso]
        puntos = []
        for t, v in zip(n["tiempos"], n["cuarto_ppm"]):
            if t > t_sim:
                break
            puntos.append((gx0 + (gx1 - gx0) * t / 90.0,
                           gy1 - (gy1 - gy0) * v / ymax))
        if len(puntos) > 1:
            d.line(puntos, fill=color, width=6)
            d.ellipse([puntos[-1][0] - 8, puntos[-1][1] - 8,
                       puntos[-1][0] + 8, puntos[-1][1] + 8], fill=color)
    texto(d, (gx1 - 8, gy0 + 6), "— viento a favor", 27, ROJO, "SemiBold", "ra")
    texto(d, (gx1 - 8, gy0 + 44), "— viento en contra", 27, TEAL, "SemiBold", "ra")
    texto(d, (gx1, gy1 + 10), "90 s", 24, GRIS, "SemiBold", "ra")
    texto(d, (gx0, gy1 + 10), "0 s", 24, GRIS, "SemiBold")


def contador(img, x, y, etiqueta, valor, color):
    """Tarjeta con una cifra en vivo (etiqueta arriba, valor grande)."""
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([x, y, x + 470, y + 150], 18, fill=(24, 18, 26),
                        outline=color, width=3)
    texto(d, (x + 235, y + 14), etiqueta, 27, GRIS, "SemiBold", "ma")
    texto(d, (x + 235, y + 52), valor, 52, color, "ExtraBold", "ma")


def fotograma(datos, trayectorias_casos, t):
    """Compone el fotograma del tiempo t del vídeo (0 a 45 s)."""
    if t >= 42.0:
        return datos.tarjeta.copy()
    img = Image.new("RGBA", (W, H), FONDO + (255,))
    d = ImageDraw.Draw(img, "RGBA")
    vista_grande = Vista((30, 292, 1050, 1422), (-3.6, 1.7, 2.9, 8.9))

    def particulas(caso, t_sim):
        """Posiciones de partículas del caso al tiempo de simulación dado."""
        s = int(np.clip(round(t_sim / 0.5), 0, 180))
        return trayectorias_casos[caso][s]

    if t < 12.0:
        # Gancho y mecanismo: viento a favor, pluma subiendo por la fachada.
        t_sim = t / 12.0 * 50.0
        humo, _ = datos.campo("favor", t_sim)
        cabecera(img, datos, "Tu vecino fuma abajo.\n¿Llega a tu ventana?")
        dibujar_escena(img, vista_grande, humo, particulas("favor", t_sim), t)
        d = ImageDraw.Draw(img, "RGBA")
        flecha(d, vista_grande.px(2.75, 6.9), vista_grande.px(1.95, 6.9), TEAL)
        etiqueta_viento = vista_grande.px(2.62, 7.25)
        d.rounded_rectangle([etiqueta_viento[0] - 74, etiqueta_viento[1] - 8,
                             etiqueta_viento[0] + 74, etiqueta_viento[1] + 76],
                            12, fill=(16, 12, 18, 215))
        texto(d, etiqueta_viento, "viento\n1.5 m/s", 28, TEAL,
              "SemiBold", "ma")
        texto(d, (540, 1448), "5 °C fuera · 21 °C en tu cuarto · ventana abierta",
              32, GRIS, "SemiBold", "ma")
        contador(img, 60, 1510, "humo en tu cuarto",
                 formato_ppm(datos.ppm("favor", t_sim)) + " ppm", ROJO)
        contador(img, 550, 1510, "tiempo de simulación",
                 "%.0f s" % t_sim, CREMA)
        if t >= 5.0:
            # Anotaciones del mecanismo sobre la escena.
            for destino, caja_xy, etiqueta in (
                    (vista_grande.px(1.7, 5.5), (660, 880),
                     "la losa de tu balcón\nactúa como tapa"),
                    (vista_grande.px(0.3, 6.7), (660, 620),
                     "el humo bordea la losa\ny entra por la ventana")):
                d.rounded_rectangle([caja_xy[0], caja_xy[1], caja_xy[0] + 380,
                                     caja_xy[1] + 104], 14, fill=(16, 12, 18, 225),
                                    outline=DORADO, width=2)
                texto(d, (caja_xy[0] + 24, caja_xy[1] + 14), etiqueta, 27,
                      DORADO, "SemiBold")
                flecha(d, (caja_xy[0] - 16, caja_xy[1] + 52), destino, DORADO)
            texto(d, (540, 1710),
                  "El aire tibio del cigarro sube pegado a la fachada.", 34,
                  CREMA, "SemiBold", "ma")
    elif t < 26.0:
        # Contraste lado a lado, misma escala de color y de geometría.
        t_sim = (t - 12.0) / 14.0 * 90.0
        cabecera(img, datos, "¿Y si el viento sopla\nal revés?")
        for caso, rect, etiqueta, color in (
                ("favor", (20, 292, 530, 1022), "A FAVOR → fachada", ROJO),
                ("contra", (550, 292, 1060, 1022), "EN CONTRA ← calle", TEAL)):
            vista = Vista(rect, (-3.5, 1.6, 1.95, 9.4))
            humo, _ = datos.campo(caso, t_sim)
            dibujar_escena(img, vista, humo, particulas(caso, t_sim), t,
                           detalle=False)
            d = ImageDraw.Draw(img, "RGBA")
            d.rounded_rectangle([rect[0] + 12, rect[1] + 12, rect[2] - 12,
                                 rect[1] + 66], 14, fill=(16, 12, 18, 215))
            texto(d, ((rect[0] + rect[2]) / 2, rect[1] + 22), etiqueta, 27,
                  color, "ExtraBold", "ma")
            signo = -1 if caso == "favor" else 1
            a = vista.px(1.55, 8.75)
            flecha(d, (a[0] - signo * 70, a[1]), (a[0] + signo * 70, a[1]), color)
        grafica(img, datos, t_sim)
        contador(img, 60, 1460, "a favor: en tu cuarto",
                 formato_ppm(datos.ppm("favor", t_sim)) + " ppm", ROJO)
        contador(img, 550, 1460, "en contra: en tu cuarto",
                 formato_ppm(datos.ppm("contra", t_sim)) + " ppm", TEAL)
        texto(d, (540, 1660), "Misma ventana, misma escala: solo cambia el viento.",
              33, CREMA, "SemiBold", "ma")
        texto(d, (540, 1716), "t = %.0f s de simulación" % t_sim, 30, GRIS,
              "SemiBold", "ma")
    elif t < 31.0:
        # Método y fragmento de código.
        t_sim = 90.0
        humo, _ = datos.campo("favor", t_sim)
        cabecera(img, datos, "Así lo simulamos")
        vista = Vista((30, 292, 1050, 1012), (-3.6, 2.2, 2.9, 7.6))
        dibujar_escena(img, vista, humo, particulas("favor", t_sim), t)
        d = ImageDraw.Draw(img, "RGBA")
        d.rounded_rectangle([60, 1050, 1020, 1420], 18, fill=(20, 16, 24),
                            outline=(70, 58, 66), width=2)
        codigo = ("humoTransporte {\n"
                  "    type scalarTransport;\n"
                  "    field humo;  // trazador del cigarro\n"
                  "    diffusivity viscosity;\n"
                  "    alphat 1.18; // Schmidt turbulento 0.85\n"
                  "}")
        d.multiline_text((100, 1082), codigo,
                         font=ImageFont.truetype(FUENTE_MONO, 33),
                         fill=(168, 230, 190), spacing=12)
        texto(d, (540, 1460),
              "OpenFOAM 2D · 32 422 celdas de 5 cm · k-omega SST\n"
              "90 s simulados por caso · trazador normalizado:\n"
              "la fuente vale 1 000 000 ppm y medimos cuánto llega.",
              33, CREMA, "SemiBold", "ma")
    elif t < 38.0:
        # Veredicto con las cifras finales medidas.
        t_sim = 90.0
        humo, _ = datos.campo("favor", t_sim)
        cabecera(img, datos, "El veredicto a los 90 s")
        dibujar_escena(img, vista_grande, humo, particulas("favor", t_sim), t)
        d = ImageDraw.Draw(img, "RGBA")
        favor = datos.numeros["favor"]["cuarto_final_ppm"]
        contra = datos.numeros["contra"]["cuarto_final_ppm"]
        almohada = datos.numeros["favor"]["almohada_final_ppm"]
        contador(img, 60, 1460, "viento a favor: tu cuarto",
                 formato_ppm(favor) + " ppm", ROJO)
        contador(img, 550, 1460, "viento en contra: tu cuarto",
                 formato_ppm(contra) + " ppm", TEAL)
        texto(d, (540, 1650),
              "Junto a tu almohada: %s ppm con viento a favor." % formato_ppm(almohada),
              34, CREMA, "SemiBold", "ma")
        texto(d, (540, 1718),
              "Más de 1 000 veces menos si el viento va en contra:\n"
              "si empuja hacia tu fachada, cierra la ventana.",
              34, DORADO, "Bold", "ma")
    else:
        # Leyenda de palabra clave antes de la tarjeta oficial.
        t_sim = 90.0
        humo, _ = datos.campo("contra", t_sim)
        cabecera(img, datos, "Ciencia y tecnología sin humo")
        dibujar_escena(img, vista_grande, humo, particulas("contra", t_sim), t)
        d = ImageDraw.Draw(img, "RGBA")
        d.rounded_rectangle([50, 1470, 1030, 1700], 22, fill=VINO,
                            outline=DORADO, width=3)
        texto(d, (540, 1506),
              "Comenta BALCON y te compartimos\nla simulación y su código\npúblico en GitHub",
              43, CREMA, "ExtraBold", "ma")
    return img.convert("RGB")


def main():
    """Punto de entrada: renderiza fotogramas y codifica con la música."""
    base = Path(sys.argv[1])
    salida = Path(sys.argv[2])
    datos = Datos(base)
    trayectorias_casos = {caso: trayectorias(datos, caso)
                          for caso in ("favor", "contra")}
    musica = base / "musica.wav"
    proceso = subprocess.Popen(
        ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-",
         "-i", str(musica), "-map", "0:v", "-map", "1:a",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17",
         "-preset", "medium", "-c:a", "aac", "-b:a", "160k",
         "-af", "loudnorm=I=-14:TP=-1.5:LRA=11,afade=t=out:st=43.5:d=1.5",
         "-t", str(DUR), "-movflags", "+faststart", str(salida)],
        stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for n in range(int(DUR * FPS)):
        proceso.stdin.write(
            fotograma(datos, trayectorias_casos, n / FPS).tobytes())
        if n % 150 == 0:
            print("fotograma", n, flush=True)
    proceso.stdin.close()
    proceso.wait()
    print("listo:", salida)


if __name__ == "__main__":
    main()
