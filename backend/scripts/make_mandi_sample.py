"""Generate SAMPLE mandi prices in Agmarknet format (clearly labelled sample).
Run: .venv/bin/python -m backend.scripts.make_mandi_sample
"""
import csv, random
from datetime import date, timedelta
from backend.app.config import settings

MARKETS = [("Thanjavur", "Thanjavur"), ("Kumbakonam", "Thanjavur"), ("Pattukkottai", "Thanjavur"),
           ("Tirunelveli", "Tirunelveli"), ("Ambasamudram", "Tirunelveli")]
# Starting modal price (Rs/quintal) per commodity for the random walk — invented sample numbers.
COMMODITIES = [("Paddy", "Common", 2350), ("Black Gram", "Other", 7800), ("Groundnut", "Pods", 6200)]

def main(days=14, seed=7):
    random.seed(seed)
    end = date.today()
    out = settings.data_dir / "sample" / "mandi_sample.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "market", "district", "commodity", "variety", "min_price", "max_price", "modal_price"])
        for com, var, base in COMMODITIES:
            for mi, (m, dist) in enumerate(MARKETS):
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
