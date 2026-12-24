import io
import sys
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import piexif
import pytest
from PIL import Image, ImageCms

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

MAKER = b'SONY DSC \0\0\0' + bytes(range(256)) * 2


@lru_cache(maxsize=4)
def _escena(alto=864, ancho=1152, ruido=4, oscura=False, semilla=1):
    r = np.random.default_rng(semilla)
    a = cv2.resize(r.random((6, 8, 3)).astype('f4'), (ancho, alto), interpolation=cv2.INTER_CUBIC)
    a = a * (22 if oscura else 190) + (6 if oscura else 30)
    a += cv2.GaussianBlur(r.standard_normal(a.shape, 'f4') * ruido * 1.6, (0, 0), 0.7)
    return np.clip(a, 0, 255).astype(np.uint8)


def escena(alto=864, ancho=1152, ruido=4, oscura=False, semilla=1):
    return _escena(alto, ancho, ruido, oscura, semilla).copy()


def guardar(ruta, a, modelo=b'DSC-W650', orientacion=1, icc=False, con_exif=True, calidad=94):
    mini = io.BytesIO()
    Image.fromarray(a).resize((160, 120)).save(mini, 'JPEG', quality=92)
    ex = {'0th': {piexif.ImageIFD.Make: b'SONY', piexif.ImageIFD.Model: modelo,
                  piexif.ImageIFD.Orientation: orientacion,
                  piexif.ImageIFD.DateTime: b'2026:12:22 20:15:00'},
          'Exif': {piexif.ExifIFD.DateTimeOriginal: b'2026:12:22 20:15:00',
                   piexif.ExifIFD.ISOSpeedRatings: 800, piexif.ExifIFD.ExposureTime: (1, 30),
                   piexif.ExifIFD.FNumber: (26, 10), piexif.ExifIFD.FocalLength: (45, 10), piexif.ExifIFD.MakerNote: MAKER,
                   piexif.ExifIFD.PixelXDimension: a.shape[1], piexif.ExifIFD.PixelYDimension: a.shape[0]},
          'GPS': {}, '1st': {piexif.ImageIFD.Compression: 6}, 'thumbnail': mini.getvalue()}
    extra = {'exif': piexif.dump(ex)} if con_exif else {}
    if icc:
        extra['icc_profile'] = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    Image.fromarray(a).save(ruta, 'JPEG', quality=calidad, subsampling=1, **extra)
    return str(ruta)


def leer(ruta):
    return np.asarray(Image.open(ruta).convert('RGB')).astype('f4')


def psnr(a, b):
    return 10 * np.log10(255 ** 2 / max(1e-9, float(((a - b) ** 2).mean())))


@pytest.fixture
def foto(tmp_path):
    return guardar(tmp_path / 'DSC00001.JPG', escena(), icc=True)
