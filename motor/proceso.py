"""Orden de los pasos. La vista previa y la exportación pasan por aquí."""
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import caras, efectos
from .ajustes import luz_y_color, para_piel

BORDE = 16          # px extra que necesitan los filtros en cada lado
FILAS = 256
_HILOS = ThreadPoolExecutor(min(4, os.cpu_count() or 2))


def _region(img, aj, auto, texto, esc, y0, x0, alto, ancho, piel):
    img = efectos.reducir_ruido(img, aj.get('ruido', 0), esc)
    base, img = img, luz_y_color(img, aj, auto)
    if piel is not None:
        m = caras.muestra(piel, y0, x0, *img.shape[:2], alto, ancho)
        if m.max() > 0.004:
            img = img + (luz_y_color(base, *para_piel(aj, auto)) - img) * m[..., None]
    img = efectos.nitidez(img, aj.get('nitidez', 0), esc)
    img = efectos.vineta(img, aj.get('vineta', 0), y0, x0, alto, ancho)
    img = efectos.grano(img, aj.get('grano', 0), y0, x0, esc)
    return efectos.fecha(img, texto, y0, x0, alto, ancho)


def a_float(a):
    if a.dtype == np.uint8:
        return a.astype('f4') / 255
    if a.dtype == np.uint16:
        return a.astype('f4') / 65535
    return a


def procesar(img, aj, auto=None, texto='', bits=8, esc=1.0, zona=None, cancelar=None, piel=None):
    """Aplica los ajustes por franjas (poca memoria) y devuelve uint8 o uint16.

    piel = máscara de caras.mascara(): ahí el estilo actúa más suave.
    zona = (y0, y1, x0, x1) procesa solo ese recorte, igual que en la foto entera.
    """
    alto, ancho = img.shape[:2]
    y0, y1, x0, x1 = zona or (0, alto, 0, ancho)
    tope, tipo = (255, np.uint8) if bits == 8 else (65535, np.uint16)
    out = np.empty((y1 - y0, x1 - x0, 3), tipo)
    xa, xb = max(0, x0 - BORDE) // 2 * 2, min(ancho, x1 + BORDE)

    def franja(a):
        if cancelar and cancelar():
            return False
        b = min(a + FILAS, y1)
        # inicio par: la reducción de ruido trabaja a media resolución
        ya, yb = max(0, a - BORDE) // 2 * 2, min(alto, b + BORDE)
        r = _region(a_float(img[ya:yb, xa:xb]), aj, auto, texto, esc, ya, xa, alto, ancho, piel)
        r = r[a - ya:b - ya, x0 - xa:x1 - xa]
        np.copyto(out[a - y0:b - y0], np.clip(r, 0, 1) * np.float32(tope) + np.float32(0.5), casting='unsafe')
        return True

    return out if all(list(_HILOS.map(franja, range(y0, y1, FILAS)))) else None
