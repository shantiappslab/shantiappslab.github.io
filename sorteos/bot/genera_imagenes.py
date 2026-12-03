"""Dibuja las imágenes de Sorteoteca a partir del mismo trébol que sorteos/icono.svg (se ejecuta a mano, no en Actions).

Web (sorteos/): icono-192.png, icono-512.png, apple-touch-icon.png y og.png (imagen al compartir, 1200x630).
App (si se pasa la carpeta del proyecto Android): iconos clásicos mipmap-*/ic_launcher(.png|_round.png),
el icono de Google Play (512x512) y el gráfico destacado (1024x500).

Uso: python sorteos/bot/genera_imagenes.py [carpeta_del_proyecto_android]
Necesita Pillow y las fuentes Segoe UI de Windows.
"""
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

CARPETA_WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERDE = (21, 128, 61)        # #15803d, el color de la marca
VERDE_OSCURO = (15, 42, 28)  # #0f2a1c, la cabecera de la web
BLANCO = (255, 255, 255)
CLARO = (220, 252, 231)
FUENTE = "C:/Windows/Fonts/segoeuib.ttf"
FUENTE_NORMAL = "C:/Windows/Fonts/segoeui.ttf"
SS = 4  # supermuestreo para suavizar los bordes

# La hoja del trébol (corazón con la punta en el centro), igual que en icono.svg: cubicas desde (0,0)
HOJA = [((0, 0), (-4, -4), (-13, -9), (-13, -16)), ((-13, -16), (-13, -21), (-8, -24), (-4, -22)),
        ((-4, -22), (-2, -21), (-1, -20), (0, -18)), ((0, -18), (1, -20), (2, -21), (4, -22)),
        ((4, -22), (8, -24), (13, -21), (13, -16)), ((13, -16), (13, -9), (4, -4), (0, 0))]
TALLO = ((32, 29), (33, 38), (35, 45), (41, 52))


def bezier(p0, p1, p2, p3, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def trebol(draw, x, y, lado, color, fondo):
    """Dibuja el trébol de icono.svg (caja de 64x64) en el cuadrado (x, y, lado) de un lienzo supermuestreado."""
    k = lado / 64
    # Sin puntos repetidos entre tramos (darían picos en las juntas del borde)
    puntos_hoja = [p for i, seg in enumerate(HOJA) for p in bezier(*seg)[(1 if i else 0):]][:-1]

    def hoja(grados, escala):
        r = math.radians(grados)
        pts = []
        for px, py in puntos_hoja:
            px, py = px * escala, py * escala
            rx, ry = px * math.cos(r) - py * math.sin(r), px * math.sin(r) + py * math.cos(r)
            pts.append((x + (32 + rx) * k, y + (28 + ry) * k))
        return pts

    for grados in (45, 135, 225, 315):
        # Como el trazo del SVG: cada hoja lleva un borde del color del fondo que la separa de la anterior
        pts = hoja(grados, 0.82)
        draw.polygon(pts, fill=color)
        trazo(draw, pts + [pts[0]], 1.6 * k, fondo)
    trazo(draw, [(x + px * k, y + py * k) for px, py in bezier(*TALLO)], 3.6 * k, color)


def trazo(draw, pts, ancho, color):
    """Línea de punta redonda hecha con círculos muy juntos (las juntas de ImageDraw.line dejan picos)."""
    r = ancho / 2
    paso = max(0.5, r / 10)
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / paso))
        for i in range(n + 1):
            cx, cy = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=color)


