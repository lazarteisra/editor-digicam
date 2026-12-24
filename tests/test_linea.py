from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from conftest import escena, guardar, leer
from motor import archivo, linea_sensor as L, sidecar


def con_linea(ancho=4608, alto=1728, fuerza=16, focal=4.5, oscura=True, semilla=3):
    """Foto con una línea magenta en la posición calibrada para ese zoom."""
    limpia = escena(alto, ancho, ruido=2, oscura=oscura, semilla=semilla).astype('f4')
    e = ancho / 4608
    x = np.polyval(L.curva(focal, ancho, alto), np.linspace(-1, 1, alto))
    f, c = np.arange(alto)[:, None], np.round(x).astype(int)[:, None] + np.arange(-3, 4)
    n = np.clip(1.6 - np.abs(c - x[:, None]) / max(.5, min(1, e)), 0, 1) * fuerza
    sucia = limpia.copy()
    sucia[f, c] += (n[..., None] * np.array([1.0, 0.25, 0.9])).astype('f4')
    return limpia, np.clip(sucia, 0, 255).astype(np.uint8), np.round(x).astype(int)


def sobra(a, x):
    """Niveles que sobresalen de la línea respecto a los costados."""
    f = np.arange(40, len(x) - 40)[:, None]
    z = a[f, x[f[:, 0], None] + np.arange(-14, 15)].mean(0)
    lados = np.concatenate([z[:5], z[-5:]]).mean(0)
    return float(np.abs(z[8:21] - lados).max())


def test_foto_oscura(tmp_path):
    limpia, sucia, x = con_linea()
    p = guardar(tmp_path / 'n.JPG', sucia)
    antes, despues = leer(p), leer(archivo.exportar(p, sidecar.nuevo()))
    assert sobra(antes, x) > 8 and sobra(despues, x) < 1.5
    fijo, ln = L.corregir(antes / 255)
    assert ln.encontrada and np.abs(np.polyval(ln.coef, np.linspace(-1, 1, len(x))) - x).max() < 1.6
    # fuera de la franja no cambia nada
    dif = np.abs(fijo - antes / 255).max(2) > 0
    columnas = np.abs(np.arange(4608)[None] - x[:, None])
    assert not dif[columnas > 8].any()
    # y debajo de la línea queda la foto real, con su grano
    f = np.arange(len(x))[:, None]
    c = x[:, None] + np.arange(-2, 3)
    assert np.abs(fijo[f, c] * 255 - limpia[f, c]).mean() < 4
    g = lambda a: np.diff(a[f, c], axis=0).std()
    assert 0.8 < g(fijo * 255) / g(antes) < 1.2


@pytest.mark.parametrize('focal', [4.5, 7.4, 9.98, 13.81])
def test_curva_segun_el_zoom(focal):
    _, sucia, x = con_linea(focal=focal, alto=3456)
    r, ln = L.corregir(sucia.astype('f4') / 255, focal=focal)
    assert ln.encontrada and sobra(r * 255, x) < 1.5


def test_no_busca_lejos_de_la_calibracion():
    """Una raya real de la escena, a pocos píxeles, no es la línea."""
    for lejos in (-30, -6, 6, 30):
        a = escena(1728, 4608, ruido=2, oscura=True).astype('f4')
        x = np.round(np.polyval(L.curva(9.98, 4608, 1728), np.linspace(-1, 1, 1728))).astype(int)
        a[np.arange(1728)[:, None], x[:, None] + lejos + np.arange(-1, 2)] += 40
        r, ln = L.corregir(a / 255, focal=9.98)
        assert not ln.encontrada and np.array_equal(r, a / 255)


def test_borde_real_junto_a_la_linea():
    """Una ranura oscura pegada a la línea debe quedar como estaba."""
    limpia, _, x = con_linea(focal=9.98, oscura=False)
    limpia = limpia * 0.2 + 60
    y = np.arange(600, 1000)[:, None]
    limpia[y, x[y[:, 0], None] + np.arange(0, 9)] -= 45
    limpia = np.clip(limpia, 0, 255)
    f, c = np.arange(1728)[:, None], x[:, None] + np.arange(-3, 4)
    d = np.abs(c - np.polyval(L.curva(9.98, 4608, 1728), np.linspace(-1, 1, 1728))[:, None])
    sucia = limpia.copy()                        # como la real: en lo oscuro se nota más
    sucia[f, c] += np.clip(1.6 - d, 0, 1)[..., None] * 25 * L._peso(limpia[f, c])
    r, ln = L.corregir(sucia.astype('f4') / 255, focal=9.98)
    assert ln.encontrada and ln.protegidas >= 10
    c = x[y[:, 0], None] + np.arange(-8, 12)
    assert np.abs((r[y, c] * 255 - limpia[y, c]).mean(0)).max() < 6      # el borde mide 45


def test_linea_muy_fuerte_con_ruido():
    """ISO 800: la línea suma más de 100 niveles y el ruido parece textura."""
    _, sucia, x = con_linea(fuerza=130)
    ruido = np.random.default_rng(1).standard_normal(sucia.shape, 'f4') * 9
    a = np.clip(sucia + ruido, 0, 255).astype('f4') / 255
    r, ln = L.corregir(a)
    assert ln.encontrada and sobra(a * 255, x) > 60
    assert sobra(r * 255, x) < 2


