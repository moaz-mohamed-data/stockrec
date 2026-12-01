from stockrec.models import StockLine
from stockrec.rules import Tolerances, aggregate, reconcile


def line(sku, qty, loc="A1", uom="EA", value=None, row=2):
    return StockLine(sku, loc, qty, uom, unit_value=value, source_row=row)


def codes(findings):
    return {(f.sku, f.code) for f in findings}


def test_matching_quantities_produce_no_findings():
    assert reconcile([line("1", 10)], [line("1", 10)]) == []


def test_shortage_and_overage():
    f = reconcile([line("1", 10), line("2", 5)], [line("1", 7), line("2", 8)])
    assert codes(f) == {("1", "SHORTAGE"), ("2", "OVERAGE")}
    short = next(x for x in f if x.sku == "1")
    assert short.variance == -3 and round(short.variance_pct, 1) == -30.0


def test_tolerance_hides_small_differences():
    f = reconcile([line("1", 100)], [line("1", 99)], Tolerances(abs_units=1))
    assert f == []
    f = reconcile([line("1", 100)], [line("1", 98)], Tolerances(pct=1))
    assert codes(f) == {("1", "SHORTAGE")}


def test_not_counted_and_unexpected():
    f = reconcile([line("1", 4)], [line("2", 3)])
    assert codes(f) == {("1", "NOT_COUNTED"), ("2", "UNEXPECTED_ITEM")}


def test_negative_system_stock_is_high_severity():
    f = reconcile([line("1", -2)], [line("1", 5)])
    assert f[0].code == "NEGATIVE_SYSTEM_STOCK" and f[0].severity == "high"


def test_duplicate_rows_are_summed_and_noted():
    f = reconcile([line("1", 5, row=2), line("1", 5, row=3)], [line("1", 7)])
    assert f[0].system_qty == 10 and any("2 system rows summed" in n for n in f[0].notes)


def test_value_impact_drives_severity():
    f = reconcile([line("1", 100, value=10.0)], [line("1", 40, value=10.0)], Tolerances(high_value=500))
    assert f[0].value_impact == -600.0 and f[0].severity == "high"
    f = reconcile([line("1", 1000, value=0.1)], [line("1", 990, value=0.1)])
    assert f[0].severity == "low"


def test_zero_system_quantity_has_no_percentage():
    f = reconcile([line("1", 0)], [line("1", 3)])
    assert f[0].code == "OVERAGE" and f[0].variance_pct is None


def test_same_sku_in_two_locations_is_kept_separate():
    f = reconcile([line("1", 5, "A1"), line("1", 5, "B2")], [line("1", 5, "A1"), line("1", 2, "B2")])
    assert [(x.location, x.code) for x in f] == [("B2", "SHORTAGE")]


def test_uom_mismatch_reported_not_guessed():
    f = reconcile([line("1", 24)], [], uom_mismatches=[(line("1", 2, uom="CS"), "EA")])
    assert f[0].code == "UOM_MISMATCH"


def test_aggregate_row_counts():
    merged, counts = aggregate([line("1", 1), line("1", 2), line("2", 4)])
    assert counts[("1", "A1")] == 2 and merged[("1", "A1")].qty == 3
