"""Ventana principal."""
import copy
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QProgressBar,
                               QPushButton, QVBoxLayout, QWidget)

from motor import archivo, redes, sidecar
from motor.proceso import procesar

from .lupa import Lupa
from .miniaturas import Miniaturas
from .panel import Panel
from .tareas import Exportador, Trabajos, cargar, preparar
from .visor import Visor

ESTILO = """
* { font-size: 13px; }
QMainWindow, QDialog, QMessageBox { background: #121820; }
QWidget { color: #d5dee9; }
#barra, #pie { background: #161e28; }
#panel, QScrollArea, QListWidget { background: #161e28; border: none; }
QLabel#titulo { color: #8fc1e3; font-weight: 600; padding-top: 10px; }
QLabel#suave { color: #93a2b4; }
QPushButton, QComboBox, QSpinBox, QLineEdit { background: #222d3a; border: 1px solid #2f3d4e; border-radius: 6px; padding: 6px 12px; }
QPushButton:hover, QComboBox:hover { background: #2a3848; }
QPushButton:pressed { background: #1b2530; }
QPushButton:focus, QComboBox:focus, QSpinBox:focus, QLineEdit:focus { border-color: #6fb1dc; }
QPushButton:disabled, QComboBox:disabled { color: #5d6b7b; background: #1a232e; border-color: #222d3a; }
QPushButton#fuerte, QPushButton#auto:checked { background: #2f7fb3; border-color: #2f7fb3; color: white; }
QPushButton#fuerte:hover { background: #3a8fc6; }
QPushButton#fuerte:disabled { background: #1f3a4e; border-color: #1f3a4e; color: #7d93a6; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow, QSpinBox::down-arrow { image: url(ICONOS/abajo.svg); width: 12px; height: 12px; }
QSpinBox::up-arrow { image: url(ICONOS/arriba.svg); width: 12px; height: 12px; }
QSpinBox::up-button, QSpinBox::down-button { border: none; background: transparent; width: 20px; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #4a5c70; border-radius: 4px; background: #222d3a; }
QCheckBox::indicator:hover, QCheckBox:focus::indicator { border-color: #6fb1dc; }
QCheckBox::indicator:checked { background: #2f7fb3; border-color: #2f7fb3; image: url(ICONOS/marca.svg); }
QCheckBox::indicator:disabled { background: #1a232e; border-color: #2a3644; }
QCheckBox:disabled { color: #5d6b7b; }
QComboBox QAbstractItemView { background: #222d3a; selection-background-color: #2f7fb3; }
QListWidget::item { color: #aebccb; border-radius: 6px; padding-top: 6px; }
QListWidget::item:selected { background: #263f54; color: white; }
QSlider::groove:horizontal { height: 4px; background: #2f3d4e; border-radius: 2px; }
QSlider::handle:horizontal { width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: #a9d2ee; }
QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus { background: white; }
QSlider::groove:vertical { width: 4px; background: #2f3d4e; border-radius: 2px; }
QSlider::handle:vertical { height: 14px; width: 14px; margin: 0 -5px; border-radius: 7px; background: #a9d2ee; }
QSlider::handle:horizontal:disabled { background: #3b4a5b; }
QSlider { background: transparent; }
QProgressBar { background: #222d3a; border: none; border-radius: 4px; height: 8px; }
QProgressBar::chunk { background: #4fa3d6; border-radius: 4px; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #34455a; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QToolTip { background: #222d3a; color: #d5dee9; border: 1px solid #2f3d4e; }
""".replace('ICONOS', (Path(__file__).resolve().parent / 'iconos').as_posix())


