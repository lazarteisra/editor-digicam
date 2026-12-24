"""Ajustes de luz y color. Todos valen 0 por defecto y en 0 no tocan la imagen."""
import cv2
import numpy as np

# nombre: (etiqueta, mínimo, máximo, grupo)
DESLIZADORES = {
    'exposicion': ('Exposición', -100, 100, 'Luz'),
    'contraste': ('Contraste', -100, 100, 'Luz'),
    'sombras': ('Sombras', -100, 100, 'Luz'),
    'luces': ('Luces', -100, 100, 'Luz'),
    'saturacion': ('Saturación', -100, 100, 'Color'),
    'vibracion': ('Vibración', -100, 100, 'Color'),
    'calidez': ('Calidez', -100, 100, 'Color'),
    'tinte': ('Tinte', -100, 100, 'Color'),
    'nitidez': ('Nitidez', 0, 100, 'Detalle'),
    'ruido': ('Reducir ruido', 0, 100, 'Detalle'),
    'grano': ('Grano', 0, 100, 'Efectos'),
    'vineta': ('Viñeta', 0, 100, 'Efectos'),
}
N_LUT = 4096
OSCURA, META = 90 / 255, 110 / 255      # mediana de luz: desde dónde se aclara y hasta dónde
LEVANTE_MAX = 2.4                       # más que esto saca ruido (y la curva deja de ser creciente a los 3)


def neutros():
    return {k: 0 for k in DESLIZADORES}


def calcular_auto(img):
    """Auto suave: negro, blanco, balance de blancos (máx. ±12%) y más luz si está oscura."""
    lado = max(img.shape[:2])
    if lado > 800:
        img = cv2.resize(img, None, fx=800 / lado, fy=800 / lado, interpolation=cv2.INTER_AREA)
    y = _luma(img)
    negro, blanco = np.percentile(y, (0.5, 99.5))
    negro = min(float(negro), 0.06)
    blanco = max(float(blanco), 0.80)
    # grises: solo píxeles poco saturados y sin quemar
    croma = img.max(2) - img.min(2)
    m = (y > 0.15) & (y < 0.92) & (croma < 0.22)
    gan = np.ones(3)
    if m.mean() > 0.03:
        med = img[m].mean(0)
        gan = np.clip(1 + (med.mean() / med - 1) * 0.5, 0.88, 1.12)
    auto = {'negro': negro, 'blanco': blanco, 'ganancia': [float(g) for g in gan], 'levante': 0.0, 'tope': 1.0}
    if np.median(y) < OSCURA:
        x = np.clip((y - negro) / (blanco - negro), 0, 1)
        m, tope = float(np.median(x)), float(np.clip(np.percentile(x, 90), 0.75, 0.9))
        falta = (META - m) / max(1e-4, m * (1 - m / tope) ** 2) if m < META else 0.0
        auto.update(levante=float(np.clip(falta, 0, LEVANTE_MAX)), tope=tope)
    return auto


def _levantar(img, auto):
    """Aclara sombras y medios según la luz de cada píxel, casi sin cambiar su color.

    Desde `tope` hacia arriba no toca nada, y ningún canal pasa del máximo: no quema.
    """
    n, rango = np.float32(auto['negro']), np.float32(auto['blanco'] - auto['negro'])
    x = np.clip((_luma(img) - n) / rango, 0, 1)
    g = 1 + np.float32(auto['levante']) * np.clip(1 - x / np.float32(auto['tope']), 0, 1) ** 2
    mayor = (img.max(2) - n) / rango
    g = np.minimum(g, np.maximum(1, np.float32(0.96) / np.maximum(mayor, np.float32(1e-3))))
    y = _luma(img)
    luz = np.where(y > n, n + (y - n) * g, y)
    # el color crece menos que la luz; si no, las zonas oscuras salen anaranjadas
    return np.maximum(luz[..., None] + (img - y[..., None]) * np.sqrt(g)[..., None], 0)


