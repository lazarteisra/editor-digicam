"""Editor Digicam. Ejecutar: python main.py [carpeta o foto]"""
import sys
import traceback
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REGISTRO = AQUI / 'errores.txt'


def anotar(tipo, valor, tb):
    texto = ''.join(traceback.format_exception(tipo, valor, tb))
    try:
        with open(REGISTRO, 'a', encoding='utf-8') as f:
            f.write(f'\n--- {datetime.now():%Y-%m-%d %H:%M:%S}\n{texto}')
    except OSError:
        pass
    if sys.stderr:
        sys.stderr.write(texto)


def main():
    # con pythonw no hay consola: lo que se imprima va al registro
    if sys.stderr is None:
        sys.stderr = sys.stdout = open(REGISTRO, 'a', encoding='utf-8', buffering=1)
    sys.excepthook = anotar
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
    from PySide6.QtWidgets import QApplication

    from interfaz.ventana import Ventana
    app = QApplication(sys.argv)
    app.setApplicationName('Editor Digicam')
    app.setDesktopFileName('editor-digicam')     # une la ventana con su icono en Linux
    app.setStyle('Fusion')
    tr = QTranslator(app)                      # botones Sí/No/Cancelar en español
    if tr.load(QLocale('es'), 'qtbase', '_', QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(tr)
    v = Ventana()
    v.show()
    if len(sys.argv) > 1:
        p = Path(sys.argv[1]).resolve()
        if p.exists():
            v.abrir_carpeta(str(p if p.is_dir() else p.parent), str(p))
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
