"""Command line interface: import, reconcile, report."""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from . import db, ingest, report
from .rules import Tolerances, reconcile


def _cmd_import(args, source: str) -> int:
    profile = args.profile or ("canonical" if source == "system" else "count")
    mapping = ingest.load_mapping(profile, args.map)
    lines, issues = ingest.read_lines(args.file, mapping, source)
    conn = db.connect(args.db)
    batch = db.save_batch(conn, source, args.file, lines, issues)
    print(f"{source}: imported {len(lines)} rows, skipped {len(issues)} (batch {batch})")
    for row, code, message in db.issues_for(conn, batch)[:10]:
        print(f"  row {row}: {code}: {message}")
    return 0


def _cmd_reconcile(args) -> int:
    conn = db.connect(args.db)
    sys_batch = db.latest_batch(conn, "system")
    cnt_batch = db.latest_batch(conn, "count")
    system = db.load_lines(conn, "system", sys_batch)
    counts = db.load_lines(conn, "count", cnt_batch)

    system_uom = {(l.sku, l.location): l.uom for l in system}
    table = ingest.load_uom_table(args.uom_table)
    counts, unresolved = ingest.convert_count_uom(counts, system_uom, table)

    tol = Tolerances(abs_units=args.tolerance_abs, pct=args.tolerance_pct,
                     high_pct=args.high_pct, high_value=args.high_value)
    findings = reconcile(system, counts, tol, unresolved)
    db.save_run(conn, sys_batch, cnt_batch, args.tolerance_abs, args.tolerance_pct, findings)

    text = report.RENDERERS[args.format](findings)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(text if text.endswith("\n") else text + "\n")
        print(f"wrote {len(findings)} findings to {args.output}")
    else:
        print(text)
    return 1 if args.fail_on_findings and findings else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stockrec", description=__doc__)
    parser.add_argument("--db", default="stockrec.db", help="SQLite file (default: stockrec.db)")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, helptext in (("import-system", "load an ERP stock export"),
                           ("import-count", "load a physical count sheet")):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("file")
        p.add_argument("--profile", choices=sorted(ingest.PROFILES), help="column-name profile")
        p.add_argument("--map", help="JSON file overriding column names")

    rec = sub.add_parser("reconcile", help="compare the latest system and count imports")
    rec.add_argument("--tolerance-abs", type=float, default=0.0, help="ignore differences up to N units")
    rec.add_argument("--tolerance-pct", type=float, default=0.0, help="ignore differences up to N percent")
    rec.add_argument("--high-pct", type=float, default=20.0, help="percent variance counted as high severity")
    rec.add_argument("--high-value", type=float, default=500.0, help="value impact counted as high severity")
    rec.add_argument("--uom-table", help="JSON file of pack-size conversions")
    rec.add_argument("--format", choices=sorted(report.RENDERERS), default="text")
    rec.add_argument("--output", help="write the report to a file instead of stdout")
    rec.add_argument("--fail-on-findings", action="store_true", help="exit 1 when anything is reported")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "import-system":
            return _cmd_import(args, "system")
        if args.command == "import-count":
            return _cmd_import(args, "count")
        return _cmd_reconcile(args)
    except (ValueError, LookupError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
