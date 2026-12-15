import json

import pytest

from tlapalero.paths import PROTOTIPO
from tlapalero.storage.config_store import ConfigStore
from tlapalero.storage.price_store import PriceStore, universo_codigos


def test_config_guardado_atomico_y_recarga(tmp_path):
    cs = ConfigStore(tmp_path / "c.json", tmp_path / "resp")
    cs.guardar({"a": 1, "ñ": "á"})
    assert cs.cargar() == {"a": 1, "ñ": "á"}
    assert not list(tmp_path.glob(".config_*.tmp"))        # sin temporales sueltos


def test_config_crea_respaldo_y_no_llena_el_disco(tmp_path):
    cs = ConfigStore(tmp_path / "c.json", tmp_path / "resp", intervalo_respaldo=3600)
    cs.guardar({"v": 1})
    for i in range(2, 8):
        cs.guardar({"v": i})
    assert len(cs.listar_respaldos()) == 1                  # un solo respaldo por intervalo


def test_config_corrupto_se_recupera_del_respaldo(tmp_path):
    cs = ConfigStore(tmp_path / "c.json", tmp_path / "resp")
    cs.guardar({"v": 1})
    cs.guardar({"v": 2}, forzar_respaldo=True)             # el respaldo guarda v=1
    (tmp_path / "c.json").write_text("{ esto no es json", encoding="utf-8")
    assert cs.cargar() == {"v": 1}
    assert (tmp_path / "c.json.corrupto").exists()


def test_config_sin_cambios_no_reescribe(tmp_path):
    cs = ConfigStore(tmp_path / "c.json", tmp_path / "resp")
    cs.guardar({"v": 1})
    antes = (tmp_path / "c.json").stat().st_mtime_ns
    cs.guardar({"v": 1})
    assert (tmp_path / "c.json").stat().st_mtime_ns == antes


def test_precios_cero_equivale_a_sin_precio(tmp_path):
    ps = PriceStore(tmp_path / "p.db")
    ps.set("0000", 10)
    ps.set("0000", 0)
    assert ps.get("0000") == 0 and ps.contar() == 0


def test_precios_rechaza_negativos(tmp_path):
    ps = PriceStore(tmp_path / "p.db")
    with pytest.raises(ValueError):
        ps.set("0000", -1)


def test_precios_deshacer_encadenado(tmp_path):
    ps = PriceStore(tmp_path / "p.db")
    ps.set("0000", 100)
    ps.set("0000", 200)
    assert ps.deshacer_lote() == 1 and ps.get("0000") == 100
    assert ps.deshacer_lote() == 1 and ps.get("0000") == 0
    assert ps.deshacer_lote() == 0


def test_precios_persisten_al_reabrir(tmp_path):
    ps = PriceStore(tmp_path / "p.db")
    ps.set_muchos({"0000": 5.5, "0001": 7})
    ps.cerrar()
    assert PriceStore(tmp_path / "p.db").get_muchos(["0000", "0001"]) == {"0000": 5.5, "0001": 7.0}


@pytest.mark.skipif(not (PROTOTIPO / "precios.json").exists(), reason="no está el prototipo")
def test_importar_y_exportar_formato_prototipo(tmp_path):
    original = json.loads((PROTOTIPO / "precios.json").read_text(encoding="utf-8"))["precios"]
    ps = PriceStore(tmp_path / "p.db")
    ps.importar_json(PROTOTIPO / "precios.json")
    assert ps.contar() == sum(1 for p in original.values() if p > 0)
    ps.exportar_json(tmp_path / "salida.json")
    exportado = json.loads((tmp_path / "salida.json").read_text(encoding="utf-8"))["precios"]
    assert len(exportado) == len(list(universo_codigos())) == 746496
    assert all(exportado[c] == p for c, p in original.items())     # ida y vuelta sin pérdida


def test_csv_ida_y_vuelta(tmp_path):
    ps = PriceStore(tmp_path / "p.db")
    ps.set_muchos({"0000": 12.5, "3004": 99})
    ps.exportar_csv(tmp_path / "p.csv")
    ps2 = PriceStore(tmp_path / "p2.db")
    n, errores = ps2.importar_csv(tmp_path / "p.csv")
    assert (n, errores) == (2, []) and ps2.get("3004") == 99
