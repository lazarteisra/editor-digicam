import os
import time

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import numpy as np
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from conftest import escena, guardar
from interfaz.ventana import Ventana
from motor import sidecar


@pytest.fixture
def v(tmp_path, monkeypatch):
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / 'cfg'))
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QMessageBox, 'question', lambda *a, **k: QMessageBox.StandardButton.Yes)
    fotos = tmp_path / 'fotos'
    fotos.mkdir()
    for i, m in enumerate((b'DSC-W650', b'DSC-T20', b'DSC-W650')):
        guardar(fotos / f'DSC0000{i}.JPG', escena(semilla=i), modelo=m, orientacion=(1, 1, 6)[i])
    w = Ventana()
    w.show()
    w.abrir_carpeta(str(fotos))
    w.app = app
    esperar(w, lambda: w.visor.previa is not None)
    yield w
    w.close()


def esperar(w, cond, s=20):
    fin = time.time() + s
    while not cond():
        assert time.time() < fin, 'tardó demasiado'
        w.app.processEvents()
        time.sleep(.005)


def quieta(w):
    esperar(w, lambda: not w.fino.isActive() and not w.dibujando and not w.pendiente and not w.alineando and w.datos)


def test_recorrido_completo(v):
    assert v.lista.count() == 3 and v.panel.linea.isChecked()
    v.panel.des['contraste'].setValue(40)
    v.panel.auto.setChecked(True)
    quieta(v)
    v.visor.zoom(True)
    esperar(v, lambda: v.visor.zona is not None)
    v.visor.mostrar_original(True)
    v.grab()
    v.visor.mostrar_original(False)
    v.aplicar_a_todas()
    for r in v.rutas:
        s = sidecar.cargar(r)
        assert s['ajustes']['contraste'] == 40 and s['auto'] and s['linea']['activa'] is None
    v.exportar(v.rutas)
    esperar(v, lambda: v.exportador is None, 60)
    assert len(list(v.salida.glob('*.jpg'))) == 3


def test_cambiar_foto_guarda_y_t20_no_corrige(v):
    v.panel.des['calidez'].setValue(25)
    v.lista.setCurrentRow(1)
    assert sidecar.cargar(v.rutas[0])['ajustes']['calidez'] == 25
    esperar(v, lambda: v.datos is not None)
    assert not v.panel.linea.isChecked() and v.datos['linea'] is None
    assert v.panel.des['calidez'].value() == 0


@pytest.mark.parametrize('fila', [0, 2])
def test_lupa(v, fila):
    v.lista.setCurrentRow(fila)
    esperar(v, lambda: v.datos is not None)
    v.panel.forzar.setChecked(True)
    quieta(v)
    v.abrir_lupa()
    L = v.lupa
    assert np.abs(L.a / 255 - L.b / 65535).max(2).mean() < .01      # misma orientación
    L._mover(1); L._mover(1)
    L.ancho.setValue(4)
    quieta(v)
    assert v.receta['linea']['desplazamiento'] == 2 and v.receta['linea']['ancho'] == 4
    L.y.setValue(0); L.y.setValue(L.y.maximum()); L.realce.setChecked(True)
    L.accept()
    assert v.lupa is None


def test_estilo_y_cero(v):
    v.panel.estilo.setCurrentText('Digicam 2007')
    v.panel._elegir_estilo(0)
    assert v.receta['estilo'] == 'Digicam 2007' and v.panel.des['nitidez'].value() > 0
    v.panel.des['nitidez'].setValue(1)
    assert v.panel.estilo.currentText() == 'Personalizado'
    v.panel._a_cero()
    assert sidecar.sin_cambios(v.receta) and v.panel.estilo.currentText() == 'Sin estilo'


def test_exportar_para_instagram(v):
    v.formato.setCurrentIndex(v.formato.findData('historia'))
    v.exportar([v.ruta])
    esperar(v, lambda: v.exportador is None, 60)
    assert [p.name for p in v.salida.iterdir()] == ['DSC00000_historia.jpg']
    assert 'editadas/instagram' in v.info.text()


def test_recorte_de_historia(v):
    v.panel.historia.setCurrentIndex(1)
    v.panel.historia.activated.emit(1)
    assert v.visor.marco and v.panel.caja_pos.isVisibleTo(v.panel)
    v.panel.posicion.setValue(0)
    assert v.visor.marco[0] == 0
    v.visor._llevar_marco(v.visor.width())             # arrastrar hasta la derecha
    assert v.receta['historia'] == {'recortar': True, 'posicion': 100}
    v.guardar()
    assert sidecar.cargar(v.ruta)['historia']['posicion'] == 100
