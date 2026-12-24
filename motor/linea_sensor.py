"""Quita la línea vertical del CCD defectuoso de la Sony DSC-W650.

La columna dañada del sensor es siempre la misma. En el JPG se ve como una curva suave,
porque la cámara corrige la distorsión del lente después de leer el sensor, y esa
corrección solo depende del zoom. Por eso la posición no se busca en cada foto: está
medida una vez para cada distancia focal en linea_calibracion.json.

La línea suma luz. Aquí se mide cuánto suma y se resta solo eso: lo que hay debajo
(bordes, hojas, grano) queda como estaba.

Todas las funciones trabajan con la imagen tal como sale del sensor (sin rotar),
en RGB float32 de 0 a 1.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

CAL = json.loads((Path(__file__).parent / 'linea_calibracion.json').read_text(encoding='utf-8'))
ANCHO_REF = CAL['ancho_ref']
SEMIANCHO = CAL['semiancho']     # núcleo de la línea más 1 px a cada lado
POSICION = CAL['curvas'][0]['c'] / ANCHO_REF
TRAMOS = 16
MEDIA = 40                       # semiancho de la franja enderezada
VENTANA = 32                     # alto de cada medición, en px
MARGEN = 1                       # px que se puede correr respecto a la calibración
SATURADO = 250
BORDE = 25                       # niveles
# Cuánto se nota la línea según el brillo de la zona (0-255): en las claras, menos.
BRILLO = (0, 40, 62, 90, 122, 160, 220, 255)
PESO = (1, 1, .82, .60, .40, .28, .12, .04)


@dataclass
class Linea:
    encontrada: bool = False
    # polinomio de la trayectoria, en px, con y normalizada entre -1 y 1
    coef: list = field(default_factory=list)
    tramos: list = field(default_factory=lambda: [False] * TRAMOS)
    fuerza: float = 0.0          # niveles (0-255) que suma en las sombras
    ancho: int = SEMIANCHO       # semiancho corregido
    protegidas: int = 0          # ventanas que no se tocaron por tener un borde real
    giro: int = 0                # cuartos de vuelta si el archivo ya venía rotado


def curva(focal, ancho, alto):
    """Coeficientes calibrados de la línea para ese zoom y tamaño de imagen."""
    f = [c['focal'] for c in CAL['curvas']]
    c, q, r = (float(np.interp(np.log(focal), np.log(f), [v[k] for v in CAL['curvas']])) for k in 'cqr')
    esc = ancho / ANCHO_REF
    u = alto / (esc * CAL['alto_ref'])           # en 16:9 la cámara recorta arriba y abajo
    # en la imagen reducida, el centro del píxel x queda en (x + 0,5) * esc - 0,5
    return [r * u ** 4 * esc, 0.0, q * u ** 2 * esc, 0.0, (c + .5) * esc - .5]


def semiancho(iso=None):
    """A ISO muy alto la cámara junta píxeles y la línea sale más ancha."""
    return CAL['semiancho_iso_alto'] if iso and iso >= CAL['iso_alto'] else SEMIANCHO


def _trayectoria(coef, alto):
    return np.polyval(coef, np.linspace(-1, 1, alto))


def _enderezar(img, coef, corrido=0):
    alto, ancho = img.shape[:2]
    px = np.clip(np.round(_trayectoria(coef, alto) + corrido).astype(int), MEDIA, ancho - MEDIA - 1)
    idx = px[:, None] + np.arange(-MEDIA, MEDIA + 1)
    fil = np.arange(alto)[:, None]
    return img[fil, idx].astype('f4') * 255, fil, idx


def _ventanas(alto):
    """Filas de cada ventana, todas del mismo alto: matriz ventana x fila."""
    n = max(1, alto // VENTANA)
    inicio = np.round(np.linspace(0, alto - VENTANA, n)).astype(int)
    return inicio[:, None] + np.arange(VENTANA)


def _mediana_error(d):
    """Mediana de cada ventana y su error probable. d: ventana x fila x columna x canal."""
    m = np.median(d, 1)
    return m, np.median(np.abs(d - m[:, None]), 1) * 1.85 / np.sqrt(d.shape[1]) + 0.3


def _vecinas(st, w, c=0):
    """Promedio de las columnas a w+1 y w+2 px a cada lado, para cada columna de la franja."""
    m = MEDIA + c
    izq, der = st[:, m - w - 2:m - w].mean(1), st[:, m + w + 1:m + w + 3].mean(1)
    u = ((np.arange(-w, w + 1) + w + 1.5) / (2 * w + 3)).astype('f4')[None, :, None]
    return izq[:, None] * (1 - u) + der[:, None] * u


def _peso(base):
    return np.interp(base.mean(-1, keepdims=True), BRILLO, PESO).astype('f4')


def _medir(st, w, c=0):
    """Por ventana, columna y canal: lo que sobra respecto a las vecinas, y su error."""
    base = _vecinas(st, w, c)
    d = st[:, MEDIA + c - w:MEDIA + c + w + 1] - base
    v = _ventanas(len(st))
    med, err = _mediana_error(d[v])
    return med, err, _peso(np.median(base[v], 1))


def _mediana(x, p):
    """Mediana con pesos a lo largo del eje 0."""
    i = np.argsort(x, 0)
    x, p = np.take_along_axis(x, i, 0), np.cumsum(np.take_along_axis(p, i, 0), 0)
    return np.take_along_axis(x, (p >= p[-1:] / 2).argmax(0)[None], 0)[0]


def _perfil(st, w, c=0):
    """Lo que suma la línea en toda la foto, llevado a zona oscura: columna x canal."""
    med, err, peso = _medir(st, w, c)
    return _mediana(med / peso, (peso / err) ** 2)


def _evaluar(img, coef, w):
    """Linea en la posición calibrada, si ahí de verdad hay algo que sobra."""
    st, _, _ = _enderezar(img, coef)
    # La misma medida en columnas vecinas dice cuánto sobra por casualidad.
    lejos = [_perfil(st, w, c)[w - 1:w + 2].sum(0).mean() for c in range(-30, 31, 3) if abs(c) >= 2 * w + 5]
    limite = max(3.0, 4 * 1.48 * float(np.median(np.abs(lejos))))
    mejor = (-1e9, 0)
    for c in range(-MARGEN, MARGEN + 1):
        p = _perfil(st, w, c)
        # centrada: gana la posición cuyo centro es lo más claro
        mejor = max(mejor, (float(p[w].mean()) + (1e-3 if c == 0 else 0), c))
    c = mejor[1]
    p = _perfil(st, w, c)
    total = float(p[w - 1:w + 2].sum(0).mean())
    coef = coef[:-1] + [coef[-1] + c]
    med, err, peso = _medir(st, w, c)
    visto = med[:, w].mean(1) > np.maximum(0.35 * p[w].mean() * peso[:, 0, 0], 2 * err[:, w].mean(1))
    tramos = [bool(b.mean() > 0.3) for b in np.array_split(visto, TRAMOS)]
    # La línea suma en los tres canales; un borde de la escena no se repite así.
    ok = total > limite and p[w].min() > 0 and sum(tramos) >= 3
    return Linea(bool(ok), [float(v) for v in coef], tramos, float(p[w].max())), total / limite


def detectar(img, focal=None, iso=None):
    """Comprueba si la línea se ve en su posición calibrada.

    Sin distancia focal (foto sin EXIF) se prueba cada curva de la calibración. Si el
    archivo ya venía girado, se prueban los dos sentidos.
    """
    mejor = (-1e9, Linea())
    for giro in (0,) if img.shape[1] >= img.shape[0] else (1, 3):
        a = np.ascontiguousarray(np.rot90(img, giro)) if giro else img
        alto, ancho = a.shape[:2]
        if ancho < 600 or alto < TRAMOS * 8:
            continue
        w = semiancho(iso)
        focales = [focal] if focal else [c['focal'] for c in CAL['curvas']]
        if not focal:                     # primero, a ojo: dónde el centro es más claro
            claro = [_perfil(_enderezar(a, curva(f, ancho, alto))[0], w)[w].min() for f in focales]
            focales = [focales[int(np.argmax(claro))]]
        for f in focales:
            ln, nota = _evaluar(a, curva(f, ancho, alto), semiancho(iso))
            ln.giro = giro
            if (ln.encontrada, nota) > (mejor[1].encontrada, mejor[0]):
                mejor = (nota, ln)
    return mejor[1]


def _interpolar(m, alto):
    """De un valor por ventana a uno por fila, sin escalones."""
    v = _ventanas(alto)
    p = np.interp(np.arange(alto), v.mean(1), np.arange(len(v)))
    i = np.minimum(p.astype(int), max(0, len(v) - 2))
    u = (p - i).astype('f4').reshape((-1,) + (1,) * (m.ndim - 1))
    return m[i] * (1 - u) + m[np.minimum(i + 1, len(v) - 1)] * u


def _bordes(st, w):
    """Ventanas con un borde vertical real: también se ve a 3-6 px de la línea."""
    v = _ventanas(len(st))
    izq = np.median(st[:, MEDIA - w - 4:MEDIA - w][v], 1).mean(2)
    der = np.median(st[:, MEDIA + w + 1:MEDIA + w + 5][v], 1).mean(2)
    return np.max([np.ptp(izq, 1), np.ptp(der, 1), np.abs(izq.mean(1) - der.mean(1))], 0) > BORDE


def _huella(d, peso, sitio, seguro):
    """Forma de la línea en toda la foto: cuánto suma según la distancia a su centro.

    La línea cae entre dos píxeles y esa fracción cambia a lo largo de la curva; por eso
    se mide cada cuarto de píxel. Devuelve lo que suma en cada píxel de la franja.
    """
    pos = np.round(sitio * 4).astype(int)
    p2 = (peso[..., 0] * seguro) ** 2
    donde, valor = [], []
    for q in range(pos.min(), pos.max() + 1):
        m = (pos == q) & (seguro > 0)
        if m.sum() >= 40:
            donde.append(q / 4)
            valor.append(_mediana(d[m] / peso[m], np.repeat(p2[m][:, None], 3, 1)))
    if not donde:
        return np.zeros(sitio.shape + (3,), 'f4')
    valor = np.array(valor)
    return np.stack([np.interp(sitio, donde, valor[:, c]) for c in range(3)], -1).astype('f4')


def _sumado(st, w, corre, flexible):
    """Lo que la línea suma en cada píxel de la franja. Devuelve (suma, vecinas, protegidas)."""
    alto = len(st)
    zona, base = st[:, MEDIA - w:MEDIA + w + 1], _vecinas(st, w)
    peso = _peso(base)
    vent = _ventanas(alto)
    # 1. Lo que suma en toda la foto. Pesan más las ventanas lisas, donde se mide mejor;
    #    las que tienen un borde real pegado a la línea no cuentan.
    protegida = _bordes(st, w)
    err = _medir(st, w)[1][:, w].mean(1)
    seguro = np.interp(np.arange(alto), vent.mean(1), 1 / err)[:, None]
    borde = np.zeros(alto, bool)
    borde[vent[protegida]] = True
    if (~borde).sum() > alto / 5:
        seguro[borde] = 0
    n = np.arange(-w, w + 1)[None]
    espera = _huella(zona - base, peso, n + corre, np.repeat(seguro, 2 * w + 1, 1)) * peso
    # 2. Ajuste por ventana, columna y canal: la mediana de lo que falta o sobra.
    m, e = _mediana_error((zona - base - espera)[vent])
    holgura = flexible * np.abs(np.median(espera[vent], 1)) + 0.7
    # Lo que se aparta mucho de lo esperado no es la línea, es la escena.
    ajuste = np.clip(m * holgura ** 2 / (holgura ** 2 + e ** 2), -2 * holgura, 2 * holgura).astype('f4')
    ajuste[protegida] = 0                        # borde real: de ahí no se mide nada
    return espera + _interpolar(ajuste, alto), base, protegida


def corregir(img, linea=None, desplazamiento=0, ancho=0, forzar=False, focal=None, iso=None):
    """Devuelve (imagen corregida, Linea). Los píxeles fuera de la franja no cambian.

    ancho = 0 usa el calibrado; forzar corrige aunque no se haya detectado.
    """
    linea = linea or detectar(img, focal, iso)
    if not linea.encontrada and not forzar:
        return img, linea
    giro = linea.giro
    trab = np.ascontiguousarray(np.rot90(img, giro)) if giro else img.copy()
    alto, anc = trab.shape[:2]
    coef = linea.coef or curva(focal or CAL['curvas'][0]['focal'], anc, alto)
    st, fil, idx = _enderezar(trab, coef, desplazamiento)
    corre = (idx[:, MEDIA] - _trayectoria(coef, alto) - desplazamiento)[:, None]   # fracción de píxel
    w = ancho or semiancho(iso)
    flexible = 0.5 if w > SEMIANCHO else 0.25

    # El JPG guarda el color a media resolución y mancha unos píxeles más que la línea.
    # Primero se quita ese tinte, sin tocar la luz.
    h = w + CAL['color']
    tinte, base, _ = _sumado(st, h, corre, flexible)
    tinte -= tinte @ np.array([.299, .587, .114], 'f4')[:, None]
    tinte[base.min(2) >= SATURADO - 10] = 0
    st[:, MEDIA - h:MEDIA + h + 1] -= tinte

    # Después, la línea misma.
    franja = slice(MEDIA - w, MEDIA + w + 1)
    resta, base, protegida = _sumado(st, w, corre, flexible)
    linea.protegidas = int(protegida.sum())
    zona = st[:, franja].copy()
    # En lo que ya es claro por sí mismo la línea casi no se nota: se resta menos.
    nueva = zona - resta * _peso(np.maximum(base, zona - resta)) / _peso(base)
    nueva = np.where(np.minimum(base, zona) >= SATURADO, zona, nueva)
    # Donde la línea llegó al tope del sensor no hay nada que restar: se interpola.
    tope = (zona >= SATURADO) & (base + resta >= SATURADO) & (resta > 5) & (base < SATURADO - 15)
    st[:, franja] = np.where(tope.any(2, keepdims=True), base, nueva)

    trab[fil, idx] = np.clip(st / 255, 0, 1)
    linea.ancho = w
    if giro:
        trab = np.ascontiguousarray(np.rot90(trab, -giro))
    return trab, linea
