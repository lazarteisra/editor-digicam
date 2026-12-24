from pathlib import Path

import cv2
import numpy as np
import pytest

from conftest import escena
from motor import archivo, caras, efectos, estilos
from motor.ajustes import DESLIZADORES, calcular_auto, luz_y_color, neutros
from motor.proceso import procesar

IMG = escena(500, 640)
F = IMG.astype('f4') / 255


def test_en_cero_no_cambia():
    assert np.array_equal(procesar(IMG, neutros()), IMG)


@pytest.mark.parametrize('k', DESLIZADORES)
def test_cada_deslizador_actua(k):
    for v in DESLIZADORES[k][1:3]:
        if v:
            r = procesar(IMG, {**neutros(), k: v})
            assert not np.array_equal(r, IMG) and r.std() > 5


@pytest.mark.parametrize('k', ['exposicion', 'contraste', 'sombras', 'luces'])
@pytest.mark.parametrize('v', [-100, 100])
def test_curvas_sin_saltos(k, v):
    x = np.repeat(np.linspace(0, 1, 1000, dtype='f4')[None, :, None], 3, 2)
    y = luz_y_color(x, {**neutros(), k: v})[0, :, 1]
    assert (np.diff(y) > -1e-5).all() and y[0] < .01 and y[-1] > .99


def test_auto_es_suave():
    a = calcular_auto(np.clip(F * np.array([1.0, .7, .5], 'f4'), 0, 1))
    assert a['negro'] <= .06 and a['blanco'] >= .8
    assert all(.88 <= g <= 1.12 for g in a['ganancia'])


def test_nitidez_sin_halos():
    b = np.full((60, 60, 3), .3, 'f4'); b[:, 30:] = .7
    r = efectos.nitidez(b, 100)
    assert r.min() > .28 and r.max() < .72


@pytest.mark.parametrize('nombre', list(estilos.listar()))
def test_recorte_igual_que_entera(nombre):
    aj = {**estilos.listar()[nombre], 'ruido': 30, 'grano': 20, 'vineta': 20}
    z = (100, 420, 200, 500)
    todo = procesar(IMG, aj, texto="'26 12 22")[100:420, 200:500].astype(int)
    parte = procesar(IMG, aj, texto="'26 12 22", zona=z).astype(int)
    assert np.abs(todo - parte).max() <= 1


def test_estilos(tmp_path, monkeypatch):
    assert list(estilos.listar())[:7] == estilos.ORDEN
    monkeypatch.setattr(estilos, 'CARPETA', tmp_path)
    estilos.guardar('Mío: ñ', {'contraste': 10, 'calidez': 0})
    assert estilos.listar()['Mío: ñ']['contraste'] == 10
    estilos.borrar('Mío: ñ')
    assert not estilos.listar()


def luz(a):
    return cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)


def test_auto_aclara_las_oscuras_sin_quemar():
    x = np.tile(np.linspace(0, 1, 640, dtype='f4') ** 2.2, (400, 1))      # casi todo oscuro
    a = (np.stack([x, x * .9, x * .8], 2) * 235).astype(np.uint8)
    assert np.median(luz(a)) < 60
    auto = calcular_auto(a.astype('f4') / 255)
    r, sin = procesar(a, neutros(), auto), procesar(a, neutros(), {**auto, 'levante': 0})
    assert 95 <= np.median(luz(r)) <= 115
    assert (luz(r) >= 250).mean() <= (luz(sin) >= 250).mean() + 0.001
    fila = luz(r)[200].astype(int)
    assert (np.diff(fila) >= -1).all()                                  # sin inversiones
    clara = np.clip(F * .5 + .4, 0, 1)
    assert calcular_auto(clara)['levante'] == 0                         # las claras no se tocan


def test_piel_mas_suave_y_solo_en_la_mascara():
    a = np.full((300, 300, 3), (205, 140, 105), np.uint8)
    a[:, :60] = 20
    aj = {**neutros(), 'calidez': 60, 'saturacion': 40, 'contraste': 30}
    m = np.zeros((60, 60), 'f4')
    m[20:40, 25:45] = 1
    sin, con = procesar(a, aj), procesar(a, aj, piel=m)
    dif = lambda r: np.ptp(r[150, 170].astype(int)) - np.ptp(a[150, 170].astype(int))
    assert 0 < dif(con) < 0.65 * dif(sin)
    assert np.array_equal(con[:80], sin[:80])
    z = (100, 220, 110, 260)
    assert np.abs(procesar(a, aj, piel=m, zona=z).astype(int) - con[100:220, 110:260]).max() <= 1


REALES = Path.home() / 'Imágenes' / 'Digicam'


@pytest.mark.parametrize('foto,hay', [('2026-12-20/DSC08453', True), ('2026-12-20/DSC08455', True),
                                      ('2026-12-12/DSC08414', False), ('sin-fecha/DSC08458', False)])
def test_caras_reales(foto, hay):
    """Encuentra la cara y no confunde a los gatos. Las fotos son personales: sin ellas se salta."""
    p = REALES / f'{foto}.JPG'
    if not p.exists():
        pytest.skip(f'falta {p}')
    a = archivo.abrir(p)
    a = archivo.rotar(a.pixeles, a.orientacion)
    a = cv2.resize(a, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)
    m = caras.mascara(a)
    assert (m is not None) == hay
    if hay:
        z = cv2.resize(m, a.shape[1::-1]) > .6
        aj, auto = estilos.listar()['Y2K con flash'], calcular_auto(a.astype('f4') / 255)
        tope = lambda r: (r[z].max(1) >= 250).mean()
        assert 0.01 < z.mean() < 0.25
        assert tope(procesar(a, aj, auto, piel=m)) < 0.5 * tope(procesar(a, aj, auto))


def test_auto_foto_oscura_real():
    p = REALES / '2026-12-12' / 'DSC08414.JPG'
    if not p.exists():
        pytest.skip(f'falta {p}')
    a = cv2.resize(archivo.abrir(p).pixeles, None, fx=.25, fy=.25, interpolation=cv2.INTER_AREA)
    auto = calcular_auto(a.astype('f4') / 255)
    r, sin = procesar(a, neutros(), auto), procesar(a, neutros(), {**auto, 'levante': 0})
    assert np.median(luz(a)) < 60 and 100 <= np.median(luz(r)) <= 115
    assert (luz(r) >= 250).mean() <= (luz(sin) >= 250).mean() + 0.001
