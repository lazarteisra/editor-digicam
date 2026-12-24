"""Ruido, nitidez, viñeta, grano y fecha.

`esc` es la escala de la imagen respecto al tamaño completo (1 al exportar), para
que la vista previa se parezca al resultado final.
"""
from functools import lru_cache

import cv2
import numpy as np


def reducir_ruido(img, v, esc=1.0):
    """Limpia las manchas de color y suaviza apenas la luz, dejando el grano fino."""
    if not v:
        return img
    v /= 100
    ycc = cv2.cvtColor(img, cv2.COLOR_RGB2YCrCb)
    y = ycc[..., 0]
    h, w = y.shape
    # color: filtro que respeta bordes, a media resolución (las manchas son grandes)
    f = 0.5 if esc > 0.6 else 1.0
    chico = cv2.resize(ycc, None, fx=f, fy=f, interpolation=cv2.INTER_AREA) if f < 1 else ycc
    guia = chico * np.array([0.6, 1, 1], 'f4')
    limpio = cv2.bilateralFilter(guia, 7, 0.03 + 0.05 * v, max(1.0, 3.5 * esc / f * 0.7))
    dif = limpio[..., 1:] - chico[..., 1:]
    if f < 1:
        dif = cv2.resize(dif, (w, h), interpolation=cv2.INTER_LINEAR)
    out = ycc.copy()
    out[..., 1:] += dif * min(1, 1.5 * v)
    # luz: solo baja los detalles muy débiles, y nunca más del 45%
    base = cv2.GaussianBlur(y, (0, 0), max(0.5, 1.3 * esc))
    d = y - base
    umbral = 0.012 + 0.02 * v
    out[..., 0] = base + d * (1 - np.float32(0.45 * v) * cv2.exp(-(d / np.float32(umbral)) ** 2))
    return np.clip(cv2.cvtColor(out, cv2.COLOR_YCrCb2RGB), 0, 1)


def nitidez(img, v, esc=1.0):
    """Máscara de enfoque de radio pequeño, limitada al rango local (sin halos)."""
    if not v:
        return img
    y = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    d = y - cv2.GaussianBlur(y, (0, 0), max(0.45, 0.9 * esc))
    d2 = d * d
    d = d * (d2 / (d2 + np.float32(0.006 ** 2)))         # no realza el ruido plano
    nuevo = y + d * (1.6 * v / 100)
    k = np.ones((3, 3), np.uint8)
    margen = 0.012
    nuevo = np.clip(nuevo, cv2.erode(y, k) - margen, cv2.dilate(y, k) + margen)
    return np.clip(img + (nuevo - y)[..., None], 0, 1)


def vineta(img, v, y0, x0, alto, ancho):
    if not v:
        return img
    h, w = img.shape[:2]
    yy = ((np.arange(y0, y0 + h, dtype='f4') + .5) / alto * 2 - 1)[:, None]
    xx = ((np.arange(x0, x0 + w, dtype='f4') + .5) / ancho * 2 - 1)[None]
    r2 = (xx * xx + yy * yy) / 2
    return img * (1 - 0.6 * v / 100 * r2 * np.sqrt(r2))[..., None]


@lru_cache(1)
def preparar_grano():
    n = np.random.default_rng(2007).normal(0, 1, (2048, 2048)).astype('f4')
    n = cv2.GaussianBlur(np.pad(n, 4, 'wrap'), (0, 0), 0.7)[4:-4, 4:-4]    # sin costuras
    return n / n.std()


def grano(img, v, y0, x0, esc=1.0):
    if not v:
        return img
    h, w = img.shape[:2]
    t = preparar_grano()
    g = t[np.arange(y0, y0 + h)[:, None] % 2048, np.arange(x0, x0 + w)[None] % 2048]
    y = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    fuerza = 0.055 * v / 100 * min(1, 0.25 + esc) * (0.35 + 2.6 * y * (1 - y))
    return np.clip(img + (g * fuerza)[..., None], 0, 1)


