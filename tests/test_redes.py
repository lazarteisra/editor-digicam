import hashlib
from pathlib import Path

import numpy as np
import piexif
import pytest
from PIL import Image

from conftest import escena, guardar, leer
from motor import archivo, redes, sidecar


@pytest.mark.parametrize('o,formato,tam', [
    (1, 'publicacion', (1080, 810)), (6, 'publicacion', (1080, 1440)),
    (1, 'historia', (1080, 1920)), (6, 'historia', (1080, 1920)),
    (1, 'historia_llena', (1080, 1920)), (6, 'historia_llena', (1080, 1920))])
def test_medidas(tmp_path, o, formato, tam):
    p = guardar(tmp_path / 'a.JPG', escena(1728, 2304), modelo=b'DSC-T20', orientacion=o)
    antes = hashlib.sha256(Path(p).read_bytes()).digest()
    r = sidecar.nuevo()
    sin = archivo.exportar(p, r, formato)
    a = leer(sin)
    r['fecha'] = True
    b = leer(archivo.exportar(p, r, formato))
    im = Image.open(sin)
    assert im.size == tam and Path(sin).parent.name == 'instagram'
    assert piexif.load(sin)['0th'][piexif.ImageIFD.Orientation] == 1
    assert hashlib.sha256(Path(p).read_bytes()).digest() == antes
    # la fecha está, entera, y en las historias queda por encima de los botones
    ys, xs = np.nonzero(np.abs(a - b).max(2) > 60)
    assert len(ys) > 200 and xs.max() < 1060
    if formato != 'publicacion':
        assert ys.max() < 1920 - 230


def test_no_agranda(tmp_path):
    p = guardar(tmp_path / 'a.JPG', escena(480, 640), modelo=b'DSC-T20')
    assert Image.open(archivo.exportar(p, sidecar.nuevo(), 'publicacion')).size == (640, 480)


def test_recorte_de_historia_se_mueve(tmp_path):
    a = np.zeros((864, 1152, 3), np.uint8)
    a[:, :384], a[:, 384:768], a[:, 768:] = (200, 40, 40), (40, 200, 40), (40, 40, 200)
    p = guardar(tmp_path / 'a.JPG', a, modelo=b'DSC-T20')
    r = sidecar.nuevo()
    assert leer(archivo.exportar(p, r, 'historia'))[100, 540].max() < 140     # fondo oscurecido
    r['historia']['recortar'] = True
    for pos, canal in ((0, 0), (50, 1), (100, 2)):
        r['historia']['posicion'] = pos
        s = leer(archivo.exportar(p, r, 'historia'))
        assert s.shape == (1920, 1080, 3) and s[960, 540].argmax() == canal and s[100, 540].max() > 150
    assert redes.recorte(1152, 864, 0)[0] == 0 and redes.recorte(1152, 864, 100)[0] == 1152 - 486


def test_receta_vieja_sigue_valiendo(tmp_path):
    p = tmp_path / 'a.JPG'
    (tmp_path / 'a.JPG.json').write_text('{"version": 1, "auto": true}')
    r = sidecar.cargar(p)
    assert r['auto'] and r['piel'] and r['historia'] == {'recortar': False, 'posicion': 50}
