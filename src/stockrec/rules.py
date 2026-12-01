"""Reconciliation rules: compare system stock to counted stock per (sku, location)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Tuple

from .models import Finding, StockLine

Key = Tuple[str, str]


@dataclass(frozen=True)
class Tolerances:
    """How much difference is acceptable before it is reported as a variance."""

    abs_units: float = 0.0  # absolute difference allowed, in units
    pct: float = 0.0  # percentage of system quantity allowed
    high_pct: float = 20.0  # variance at or above this % is severity "high"
    high_value: float = 500.0  # value impact at or above this is severity "high"


def aggregate(lines: Iterable[StockLine]) -> Tuple[Dict[Key, StockLine], Dict[Key, int]]:
    """Merge duplicate (sku, location) rows by summing quantity.

    ERP exports repeat a material when it sits in several batches or storage
    bins, and count sheets repeat it when two people count the same shelf.
    Returns the merged lines and how many source rows each key had.
    """
    grouped: Dict[Key, List[StockLine]] = defaultdict(list)
    for line in lines:
        grouped[(line.sku, line.location)].append(line)

    merged: Dict[Key, StockLine] = {}
    row_counts: Dict[Key, int] = {}
    for key, group in grouped.items():
        first = group[0]
        value = next((g.unit_value for g in group if g.unit_value is not None), None)
        merged[key] = StockLine(
            sku=first.sku,
            location=first.location,
            qty=sum(g.qty for g in group),
            uom=first.uom,
            description=next((g.description for g in group if g.description), ""),
            unit_value=value,
            source_row=first.source_row,
        )
        row_counts[key] = len(group)
    return merged, row_counts


def _severity(pct, value_impact, tol: Tolerances) -> str:
    if value_impact is not None and abs(value_impact) >= tol.high_value:
        return "high"
    if pct is not None and abs(pct) >= tol.high_pct:
        return "high"
    if pct is not None and abs(pct) >= tol.high_pct / 4:
        return "medium"
    return "low"


def reconcile(
    system: Iterable[StockLine],
    counts: Iterable[StockLine],
    tol: Tolerances = Tolerances(),
    uom_mismatches: Iterable[Tuple[StockLine, str]] = (),
) -> List[Finding]:
    """Return findings for every key that needs a human to look at it."""
    sys_map, sys_rows = aggregate(system)
    cnt_map, cnt_rows = aggregate(counts)
    findings: List[Finding] = []

    mismatched = {(line.sku, line.location): (line, target) for line, target in uom_mismatches}
    for key, (line, target) in mismatched.items():
        findings.append(
            Finding(
                sku=line.sku,
                location=line.location,
                code="UOM_MISMATCH",
                severity="medium",
                system_qty=sys_map[key].qty if key in sys_map else None,
                counted_qty=line.qty,
                uom=line.uom,
                variance=None,
                variance_pct=None,
                value_impact=None,
                description=line.description,
                notes=[f"counted in {line.uom}, system holds {target}; no conversion factor on file"],
            )
        )

    for key in sorted(set(sys_map) | set(cnt_map)):
        if key in mismatched:
            continue
        sku, location = key
        sysline, cntline = sys_map.get(key), cnt_map.get(key)
        desc = (sysline.description if sysline else "") or (cntline.description if cntline else "")
        uom = (sysline.uom if sysline else "") or (cntline.uom if cntline else "")
        unit_value = (sysline.unit_value if sysline and sysline.unit_value is not None
                      else (cntline.unit_value if cntline else None))
        notes: List[str] = []
        if sys_rows.get(key, 0) > 1:
            notes.append(f"{sys_rows[key]} system rows summed")
        if cnt_rows.get(key, 0) > 1:
            notes.append(f"{cnt_rows[key]} count rows summed")

        if sysline is None:
            findings.append(Finding(sku, location, "UNEXPECTED_ITEM", "medium", None, cntline.qty, uom,
                                    cntline.qty, None,
                                    cntline.qty * unit_value if unit_value is not None else None,
                                    desc, notes + ["counted but not in the system for this location"]))
            continue
        if cntline is None:
            findings.append(Finding(sku, location, "NOT_COUNTED", "low", sysline.qty, None, uom,
                                    None, None, None, desc, notes + ["in the system but not counted"]))
            if sysline.qty < 0:
                findings[-1].notes.append("system quantity is negative")
            continue

        variance = cntline.qty - sysline.qty
        pct = (variance / sysline.qty * 100.0) if sysline.qty != 0 else None
        value_impact = variance * unit_value if unit_value is not None else None

        if sysline.qty < 0:
            notes.append("system quantity is negative (posting error upstream)")
            findings.append(Finding(sku, location, "NEGATIVE_SYSTEM_STOCK", "high", sysline.qty, cntline.qty,
                                    uom, variance, pct, value_impact, desc, notes))
            continue

        within = abs(variance) <= tol.abs_units or (pct is not None and abs(pct) <= tol.pct)
        if variance == 0 or within:
            continue  # matches, or inside tolerance: nothing to report
        code = "SHORTAGE" if variance < 0 else "OVERAGE"
        if pct is None:
            notes.append("system quantity is zero, percentage not defined")
        findings.append(Finding(sku, location, code, _severity(pct, value_impact, tol), sysline.qty,
                                cntline.qty, uom, variance, pct, value_impact, desc, notes))

    order = {"high": 0, "medium": 1, "low": 2, "info": 3}
    findings.sort(key=lambda f: (order[f.severity], -(abs(f.value_impact) if f.value_impact else 0), f.sku))
    return findings