# ------------------------------------------------------------ fecha naranja

SEG = {'0': 'abcdef', '1': 'bc', '2': 'abged', '3': 'abgcd', '4': 'fgbc',
       '5': 'afgcd', '6': 'afgedc', '7': 'abc', '8': 'abcdefg', '9': 'abfgcd'}


@lru_cache(8)
def _mascara_fecha(texto, alto_foto, ancho_foto):
    """Dibuja la fecha con dígitos de 7 segmentos. Devuelve (máscara, y, x)."""
    corto = min(alto_foto, ancho_foto)
    ss = 4                                              # sobremuestreo
    H = max(8, corto * 0.030) * ss
    A, g = H * 0.52, H * 0.13                           # ancho y grosor
    m = np.zeros((int(H * 1.5), int(H * 0.82 * (len(texto) + 1))), np.uint8)
    y0, x = H * 0.25, H * 0.3

    def barra(xa, ya, xb, yb):
        e = g * 0.55
        if abs(yb - ya) < 1e-6:
            p = [(xa + e, ya - g / 2), (xb - e, ya - g / 2), (xb - e / 3, ya), (xb - e, ya + g / 2),
                 (xa + e, ya + g / 2), (xa + e / 3, ya)]
        else:
            p = [(xa - g / 2, ya + e), (xa, ya + e / 3), (xa + g / 2, ya + e), (xa + g / 2, yb - e),
                 (xa, yb - e / 3), (xa - g / 2, yb - e)]
        cv2.fillPoly(m, [np.round(np.array(p)).astype(np.int32)], 255, cv2.LINE_AA)

    for c in texto:
        if c == "'":
            cv2.fillPoly(m, [np.round(np.array([(x + g, y0), (x + 2.1 * g, y0), (x + g, y0 + H * .27)]))
                             .astype(np.int32)], 255, cv2.LINE_AA)
            x += H * 0.32
        elif c == ' ':
            x += H * 0.42
        else:
            m1, b1 = y0 + H / 2, y0 + H
            L = {'a': (x, y0, x + A, y0), 'g': (x, m1, x + A, m1), 'd': (x, b1, x + A, b1),
                 'f': (x, y0, x, m1), 'e': (x, m1, x, b1),
                 'b': (x + A, y0, x + A, m1), 'c': (x + A, m1, x + A, b1)}
            for s in SEG[c]:
                barra(*L[s])
            x += H * 0.78
    m = m[:, :int(x)]
    m = cv2.resize(m, (m.shape[1] // ss, m.shape[0] // ss), interpolation=cv2.INTER_AREA)
    m = m.astype('f4') / 255
    margen = int(corto * 0.045)
    return m, alto_foto - margen - m.shape[0], ancho_foto - margen - m.shape[1]


def fecha(img, texto, y0, x0, alto, ancho):
    if not texto:
        return img
    m, my, mx = _mascara_fecha(texto, alto, ancho)
    pad = m.shape[0]
    m = np.pad(m, pad)
    brillo = np.clip(cv2.GaussianBlur(m, (0, 0), max(0.6, pad * 0.09)) * 0.55, 0, 1)
    my, mx = my - pad, mx - pad
    h, w = img.shape[:2]
    ya, yb = max(my, y0), min(my + m.shape[0], y0 + h)
    xa, xb = max(mx, x0), min(mx + m.shape[1], x0 + w)
    if ya >= yb or xa >= xb:
        return img
    img = img.copy()
    r = (slice(ya - y0, yb - y0), slice(xa - x0, xb - x0))
    k = (slice(ya - my, yb - my), slice(xa - mx, xb - mx))
    z = img[r]
    z = 1 - (1 - z) * (1 - brillo[k][..., None] * np.array([1, .32, .04], 'f4'))
    a = m[k][..., None] * 0.95
    img[r] = z * (1 - a) + np.array([1.0, 0.55, 0.14], 'f4') * a
    return img
