"""Al conectar la tarjeta de la W650 o la T20: copia las fotos nuevas, las edita con
estilo Y2K y prepara las versiones de Instagram. A Google Drive sube solo las elegidas.

Nunca escribe ni borra nada en la tarjeta. Lo lanza systemd (ver instalar-automatico.sh).
"""
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import piexif

from motor import archivo, estilos, sidecar
from motor.ajustes import neutros

TARJETAS = Path('/media') / os.environ.get('USER', Path.home().name)
LOCAL = Path.home() / 'Imágenes' / 'Digicam'
DRIVE = 'gdrive:Fotos Digicam'
CAMARAS = ('DSC-W650', 'DSC-T20')            # no toca memorias de otras cámaras o celulares
ENVIO = LOCAL / '.enviando'
ESTILO_DIA, ESTILO_FLASH = 'Y2K de día', 'Y2K con flash'
VERSIONES = ('jpg', 'publicacion', 'historia')
SIN_FECHA = 'sin-fecha'
REGISTRO = LOCAL / '.registro.json'
SIN_SUBIR = 75                               # código de salida: systemd reintenta


def avisar(texto, urgente=False):
    print(texto, flush=True)
    try:
        subprocess.run(['notify-send', '-a', 'Editor Digicam', '-i', 'camera-photo',
                        '-u', 'critical' if urgente else 'normal', 'Editor Digicam', texto], timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


def leer_registro():
    try:
        r = json.loads(REGISTRO.read_text(encoding='utf-8'))
        return {'copiadas': dict(r['copiadas']), 'subidas': dict(r['subidas'])}
    except FileNotFoundError:
        return {'copiadas': {}, 'subidas': {}}


def guardar_registro(r):
    tmp = REGISTRO.with_suffix('.tmp')
    tmp.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, REGISTRO)


def tarjetas():
    r = set()
    for d in TARJETAS.glob('*') if TARJETAS.exists() else ():
        try:
            if (d / 'DCIM').is_dir():
                r.add(d / 'DCIM')
        except OSError:                      # a medio montar, o la sacaron: se mira otra vez luego
            pass
    return r


def fotos_de_tarjeta():
    """La carpeta aparece un instante antes de que la tarjeta esté lista: se espera un poco."""
    for _ in range(10):
        dcim = tarjetas()
        if dcim:
            return sorted(p for d in dcim for p in d.rglob('*')
                          if p.suffix.lower() in archivo.EXTENSIONES and not p.name.startswith('.'))
        time.sleep(1)
    return []


def datos_exif(ruta):
    """(modelo, fecha 'AAAA:MM:DD hh:mm:ss', disparó el flash)"""
    try:
        e = piexif.load(str(ruta))
    except Exception:
        return '', '', False
    ex = e['Exif']
    return (e['0th'].get(piexif.ImageIFD.Model, b'').decode('latin-1').strip('\0 '),
            ex.get(piexif.ExifIFD.DateTimeOriginal, b'').decode('latin-1').strip('\0 '),
            bool(ex.get(piexif.ExifIFD.Flash, 0) & 1))


def carpeta_del_dia(fecha):
    """La T20 vuelve a 2007 cuando se queda sin batería: esa fecha no sirve."""
    dia = fecha[:10].replace(':', '-')
    try:
        return dia if datetime.strptime(dia, '%Y-%m-%d').year >= 2020 else SIN_FECHA
    except ValueError:
        return SIN_FECHA


def copiar_nuevas(reg):
    nuevas = vistas = 0
    for p in fotos_de_tarjeta():
        try:
            modelo, fecha, _ = datos_exif(p)
            if modelo not in CAMARAS:
                continue
            vistas += 1
            tam = p.stat().st_size
            clave = f'{modelo}|{p.name}|{tam}|{fecha}'
            if clave in reg['copiadas']:
                continue
            dia = carpeta_del_dia(fecha)
            destino = LOCAL / dia / p.name
            n = 2
            while destino.exists():          # mismo nombre, otra foto
                destino = LOCAL / dia / f'{p.stem}_{n}{p.suffix}'
                n += 1
            destino.parent.mkdir(parents=True, exist_ok=True)
            tmp = destino.with_name('.' + destino.name + '.tmp')
            shutil.copy2(p, tmp)
            if tmp.stat().st_size != tam:
                raise OSError('copia incompleta')
            os.replace(tmp, destino)
        except OSError as e:
            print(f'No se pudo copiar {p}: {e}', flush=True)
            continue
        reg['copiadas'][clave] = str(destino.relative_to(LOCAL))
        guardar_registro(reg)
        nuevas += 1
    return nuevas, vistas


def elegir_ajustes(ruta):
    """Estilo según el flash. Si la foto quedó oscura, la aclara el Auto."""
    nombre = ESTILO_FLASH if datos_exif(ruta)[2] else ESTILO_DIA
    r = sidecar.nuevo()
    r.update(ajustes=estilos.listar().get(nombre) or neutros(), auto=True, estilo=nombre)
    return r


def editar_pendientes(reg):
    """Edita lo copiado que aún no tiene sus versiones (también si antes se cortó la luz)."""
    hechas, fallos = 0, 0
    for rel in list(reg['copiadas'].values()):
        p = LOCAL / rel
        marca = f'editada|{rel}'
        if not p.exists() or marca in reg['subidas']:
            continue
        try:
            if not Path(sidecar.ruta(p)).exists():
                sidecar.guardar(p, elegir_ajustes(p))
            for v in VERSIONES:
                archivo.exportar(p, formato=v)
        except Exception:
            traceback.print_exc()
            fallos += 1
            continue
        reg['subidas'][marca] = True
        guardar_registro(reg)
        hechas += 1
    return hechas, fallos


