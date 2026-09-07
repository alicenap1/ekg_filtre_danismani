"""Yerel API için sentetik verili inceleme senaryoları; uygulamayı değiştirmez."""
import io
import json
from pathlib import Path
import sys

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from danisman.sinyal.ekg_kaynak import sentetik_ekg


def csv(array):
    buffer = io.StringIO()
    np.savetxt(buffer, array, delimiter=",")
    return buffer.getvalue()


def main():
    x = sentetik_ekg(np.arange(2500) / 250, 72)
    cases = [
        ("normal", csv(x), 250, False),
        ("header", "ecg\n" + csv(x), 250, False),
        ("time_first", csv(np.column_stack([np.arange(len(x)) / 250, x])), 250, False),
        ("zero_fs", csv(x), 0, False),
        ("flatline", csv(np.zeros(2500)), 250, False),
        ("one_sample", "1\n", 250, False),
        ("missing_reference", csv(x), 250, True),
        ("nan", "NaN\n" + csv(x[1:]), 250, False),
    ]
    rows = []
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=15, trust_env=False) as client:
        for name, body, fs, ref in cases:
            response = client.post("/api/tavsiye",
                files={"file": ("ecg.csv", body, "text/csv")},
                data={"fs": fs, "referans_var": str(ref).lower()})
            try:
                result = response.json()
            except ValueError:
                result = {"detail": response.text}
            advice = result.get("tavsiye", {})
            row = {"case": name, "status": response.status_code,
                   "detail": result.get("detail"), "selected": advice.get("yontem_adi"),
                   "environment": advice.get("ortam_tahmini"),
                   "environment_confidence": advice.get("ortam_guveni"),
                   "response_keys": list(result)}
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)
    out = ROOT / "inceleme/sonuclar"
    out.mkdir(parents=True, exist_ok=True)
    (out / "api_sinamalari.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
