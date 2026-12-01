"""Generate a small SYNTHETIC dataset for trying stockrec.

Nothing here comes from a real company. The numbers are random (fixed seed)
and the differences between "system" and "count" are injected on purpose so
each reconciliation rule has something to find. Run:

    python scripts/make_sample_data.py
"""

import csv
import json
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "sample_data"
random.seed(42)

ITEMS = [
    ("Rice 1kg", 1.9), ("Sugar 1kg", 1.4), ("Cooking oil 1.5L", 4.8), ("Pasta 500g", 0.9),
    ("Tea bags 100pk", 2.7), ("Detergent 3kg", 9.5), ("Shampoo 400ml", 3.6), ("Tomato paste 200g", 0.7),
    ("Mineral water 1.5L", 0.4), ("Biscuits 150g", 0.6), ("Coffee 200g", 5.9), ("Milk UHT 1L", 1.1),
    ("Toilet paper 12pk", 4.2), ("Dish soap 750ml", 1.8), ("Canned tuna 160g", 1.3),
    ("Olive oil 500ml", 6.4), ("Flour 1kg", 0.8), ("Salt 1kg", 0.3), ("Honey 350g", 4.1), ("Jam 370g", 1.7),
]
LOCATIONS = ["0001", "0002"]


def main() -> None:
    OUT.mkdir(exist_ok=True)
    system, counts = [], []
    for i, (name, price) in enumerate(ITEMS, start=1):
        matnr = f"{100000 + i * 37:018d}"  # SAP pads material numbers to 18 digits
        for loc in LOCATIONS:
            qty = random.randint(20, 400)
            system.append([matnr, loc, str(qty), "EA", name, f"{price:.2f}"])
            counts.append([matnr.lstrip("0"), loc, str(qty), "EA", name, ""])

    # Inject differences so every rule has something to detect.
    counts[0][2] = str(int(counts[0][2]) - 12)           # small shortage
    counts[5][2] = str(int(counts[5][2]) - 70)           # large shortage
    counts[9][2] = str(int(counts[9][2]) + 25)           # overage
    counts.pop(14)                                       # item never counted
    counts.append(["999999", "0001", "14", "EA", "Unlisted gift set", ""])  # not in system
    system[20][2] = "7-"                                 # SAP negative stock, trailing minus
    dup = list(counts[3]); counts.append(dup)            # shelf counted twice
    system[12][2] = "36"
    counts[12][3] = "CS"; counts[12][2] = "3"            # counted as 3 cases of 12; system holds 36 units
    counts.append(["abc", "0001", "n/a", "EA", "Broken row", ""])  # unreadable quantity

    with open(OUT / "system_stock_sap.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["MATNR", "LGORT", "LABST", "MEINS", "MAKTX", "VERPR"])
        w.writerows(system)
    with open(OUT / "counts.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sku", "location", "counted_qty", "uom", "description", "unit_value"])
        w.writerows(counts)
    matnr_case = counts[12][0]
    (OUT / "uom_table.json").write_text(json.dumps({matnr_case: {"CS": 12}}, indent=2) + "\n")
    print(f"wrote {len(system)} system rows and {len(counts)} count rows to {OUT}")


if __name__ == "__main__":
    main()