def icono(lado, redondo=False, esquinas=True):
    """El icono: trébol blanco sobre verde. esquinas=False → cuadrado entero (Play y Apple ya recortan)."""
    g = lado * SS
    img = Image.new("RGBA", (g, g), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if redondo:
        d.ellipse((0, 0, g - 1, g - 1), fill=VERDE)
    elif esquinas:
        d.rounded_rectangle((0, 0, g - 1, g - 1), radius=round(g * 14 / 64), fill=VERDE)
    else:
        d.rectangle((0, 0, g, g), fill=VERDE)
    m = g * 0.06 if redondo else 0  # en el redondo, algo más pequeño para que no toque el borde
    trebol(d, m, m, g - 2 * m, BLANCO, VERDE)
    return img.resize((lado, lado), Image.LANCZOS)


def cartel(ancho, alto, titulo, lineas):
    """Imagen horizontal: icono a la izquierda y textos a la derecha, sobre el verde oscuro de la cabecera."""
    g = Image.new("RGB", (ancho * SS, alto * SS), VERDE_OSCURO)
    d = ImageDraw.Draw(g)
    # Tréboles grandes y tenues de fondo
    for cx, cy, lado in ((ancho * 0.86, alto * 0.78, alto * 0.9), (ancho * 0.97, alto * 0.05, alto * 0.5)):
        trebol(d, (cx - lado / 2) * SS, (cy - lado / 2) * SS, lado * SS, (24, 64, 42), VERDE_OSCURO)
    lado = round(alto * 0.42)
    x0, y0 = round(alto * 0.13), (alto - lado) // 2
    g.paste(icono(lado * SS), (x0 * SS, y0 * SS), icono(lado * SS))
    xt = (x0 + lado + round(alto * 0.09)) * SS
    f1 = ImageFont.truetype(FUENTE, round(alto * 0.17) * SS)
    d.text((xt, round(alto * 0.25) * SS), titulo, font=f1, fill=BLANCO)
    y = round(alto * 0.25 + alto * 0.24) * SS
    # Línea 0: qué es (negrita); línea 1: detalle; la última: el eslogan, más grande y en dorado para que llame la atención
    estilos = ((FUENTE, 0.068, CLARO), (FUENTE_NORMAL, 0.056, (190, 214, 199)), (FUENTE, 0.082, (253, 224, 71)))
    for i, texto in enumerate(lineas):
        fuente, tam, color = estilos[min(i, len(estilos) - 1)]
        d.text((xt, y), texto, font=ImageFont.truetype(fuente, round(alto * tam) * SS), fill=color)
        y += round(alto * (0.095 if i == 0 else 0.11)) * SS
    return g.resize((ancho, alto), Image.LANCZOS)


def guarda(img, ruta):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    img.save(ruta, optimize=True)
    print("  ", os.path.relpath(ruta))


def main():
    guarda(icono(192), os.path.join(CARPETA_WEB, "icono-192.png"))
    guarda(icono(512), os.path.join(CARPETA_WEB, "icono-512.png"))
    guarda(icono(180, esquinas=False).convert("RGB"), os.path.join(CARPETA_WEB, "apple-touch-icon.png"))
    guarda(cartel(1200, 630, "Sorteoteca", ["Sorteos de hoy en España", "Gana premios: sorteos y concursos",
                                             "¡Hoy te puede tocar a ti!"]), os.path.join(CARPETA_WEB, "og.png"))
    if len(sys.argv) > 1:
        app = os.path.abspath(sys.argv[1])
        res = os.path.join(app, "app", "src", "main", "res")
        for carpeta, lado in (("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)):
            guarda(icono(lado), os.path.join(res, f"mipmap-{carpeta}", "ic_launcher.png"))
            guarda(icono(lado, redondo=True), os.path.join(res, f"mipmap-{carpeta}", "ic_launcher_round.png"))
        play = os.path.join(os.path.dirname(app), "docs", "play")
        guarda(icono(512, esquinas=False).convert("RGB"), os.path.join(play, "icono-play-512.png"))
        guarda(cartel(1024, 500, "Sorteoteca", ["Gana premios gratis", "Sorteos y concursos de España",
                                                 "¡Hoy te puede tocar a ti!"]), os.path.join(play, "grafico-destacado-1024x500.png"))


if __name__ == "__main__":
    main()