@pytest.mark.parametrize('o', [3, 6, 8])
def test_linea_con_orientacion(tmp_path, o):
    _, sucia, x = con_linea()
    p = guardar(tmp_path / 'v.JPG', sucia, orientacion=o)
    r = leer(archivo.exportar(p, sidecar.nuevo()))
    vuelta = {3: lambda a: a[::-1, ::-1], 6: lambda a: np.rot90(a, 1), 8: lambda a: np.rot90(a, -1)}[o](r)
    assert sobra(vuelta, x) < 1.5


@pytest.mark.parametrize('giro', [1, 3])
def test_archivo_ya_rotado(giro):
    _, sucia, x = con_linea()
    a = np.rot90(sucia, giro).astype('f4') / 255
    r, ln = L.corregir(np.ascontiguousarray(a))
    assert ln.encontrada and r.shape == a.shape
    assert sobra(np.rot90(r, -giro) * 255, x) < 1.5


def test_foto_reducida():
    _, sucia, x = con_linea(2304, 1728, fuerza=22)
    r, ln = L.corregir(sucia.astype('f4') / 255)
    assert ln.encontrada and sobra(r * 255, x) < 2


def test_sin_linea_no_toca_nada():
    for s in range(4):
        a = escena(1728, 4608, ruido=3, oscura=s % 2 == 0, semilla=s).astype('f4') / 255
        r, ln = L.corregir(a)
        assert not ln.encontrada and np.array_equal(r, a)


def test_solo_w650(tmp_path):
    _, sucia, _ = con_linea()
    otra = archivo.abrir(guardar(tmp_path / 't.JPG', sucia, modelo=b'DSC-T20'))
    r = sidecar.nuevo()
    assert not archivo.linea_activa(otra, r)
    r['linea']['activa'] = True                     # casilla manual
    assert archivo.linea_activa(otra, r) and archivo.corregir_linea(otra, r)[1].encontrada
    assert archivo.linea_activa(archivo.abrir(guardar(tmp_path / 'w.JPG', sucia)), sidecar.nuevo())


def test_manual_y_forzar():
    a = escena(1728, 4608, ruido=3).astype('f4') / 255
    r, _ = L.corregir(a, desplazamiento=1, ancho=4, forzar=True)
    assert 0 < (np.abs(r - a).max(2) > 0).mean() < 0.005


# ---------------------------------------------------------------- fotos reales
# No van dentro del proyecto porque son personales. Sin ellas, estas pruebas se saltan.
REALES = Path.home() / 'Imágenes' / 'Digicam'


def real(nombre):
    ruta = next(REALES.glob(f'*/{nombre}.JPG'), None)
    if ruta is None:
        pytest.skip(f'falta {nombre}')
    f = archivo.abrir(ruta)
    r = sidecar.nuevo()
    a = archivo.a_float(f.pixeles)
    b, ln = archivo.corregir_linea(f, r)
    assert ln.encontrada
    n = lambda i: L._enderezar(i, ln.coef)[0]
    return a, b, n(a), n(b), ln


@pytest.mark.parametrize('nombre', ['DSC00030', 'DSC00069', 'DSC00053', 'DSC00067', 'DSC00074'])
def test_queda_sin_linea(nombre):
    a, b, sa, sb, ln = real(nombre)

    def raya(st, c):
        """Lo que sobresale una columna de sus vecinas: mediana de toda la altura."""
        m = L.MEDIA + c
        return abs(float(np.median(st[:, m] - (st[:, m - 4] + st[:, m + 4]) / 2)))
    otras = [raya(sa, c) for c in range(-34, 35) if abs(c) > 12]
    limite = max(1.0, np.percentile(otras, 99))
    assert max(raya(sa, c) for c in (-1, 0, 1)) > limite
    assert max(raya(sb, c) for c in (-1, 0, 1)) <= limite
    assert (np.abs(a - b).max(2) > 0).mean() < 0.004
    assert np.array_equal(sa[:, :L.MEDIA - 7], sb[:, :L.MEDIA - 7])
    assert np.array_equal(sa[:, L.MEDIA + 8:], sb[:, L.MEDIA + 8:])


# filas de DSC00053: follaje, ranura de la puerta, borde de la ventana, hoja sobre lo rosado
@pytest.mark.parametrize('y0, y1', [(400, 760), (1700, 1920), (2030, 2110), (2640, 2780)])
def test_cabina_conserva_el_detalle(y0, y1):
    _, _, sa, sb, _ = real('DSC00053')
    z = slice(L.MEDIA - 2, L.MEDIA + 3)
    a, b = sa[y0:y1, z].mean(2), sb[y0:y1, z].mean(2)
    da, db = np.diff(a, axis=0), np.diff(b, axis=0)
    # Restar una cantidad pareja no cambia el dibujo de arriba abajo; rellenar, sí.
    assert np.corrcoef(da.ravel(), db.ravel())[0, 1] > 0.97
    assert 0.9 < db.std() / da.std() < 1.1
