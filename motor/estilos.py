"""Estilos: un .json por estilo en la carpeta "estilos", modificables."""
import json
import re
from pathlib import Path

from .ajustes import DESLIZADORES, neutros

CARPETA = Path(__file__).resolve().parent.parent / 'estilos'
ORDEN = ['Natural', 'Digicam 2007', 'Flash de noche', 'Cálido', 'Frío Y2K', 'Desvanecido', 'Blanco y negro']


def _archivo(nombre):
    return CARPETA / (re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', nombre).strip(' .') + '.json')


def listar():
    r = {}
    for p in sorted(CARPETA.glob('*.json')):
        try:
            d = json.loads(p.read_text(encoding='utf-8'))
            aj = neutros()
            for k, v in d['ajustes'].items():
                if k in DESLIZADORES:
                    aj[k] = int(min(max(v, DESLIZADORES[k][1]), DESLIZADORES[k][2]))
            r[d['nombre']] = aj
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return dict(sorted(r.items(), key=lambda x: (ORDEN.index(x[0]) if x[0] in ORDEN else 99, x[0])))


def guardar(nombre, ajustes):
    CARPETA.mkdir(exist_ok=True)
    d = {'nombre': nombre, 'ajustes': {k: v for k, v in ajustes.items() if v}}
    _archivo(nombre).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding='utf-8')


def borrar(nombre):
    _archivo(nombre).unlink(missing_ok=True)