def para_piel(aj, auto):
    """El mismo estilo con el color a la mitad, y con menos contraste y blancos.

    Lo que pone amarilla una cara con flash no es solo el color del estilo: al subir
    contraste y blancos, el rojo llega al tope y el verde lo alcanza.
    """
    aj = {**aj, **{k: aj.get(k, 0) / 2 for k in ('calidez', 'tinte', 'saturacion', 'vibracion', 'contraste')}}
    aj['luces'] = min(0, aj.get('luces', 0))
    if auto:
        auto = {**auto, 'blanco': max(auto['blanco'], 1.0), 'ganancia': [(1 + g) / 2 for g in auto['ganancia']]}
    return aj, auto


def _curvas(aj, auto):
    """Una curva por canal con todo lo tonal, o None si no hay nada que hacer."""
    e, c, s, l, w, t = (aj.get(k, 0) / 100 for k in
                        ('exposicion', 'contraste', 'sombras', 'luces', 'calidez', 'tinte'))
    if not (auto or e or c or s or l or w or t):
        return None
    x = np.linspace(0, 1, N_LUT)
    gan = np.ones(3)
    if auto:
        x = np.clip((x - auto['negro']) / (auto['blanco'] - auto['negro']), 0, 1)
        gan = gan * auto['ganancia']
    if e:                                   # en luz lineal, sin quemar los blancos
        g = 2 ** (1.7 * e)
        lin = x ** 2.2
        x = (lin * g / (1 + lin * (g - 1))) ** (1 / 2.2)
    if s:
        x = x + s * 0.9 * x * (1 - x) ** 4
    if l:
        x = x + l * 0.9 * (1 - x) * x ** 4
    if c:
        x = x - c * 0.10 * np.sin(2 * np.pi * x)
    gan = gan * (1 + np.array([0.13, 0.02, -0.13]) * w) * (1 + np.array([0.04, -0.08, 0.04]) * t)
    # la ganancia se apaga cerca del blanco para no teñir ni quemar las luces
    return np.stack([np.clip(x * (1 + (g - 1) * (1 - x ** 6)), 0, 1) for g in gan], 1).astype('f4')


def _luma(img):
    return cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)


def _aplicar_curva(canal, lut):
    """Curva con interpolación lineal entre puntos (sin escalones)."""
    p = canal * np.float32(N_LUT - 1)
    i = np.clip(p.astype(np.int32), 0, N_LUT - 2)
    p -= i
    np.clip(p, 0, 1, out=p)
    paso = np.append(np.diff(lut), np.float32(0))
    p *= paso[i]
    p += lut[i]
    return p


def luz_y_color(img, aj, auto=None):
    if auto and auto.get('levante'):
        img = _levantar(img, auto)
    lut = _curvas(aj, auto)
    if lut is not None:
        img = cv2.merge([_aplicar_curva(c, lut[:, k].copy()) for k, c in enumerate(cv2.split(img))])
    sat, vib = aj.get('saturacion', 0) / 100, aj.get('vibracion', 0) / 100
    if sat or vib:
        y = _luma(img)
        canales = cv2.split(img)
        k = np.float32(1 + sat)
        if vib:
            r, g, b = canales
            mx = cv2.max(cv2.max(r, g), b)
            s = 1 - (mx - cv2.min(cv2.min(r, g), b)) / (mx + np.float32(0.05))
            k = np.maximum(k + np.float32(vib * 0.9) * s * s * (1 - np.float32(0.75) * _piel(r, g, b)), 0)
        img = cv2.merge([(c - y) * k + y for c in canales])
        np.clip(img, 0, 1, out=img)
    return img


def _piel(r, g, b):
    """Máscara suave (0–1) de tonos de piel, según el matiz."""
    cr = r - g
    ang = cv2.phase(np.abs(cr) + np.float32(1e-6), g - b)     # piel: rojo > verde > azul
    ang = np.where(ang > np.pi, ang - np.float32(2 * np.pi), ang)
    m = cv2.exp(-((ang - np.float32(0.45)) / np.float32(0.35)) ** 2)
    return m * np.clip((cr - np.float32(0.02)) / np.float32(0.06), 0, 1) * np.clip(
        (r - np.float32(0.15)) / np.float32(0.15), 0, 1)