def destino_drive(p):
    """Tres carpetas según el uso, sin subcarpetas: «Para historias/2026-12-23 W650 00067.jpg»."""
    dia, nombre = p.relative_to(LOCAL).parts[0], p.stem
    carpeta = 'Tamaño completo'
    if p.parent.name == 'instagram':
        for fin, uso in (('_publicacion', 'Para publicar'), ('_historia', 'Para historias')):
            if nombre.endswith(fin):
                carpeta, nombre = uso, nombre[:-len(fin)]
    camara = datos_exif(p)[0].replace('DSC-', '') or 'Foto'
    numero = nombre[3:] if nombre.startswith('DSC') else nombre
    final = f'{camara} {numero} (sin fecha)' if dia == SIN_FECHA else f'{dia} {camara} {numero}'
    return f'{DRIVE}/{carpeta}/{final}{p.suffix}'


def copiar_a_drive(carpeta):
    """Sube una carpeta entera con un solo rclone y va diciendo qué archivo terminó.

    Uno por archivo hace muchas más peticiones, y Google las frena. Entrega la ruta de
    cada archivo subido, None cada pocos segundos, y al final True o False.
    """
    p = subprocess.Popen(['rclone', 'copy', str(carpeta), DRIVE, '-v', '--use-json-log', '--stats', '5s',
                          '--transfers', '3', '--checkers', '2', '--fast-list', '--drive-chunk-size', '16M',
                          '--retries', '3', '--low-level-retries', '20', '--contimeout', '20s', '--timeout', '90s'],
                         stderr=subprocess.PIPE, text=True)
    try:
        for linea in p.stderr:
            try:
                d = json.loads(linea)
            except ValueError:
                continue
            if d.get('level') == 'error':
                print(d.get('msg', '')[:300], flush=True)
            yield d.get('object') if d.get('msg', '').startswith('Copied') else None
        yield p.wait() == 0
    finally:
        if p.poll() is None:                     # se interrumpió: no dejarlo suelto
            p.terminate()
            p.wait()


def elegida(p):
    """Si la foto de la que salió este archivo está marcada para Drive."""
    nombre = p.stem
    if p.parent.name == 'instagram':
        nombre = nombre.rsplit('_', 1)[0] if not nombre.endswith('_historia_llena') else nombre[:-15]
    carpeta = p.relative_to(LOCAL).parts[0]
    return any(sidecar.cargar(LOCAL / carpeta / (nombre + x))['drive'] for x in ('.JPG', '.jpg', '.JPEG', '.jpeg'))


def subir(reg):
    """Sube las fotos elegidas, si son nuevas o se volvieron a exportar."""
    puestas, subidas, faltan = tarjetas(), 0, 0
    lotes = ({}, {})                             # primero las de Instagram: pesan poco
    for p in sorted(LOCAL.glob('*/editadas/**/*')):
        if not p.is_file() or p.name.startswith('.') or not elegida(p):
            continue
        s = p.stat()
        firma, clave = f'{s.st_size}|{int(s.st_mtime)}', str(p.relative_to(LOCAL))
        if reg['subidas'].get(clave) != firma:
            destino = destino_drive(p)[len(DRIVE) + 1:]
            lotes[p.parent.name != 'instagram'][destino] = (p, clave, firma)
    for lote in lotes:
        if not lote:
            continue
        # carpeta temporal con los nombres finales; son enlaces, no ocupan espacio
        shutil.rmtree(ENVIO, ignore_errors=True)
        for destino, (p, _, _) in lote.items():
            (ENVIO / destino).parent.mkdir(parents=True, exist_ok=True)
            os.link(p, ENVIO / destino)

        def listo(destino):
            _, clave, firma = lote.pop(destino)
            reg['subidas'][clave] = firma
            guardar_registro(reg)

        for hecho in copiar_a_drive(ENVIO):
            if hecho is True:                    # lo que no se copió ya estaba igual
                for destino in list(lote):
                    listo(destino)
                    subidas += 1
            elif hecho and hecho in lote:
                listo(hecho)
                subidas += 1
            if tarjetas() - puestas:             # pusieron otra tarjeta: atenderla primero
                return subidas, -1
        faltan += len(lote)
    shutil.rmtree(ENVIO, ignore_errors=True)
    return subidas, faltan


def main():
    LOCAL.mkdir(parents=True, exist_ok=True)
    with open(LOCAL / '.en-uso', 'w') as candado:
        try:
            fcntl.flock(candado, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('Ya hay otra copia trabajando.')
            return 0
        reg = leer_registro()
        subidas = 0
        while True:
            nuevas, vistas = copiar_nuevas(reg)
            if nuevas:
                avisar(f'{nuevas} fotos nuevas copiadas. Ya puedes expulsar la tarjeta; ahora las edito.')
            elif vistas:
                avisar('Tarjeta revisada: no hay fotos nuevas.')
            hechas, fallos = editar_pendientes(reg)
            if hechas:
                avisar(f'{hechas} fotos editadas, en Imágenes/Digicam. Marca «Subir a Drive» en las que más te gusten.')
            n, pendientes = subir(reg)
            subidas += n
            if pendientes >= 0:
                break
        if pendientes:
            avisar(f'Fotos editadas, pero faltan subir {pendientes} archivos. Lo intento de nuevo en 10 minutos.')
            return SIN_SUBIR
        if subidas:
            avisar(f'Listo: {subidas} archivos subidos a Drive, en «Fotos Digicam».')
        if fallos:
            avisar(f'{fallos} fotos no se pudieron editar.', True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
