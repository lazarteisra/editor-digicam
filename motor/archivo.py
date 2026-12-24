"""Abrir y exportar fotos conservando calidad, EXIF y perfil de color.

El original solo se abre para lectura; nunca se escribe sobre él.
"""
import io
import os
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import piexif
import tifffile
from PIL import Image

from . import caras, linea_sensor, redes, sidecar
from .ajustes import calcular_auto
from .proceso import a_float, procesar

EXTENSIONES = ('.jpg', '.jpeg')
CARPETA_SALIDA = 'editadas'
FORMATOS = {'jpg': 'JPG calidad 98 (recomendado)', 'tiff': 'TIFF 16 bits (sin pérdida)',
            'png': 'PNG 16 bits (sin pérdida)',
            **{k: v[0] for k, v in redes.FORMATOS.items()}}


@dataclass
class Foto:
    ruta: str
    pixeles: np.ndarray          # uint8 RGB, sin rotar
    exif: bytes = b''            # bloque original, con cabecera "Exif\0\0"
    icc: bytes = None
    xmp: bytes = None
    orientacion: int = 1
    modelo: str = ''
    fecha: str = ''              # "2026:12:22 18:30:00"
    datos: str = ''              # resumen para mostrar
    focal: float = None          # zoom usado, en mm
    iso: int = None

    @property
    def es_w650(self):
        return 'W650' in self.modelo.upper()


def fotos_en(carpeta):
    return sorted((str(p) for p in Path(carpeta).iterdir()
                   if p.suffix.lower() in EXTENSIONES and p.is_file() and not p.name.startswith('.')),
                  key=lambda s: s.lower())


def abrir(ruta):
    crudo = Path(ruta).read_bytes()
    im = Image.open(io.BytesIO(crudo))
    info = dict(im.info)
    # cv2 necesita un arreglo propio, no uno de solo lectura
    f = Foto(str(ruta), np.array(im.convert('RGB')), info.get('exif') or b'',
             info.get('icc_profile'), info.get('xmp'))
    if f.exif:
        try:
            e = piexif.load(f.exif)
            i0, ex = e['0th'], e['Exif']

            def txt(d, k):
                return d.get(k, b'').decode('latin-1').strip('\0 ')
            f.modelo = txt(i0, piexif.ImageIFD.Model)
            f.orientacion = i0.get(piexif.ImageIFD.Orientation, 1)
            f.fecha = txt(ex, piexif.ExifIFD.DateTimeOriginal) or txt(i0, piexif.ImageIFD.DateTime)
            iso = ex.get(piexif.ExifIFD.ISOSpeedRatings)
            iso = iso[0] if isinstance(iso, tuple) and iso else iso
            f.iso = iso or None
            z = ex.get(piexif.ExifIFD.FocalLength)
            f.focal = z[0] / z[1] if z and z[0] and z[1] else None
            t, n = ex.get(piexif.ExifIFD.ExposureTime), ex.get(piexif.ExifIFD.FNumber)
            partes = [f.modelo]
            if iso:
                partes.append(f'ISO {iso}')
            if t and t[0] and t[1]:
                s = t[0] / t[1]
                partes.append(f'1/{round(1 / s)} s' if s < 0.5 else f'{s:g} s')
            if n and n[1]:
                partes.append(f'f/{n[0] / n[1]:.1f}')
            f.datos = ' · '.join(p for p in partes if p)
        except Exception:                       # EXIF dañado: se copia igual, sin leerlo
            pass
    if f.orientacion not in range(1, 9):
        f.orientacion = 1
    return f


def rotar(a, o):
    """Aplica la orientación EXIF a los píxeles."""
    r = {1: lambda x: x, 2: lambda x: x[:, ::-1], 3: lambda x: x[::-1, ::-1], 4: lambda x: x[::-1],
         5: lambda x: x.swapaxes(0, 1), 6: lambda x: np.rot90(x, -1),
         7: lambda x: x.swapaxes(0, 1)[::-1, ::-1], 8: lambda x: np.rot90(x, 1)}[o](a)
    return np.ascontiguousarray(r)


def texto_fecha(foto):
    """'2026:12:22 …' -> "'26 12 22"."""
    p = foto.fecha.split(' ')[0].replace('-', ':').split(':')
    if len(p) != 3 or not all(x.isdigit() for x in p) or int(p[0]) == 0:
        return ''
    return f"'{p[0][-2:]} {int(p[1]):02d} {int(p[2]):02d}"


def linea_activa(foto, receta):
    a = receta['linea']['activa']
    return foto.es_w650 if a is None else bool(a)


def corregir_linea(foto, receta, linea=None):
    """Imagen float32 a tamaño completo, sin rotar, con la línea corregida si toca."""
    img = a_float(foto.pixeles)
    if not linea_activa(foto, receta):
        return img, None
    o = receta['linea']
    return linea_sensor.corregir(img, linea, o['desplazamiento'], o['ancho'], o['forzar'],
                                 foto.focal, foto.iso)


