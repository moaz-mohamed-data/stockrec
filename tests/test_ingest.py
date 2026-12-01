import json

import pytest

from stockrec import ingest
from stockrec.models import StockLine


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_sap_profile_normalizes_material_numbers_and_trailing_minus(tmp_path):
    path = write(tmp_path, "s.csv", "MATNR,LGORT,LABST,MEINS,MAKTX,VERPR\n"
                 "000000000000100037,0001,7-,EA,Rice,1.90\n")
    lines, issues = ingest.read_lines(path, ingest.load_mapping("sap"), "system")
    assert issues == []
    assert lines[0].sku == "100037" and lines[0].qty == -7 and lines[0].unit_value == 1.9


def test_bad_rows_become_issues_not_crashes(tmp_path):
    path = write(tmp_path, "c.csv", "sku,location,counted_qty,uom\n"
                 "1,A,5,EA\n,A,3,EA\n2,A,abc,EA\n")
    lines, issues = ingest.read_lines(path, ingest.load_mapping("count"), "count")
    assert len(lines) == 1
    assert [(i.row, i.code) for i in issues] == [(3, "MISSING_KEY"), (4, "BAD_QTY")]


def test_missing_required_column_gives_helpful_error(tmp_path):
    path = write(tmp_path, "x.csv", "item,place,amount\n1,A,5\n")
    with pytest.raises(ValueError, match="missing required column"):
        ingest.read_lines(path, ingest.load_mapping("canonical"), "system")


def test_semicolon_delimited_files_are_detected(tmp_path):
    path = write(tmp_path, "semi.csv", "sku;location;qty;uom\n1;A;5;EA\n2;A;6;EA\n")
    lines, _ = ingest.read_lines(path, ingest.load_mapping("canonical"), "system")
    assert [l.qty for l in lines] == [5, 6]


def test_mapping_override_file(tmp_path):
    override = write(tmp_path, "m.json", json.dumps({"qty": "on_hand"}))
    mapping = ingest.load_mapping("canonical", override)
    assert mapping["qty"] == "on_hand"
    with pytest.raises(ValueError):
        ingest.load_mapping("canonical", write(tmp_path, "bad.json", json.dumps({"nope": "x"})))


def test_uom_conversion_and_unresolved():
    counts = [StockLine("1", "A", 3, "CS"), StockLine("2", "A", 2, "CS"), StockLine("3", "A", 5, "EA")]
    system_uom = {("1", "A"): "EA", ("2", "A"): "EA", ("3", "A"): "EA"}
    converted, unresolved = ingest.convert_count_uom(counts, system_uom, {"1": {"CS": 12}})
    assert {l.sku: l.qty for l in converted} == {"1": 36, "3": 5}
    assert [(l.sku, target) for l, target in unresolved] == [("2", "EA")]
