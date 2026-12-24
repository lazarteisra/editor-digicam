"""Columna de miniaturas de la carpeta abierta."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QListWidget, QListWidgetItem

from motor import sidecar

from .tareas import Trabajos, miniatura
from .visor import a_qimage

RUTA = Qt.ItemDataRole.UserRole


class Miniaturas(QListWidget):
    elegida = Signal(str)

    def __init__(self):
        super().__init__()
        self.setFixedWidth(190)
        self.setIconSize(QSize(148, 112))
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setFlow(QListWidget.Flow.TopToBottom)
        self.setWrapping(False)
        self.setMovement(QListWidget.Movement.Static)
        self.setGridSize(QSize(166, 146))
        self.setUniformItemSizes(True)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.trabajos = Trabajos(1)
        self.items = {}
        self.currentItemChanged.connect(lambda a, _: a and self.elegida.emit(a.data(RUTA)))

    def poner(self, rutas):
        self.trabajos.pool.clear()
        self.blockSignals(True)
        self.clear()
        self.items = {}
        gris = QPixmap(148, 112)
        gris.fill('#1a222d')
        for r in rutas:
            it = QListWidgetItem(QIcon(gris), '')
            it.setData(RUTA, r)
            it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.addItem(it)
            self.items[r] = it
            self.marcar(r)
        self.blockSignals(False)
        for r in rutas:
            self.trabajos.lanzar(miniatura, r, listo=self._icono)
        if rutas:
            self.setCurrentRow(0)

    def _icono(self, r):
        it = self.items.get(r[0])
        if it:
            pm = QPixmap.fromImage(a_qimage(r[1]))
            ic = QIcon(pm)
            ic.addPixmap(pm, QIcon.Mode.Selected)       # sin teñir la foto elegida
            it.setIcon(ic)

    def marcar(self, ruta, receta=None):
        """Un punto indica que la foto tiene ajustes."""
        it = self.items.get(ruta)
        if it:
            r = receta or sidecar.cargar(ruta)
            it.setText(('' if sidecar.sin_cambios(r) else '● ') + Path(ruta).stem)
