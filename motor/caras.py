"""Encuentra caras y arma una máscara suave de su piel. Funciona sin internet.

Usa YuNet, el detector de OpenCV (las versiones nuevas ya no traen Haar). El color de
piel solo no alcanza: marcaría también mantas, madera o gatos siameses.
"""
from pathlib import Path

import cv2
import numpy as np

MODELO = Path(__file__).resolve().parent / 'modelos' / 'face_detection_yunet_2023mar.onnx'
LADO = 640
SEGURIDAD = 0.8


def _detectar(rgb):
    """Caras en la posición en que mejor se ven. Devuelve (cuartos de vuelta, cajas)."""
    det = cv2.FaceDetectorYN.create(str(MODELO), '', (320, 320), SEGURIDAD, 0.3, 50)
    mejor = (0, 0, [])
    for giro in (0, 1, 3):                       # también si la persona está acostada
        a = cv2.cvtColor(np.ascontiguousarray(np.rot90(rgb, giro)), cv2.COLOR_RGB2BGR)
        det.setInputSize((a.shape[1], a.shape[0]))
        _, r = det.detect(a)
        if r is not None and r[:, -1].sum() > mejor[0] + 0.05:
            mejor = (float(r[:, -1].sum()), giro, [c[:4] for c in r])
    return mejor[1], mejor[2]


def mascara(img):
    """Máscara 0–1 en pequeño, con la forma de la foto, o None si no hay caras."""
    k = min(1, LADO / max(img.shape[:2]))
    rgb = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    if rgb.dtype != np.uint8:
        rgb = np.clip(rgb * (255 / 65535 if rgb.dtype == np.uint16 else 255.0), 0, 255).astype(np.uint8)
    try:
        giro, cajas = _detectar(rgb)
    except (cv2.error, AttributeError):          # sin detector se edita como siempre
        return None
    if not len(cajas):
        return None
    a = np.ascontiguousarray(np.rot90(rgb, giro))
    color = cv2.cvtColor(a, cv2.COLOR_RGB2YCrCb).astype('f4')[..., 1:]
    yy, xx = np.mgrid[:a.shape[0], :a.shape[1]].astype('f4')
    m = np.zeros(a.shape[:2], 'f4')
    for x, y, w, h in cajas:
        dentro = color[max(0, int(y + .3 * h)):int(y + .8 * h), max(0, int(x + .25 * w)):int(x + .75 * w)]
        if not dentro.size:
            continue
        tono = np.median(dentro.reshape(-1, 2), 0)
        # un poco más grande que la cara, para incluir orejas y cuello sin dejar un borde
        r = np.sqrt(((xx - x - w / 2) / (.95 * w)) ** 2 + ((yy - y - .6 * h) / (1.05 * h)) ** 2)
        forma = np.clip((1 - r) / .35, 0, 1)
        parecido = np.exp(-((color - tono) ** 2).sum(2) / (2 * 16 ** 2))
        m = np.maximum(m, cv2.GaussianBlur(forma * parecido, (0, 0), max(1.0, w * .035)))
    return np.ascontiguousarray(np.rot90(m, -giro))


def muestra(m, y0, x0, h, w, alto, ancho):
    """Trozo de la máscara llevado al tamaño real de esa zona de la foto."""
    ky, kx = m.shape[0] / alto, m.shape[1] / ancho
    M = np.array([[kx, 0, (x0 + .5) * kx - .5], [0, ky, (y0 + .5) * ky - .5]], 'f4')
    return cv2.warpAffine(m, M, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_REPLICATE)
