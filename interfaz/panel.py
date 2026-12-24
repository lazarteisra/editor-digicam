"""Panel derecho: estilos, Auto, deslizadores y línea del sensor."""
import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QMessageBox,
                               QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget)

from motor import estilos
from motor.ajustes import DESLIZADORES, neutros

SIN, PERSONAL = 'Sin estilo', 'Personalizado'


class Deslizador(QSlider):
    def __init__(self, mn, mx):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(mn, mx)
        self.setPageStep(5)
        self.centro = 0

    def wheelEvent(self, e):                 # la rueda mueve el panel, no los valores
        e.ignore()

    def mouseDoubleClickEvent(self, _):
        self.setValue(self.centro)


class Panel(QScrollArea):
    cambio = Signal()                        # ajustes, Auto, fecha
    cambio_linea = Signal()
    cambio_historia = Signal()
    abrir_lupa = Signal()

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFixedWidth(336)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        cuerpo = QWidget(objectName='panel')
        self.setWidget(cuerpo)
        v = QVBoxLayout(cuerpo)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(8)
        self.receta = None
        self.mudo = False

        v.addWidget(self._titulo('Línea del sensor (W650)'))
        self.linea = QCheckBox('Quitar la línea')
        self.linea.toggled.connect(self._linea)
        self.estado = QLabel('', objectName='suave', wordWrap=True)
        self.forzar = QCheckBox('Corregir aunque no se detecte')
        self.forzar.toggled.connect(self._forzar)
        self.lupa = QPushButton('Revisar con lupa 4×')
        self.lupa.clicked.connect(self.abrir_lupa)
        for w in (self.linea, self.estado, self.forzar, self.lupa):
            v.addWidget(w)

        v.addWidget(self._titulo('Estilo'))
        self.estilo = QComboBox()
        self.estilo.activated.connect(self._elegir_estilo)
        v.addWidget(self.estilo)
        h = QHBoxLayout()
        self.b_guardar = QPushButton('Guardar estilo…')
        self.b_guardar.clicked.connect(self._guardar_estilo)
        self.b_borrar = QPushButton('Borrar')
        self.b_borrar.clicked.connect(self._borrar_estilo)
        h.addWidget(self.b_guardar, 1)
        h.addWidget(self.b_borrar)
        v.addLayout(h)

        h = QHBoxLayout()
        self.auto = QPushButton('Auto', checkable=True, objectName='auto')
        self.auto.setToolTip('Negros, blancos y balance de blancos, muy suave; aclara las fotos oscuras. Otro clic lo quita.')
        self.auto.toggled.connect(self._auto)
        self.cero = QPushButton('Todo a cero')
        self.cero.clicked.connect(self._a_cero)
        h.addWidget(self.auto, 1)
        h.addWidget(self.cero, 1)
        v.addLayout(h)

        self.piel = QCheckBox('Cuidar los tonos de piel')
        self.piel.setToolTip('En las caras, el color del estilo actúa a la mitad y con menos contraste')
        self.piel.toggled.connect(self._piel)
        v.addWidget(self.piel)

        self.des, self.num = {}, {}
        grupo = None
        for k, (nombre, mn, mx, g) in DESLIZADORES.items():
            if g != grupo:
                v.addWidget(self._titulo(g))
                rej = QGridLayout()
                rej.setHorizontalSpacing(8)
                rej.setVerticalSpacing(6)
                rej.setColumnMinimumWidth(0, 92)
                rej.setColumnMinimumWidth(2, 34)
                v.addLayout(rej)
                grupo, fila = g, 0
            s = Deslizador(mn, mx)
            s.setToolTip('Doble clic para volver a cero')
            s.setAccessibleName(nombre)
            n = QLabel('0', alignment=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            s.valueChanged.connect(lambda val, k=k: self._mover(k, val))
            rej.addWidget(QLabel(nombre), fila, 0)
            rej.addWidget(s, fila, 1)
            rej.addWidget(n, fila, 2)
            self.des[k], self.num[k] = s, n
            fila += 1
        self.fecha = QCheckBox('Fecha naranja de cámara')
        self.fecha.toggled.connect(self._fecha)
        v.addWidget(self.fecha)

        self.drive = QCheckBox('Subir a Drive')
        self.drive.setToolTip('Se sube, ya exportada, la próxima vez que conectes la tarjeta')
        self.drive.toggled.connect(self._drive)
        self.drive.setVisible(sys.platform.startswith('linux'))
        v.addWidget(self.drive)

        v.addWidget(self._titulo('Historia de Instagram'))
        self.historia = QComboBox()
        self.historia.addItems(['Completa con fondo desenfocado', 'Recortar para llenar la pantalla'])
        self.historia.activated.connect(self._historia)
        v.addWidget(self.historia)
        self.caja_pos = QWidget()
        h = QHBoxLayout(self.caja_pos)
        h.setContentsMargins(0, 0, 0, 0)
        self.posicion = Deslizador(0, 100)
        self.posicion.centro = 50
        self.posicion.setAccessibleName('Posición del recorte')
        self.posicion.setToolTip('También puedes arrastrar el recuadro sobre la foto. Doble clic: al centro')
        self.posicion.valueChanged.connect(self._posicion)
        for w in (QLabel('Izq.'), self.posicion, QLabel('Der.')):
            h.addWidget(w, 1 if w is self.posicion else 0)
        v.addWidget(self.caja_pos)
        v.addStretch(1)
        self._listar_estilos()
        cuerpo.setEnabled(False)

    @staticmethod
    def _titulo(t):
        return QLabel(t, objectName='titulo')

    # ---- mostrar una foto
    def poner(self, receta, activa, tiene_fecha):
        self.receta, self.mudo = receta, True
        for k, s in self.des.items():
            s.setValue(receta['ajustes'][k])
            self.num[k].setText(str(receta['ajustes'][k]))
        self.auto.setChecked(receta['auto'])
        self.fecha.setChecked(receta['fecha'])
        self.fecha.setEnabled(tiene_fecha)
        self.fecha.setToolTip('' if tiene_fecha else 'Esta foto no guarda la fecha en sus datos EXIF')
        self.linea.setChecked(activa)
        self.forzar.setChecked(receta['linea']['forzar'])
        self.drive.setChecked(receta['drive'])
        self.piel.setChecked(receta['piel'])
        self.historia.setCurrentIndex(int(receta['historia']['recortar']))
        self.posicion.setValue(receta['historia']['posicion'])
        self.caja_pos.setVisible(receta['historia']['recortar'])
        self._mostrar_estilo()
        self.mudo = False
        self.widget().setEnabled(True)

    def desactivar(self):
        self.widget().setEnabled(False)
        self.estado.setText('')

    def poner_estado_linea(self, foto, linea):
        if linea is None:
            t = 'Corrección apagada.' if foto.es_w650 else (
                f'Esta foto es de {foto.modelo}: no la necesita.' if foto.modelo
                else 'La foto no dice con qué cámara se tomó. Marca la casilla si es de la W650.')
        elif linea.encontrada:
            t = 'Línea corregida.'
        elif self.receta['linea']['forzar']:
            t = 'No se detectó; se corrige en la posición calibrada. Revísala con la lupa.'
        else:
            t = 'No se ve la línea en esta foto; no se tocó nada.'
        self.estado.setText(t)
        self.forzar.setVisible(linea is not None and not linea.encontrada)
        self.lupa.setEnabled(linea is not None)

    # ---- cambios del usuario
    def _mover(self, k, val):
        self.num[k].setText(str(val))
        if not self.mudo:
            self.receta['ajustes'][k] = val
            self._mostrar_estilo()
            self.cambio.emit()

    def _auto(self, si):
        if not self.mudo:
            self.receta['auto'] = si
            self.cambio.emit()

    def _piel(self, si):
        if not self.mudo:
            self.receta['piel'] = si
            self.cambio.emit()

    def _drive(self, si):
        if not self.mudo:
            self.receta['drive'] = si
            self.cambio_historia.emit()          # solo guarda: no cambia la imagen

    def _historia(self, i):
        self.receta['historia']['recortar'] = bool(i)
        self.caja_pos.setVisible(bool(i))
        self.cambio_historia.emit()

    def _posicion(self, val):
        if not self.mudo:
            self.receta['historia']['posicion'] = val
            self.cambio_historia.emit()

    def _fecha(self, si):
        if not self.mudo:
            self.receta['fecha'] = si
            self.cambio.emit()

    def _linea(self, si):
        if not self.mudo:
            self.receta['linea']['activa'] = si
            self.cambio_linea.emit()

    def _forzar(self, si):
        if not self.mudo:
            self.receta['linea']['forzar'] = si
            self.cambio_linea.emit()

    def _aplicar(self, aj, nombre):
        self.mudo = True
        self.receta['ajustes'] = dict(aj)
        self.receta['estilo'] = nombre
        for k, s in self.des.items():
            s.setValue(aj[k])
        self.mudo = False
        self._mostrar_estilo()
        self.cambio.emit()

    def _a_cero(self):
        self.auto.setChecked(False)
        self.fecha.setChecked(False)
        self._aplicar(neutros(), '')

    # ---- estilos
    def _listar_estilos(self):
        self.lista = estilos.listar()
        self.estilo.clear()
        self.estilo.addItems([SIN, *self.lista])

    def _mostrar_estilo(self):
        aj, nombre = self.receta['ajustes'], self.receta['estilo']
        if not any(aj.values()):
            t = SIN
        elif self.lista.get(nombre) == aj:
            t = nombre
        else:
            t = next((n for n, a in self.lista.items() if a == aj), PERSONAL)
        i = self.estilo.findText(PERSONAL)
        if t == PERSONAL and i < 0:
            self.estilo.addItem(PERSONAL)
        elif t != PERSONAL and i >= 0:
            self.estilo.removeItem(i)
        self.estilo.setCurrentText(t)
        self.b_borrar.setEnabled(t in self.lista)

    def _elegir_estilo(self, _):
        t = self.estilo.currentText()
        if t == SIN:
            self._aplicar(neutros(), '')
        elif t in self.lista:
            self._aplicar(self.lista[t], t)

    def _guardar_estilo(self):
        actual = self.receta['estilo'] if self.receta['estilo'] in self.lista else ''
        nombre, ok = QInputDialog.getText(self, 'Guardar estilo',
                                          'Nombre (usa uno existente para reemplazarlo):', text=actual)
        nombre = nombre.strip()
        if not ok or not nombre:
            return
        if nombre in (SIN, PERSONAL):
            QMessageBox.information(self, 'Guardar estilo', 'Ese nombre está reservado. Elige otro.')
            return
        try:
            estilos.guardar(nombre, self.receta['ajustes'])
        except OSError as e:
            QMessageBox.warning(self, 'Guardar estilo', f'No se pudo guardar el estilo:\n{e}')
            return
        self.receta['estilo'] = nombre
        self._listar_estilos()
        self._mostrar_estilo()
        self.cambio.emit()

    def _borrar_estilo(self):
        t = self.estilo.currentText()
        if t in self.lista and QMessageBox.question(
                self, 'Borrar estilo', f'¿Borrar el estilo «{t}»? Las fotos que ya lo usan no cambian.'
        ) == QMessageBox.StandardButton.Yes:
            estilos.borrar(t)
            self._listar_estilos()
            self._mostrar_estilo()
