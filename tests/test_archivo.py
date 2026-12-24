import hashlib
from pathlib import Path

import cv2
import numpy as np
import piexif
import pytest
import tifffile
from PIL import Image

from conftest import MAKER, escena, guardar, leer, psnr
from motor import archivo, estilos, sidecar


def huella(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest(), Path(p).stat().st_mtime_ns


@pytest.mark.parametrize('formato', ['jpg', 'tiff', 'png'])
def test_el_original_no_cambia(foto, formato):
    antes = huella(foto)
    r = sidecar.nuevo()
    r['ajustes'] = estilos.listar()['Digicam 2007']
    r['auto'] = r['fecha'] = True
    sal = archivo.exportar(foto, r, formato)
    assert huella(foto) == antes
    assert Path(sal).parent.name == 'editadas' and Path(sal).exists()


@pytest.mark.parametrize('ruido', [0, 4, 12])
def test_sin_ajustes_es_casi_identica(tmp_path, ruido):
    p = guardar(tmp_path / 'a.JPG', escena(ruido=ruido), modelo=b'DSC-T20')
    v = psnr(leer(p), leer(archivo.exportar(p, sidecar.nuevo())))
    assert v > 45, v


@pytest.mark.parametrize('formato', ['tiff', 'png'])
def test_formatos_sin_perdida(tmp_path, formato):
    p = guardar(tmp_path / 'a.JPG', escena(), modelo=b'DSC-T20', icc=True)
    sal = archivo.exportar(p, sidecar.nuevo(), formato)
    a = tifffile.imread(sal) if formato == 'tiff' else cv2.imread(sal, cv2.IMREAD_UNCHANGED)[..., ::-1]
    assert a.dtype == np.uint16
    assert np.array_equal(np.round(a / 257).astype('f4'), leer(p))
    im = Image.open(sal)
    assert im.info.get('icc_profile') == Image.open(p).info['icc_profile']
    ex = im.getexif().get_ifd(0x8769)
    assert ex[0x9003].strip('\0') == '2026:12:22 20:15:00' and ex[0x8827] == 800
    assert im.getexif()[0x0110].strip('\0') == 'DSC-W650'.replace('W650', 'T20')


def test_exif_perfil_y_submuestreo(foto):
    sal = archivo.exportar(foto, sidecar.nuevo())
    a, b = piexif.load(foto), piexif.load(sal)
    assert a['0th'] == b['0th'] and a['Exif'] == b['Exif']
    assert b['Exif'][piexif.ExifIFD.MakerNote] == MAKER
    im, orig = Image.open(sal), Image.open(foto)
    assert im.info['icc_profile'] == orig.info['icc_profile']
    assert all(c[1:3] == (1, 1) for c in im.layer)             # 4:4:4
    assert im.size == orig.size


@pytest.mark.parametrize('o', range(1, 9))
def test_orientacion(tmp_path, o):
    from PIL import ImageOps
    p = guardar(tmp_path / 'v.JPG', escena(), modelo=b'DSC-T20', orientacion=o)
    sal = archivo.exportar(p, sidecar.nuevo())
    e = piexif.load(sal)
    assert e['0th'][piexif.ImageIFD.Orientation] == 1
    bien = np.asarray(ImageOps.exif_transpose(Image.open(p))).astype('f4')
    assert psnr(bien, leer(sal)) > 45
    assert e['Exif'][piexif.ExifIFD.PixelXDimension] == bien.shape[1]
    mini = Image.open(__import__('io').BytesIO(e['thumbnail']))
    assert (mini.width > mini.height) == (bien.shape[1] > bien.shape[0])


def test_sin_exif(tmp_path):
    p = guardar(tmp_path / 's.JPG', escena(), con_exif=False)
    f = archivo.abrir(p)
    assert not archivo.linea_activa(f, sidecar.nuevo()) and archivo.texto_fecha(f) == ''
    for fm in archivo.FORMATOS:
        assert Path(archivo.exportar(p, sidecar.nuevo(), fm)).exists()


def test_sidecar(foto):
    r = sidecar.nuevo()
    r['ajustes']['contraste'] = 30
    r['linea']['ancho'] = 4
    sidecar.guardar(foto, r)
    assert Path(foto + '.json').exists() and sidecar.cargar(foto) == r
    Path(foto + '.json').write_text('{roto')
    assert sidecar.cargar(foto) == sidecar.nuevo()
