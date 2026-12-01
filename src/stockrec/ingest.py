"""Read ERP stock exports and count sheets into normalized StockLine objects.

Column names are configurable because every ERP export names things
differently. Two built-in profiles are provided: "canonical" (our own header
names) and "sap" (MATNR / LGORT / LABST / MEINS / MAKTX, as in common SAP
stock-overview exports).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from .models import ImportIssue, StockLine
from .parsing import normalize_sku, parse_qty

PROFILES: Dict[str, Dict[str, str]] = {
    "canonical": {
        "sku": "sku",
        "location": "location",
        "qty": "qty",
        "uom": "uom",
        "description": "description",
        "unit_value": "unit_value",
    },
    "sap": {
        "sku": "MATNR",
        "location": "LGORT",
        "qty": "LABST",
        "uom": "MEINS",
        "description": "MAKTX",
        "unit_value": "VERPR",
    },
    "count": {
        "sku": "sku",
        "location": "location",
        "qty": "counted_qty",
        "uom": "uom",
        "description": "description",
        "unit_value": "unit_value",
    },
}

REQUIRED = ("sku", "location", "qty")


def load_mapping(profile: str = "canonical", mapping_path: Optional[str] = None) -> Dict[str, str]:
    """Return the column mapping: a built-in profile, optionally overridden by a JSON file."""
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r}; choose from {sorted(PROFILES)}")
    mapping = dict(PROFILES[profile])
    if mapping_path:
        overrides = json.loads(Path(mapping_path).read_text(encoding="utf-8"))
        unknown = set(overrides) - set(mapping)
        if unknown:
            raise ValueError(f"unknown mapping keys: {sorted(unknown)}")
        mapping.update(overrides)
    return mapping


def _sniff_dialect(sample: str) -> csv.Dialect:
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        return csv.excel


def read_lines(
    path: str, mapping: Dict[str, str], source: str
) -> Tuple[List[StockLine], List[ImportIssue]]:
    """Read one CSV file. Bad rows become ImportIssues instead of crashing the run."""
    lines: List[StockLine] = []
    issues: List[ImportIssue] = []

    with open(path, newline="", encoding="utf-8-sig") as handle:
        sample = handle.read(4096)
        handle.seek(0)
        reader = csv.DictReader(handle, dialect=_sniff_dialect(sample))
        headers = reader.fieldnames or []

        missing = [mapping[key] for key in REQUIRED if mapping[key] not in headers]
        if missing:
            raise ValueError(
                f"{path}: missing required column(s) {missing}; found {headers}. "
                "Use --profile or --map to describe this file's headers."
            )

        for row_number, row in enumerate(reader, start=2):  # row 1 is the header
            sku = normalize_sku(row.get(mapping["sku"], ""))
            location = (row.get(mapping["location"], "") or "").strip().upper()
            if not sku or not location:
                issues.append(ImportIssue(source, row_number, "MISSING_KEY", "empty sku or location"))
                continue
            try:
                qty = parse_qty(row.get(mapping["qty"], ""))
            except ValueError as exc:
                issues.append(ImportIssue(source, row_number, "BAD_QTY", str(exc)))
                continue

            unit_value = None
            raw_value = (row.get(mapping["unit_value"], "") or "").strip()
            if raw_value:
                try:
                    unit_value = parse_qty(raw_value)
                except ValueError:
                    issues.append(ImportIssue(source, row_number, "BAD_VALUE", f"bad unit value {raw_value!r}"))

            lines.append(
                StockLine(
                    sku=sku,
                    location=location,
                    qty=qty,
                    uom=(row.get(mapping["uom"], "") or "").strip().upper(),
                    description=(row.get(mapping["description"], "") or "").strip(),
                    unit_value=unit_value,
                    source_row=row_number,
                )
            )
    return lines, issues


def load_uom_table(path: Optional[str]) -> Dict[str, Dict[str, float]]:
    """Load pack-size conversions: {"SKU": {"CS": 12}} means 1 CS = 12 of that SKU's system unit."""
    if not path:
        return {}
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {normalize_sku(sku): {u.upper(): float(f) for u, f in units.items()} for sku, units in raw.items()}


def convert_count_uom(
    counts: Iterable[StockLine],
    system_uom: Dict[Tuple[str, str], str],
    table: Dict[str, Dict[str, float]],
) -> Tuple[List[StockLine], List[Tuple[StockLine, str]]]:
    """Convert counted quantities into the system's unit of measure when a factor is known.

    Returns (converted_lines, unresolved) where unresolved holds lines whose unit
    differs from the system's and has no conversion factor. Those are reported
    as UOM_MISMATCH rather than guessed at.
    """
    converted: List[StockLine] = []
    unresolved: List[Tuple[StockLine, str]] = []
    for line in counts:
        target = system_uom.get((line.sku, line.location))
        if not target or not line.uom or line.uom == target:
            converted.append(line)
            continue
        factor = table.get(line.sku, {}).get(line.uom)
        if factor is not None:
            converted.append(
                StockLine(
                    sku=line.sku,
                    location=line.location,
                    qty=line.qty * factor,
                    uom=target,
                    description=line.description,
                    unit_value=line.unit_value,
                    source_row=line.source_row,
                )
            )
        else:
            unresolved.append((line, target))
    return converted, unresolved
