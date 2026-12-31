"""Contraste de TODOS los pares texto/fondo de TODOS los temas (WCAG AA = 4.5:1): sin texto ilegible en ningún modo."""
import pytest

from tlapalero.core.preferencias import TEMAS as CLAVES
from tlapalero.gui.temas import ROLES, TEMAS, contraste, pares_de_contraste


def test_los_temas_coinciden_con_las_preferencias():
    assert tuple(TEMAS) == CLAVES and len(TEMAS) >= 6


def test_calculo_de_contraste():
    assert contraste("#000000", "#ffffff") == pytest.approx(21.0, abs=0.01)
    assert contraste("#777777", "#777777") == pytest.approx(1.0)
    assert contraste("#ffffff", "#000000") == contraste("#000000", "#ffffff")
    assert contraste("#fbd3d6", "#fdd8d8") < 1.1                      # dos rosas casi iguales: el caso que se quería evitar


@pytest.mark.parametrize("clave", list(TEMAS))
def test_todos_los_pares_se_leen(clave):
    t = TEMAS[clave]
    malos = [(n, round(contraste(a, b), 2), minimo) for n, a, b, minimo in pares_de_contraste(t) if contraste(a, b) < minimo]
    assert malos == [], f"{clave}: pares ilegibles {malos}"


@pytest.mark.parametrize("clave", list(TEMAS))
def test_cada_tema_define_todos_los_roles_con_su_par_fondo_texto(clave):
    t = TEMAS[clave]
    assert set(t.roles) == set(ROLES)
    for rol, (fondo, texto) in t.roles.items():
        assert fondo != texto and fondo.lower() != t.superficie.lower(), rol          # el resaltado se distingue de una fila normal
        assert contraste(fondo, texto) >= 4.5
    assert len({t.roles[r][0] for r in ("agotado", "ok", "info")}) == 3               # rojo, verde y azul no se confunden


@pytest.mark.parametrize("clave", [c for c, t in TEMAS.items() if t.oscuro])
def test_los_temas_oscuros_no_usan_fondos_de_alerta_claros(clave):
    """El error original: fondos claros de alerta con el texto claro del modo oscuro."""
    from tlapalero.gui.temas import _luminancia
    t = TEMAS[clave]
    for rol, (fondo, texto) in t.roles.items():
        if clave != "contraste":
            assert _luminancia(fondo) < _luminancia(texto), f"{rol}: el fondo debe ser más oscuro que el texto en un tema oscuro"
