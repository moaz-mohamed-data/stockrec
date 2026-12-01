"""Plain data containers shared by the ingest, rules and report layers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class StockLine:
    """One normalized row from either the ERP export or the physical count."""

    sku: str
    location: str
    qty: float
    uom: str
    description: str = ""
    unit_value: Optional[float] = None
    source_row: int = 0


@dataclass
class ImportIssue:
    """A row that could not be used, kept so nothing is dropped silently."""

    source: str  # "system" or "count"
    row: int
    code: str
    message: str


@dataclass
class Finding:
    """One reconciliation result for a (sku, location) pair."""

    sku: str
    location: str
    code: str  # SHORTAGE, OVERAGE, NOT_COUNTED, UNEXPECTED_ITEM, ...
    severity: str  # high, medium, low, info
    system_qty: Optional[float]
    counted_qty: Optional[float]
    uom: str
    variance: Optional[float]
    variance_pct: Optional[float]
    value_impact: Optional[float]
    description: str = ""
    notes: list = field(default_factory=list)
