#!/usr/bin/env python3
"""Fail-closed audit for isolated VIC routing smoke configurations."""

from __future__ import annotations

import argparse
from pathlib import Path

try:
    from tools.prepare_vic_routing_smoke_config import setting_value
except ModuleNotFoundError:  # direct execution adds tools/, not repository root
    from prepare_vic_routing_smoke_config import setting_value


STATIC_INPUT_KEYS = ("INIT_STATE", "DOMAIN", "PARAMETERS", "ROUTING_PARAMETERS")
FORCING_PREFIX = "FORCE_TYPE"
PLUGIN_FORCING_PREFIX = "PLUGIN_FORCE_TYPE"


def active_tokens(lines: list[str], key: str) -> list[list[str]]:
    return [
        line.split()
        for line in lines
        if line.strip()
        and not line.lstrip().startswith("#")
        and line.split(maxsplit=1)[0] == key
    ]


def dated_input(prefix: str, year: int) -> Path:
    return Path(f"{prefix}{year}.nc")


def audit_config(config: Path, allowed_root: Path) -> dict[str, str]:
    config = config.resolve()
    allowed_root = allowed_root.resolve()
    if not config.is_file() or not config.is_relative_to(allowed_root):
        raise ValueError(f"config must exist below allowed root: {config}")
    lines = config.read_text(encoding="utf-8").splitlines()
    year = int(setting_value(lines, "STARTYEAR"))
    if setting_value(lines, "ENDYEAR") != str(year):
        raise ValueError("smoke must remain within one forcing year")

    for key in STATIC_INPUT_KEYS:
        path = Path(setting_value(lines, key))
        if not path.is_file():
            raise FileNotFoundError(f"{key} input is missing: {path}")

    forcing = active_tokens(lines, FORCING_PREFIX)
    if len(forcing) != 7:
        raise ValueError(f"expected seven meteorological forcings, found {len(forcing)}")
    for tokens in forcing:
        path = dated_input(tokens[-1], year)
        if not path.is_file():
            raise FileNotFoundError(f"forcing input is missing: {path}")

    routing_force = setting_value(lines, "ROUTING_FORCE").upper()
    plugin_forcing = active_tokens(lines, PLUGIN_FORCING_PREFIX)
    if routing_force == "TRUE":
        if len(plugin_forcing) != 1:
            raise ValueError("ROUTING_FORCE TRUE requires one plugin forcing")
        path = dated_input(plugin_forcing[0][-1], year)
        if not path.is_file():
            raise FileNotFoundError(f"plugin forcing input is missing: {path}")

    if setting_value(lines, "GWM").upper() != "TRUE":
        raise ValueError("GWM must match the production template and initialization state")
    for key in ("EFR", "DAMS", "WATERUSE", "IRRIGATION"):
        if setting_value(lines, key).upper() != "FALSE":
            raise ValueError(f"{key} must remain FALSE for routing-only smoke")
    if setting_value(lines, "ROUTING").upper() != "TRUE":
        raise ValueError("ROUTING must be TRUE")

    result_dir = Path(setting_value(lines, "RESULT_DIR")).resolve()
    state_parent = Path(setting_value(lines, "STATENAME")).resolve().parent
    for path in (result_dir, state_parent):
        if not path.is_relative_to(allowed_root):
            raise ValueError(f"write target escapes smoke root: {path}")
        if path.exists():
            raise FileExistsError(f"refusing a non-empty/reused run path: {path}")
    return {
        "config": str(config),
        "routing": setting_value(lines, "ROUTING_PARAMETERS"),
        "result_dir": str(result_dir),
        "state_dir": str(state_parent),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--allowed-root", type=Path, required=True)
    args = parser.parse_args()
    report = audit_config(args.config, args.allowed_root)
    for key, value in report.items():
        print(f"{key}={value}")


if __name__ == "__main__":
    main()