# ------------------------------------------------------------------ EXIF
# El bloque original se copia tal cual y solo se cambian unos bytes. Rehacerlo
# con una librería movería los datos internos de Sony (MakerNote) y los dañaría.

TAM = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}

PROVISIONAL = 0x8768            # tifffile no deja escribir la 0x8769 (EXIF); se renombra después


def _ifd(t, en, pos):
    """Recorre un directorio: {etiqueta: (tipo, cantidad, posición del valor, posición de la entrada)}."""
    n = struct.unpack_from(en + 'H', t, pos)[0]
    r = {}
    for i in range(n):
        p = pos + 2 + 12 * i
        tag, tipo, cant = struct.unpack_from(en + 'HHI', t, p)
        largo = TAM.get(tipo, 1) * cant
        r[tag] = (tipo, cant, p + 8 if largo <= 4 else struct.unpack_from(en + 'I', t, p + 8)[0], p)
    sig = struct.unpack_from(en + 'I', t, pos + 2 + 12 * n)[0]
    return r, sig


def _entero(t, en, e):
    return struct.unpack_from(en + ('H' if e[0] == 3 else 'I'), t, e[2])[0]


def _poner(t, en, e, v):
    struct.pack_into(en + ('H' if e[0] == 3 else 'I'), t, e[2], v)


def exif_para_salida(exif, salida8):
    """EXIF original con orientación 1, medidas y miniatura al día."""
    if not exif:
        return b''
    cab, t = exif[:6], bytearray(exif[6:])
    try:
        en = '<' if t[:2] == b'II' else '>'
        d0, sig = _ifd(t, en, struct.unpack_from(en + 'I', t, 4)[0])
        if 0x0112 in d0:
            _poner(t, en, d0[0x0112], 1)
        if 0x8769 in d0:
            ex, _ = _ifd(t, en, _entero(t, en, d0[0x8769]))
            for tag, v in ((0xA002, salida8.shape[1]), (0xA003, salida8.shape[0])):
                if tag in ex:
                    _poner(t, en, ex[tag], v)
        if sig:
            d1, _ = _ifd(t, en, sig)
            if 0x0112 in d1:
                _poner(t, en, d1[0x0112], 1)
            if 0x0201 in d1 and 0x0202 in d1:
                pos, largo = _entero(t, en, d1[0x0201]), _entero(t, en, d1[0x0202])
                h, w = salida8.shape[:2]
                k = 160 / max(h, w)
                mini = Image.fromarray(cv2.resize(salida8, (max(1, round(w * k)), max(1, round(h * k))),
                                                  interpolation=cv2.INTER_AREA))
                for q in (90, 80, 65, 50, 35):
                    b = io.BytesIO()
                    mini.save(b, 'JPEG', quality=q)
                    b = b.getvalue()
                    if len(b) <= largo and pos + largo <= len(t):
                        t[pos:pos + largo] = b + bytes(largo - len(b))
                        _poner(t, en, d1[0x0202], len(b))
                        break
    except (struct.error, IndexError, KeyError):
        # EXIF raro: mejor devolverlo entero; solo se intenta la orientación
        return exif
    return bytes(cab) + bytes(t)


def _exif_a_tiff(ruta, exif):
    """Agrega el EXIF completo al final de un TIFF ya escrito (little-endian)."""
    o = exif[6:]
    en = '<' if o[:2] == b'II' else '>'
    d0, _ = _ifd(o, en, struct.unpack_from(en + 'I', o, 4)[0])
    if 0x8769 not in d0:
        return
    ex, _ = _ifd(o, en, _entero(o, en, d0[0x8769]))
    ex.pop(0xA005, None)                                     # interoperabilidad: apunta a otro sitio
    letra = {3: 'H', 4: 'I', 5: 'I', 8: 'h', 9: 'i', 10: 'i', 11: 'f', 12: 'd'}
    with open(ruta, 'r+b') as f:
        cab = f.read(8)
        if cab[:4] != b'II*\0':
            return
        f.seek(0)
        t = f.read()
        dt, _ = _ifd(t, '<', struct.unpack_from('<I', t, 4)[0])
        if PROVISIONAL not in dt:
            return
        inicio = len(t) + len(t) % 2
        datos_en = inicio + 2 + 12 * len(ex) + 4
        entradas, datos = b'', b''
        for tag in sorted(ex):
            tipo, cant, pos, _ = ex[tag]
            v = bytes(o[pos:pos + TAM.get(tipo, 1) * cant])
            if tipo in letra:
                n = len(v) // struct.calcsize('<' + letra[tipo])
                v = struct.pack('<%d%s' % (n, letra[tipo]), *struct.unpack(en + '%d%s' % (n, letra[tipo]), v))
            entradas += struct.pack('<HHI', tag, tipo, cant)
            if len(v) <= 4:
                entradas += v.ljust(4, b'\0')
            else:
                entradas += struct.pack('<I', datos_en + len(datos))
                datos += v + b'\0' * (len(v) % 2)
        f.seek(0, 2)
        f.write(bytes(inicio - len(t)) + struct.pack('<H', len(ex)) + entradas + bytes(4) + datos)
        f.seek(dt[PROVISIONAL][3])
        f.write(struct.pack('<HHII', 0x8769, 4, 1, inicio))


