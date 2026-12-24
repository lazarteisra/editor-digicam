"""Trabajo en segundo plano, para que la ventana nunca se congele."""
import traceback

import cv2
import numpy as np
from PIL import Image, ImageOps
from PySide6.QtCore import QObject, QRunnable, QThread, QThreadPool, Signal

from motor import archivo, caras, efectos, sidecar
from motor.ajustes import calcular_auto
from motor.proceso import a_float

LADO_PREVIA = 1400
LADO_RAPIDA = 760          # mientras se arrastra un deslizador


class _Avisos(QObject):
    listo = Signal(object)
    error = Signal(str)


class _Tarea(QRunnable):
    def __init__(self, fn, args):
        super().__init__()
        self.fn, self.args, self.avisos = fn, args, _Avisos()
        self.setAutoDelete(False)

    def run(self):
        try:
            r = self.fn(*self.args)
        except Exception as e:
            traceback.print_exc()
            self._emitir(self.avisos.error, f'{e or type(e).__name__}')
        else:
            self._emitir(self.avisos.listo, r)

    @staticmethod
    def _emitir(s, v):
        try:
            s.emit(v)
        except RuntimeError:            # la ventana ya se cerró
            pass


class Trabajos:
    """Lanza funciones en otro hilo y entrega el resultado en el de la ventana."""

    def __init__(self, hilos=1):
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(hilos)
        self.vivas = set()

    def lanzar(self, fn, *args, listo=None, error=None):
        t = _Tarea(fn, args)
        self.vivas.add(t)
        t.avisos.listo.connect(lambda r: (self.vivas.discard(t), listo and listo(r)))
        t.avisos.error.connect(lambda m: (self.vivas.discard(t), error and error(m)))
        self.pool.start(t)

    def terminar(self):
        self.pool.clear()
        self.pool.waitForDone()


def reducir(a, lado=LADO_PREVIA):
    k = lado / max(a.shape[:2])
    if k >= 1:
        return a, 1.0
    return cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), k


def preparar(foto, receta, linea=None):
    """Corrige la línea y deja lista la foto para mostrar. uint16 para ahorrar memoria."""
    img, linea = archivo.corregir_linea(foto, receta, linea)
    auto = calcular_auto(img)
    base = np.empty(img.shape, np.uint16)
    for a in range(0, len(img), 512):
        base[a:a + 512] = (np.clip(img[a:a + 512], 0, 1) * 65535 + .5).astype(np.uint16)
    del img
    base = archivo.rotar(base, foto.orientacion)
    chica, k = reducir(base)
    previa = a_float(chica)
    rapida, k2 = reducir(previa, LADO_RAPIDA)
    piel = caras.mascara(previa)
    return {'piel': piel, 'base': base, 'previa': previa, 'escala': k, 'rapida': rapida, 'escala_rapida': k * k2,
            'auto': auto, 'linea': linea}


def cargar(ruta, receta):
    efectos.preparar_grano()
    foto = archivo.abrir(ruta)
    d = preparar(foto, receta)
    d['foto'] = foto
    d['original'] = archivo.rotar(foto.pixeles, foto.orientacion)
    d['previa_original'] = reducir(d['original'])[0]
    return d


def miniatura(ruta):
    im = Image.open(ruta)
    im.draft('RGB', (360, 360))
    im = ImageOps.exif_transpose(im).convert('RGB')
    im.thumbnail((180, 180))
    return ruta, np.array(im)


class Exportador(QThread):
    avance = Signal(int, int, str)
    fin = Signal(list, list, bool)          # creadas, errores, cancelado

    def __init__(self, rutas, formato, padre=None):
        super().__init__(padre)
        self.rutas, self.formato, self.parar = rutas, formato, False

    def run(self):
        creadas, errores = [], []
        for i, r in enumerate(self.rutas):
            if self.parar:
                break
            nombre = r.replace('\\', '/').rsplit('/', 1)[-1]
            self.avance.emit(i, len(self.rutas), nombre)
            try:
                s = archivo.exportar(r, sidecar.cargar(r), self.formato, lambda: self.parar)
                if s:
                    creadas.append(s)
            except Exception as e:
                traceback.print_exc()
                errores.append(f'{nombre}: {e or type(e).__name__}')
        self.fin.emit(creadas, errores, self.parar)
