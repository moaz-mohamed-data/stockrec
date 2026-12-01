import pytest

from stockrec.parsing import normalize_sku, parse_qty


def test_sku_strips_leading_zeros_for_numeric_codes():
    assert normalize_sku("000000000012345") == "12345"
    assert normalize_sku("0000") == "0"


def test_sku_keeps_zeros_when_code_has_letters():
    assert normalize_sku(" 0a1 ") == "0A1"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("12", 12.0),
        ("1,234.5", 1234.5),
        ("1.234,5", 1234.5),
        ("12,5", 12.5),
        ("1,234", 1234.0),
        ("5-", -5.0),
        ("-5", -5.0),
        (" 7 ", 7.0),
        ("1.234.567", 1234567.0),
    ],
)
def test_parse_qty(raw, expected):
    assert parse_qty(raw) == expected


@pytest.mark.parametrize("raw", ["", "abc", "1,2,3x"])
def test_parse_qty_rejects_garbage(raw):
    with pytest.raises(ValueError):
        parse_qty(raw)