# ---------------------------------------------------------------- escribir

def _escribir_jpg(ruta, a, exif, foto):
    extra = {'exif': exif} if exif else {}
    if foto.icc:
        extra['icc_profile'] = foto.icc
    if foto.xmp:
        extra['xmp'] = foto.xmp
    Image.fromarray(a).save(ruta, 'JPEG', quality=98, subsampling=0, optimize=True, **extra)


def _escribir_tiff(ruta, a, exif, foto):
    tags = []
    if exif:
        o = exif[6:]
        en = '<' if o[:2] == b'II' else '>'
        d0, _ = _ifd(o, en, struct.unpack_from(en + 'I', o, 4)[0])
        for tag in (0x010F, 0x0110, 0x0132):                 # marca, modelo, fecha
            if tag in d0:
                _, n, pos, _ = d0[tag]
                tags.append((tag, 's', 0, bytes(o[pos:pos + n]).split(b'\0')[0].decode('latin-1'), True))
        tags += [(0x0112, 'H', 1, 1, True), (PROVISIONAL, 'I', 1, 0, True)]
    tifffile.imwrite(ruta, a, photometric='rgb', compression='zlib', predictor=True, byteorder='<',
                     metadata=None, iccprofile=foto.icc, extratags=tags, software='Editor Digicam',
                     rowsperstrip=64)
    if exif:
        _exif_a_tiff(ruta, exif)


def _escribir_png(ruta, a, exif, foto):
    ok, b = cv2.imencode('.png', cv2.cvtColor(a, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_PNG_COMPRESSION, 4])
    if not ok:
        raise OSError('No se pudo crear el PNG')
    b = b.tobytes()

    def trozo(nombre, d):
        return struct.pack('>I', len(d)) + nombre + d + struct.pack('>I', zlib.crc32(nombre + d))
    extra = b''
    if foto.icc:
        extra += trozo(b'iCCP', b'ICC\0\0' + zlib.compress(foto.icc))
    if exif:
        extra += trozo(b'eXIf', exif[6:])
    Path(ruta).write_bytes(b[:33] + extra + b[33:])          # 33 = firma + IHDR


def carpeta_salida(ruta, formato='jpg'):
    c = Path(ruta).parent / CARPETA_SALIDA
    return c / 'instagram' if formato in redes.FORMATOS else c


def exportar(ruta, receta=None, formato='jpg', cancelar=None):
    """Exporta en la carpeta "editadas" y devuelve la ruta creada.

    Siempre se procesa a tamaño completo; las copias para Instagram se reducen al final.
    """
    ruta = Path(ruta)
    receta = receta or sidecar.cargar(ruta)
    foto = abrir(ruta)
    img, _ = corregir_linea(foto, receta)
    auto = calcular_auto(img) if receta['auto'] else None
    img = rotar(img, foto.orientacion)
    foto.pixeles = None                                      # libera memoria
    social = formato in redes.FORMATOS
    texto = texto_fecha(foto) if receta['fecha'] else ''
    a = procesar(img, receta['ajustes'], auto, '' if social else texto,
                 8 if formato == 'jpg' else 16, cancelar=cancelar,
                 piel=caras.mascara(img) if receta['piel'] else None)
    del img
    if a is None:
        return None
    if social:
        a = redes.preparar(a, formato, texto, receta['historia'])
    exif = exif_para_salida(foto.exif, a if a.dtype == np.uint8 else (a >> 8).astype(np.uint8))
    destino = carpeta_salida(ruta, formato)
    destino.mkdir(parents=True, exist_ok=True)
    ext = 'jpg' if social else formato
    final = destino / (f'{ruta.stem}_{formato}.jpg' if social else f'{ruta.stem}.{ext}')
    if final.exists() and final.samefile(ruta):
        raise OSError('La salida coincide con el original')
    # se escribe aparte y se renombra: si algo falla no queda un archivo a medias
    tmp = destino / f'.{final.name}.tmp'
    try:
        {'jpg': _escribir_jpg, 'tiff': _escribir_tiff, 'png': _escribir_png}[ext](str(tmp), a, exif, foto)
        os.replace(tmp, final)
    finally:
        tmp.unlink(missing_ok=True)
    return str(final)
