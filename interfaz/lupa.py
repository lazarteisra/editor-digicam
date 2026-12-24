"""Lupa 4× sobre la línea del sensor, con antes y después lado a lado."""
import cv2
import numpy as np
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QSpinBox,
                               QVBoxLayout, QWidget)

from motor.linea_sensor import POSICION

from .visor import a_qimage

AUMENTO = 4


class _Vista(QWidget):
    rueda = Signal(int)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(340, 400)
        self.img = None

    def poner(self, a):
        self.img = a_qimage(a)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#0c1016'))
        if self.img is not None:
            w, h = self.img.width() * AUMENTO, self.img.height() * AUMENTO
            p.drawImage(QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h), self.img)

    def wheelEvent(self, e):
        self.rueda.emit(-e.angleDelta().y())


class Lupa(QDialog):
    cambio = Signal()

    def __init__(self, padre, receta, datos):
        super().__init__(padre)
        self.setWindowTitle('Lupa de la línea del sensor')
        self.resize(860, 680)
        self.op = receta['linea']
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)
        rej = QGridLayout()
        self.antes, self.despues = _Vista(), _Vista()
        self.y = QSlider(Qt.Orientation.Vertical, invertedAppearance=True)
        self.y.setAccessibleName('Recorrer la línea')
        self.y.valueChanged.connect(self.pintar)
        rej.addWidget(QLabel('Antes', objectName='titulo'), 0, 0)
        rej.addWidget(QLabel('Después', objectName='titulo'), 0, 1)
        rej.addWidget(self.antes, 1, 0)
        rej.addWidget(self.despues, 1, 1)
        rej.addWidget(self.y, 1, 2)
        rej.setRowStretch(1, 1)
        rej.setColumnStretch(0, 1)
        rej.setColumnStretch(1, 1)
        v.addLayout(rej, 1)
        for w in (self.antes, self.despues):
            w.rueda.connect(lambda d: self.y.setValue(self.y.value() + d))

        h = QHBoxLayout()
        izq, der = QPushButton('◀ 1 px'), QPushButton('1 px ▶')
        izq.clicked.connect(lambda: self._mover(-1))
        der.clicked.connect(lambda: self._mover(1))
        self.pos = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.pos.setMinimumWidth(44)
        self.ancho = QSpinBox(minimum=0, maximum=8, specialValueText='Automático', prefix='±', suffix=' px')
        self.ancho.setValue(self.op['ancho'])
        self.ancho.valueChanged.connect(self._ancho)
        self.realce = QCheckBox('Realzar para revisar')
        self.realce.setToolTip('Aumenta el contraste solo en esta ventana, para ver restos muy tenues')
        self.realce.toggled.connect(self.pintar)
        auto = QPushButton('Volver a automático')
        auto.clicked.connect(self._auto)
        for w in (QLabel('Mover'), izq, self.pos, der, QLabel('  Ancho'), self.ancho):
            h.addWidget(w)
        h.addStretch(1)
        h.addWidget(self.realce)
        v.addLayout(h)
        h = QHBoxLayout()
        self.info = QLabel(objectName='suave')
        cerrar = QPushButton('Cerrar')
        cerrar.clicked.connect(self.accept)
        h.addWidget(self.info, 1)
        h.addWidget(auto)
        h.addWidget(cerrar)
        v.addLayout(h)
        self.poner(datos)
        self.y.setValue(self.y.maximum() // 2)

    def poner(self, d):
        """Recibe la foto (de nuevo cada vez que cambia la corrección)."""
        f, ln = d['foto'], d['linea']
        # se trabaja en la orientación del sensor, donde la línea es vertical
        inv = {6: 1, 8: -1}
        o = f.orientacion
        b = d['base']
        b = (np.rot90(b, inv[o]) if o in inv else {1: b, 2: b[:, ::-1], 3: b[::-1, ::-1], 4: b[::-1],
             5: b.swapaxes(0, 1), 7: b[::-1, ::-1].swapaxes(0, 1)}[o])
        a = f.pixeles
        if ln is not None and ln.giro:
            a, b = np.rot90(a, ln.giro), np.rot90(b, ln.giro)
        self.a, self.b, self.ln = a, b, ln
        self.coef = ln.coef if ln is not None and ln.encontrada else [POSICION * a.shape[1]]
        self.y.setRange(0, a.shape[0] - 1)
        self.y.setPageStep(80)
        self.pos.setText(f"{self.op['desplazamiento']:+d}" if self.op['desplazamiento'] else '0')
        if ln is not None and ln.encontrada:
            self.info.setText(f'Línea detectada · ancho usado ±{ln.ancho} px')
        else:
            self.info.setText('Línea no detectada en esta foto')
        self.pintar()

    def pintar(self, *_):
        H, W = self.a.shape[:2]
        w = max(20, self.antes.width() // AUMENTO // 2)
        h = max(20, self.antes.height() // AUMENTO // 2)
        yc = min(max(self.y.value(), h), H - h)
        x = int(round(np.polyval(self.coef, 2 * yc / H - 1)))
        x = min(max(x, w), W - w)
        r = (slice(max(0, yc - h), yc + h), slice(x - w, x + w))
        za, zb = self.a[r].astype('f4') / 255, self.b[r].astype('f4') / 65535
        if self.realce.isChecked():
            fondo = cv2.GaussianBlur(zb, (0, 0), 25)
            za, zb = ((z - fondo) * 4 + .5 for z in (za, zb))
        for vista, z in ((self.antes, za), (self.despues, zb)):
            vista.poner((np.clip(z, 0, 1) * 255 + .5).astype(np.uint8))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.pintar()

    def showEvent(self, e):
        super().showEvent(e)
        self.pintar()

    def _aviso(self):
        self.pos.setText(f"{self.op['desplazamiento']:+d}" if self.op['desplazamiento'] else '0')
        self.info.setText('Recalculando…')
        self.cambio.emit()

    def _mover(self, d):
        self.op['desplazamiento'] = min(70, max(-70, self.op['desplazamiento'] + d))
        self._aviso()

    def _ancho(self, n):
        self.op['ancho'] = n
        self._aviso()

    def _auto(self):
        self.ancho.blockSignals(True)
        self.ancho.setValue(0)
        self.ancho.blockSignals(False)
        self.op.update(desplazamiento=0, ancho=0)
        self._aviso()
