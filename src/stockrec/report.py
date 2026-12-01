"""Render findings as text, CSV, JSON or Markdown."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from dataclasses import asdict
from typing import List

from .models import Finding

COLUMNS = ["severity", "code", "sku", "location", "system_qty", "counted_qty", "uom", "variance",
           "variance_pct", "value_impact", "notes"]


def _fmt(value, digits=2):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.{digits}f}".rstrip("0").rstrip(".") if digits else f"{value:.0f}"
    return str(value)


def summary(findings: List[Finding]) -> dict:
    by_code = Counter(f.code for f in findings)
    by_severity = Counter(f.severity for f in findings)
    net = sum(f.value_impact for f in findings if f.value_impact is not None)
    return {
        "total": len(findings),
        "by_code": dict(sorted(by_code.items())),
        "by_severity": dict(sorted(by_severity.items())),
        "net_value_impact": round(net, 2),
    }


def to_text(findings: List[Finding]) -> str:
    if not findings:
        return "No differences outside tolerance."
    rows = [[f.severity, f.code, f.sku, f.location, _fmt(f.system_qty), _fmt(f.counted_qty),
             _fmt(f.variance), _fmt(f.variance_pct, 1), _fmt(f.value_impact), "; ".join(f.notes)]
            for f in findings]
    head = ["SEV", "CODE", "SKU", "LOC", "SYSTEM", "COUNTED", "VAR", "VAR%", "VALUE", "NOTES"]
    widths = [max(len(str(r[i])) for r in [head] + rows) for i in range(len(head) - 1)]
    out = ["  ".join(h.ljust(w) for h, w in zip(head[:-1], widths)) + "  NOTES"]
    for r in rows:
        out.append("  ".join(str(c).ljust(w) for c, w in zip(r[:-1], widths)) + "  " + r[-1])
    s = summary(findings)
    out.append("")
    out.append(f"{s['total']} findings; net value impact {s['net_value_impact']:.2f}")
    return "\n".join(out)


def to_csv(findings: List[Finding]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(COLUMNS)
    for f in findings:
        d = asdict(f)
        d["notes"] = "; ".join(f.notes)
        writer.writerow(["" if d[c] is None else d[c] for c in COLUMNS])
    return buf.getvalue()


def to_json(findings: List[Finding]) -> str:
    return json.dumps({"summary": summary(findings), "findings": [asdict(f) for f in findings]}, indent=2)


def to_markdown(findings: List[Finding]) -> str:
    s = summary(findings)
    out = ["# Stock reconciliation", "", f"- Findings: {s['total']}",
           f"- Net value impact: {s['net_value_impact']:.2f}"]
    for code, n in s["by_code"].items():
        out.append(f"- {code}: {n}")
    out += ["", "| Severity | Code | SKU | Location | System | Counted | Variance | Var % | Value |",
            "|---|---|---|---|---|---|---|---|---|"]
    for f in findings:
        out.append(f"| {f.severity} | {f.code} | {f.sku} | {f.location} | {_fmt(f.system_qty)} | "
                   f"{_fmt(f.counted_qty)} | {_fmt(f.variance)} | {_fmt(f.variance_pct, 1)} | {_fmt(f.value_impact)} |")
    return "\n".join(out) + "\n"


RENDERERS = {"text": to_text, "csv": to_csv, "json": to_json, "markdown": to_markdown}
