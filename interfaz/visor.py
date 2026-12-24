"""Visor de la foto: ajustada a la ventana o al 100% (1 píxel = 1 píxel)."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QWidget


def a_qimage(a):
    a = np.ascontiguousarray(a)
    return QImage(a.data, a.shape[1], a.shape[0], a.shape[1] * 3, QImage.Format.Format_RGB888).copy()


class Visor(QWidget):
    pide_zona = Signal()
    cambio_zoom = Signal(bool)
    mueve_marco = Signal(int)             # 0 = izquierda, 100 = derecha

    def __init__(self):
        super().__init__()
        self.setMinimumSize(420, 320)
        self.setMouseTracking(True)
        self.mensaje = 'Abre una carpeta con fotos para empezar'
        self.timer = QTimer(self, singleShot=True, interval=30, timeout=self.pide_zona.emit)
        self.vaciar()

    def vaciar(self, mensaje=None):
        self.previa = self.previa_orig = self.zona = self.original = None
        self.zona_pos = (0, 0)
        self.tam = (0, 0)                 # ancho, alto de la foto completa
        self.cien = self.ver_original = False
        self.centro = QPointF(0, 0)
        self.arrastre = None
        self.marco = None                 # recorte de historia: x, y, ancho, alto
        if mensaje is not None:
            self.mensaje = mensaje
        self.update()

    def poner_foto(self, original, previa_original):
        self.vaciar('')
        self.original = original
        self.previa_orig = a_qimage(previa_original)
        self.tam = (original.shape[1], original.shape[0])
        self.centro = QPointF(self.tam[0] / 2, self.tam[1] / 2)

    def poner_previa(self, a):
        self.previa = a_qimage(a)
        self.update()

    def poner_marco(self, marco):
        self.marco = marco
        self.update()

    def _llevar_marco(self, x):
        """Centra el recuadro en esa posición horizontal de la ventana."""
        libre = self.tam[0] - self.marco[2]
        if libre > 0:
            fx = (x * self.devicePixelRatioF() - self._origen()[0]) / self._escala()
            self.mueve_marco.emit(round(100 * min(1, max(0, (fx - self.marco[2] / 2) / libre))))

    def poner_zona(self, a, x, y):
        self.zona, self.zona_pos = a_qimage(a), (x, y)
        self.update()

    # ---- geometría (en píxeles reales de pantalla)
    def _pantalla(self):
        d = self.devicePixelRatioF()
        return self.width() * d, self.height() * d

    def _escala(self):
        w, h = self._pantalla()
        return 1.0 if self.cien else min(w / self.tam[0], h / self.tam[1], 1.0)

    def _origen(self):
        """Dónde cae la esquina de la foto."""
        w, h = self._pantalla()
        k = self._escala()
        r = []
        for lado, foto, c in ((w, self.tam[0] * k, self.centro.x() * k), (h, self.tam[1] * k, self.centro.y() * k)):
            r.append(round((lado - foto) / 2 if foto <= lado or not self.cien
                           else min(0, max(lado - foto, lado / 2 - c))))
        return r

    def zona_visible(self):
        """(y0, y1, x0, x1) de la foto que se ve al 100%."""
        w, h = self._pantalla()
        ox, oy = self._origen()
        return (max(0, -oy), min(self.tam[1], int(h - oy) + 1), max(0, -ox), min(self.tam[0], int(w - ox) + 1))

    def zoom(self, cien, punto=None):
        if not self.tam[0] or cien == self.cien:
            return
        if cien and punto is not None:
            d, k, (ox, oy) = self.devicePixelRatioF(), self._escala(), self._origen()
            self.centro = QPointF((punto.x() * d - ox) / k, (punto.y() * d - oy) / k)
        self.cien, self.zona = cien, None
        self.cambio_zoom.emit(cien)
        self.update()
        if cien:
            self.timer.start()

    def mostrar_original(self, si):
        self.ver_original = si
        self.update()

    # ---- eventos
    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#0c1016'))
        if not self.tam[0] or self.previa is None:
            p.setPen(QColor('#8796a8'))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.mensaje or 'Cargando…')
            return
        d = self.devicePixelRatioF()
        p.scale(1 / d, 1 / d)
        k, (ox, oy) = self._escala(), self._origen()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        destino = QRectF(ox, oy, self.tam[0] * k, self.tam[1] * k)
        if self.cien and self.ver_original:
            y0, y1, x0, x1 = self.zona_visible()
            p.drawImage(x0 + ox, y0 + oy, a_qimage(self.original[y0:y1, x0:x1]))
        else:
            p.drawImage(destino, self.previa_orig if self.ver_original else self.previa)
            if self.cien and self.zona is not None:
                p.drawImage(self.zona_pos[0] + ox, self.zona_pos[1] + oy, self.zona)
        if self.marco and not self.cien and not self.ver_original:
            x, y, w, h = (v * k for v in self.marco)
            m = QRectF(ox + x, oy + y, w, h)
            for r in (QRectF(destino.left(), destino.top(), x, destino.height()),
                      QRectF(m.right(), destino.top(), destino.right() - m.right(), destino.height()),
                      QRectF(m.left(), destino.top(), w, y),
                      QRectF(m.left(), m.bottom(), w, destino.bottom() - m.bottom())):
                p.fillRect(r, QColor(12, 16, 22, 165))
            p.setPen(QPen(QColor('#a9d2ee'), 2))
            p.drawRect(m)
        if self.ver_original:
            p.resetTransform()
            r = QRectF(14, 14, 92, 28)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(12, 16, 22, 210))
            p.drawRoundedRect(r, 6, 6)
            p.setPen(QColor('#e6edf5'))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, 'Original')

    def resizeEvent(self, _):
        if self.cien:
            self.timer.start()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.marco and not self.cien and self.tam[0]:
            self._llevar_marco(e.position().x())
            return
        if e.button() == Qt.MouseButton.LeftButton and self.cien:
            # fija el centro real antes de arrastrar, para que los bordes no "peguen"
            w, h = self._pantalla()
            ox, oy = self._origen()
            self.centro = QPointF(w / 2 - ox, h / 2 - oy)
            self.arrastre = e.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.marco and not self.cien and e.buttons() & Qt.MouseButton.LeftButton:
            self._llevar_marco(e.position().x())
            return
        if self.arrastre is not None:
            self.centro -= (e.position() - self.arrastre) * self.devicePixelRatioF()
            self.arrastre = e.position()
            self.update()
            if not self.timer.isActive():
                self.timer.start()

    def mouseReleaseEvent(self, _):
        self.arrastre = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, e):
        self.zoom(not self.cien, e.position())
