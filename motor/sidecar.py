"""Ajustes de cada foto, en un .json junto al original (DSC00001.JPG.json)."""
import json
import os

from .ajustes import neutros


def nuevo():
    return {
        'version': 1,
        'ajustes': neutros(),
        'auto': False,
        'fecha': False,
        'estilo': '',
        'drive': False,          # elegida para subir a Google Drive (automatico.py)
        'piel': True,            # estilo más suave en las caras
        # historia de Instagram: foto completa con fondo, o recorte 9:16 (0 = izquierda, 100 = derecha)
        'historia': {'recortar': False, 'posicion': 50},
        # activa: None = según el EXIF (solo DSC-W650), True/False = elegido a mano
        'linea': {'activa': None, 'forzar': False, 'desplazamiento': 0, 'ancho': 0},
    }


def ruta(foto):
    return str(foto) + '.json'


def cargar(foto):
    r = nuevo()
    try:
        with open(ruta(foto), encoding='utf-8') as f:
            d = json.load(f)
        for k, v in d.items():
            if isinstance(r.get(k), dict) and isinstance(v, dict):
                r[k].update({a: b for a, b in v.items() if a in r[k]})
            elif k in r:
                r[k] = v
    except (OSError, ValueError, AttributeError):
        pass
    return r


def guardar(foto, receta):
    tmp = ruta(foto) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(receta, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ruta(foto))


def sin_cambios(receta):
    return not any(receta['ajustes'].values()) and not receta['auto'] and not receta['fecha']
