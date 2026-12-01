import json
import subprocess
import sys
from pathlib import Path

from stockrec.cli import main

ROOT = Path(__file__).resolve().parent.parent


def run_pipeline(tmp_path, capsys, *extra):
    db = str(tmp_path / "t.db")
    assert main(["--db", db, "import-system", str(ROOT / "sample_data/system_stock_sap.csv"),
                 "--profile", "sap"]) == 0
    assert main(["--db", db, "import-count", str(ROOT / "sample_data/counts.csv")]) == 0
    capsys.readouterr()
    rc = main(["--db", db, "reconcile", "--uom-table", str(ROOT / "sample_data/uom_table.json"), *extra])
    return rc, capsys.readouterr().out


def test_sample_data_end_to_end_json(tmp_path, capsys):
    rc, out = run_pipeline(tmp_path, capsys, "--format", "json")
    assert rc == 0
    data = json.loads(out)
    assert data["summary"]["by_code"] == {
        "NEGATIVE_SYSTEM_STOCK": 1, "NOT_COUNTED": 1, "OVERAGE": 2, "SHORTAGE": 2, "UNEXPECTED_ITEM": 1,
    }


def test_case_count_converted_so_it_reconciles(tmp_path, capsys):
    _, out = run_pipeline(tmp_path, capsys, "--format", "json")
    skus = {f["sku"] for f in json.loads(out)["findings"]}
    assert "100259" not in skus  # 3 cases x 12 = 36 units, matches the system


def test_without_uom_table_the_case_count_is_flagged(tmp_path, capsys):
    db = str(tmp_path / "t.db")
    main(["--db", db, "import-system", str(ROOT / "sample_data/system_stock_sap.csv"), "--profile", "sap"])
    main(["--db", db, "import-count", str(ROOT / "sample_data/counts.csv")])
    capsys.readouterr()
    main(["--db", db, "reconcile", "--format", "csv"])
    assert "UOM_MISMATCH" in capsys.readouterr().out


def test_fail_on_findings_exit_code(tmp_path, capsys):
    rc, _ = run_pipeline(tmp_path, capsys, "--fail-on-findings")
    assert rc == 1


def test_reconcile_before_import_is_a_clean_error(tmp_path, capsys):
    rc = main(["--db", str(tmp_path / "empty.db"), "reconcile"])
    assert rc == 2 and "no system data" in capsys.readouterr().err


def test_runs_as_module(tmp_path):
    result = subprocess.run([sys.executable, "-m", "stockrec", "--help"], capture_output=True, text=True,
                            cwd=ROOT, env={"PYTHONPATH": str(ROOT / "src"), "PATH": ""})
    assert result.returncode == 0 and "reconcile" in result.stdout