class Ventana(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Editor Digicam')
        self.setStyleSheet(ESTILO)
        self.setAcceptDrops(True)
        self.resize(1280, 760)
        self.ajustes = QSettings('EditorDigicam', 'EditorDigicam')
        self.carga, self.dibujo = Trabajos(1), Trabajos(1)
        self.ruta = self.receta = self.datos = self.lupa = self.exportador = None
        self.carpeta, self.rutas = None, []
        self.turno = 0                      # descarta resultados de fotos anteriores
        self.dibujando = self.pendiente = False
        self.alineando = self.linea_pendiente = False
        self.sucio = False

        self.guardado = QTimer(self, singleShot=True, interval=500, timeout=self.guardar)
        # al soltar el deslizador (o parar un momento) se rehace la vista con todo el detalle
        self.fino = QTimer(self, singleShot=True, interval=140, timeout=self.dibujar)
        self.espera = QTimer(self, singleShot=True, interval=90, timeout=self._abrir_elegida)

        barra = QWidget(objectName='barra')
        h = QHBoxLayout(barra)
        h.setContentsMargins(12, 10, 12, 10)
        h.setSpacing(8)
        self.b_abrir = QPushButton('Abrir carpeta', clicked=self.elegir_carpeta)
        self.b_original = QPushButton('Mantener para ver original')
        self.b_original.setToolTip('También con la barra espaciadora')
        self.b_original.pressed.connect(lambda: self.visor.mostrar_original(True))
        self.b_original.released.connect(lambda: self.visor.mostrar_original(False))
        self.b_zoom = QPushButton('Ver al 100%')
        self.b_zoom.setToolTip('También con doble clic sobre la foto')
        self.b_zoom.clicked.connect(lambda: self.visor.zoom(not self.visor.cien))
        self.b_todas = QPushButton('Aplicar a todas', clicked=self.aplicar_a_todas)
        self.b_todas.setToolTip('Copia el estilo y los ajustes de esta foto a toda la carpeta')
        self.formato = QComboBox()
        for k, t in archivo.FORMATOS.items():
            self.formato.addItem(t, k)
        self.b_una = QPushButton('Exportar esta', clicked=lambda: self.exportar([self.ruta]))
        self.b_exportar = QPushButton('Exportar todas', objectName='fuerte', clicked=lambda: self.exportar(self.rutas))
        for w in (self.b_abrir, self.b_original, self.b_zoom):
            h.addWidget(w)
        h.addStretch(1)
        for w in (self.b_todas, self.formato, self.b_una, self.b_exportar):
            h.addWidget(w)

        self.lista, self.visor, self.panel = Miniaturas(), Visor(), Panel()
        self.lista.elegida.connect(self.elegir)
        self.visor.pide_zona.connect(self.dibujar)
        self.visor.cambio_zoom.connect(lambda c: self.b_zoom.setText('Ajustar a la ventana' if c else 'Ver al 100%'))
        self.panel.cambio.connect(self.cambio)
        self.panel.cambio_linea.connect(self.cambio_linea)
        self.panel.cambio_historia.connect(self.cambio_historia)
        self.visor.mueve_marco.connect(self.panel.posicion.setValue)
        self.panel.abrir_lupa.connect(self.abrir_lupa)

        pie = QWidget(objectName='pie')
        p = QHBoxLayout(pie)
        p.setContentsMargins(12, 6, 12, 6)
        self.info = QLabel(objectName='suave')
        self.avance = QProgressBar(textVisible=False)
        self.avance.setFixedWidth(240)
        self.b_cancelar = QPushButton('Cancelar', clicked=self._cancelar)
        self.b_ver = QPushButton('Abrir carpeta de editadas', clicked=self._ver_salida)
        p.addWidget(self.info, 1)
        for w in (self.avance, self.b_cancelar, self.b_ver):
            p.addWidget(w)
            w.hide()

        centro = QWidget()
        v = QVBoxLayout(centro)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        medio = QHBoxLayout()
        medio.setSpacing(0)
        medio.addWidget(self.lista)
        medio.addWidget(self.visor, 1)
        medio.addWidget(self.panel)
        v.addWidget(barra)
        v.addLayout(medio, 1)
        v.addWidget(pie)
        self.setCentralWidget(centro)
        QShortcut(QKeySequence.StandardKey.Open, self, self.elegir_carpeta)
        for b in self.findChildren(QPushButton):      # la barra espaciadora queda para "ver original"
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._botones()
        self.lista.setFocus()

    # ---------------------------------------------------------- carpeta y foto
    def _botones(self):
        hay, libre = self.datos is not None, self.exportador is None
        for b in (self.b_original, self.b_zoom, self.b_todas):
            b.setEnabled(hay)
        self.b_una.setEnabled(hay and libre)
        self.b_exportar.setEnabled(bool(self.rutas) and libre)

    def elegir_carpeta(self):
        c = QFileDialog.getExistingDirectory(self, 'Elige la carpeta con tus fotos',
                                             self.ajustes.value('carpeta', str(Path.home())))
        if c:
            self.abrir_carpeta(c)

    def abrir_carpeta(self, carpeta, foto=None):
        try:
            rutas = archivo.fotos_en(carpeta)
        except OSError as e:
            QMessageBox.warning(self, 'Abrir carpeta', f'No se pudo abrir la carpeta:\n{e}')
            return
        self.guardar()
        self.turno += 1
        self.carpeta, self.rutas = carpeta, rutas
        self.ruta = self.receta = self.datos = None
        self.ajustes.setValue('carpeta', carpeta)
        self.setWindowTitle(f'{Path(carpeta).name} – Editor Digicam')
        self.panel.desactivar()
        self.b_ver.hide()
        self.visor.vaciar('' if rutas else 'Esta carpeta no tiene fotos JPG.\nEn una tarjeta Sony suelen estar en DCIM / 100MSDCF.')
        self.info.setText(f'{len(rutas)} fotos')
        self.lista.poner(rutas)
        if foto in rutas:
            self.lista.setCurrentItem(self.lista.items[foto])
        self._botones()

    def elegir(self, ruta):
        if ruta == self.ruta:
            return
        self.guardar()
        if self.lupa:
            self.lupa.reject()
        self.turno += 1
        self.ruta, self.receta, self.datos = ruta, sidecar.cargar(ruta), None
        self.visor.vaciar('')
        self.panel.desactivar()
        self._botones()
        self.espera.start()                 # no carga todas al pasar rápido con las flechas

    def _abrir_elegida(self):
        t = self.turno
        self.carga.pool.clear()
        self.carga.lanzar(cargar, self.ruta, copy.deepcopy(self.receta),
                          listo=lambda d: self._cargada(t, d), error=lambda m: self._fallo_carga(t, m))

    def _fallo_carga(self, t, m):
        if t == self.turno:
            self.visor.vaciar(f'No se pudo abrir esta foto.\n{m}')

    def _cargada(self, t, d):
        if t != self.turno:
            return
        self.datos = d
        f = d['foto']
        self.visor.poner_foto(d['original'], d['previa_original'])
        self.panel.poner(self.receta, archivo.linea_activa(f, self.receta), bool(archivo.texto_fecha(f)))
        self.panel.poner_estado_linea(f, d['linea'])
        self._marco()
        self.b_zoom.setText('Ver al 100%')
        if not self.exportador:
            h, w = d['original'].shape[:2]
            self.info.setText('   '.join(x for x in (Path(f.ruta).name, f'{w} × {h}', f.datos) if x))
        self._botones()
        self.dibujar()

    # ---------------------------------------------------------- vista previa
    def cambio(self):
        self.sucio = True
        self.guardado.start()
        self.fino.start()
        self.dibujar(rapido=True)

    def cambio_historia(self):
        self.sucio = True
        self.guardado.start()
        self._marco()

    def _marco(self):
        h = self.receta['historia']
        self.visor.poner_marco(redes.recorte(*self.visor.tam, h['posicion']) if h['recortar'] else None)

    def dibujar(self, rapido=False):
        """Recalcula la vista. Si ya hay un cálculo en marcha, solo hace el último pedido."""
        if self.datos is None:
            return
        if self.dibujando:
            self.pendiente = True
            return
        self.dibujando, self.pendiente = True, False
        d, r, t = self.datos, self.receta, self.turno
        args = (dict(r['ajustes']), d['auto'] if r['auto'] else None,
                archivo.texto_fecha(d['foto']) if r['fecha'] else '', 8)
        piel = d['piel'] if r['piel'] else None
        if self.visor.cien:
            z = self.visor.zona_visible()
            self.dibujo.lanzar(procesar, d['base'], *args, 1.0, z, None, piel,
                               listo=lambda a: self._dibujada(t, a, z), error=lambda m: self._dibujada(t, None))
        else:
            img, k = (d['rapida'], d['escala_rapida']) if rapido else (d['previa'], d['escala'])
            self.dibujo.lanzar(procesar, img, *args, k, None, None, piel,
                               listo=lambda a: self._dibujada(t, a), error=lambda m: self._dibujada(t, None))

    def _dibujada(self, t, a, zona=None):
        self.dibujando = False
        if t == self.turno and a is not None:
            if zona is None:
                self.visor.poner_previa(a)
            else:
                self.visor.poner_zona(a, zona[2], zona[0])
        if self.pendiente or t != self.turno:
            self.dibujar(rapido=self.fino.isActive())

    # ---------------------------------------------------------- línea del sensor
    def cambio_linea(self):
        self.sucio = True
        self.guardado.start()
        if self.datos is None:
            return
        if self.alineando:
            self.linea_pendiente = True
            return
        self.alineando, self.linea_pendiente = True, False
        t = self.turno
        self.panel.estado.setText('Recalculando…')
        self.carga.lanzar(preparar, self.datos['foto'], copy.deepcopy(self.receta), self.datos['linea'],
                          listo=lambda d: self._linea_lista(t, d), error=lambda m: self._linea_lista(t, None))

    def _linea_lista(self, t, d):
        self.alineando = False
        if t == self.turno and self.datos is not None:
            if d:
                self.datos.update(d)
                self.panel.poner_estado_linea(self.datos['foto'], d['linea'])
                if self.lupa and not self.linea_pendiente:
                    self.lupa.poner(self.datos)
                self.dibujar()
            else:
                self.panel.estado.setText('No se pudo corregir la línea en esta foto.')
        if self.linea_pendiente:
            self.cambio_linea()

    def abrir_lupa(self):
        if self.datos is None or self.lupa:
            return
        self.lupa = Lupa(self, self.receta, self.datos)
        self.lupa.cambio.connect(self.cambio_linea)
        self.lupa.finished.connect(lambda _: setattr(self, 'lupa', None))
        self.lupa.open()

    # ---------------------------------------------------------- guardar y exportar
    def guardar(self):
        self.guardado.stop()
        if not self.sucio or not self.ruta:
            return
        self.sucio = False
        try:
            sidecar.guardar(self.ruta, self.receta)
            self.lista.marcar(self.ruta, self.receta)
        except OSError as e:
            self.info.setText(f'No se pudieron guardar los ajustes junto a la foto: {e.strerror or e}')

    def aplicar_a_todas(self):
        otras = [r for r in self.rutas if r != self.ruta]
        if not otras or QMessageBox.question(
                self, 'Aplicar a todas',
                f'¿Copiar el estilo y los ajustes de esta foto a las otras {len(otras)}?\n\n'
                'Reemplaza los ajustes que ya tengan. No cambian la corrección de la línea ni el recorte de historia de cada foto.'
        ) != QMessageBox.StandardButton.Yes:
            return
        self.guardar()
        fallos = 0
        for r in otras:
            s = sidecar.cargar(r)
            for k in ('ajustes', 'auto', 'fecha', 'estilo', 'piel'):
                s[k] = copy.deepcopy(self.receta[k])
            try:
                sidecar.guardar(r, s)
                self.lista.marcar(r, s)
            except OSError:
                fallos += 1
        self.info.setText(f'No se pudieron guardar {fallos} fotos: revisa que la carpeta permita escribir.' if fallos
                          else f'Ajustes aplicados a {len(otras) + 1} fotos')

    def exportar(self, rutas):
        if self.exportador or not rutas or rutas == [None]:
            return
        self.guardar()
        self.exportador = Exportador(list(rutas), self.formato.currentData(), self)
        self.exportador.avance.connect(self._avance)
        self.exportador.fin.connect(self._exportadas)
        self.salida = archivo.carpeta_salida(rutas[0], self.formato.currentData())
        self.avance.setRange(0, len(rutas) if len(rutas) > 1 else 0)
        self.avance.setValue(0)
        self.avance.show()
        self.b_cancelar.setEnabled(True)
        self.b_cancelar.show()
        self.b_ver.hide()
        self._botones()
        self.exportador.start(Exportador.Priority.LowPriority)

    def _avance(self, i, n, nombre):
        self.avance.setValue(i)
        self.info.setText(f'Exportando {i + 1} de {n}: {nombre}')

    def _cancelar(self):
        if self.exportador:
            self.exportador.parar = True
            self.b_cancelar.setEnabled(False)
            self.info.setText('Cancelando…')

    def _exportadas(self, creadas, errores, cancelado):
        self.exportador.wait()
        self.exportador = None
        self.avance.hide()
        self.b_cancelar.hide()
        self.b_ver.setVisible(bool(creadas))
        n = len(creadas)
        t = f'{n} foto exportada' if n == 1 else f'{n} fotos exportadas'
        self.info.setText(('Exportación cancelada. ' if cancelado else '') + f'{t} en «{self.salida.relative_to(self.salida.parent if self.salida.name == archivo.CARPETA_SALIDA else self.salida.parent.parent).as_posix()}»')
        self._botones()
        if errores:
            QMessageBox.warning(self, 'Exportar', 'Estas fotos no se pudieron exportar:\n\n' + '\n'.join(errores[:15]))

    def _ver_salida(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.salida)))

    # ---------------------------------------------------------- eventos
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Space and not e.isAutoRepeat():
            self.visor.mostrar_original(True)
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key.Key_Space and not e.isAutoRepeat():
            self.visor.mostrar_original(False)
        else:
            super().keyReleaseEvent(e)

    def dragEnterEvent(self, e):
        if any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        p = Path(e.mimeData().urls()[0].toLocalFile())
        self.abrir_carpeta(str(p if p.is_dir() else p.parent), str(p))

    def closeEvent(self, e):
        if self.exportador:
            if QMessageBox.question(self, 'Salir', 'Todavía se están exportando fotos. ¿Cancelar y salir?'
                                    ) != QMessageBox.StandardButton.Yes:
                e.ignore()
                return
            if self.exportador:
                self.exportador.parar = True
                self.exportador.wait()
        self.guardar()
        for t in (self.carga, self.dibujo, self.lista.trabajos):
            t.terminar()
        e.accept()
