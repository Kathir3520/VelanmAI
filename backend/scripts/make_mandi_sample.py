"""Generate SAMPLE mandi prices in Agmarknet format (clearly labelled sample).
Run: .venv/bin/python -m backend.scripts.make_mandi_sample   then   .venv/bin/python -m backend.scripts.import_all

Each crop's price starts near a published price and then moves a little each day (random walk, ±4 % per market).
The daily numbers are NOT real market prices — the app shows "Sample data" everywhere.
Starting prices (Rs/quintal):
  - MSP: Agriculture Ministry, "Minimum Support Price (Marketing Season-wise)", as on 30.09.2026
    https://desagri.gov.in/wp-content/uploads/2026/11/MSP-Statement_English.pdf  (kharif KMS 2026-27; wheat, gram RMS 2026-27)
  - Kodo millet, cowpea (no MSP): average across reporting mandis, MandiPulse, 17-18 Dec 2026 (https://mandipulse.com)
Crops with no published price (foxtail millet, little millet, horsegram, field bean) get no rows: the app says
"Price not available yet" instead of inventing one.
"""
import csv, random
from datetime import date, timedelta
from backend.app.config import settings

MARKETS = [("Thanjavur", "Thanjavur"), ("Kumbakonam", "Thanjavur"), ("Pattukkottai", "Thanjavur"),
           ("Tirunelveli", "Tirunelveli"), ("Ambasamudram", "Tirunelveli")]
# (Agmarknet-style commodity name, variety, starting modal Rs/quintal, where the start comes from)
COMMODITIES = [
    ("Paddy", "Common", 2441, "MSP KMS 2026-27"),
    ("Maize", "Yellow", 2410, "MSP KMS 2026-27"),
    ("Ragi", "Local", 5205, "MSP KMS 2026-27"),
    ("Red Gram", "Arhar", 8450, "MSP KMS 2026-27 (Tur)"),
    ("Black Gram", "Other", 8200, "MSP KMS 2026-27 (Urad)"),
    ("Green Gram", "Moong", 8780, "MSP KMS 2026-27 (Moong)"),
    ("Groundnut", "Pods", 7517, "MSP KMS 2026-27"),
    ("Soybean", "Yellow", 5708, "MSP KMS 2026-27"),
    ("Wheat", "Other", 2585, "MSP RMS 2026-27"),
    ("Bengal Gram", "Desi", 5875, "MSP RMS 2026-27 (Gram)"),
    ("Kodo Millet", "Varagu", 2550, "MandiPulse average, 18 Dec 2026"),
    ("Cowpea", "Lobia", 4180, "MandiPulse average, 17 Dec 2026"),
]


def main(days=14, seed=7):
    random.seed(seed)
    end = date.today()
    out = settings.data_dir / "sample" / "mandi_sample.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "market", "district", "commodity", "variety", "min_price", "max_price", "modal_price"])
        for com, var, base, _src in COMMODITIES:
            for m, dist in MARKETS:
                price = base * (1 + random.uniform(-0.04, 0.04))
                trend = random.choice([-1, 1]) * base * 0.004
                for d in range(days - 1, -1, -1):
                    price = max(base * 0.8, price + trend + random.uniform(-0.006, 0.006) * base)
                    modal = round(price / 10) * 10
                    w.writerow([(end - timedelta(days=d)).isoformat(), m, dist, com, var,
                                round(modal * 0.93 / 10) * 10, round(modal * 1.06 / 10) * 10, modal])
    print("wrote", out)


if __name__ == "__main__":
    main()
