"""Copias a la medida de Instagram, a partir de la foto ya procesada."""
import cv2
import numpy as np

from . import efectos
from .proceso import a_float

ANCHO = 1080
ALTO_HISTORIA = 1920
BOTONES = 250            # px de abajo que la app tapa con sus botones en las historias


def _achicar(img, w, h):
    """Reduce promediando (sin dientes de sierra) y repone la nitidez que se pierde."""
    H, W = img.shape[:2]
    if (w, h) == (W, H):
        return img
    chica = w < W
    r = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA if chica else cv2.INTER_CUBIC)
    return efectos.nitidez(np.clip(r, 0, 1), 22, 0.6) if chica else np.clip(r, 0, 1)


def publicacion(img, texto, _):
    H, W = img.shape[:2]
    # Instagram admite hasta 3:4 en vertical; solo se recorta si la foto es más alta
    alto = min(H, round(W * 4 / 3))
    img = img[(H - alto) // 2:(H - alto) // 2 + alto]
    w = min(ANCHO, W)                                   # nunca se agranda
    r = _achicar(img, w, round(alto * w / W))
    return efectos.fecha(r, texto, 0, 0, *r.shape[:2])


def historia(img, texto, op):
    """Lo elegido para esta foto: entera sobre un fondo desenfocado, o recortada a 9:16."""
    if op['recortar']:
        return historia_llena(img, texto, op)
    H, W = img.shape[:2]
    k = min(ANCHO / W, ALTO_HISTORIA / H)
    w, h = round(W * k), round(H * k)
    foto = _achicar(img, w, h)
    foto = efectos.fecha(foto, texto, 0, 0, h, w)
    fondo = cv2.resize(_llenar(img), (108, 192), interpolation=cv2.INTER_AREA)
    fondo = cv2.GaussianBlur(fondo, (0, 0), 9) * np.float32(0.5)
    fondo = cv2.resize(fondo, (ANCHO, ALTO_HISTORIA), interpolation=cv2.INTER_CUBIC)
    # ruido mínimo para que el degradado no salga en escalones
    fondo += np.random.default_rng(1).normal(0, 0.004, (ALTO_HISTORIA, ANCHO, 1)).astype('f4')
    y, x = (ALTO_HISTORIA - h) // 2, (ANCHO - w) // 2
    fondo[y:y + h, x:x + w] = foto
    return np.clip(fondo, 0, 1)


def recorte(W, H, posicion=50):
    """(x, y, ancho, alto) del recorte 9:16. posicion: 0 = izquierda, 50 = centro, 100 = derecha."""
    w, h = min(W, round(H * 9 / 16)), min(H, round(W * 16 / 9))
    return round((W - w) * min(100, max(0, posicion)) / 100), (H - h) // 2, w, h


def _llenar(img, posicion=50):
    x, y, w, h = recorte(img.shape[1], img.shape[0], posicion)
    return img[y:y + h, x:x + w]


def historia_llena(img, texto, op):
    r = _achicar(_llenar(img, op['posicion']), ANCHO, ALTO_HISTORIA)
    return efectos.fecha(r, texto, 0, 0, ALTO_HISTORIA - BOTONES, ANCHO)


FORMATOS = {
    'publicacion': ('Instagram: publicación', publicacion),
    'historia': ('Instagram: historia (según cada foto)', historia),
    'historia_llena': ('Instagram: historia, todas recortadas', historia_llena),
}


def preparar(img, formato, texto='', historia=None):
    r = FORMATOS[formato][1](a_float(img), texto, historia or {'recortar': False, 'posicion': 50})
    return (np.clip(r, 0, 1) * 255 + 0.5).astype(np.uint8)
