import pytest

from tactile_terrain import printers
from tactile_terrain.config import load_config

NEW = {"bed_mm": [250, 210, 210], "nozzle_mm": 0.4, "grid_mm": 0.2}


@pytest.fixture(autouse=True)
def config_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("TACTILE_TERRAIN_CONFIG_DIR", str(tmp_path))


def test_add_printer_persists_and_can_become_default():
    out = printers.set_printer("friend-prusa", NEW, make_default=True)
    assert out.startswith("Added printer.")
    cfg = load_config()
    assert cfg.printers["friend-prusa"].bed_mm == [250, 210, 210]
    assert cfg.default_printer == "friend-prusa"
    assert "louisville-library" in cfg.printers


def test_edit_changes_only_named_fields():
    printers.set_printer("friend-prusa", NEW)
    out = printers.set_printer("friend-prusa", {"nozzle_mm": 0.6, "submit_notes": 'say "hi"'})
    assert out.startswith("Updated printer.")
    p = load_config().printers["friend-prusa"]
    assert p.nozzle_mm == 0.6
    assert p.bed_mm == [250, 210, 210]
    assert p.submit_notes == 'say "hi"'


def test_new_printer_needs_bed_nozzle_and_grid():
    with pytest.raises(ValueError, match="grid_mm"):
        printers.set_printer("x", {"bed_mm": [1, 1, 1], "nozzle_mm": 0.4})


def test_bad_values_and_names_are_refused_and_nothing_is_saved():
    with pytest.raises(ValueError, match="bed_mm"):
        printers.set_printer("x", NEW | {"bed_mm": [250, 210]})
    with pytest.raises(ValueError, match="nozzle_mm"):
        printers.set_printer("x", NEW | {"nozzle_mm": 0})
    with pytest.raises(ValueError, match="Printer settings"):
        printers.set_printer("x", NEW | {"colour": "red"})
    with pytest.raises(ValueError, match="name"):
        printers.set_printer("has space", NEW)
    assert "x" not in load_config().printers


def test_remove_printer_moves_default():
    printers.set_printer("friend-prusa", NEW, make_default=True)
    out = printers.remove_printer("friend-prusa")
    assert "default is now" in out
    cfg = load_config()
    assert "friend-prusa" not in cfg.printers
    assert cfg.default_printer in cfg.printers


def test_cannot_remove_unknown_or_last_printer():
    with pytest.raises(KeyError):
        printers.remove_printer("nope")
    printers.remove_printer("generic-220")
    with pytest.raises(ValueError, match="only printer"):
        printers.remove_printer("louisville-library")
