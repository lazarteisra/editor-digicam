import sys

import pytest

if sys.platform == 'win32':
    pytest.skip('solo Linux', allow_module_level=True)

import automatico as A
from conftest import escena, guardar


@pytest.fixture
def m(tmp_path, monkeypatch):
    t = tmp_path / 'media' / 'TARJETA' / 'DCIM' / '100MSDCF'
    t.mkdir(parents=True)
    local = tmp_path / 'Digicam'
    for k, v in dict(TARJETAS=tmp_path / 'media', LOCAL=local, REGISTRO=local / '.registro.json', ENVIO=local / '.enviando',
                     avisar=lambda *a: None).items():
        monkeypatch.setattr(A, k, v)
    A.env = {'ok': True, 'subidos': []}

    def copiar(carpeta):
        for p in sorted(f for f in carpeta.rglob('*') if f.is_file()):
            if A.env['ok']:
                A.env['subidos'].append(str(p.relative_to(carpeta)))
                yield str(p.relative_to(carpeta))
        yield A.env['ok']
    monkeypatch.setattr(A, 'copiar_a_drive', copiar)
    guardar(t / 'DSC00001.JPG', escena())
    guardar(t / 'DSC00002.JPG', escena(semilla=2), modelo=b'iPhone')
    return t


@pytest.fixture
def todas(monkeypatch):
    monkeypatch.setattr(A, 'elegida', lambda p: True)


def contenido(t):
    return {p.name: p.read_bytes() for p in t.iterdir()}


def test_flujo_y_no_repite(m, todas):
    antes = contenido(m)
    assert A.main() == 0
    assert sorted(A.env['subidos']) == [
        'Para historias/2026-12-22 W650 00001.jpg',
        'Para publicar/2026-12-22 W650 00001.jpg',
        'Tamaño completo/2026-12-22 W650 00001.jpg']
    assert contenido(m) == antes                 # la tarjeta queda igual
    A.env['subidos'].clear()
    assert A.main() == 0 and not A.env['subidos']
    guardar(m / 'DSC00001.JPG', escena(semilla=5))   # numeración reiniciada: otra foto, mismo nombre
    assert A.main() == 0
    assert (A.LOCAL / '2026-12-22' / 'DSC00001_2.JPG').exists() and len(A.env['subidos']) == 3


def test_sin_internet_reintenta(m, todas):
    A.env['ok'] = False
    assert A.main() == A.SIN_SUBIR
    A.env['ok'] = True
    for p in m.iterdir():                        # tarjeta ya retirada
        p.unlink()
    assert A.main() == 0 and len(A.env['subidos']) == 3


def test_otra_tarjeta_mientras_sube(m, monkeypatch, todas):
    otra = m.parents[2] / 'OTRA' / 'DCIM'
    normal = A.copiar_a_drive

    def copiar(carpeta):
        if not otra.exists():
            otra.mkdir(parents=True)
            guardar(otra / 'DSC00009.JPG', escena(semilla=9), modelo=b'DSC-T20')
        yield from normal(carpeta)
    monkeypatch.setattr(A, 'copiar_a_drive', copiar)
    assert A.main() == 0
    assert len(A.env['subidos']) == 6 and 'Para publicar/2026-12-22 T20 00009' in ''.join(A.env['subidos'])


def test_reloj_reiniciado(m):
    assert A.carpeta_del_dia('2026:12:22 10:00:00') == '2026-12-22'
    assert A.carpeta_del_dia('2007:01:01 00:00:00') == A.carpeta_del_dia('') == 'sin-fecha'
    p = A.LOCAL / 'sin-fecha' / 'editadas' / 'instagram' / 'DSC08418_historia.jpg'
    assert A.destino_drive(p) == 'gdrive:Fotos Digicam/Para historias/Foto 08418 (sin fecha).jpg'


def test_solo_sube_las_elegidas(m):
    assert A.main() == 0 and not A.env['subidos']          # editada, pero nadie la eligió
    p = A.LOCAL / '2026-12-22' / 'DSC00001.JPG'
    r = A.sidecar.cargar(p)
    r['drive'] = True
    A.sidecar.guardar(p, r)
    assert A.main() == 0 and len(A.env['subidos']) == 3


def test_tarjeta_a_medio_montar(m):
    raiz = m.parents[1]
    raiz.chmod(0)                                # como los primeros instantes al conectarla
    try:
        assert A.tarjetas() == set()
    finally:
        raiz.chmod(0o755)
    assert len(A.tarjetas()) == 1
