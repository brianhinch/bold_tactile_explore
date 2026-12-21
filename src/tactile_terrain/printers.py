"""Adding, editing and removing printers in the user config."""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from tactile_terrain.config import PrinterProfile, load_config, save_config

NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
REQUIRED_NEW = ("bed_mm", "nozzle_mm", "grid_mm")


def describe_printer(name: str, p: PrinterProfile, default: bool) -> str:
    bed = " by ".join(f"{v:g} mm" for v in p.bed_mm)
    lines = [
        f"Printer {name}{' (default)' if default else ''}",
        f"  Bed: {bed}, margin {p.bed_margin_mm:g} mm on each side.",
        f"  Nozzle: {p.nozzle_mm:g} mm. Grid: {p.grid_mm:g} mm.",
        f"  Print time limit: {f'{p.max_print_hours:g} hours' if p.max_print_hours else 'none'}.",
        f"  STL size limit: {f'{p.max_stl_mb:g} MB' if p.max_stl_mb else 'none'}.",
        f"  Filament density: {p.filament_density_g_cm3:g} g/cm3.",
        f"  Slicer config: {p.slicer_config or 'none'}.",
    ]
    if p.submit_notes:
        lines.append(f"  Submit notes: {p.submit_notes}")
    return "\n".join(lines) + "\n"


def set_printer(name: str, settings: dict[str, Any], make_default: bool = False) -> str:
    """Create a printer, or change the named fields of an existing one."""
    if not NAME_PATTERN.match(name):
        raise ValueError(
            "A printer name uses letters, digits, '-' and '_' only, for example 'friend-prusa'."
        )
    cfg = load_config()
    existing = cfg.printers.get(name)
    if existing is None:
        missing = [k for k in REQUIRED_NEW if k not in settings]
        if missing:
            raise ValueError(
                f"A new printer needs {', '.join(REQUIRED_NEW)}. Missing: {', '.join(missing)}. "
                "Ask the user for them; do not guess."
            )
    merged = (existing.model_dump() if existing else {}) | settings
    try:
        printer = PrinterProfile.model_validate(merged)
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        raise ValueError(f"Printer settings not accepted: {problems}") from None
    if len(printer.bed_mm) != 3 or min(printer.bed_mm) <= 0:
        raise ValueError("bed_mm is three positive numbers: x, y, z in mm.")
    for field in ("nozzle_mm", "grid_mm"):
        if getattr(printer, field) <= 0:
            raise ValueError(f"{field} must be greater than zero.")
    cfg.printers[name] = printer
    if make_default:
        cfg.default_printer = name
    save_config(cfg)
    verb = "Added" if existing is None else "Updated"
    return f"{verb} printer.\n" + describe_printer(name, printer, cfg.default_printer == name)


def remove_printer(name: str) -> str:
    cfg = load_config()
    if name not in cfg.printers:
        raise KeyError(f"Unknown printer '{name}'. Valid names: {', '.join(sorted(cfg.printers))}")
    if len(cfg.printers) == 1:
        raise ValueError("That is the only printer; add another before removing it.")
    del cfg.printers[name]
    note = ""
    if cfg.default_printer == name:
        cfg.default_printer = min(cfg.printers)
        note = f" The default is now {cfg.default_printer}."
    save_config(cfg)
    return (
        f"Removed printer {name}.{note} Models whose spec names it will need a different printer "
        '(update_model with {"print": {"printer": ...}}).\n'
    )
