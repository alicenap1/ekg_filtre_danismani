"""Mevcut modeli değiştirmeden resmi NSTDB kayıtlarında sınar.

python inceleme/physionet_dogrula.py --indir
PYTHONPATH=/tmp/ekg-review-deps python inceleme/physionet_dogrula.py

İkinci komut numpy, scipy, pandas ve wfdb gerektirir. İndirme için yalnızca
Python standart kütüphanesi gerekir. Test, iki kaynak kaydın MLII kanalındaki
aynı zaman pencerelerinden türetilen altı gürültü düzeyini kullanır;
pencereler/hastalar bağımsız gözlemler gibi yorumlanmamalıdır.
"""

import argparse
import hashlib
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = ROOT / "inceleme" / "veri" / "physionet"
OUT = ROOT / "inceleme" / "sonuclar"
LEVELS = {"24": 24, "18": 18, "12": 12, "06": 6, "00": 0, "_6": -6}


def download():
    sources = {
        "mitdb": [f"{r}.{ext}" for r in ("118", "119")
                  for ext in ("hea", "dat", "atr")],
        "nstdb": [f"{r}e{s}.{ext}" for r in ("118", "119")
                  for s in LEVELS for ext in ("hea", "dat", "atr")]
                  + [f"{r}.{ext}" for r in ("bw", "ma", "em")
                     for ext in ("hea", "dat")],
    }
    manifest = []
    for db, files in sources.items():
        directory = DATA / db
        directory.mkdir(parents=True, exist_ok=True)
        base = f"https://physionet.org/files/{db}/1.0.0/"
        with urllib.request.urlopen(base + "SHA256SUMS.txt", timeout=60) as response:
            sums_text = response.read().decode()
        (directory / "SHA256SUMS.txt").write_text(sums_text)
        sums = {line.split()[1].lstrip("*./"): line.split()[0]
                for line in sums_text.splitlines() if len(line.split()) == 2}

        def fetch(filename):
            path = directory / filename
            expected = sums[filename]
            if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                with urllib.request.urlopen(base + filename, timeout=90) as response:
                    payload = response.read()
                if hashlib.sha256(payload).hexdigest() != expected:
                    raise ValueError(f"SHA256 uyuşmuyor: {db}/{filename}")
                path.write_bytes(payload)
            return {"database": db, "version": "1.0.0", "file": filename,
                    "url": base + filename, "sha256": expected,
                    "bytes": path.stat().st_size}

        with ThreadPoolExecutor(max_workers=4) as executor:
            for entry in executor.map(fetch, files):
                manifest.append(entry)
                print(f"Doğrulandı: {db}/{entry['file']}", flush=True)
    (DATA / "manifest.json").write_text(json.dumps({
        "license": "Open Data Commons Attribution License v1.0",
        "sources": ["https://physionet.org/content/mitdb/1.0.0/",
                    "https://physionet.org/content/nstdb/1.0.0/"],
        "files": manifest,
    }, ensure_ascii=False, indent=2))
    print(f"{len(manifest)} dosya, {sum(e['bytes'] for e in manifest):,} bayt", flush=True)


def main():
    import numpy as np
    import wfdb
    from danisman.tavsiye import FiltreDanismani, kayit_olustur
    from danisman.veri_seti import kaydi_degerlendir
    from danisman.sinyal.kayit import Kayit
    from danisman.tepe_bulma import r_tepeleri_bul
    from danisman.filtreler import yontem_getir

    OUT.mkdir(parents=True, exist_ok=True)
    advisor = FiltreDanismani.yukle(ROOT / "ciktilar/model.json", ROOT / "ciktilar/ortam_modeli.json")
    rows = []
    controls = []
    # İlk 5 dakika temizdir. İlk altı gürültülü 120 sn bloktan dörder adet
    # 10 sn pencere; blok başından 5 sn uzak, adım 30 sn. Toplam 288 pencere.
    starts = [start + offset for start in range(300, 1501, 240)
              for offset in (5, 35, 65, 95)]
    beat_symbols = set("NLRBAaJSVrFejnEQ/?f")

    def beat_counts(reference, detected, tolerance):
        used = set()
        hits = 0
        for actual in reference:
            candidates = [(abs(int(actual) - int(v)), i) for i, v in enumerate(detected)
                          if i not in used and abs(int(actual) - int(v)) <= tolerance]
            if candidates:
                _, i = min(candidates)
                used.add(i)
                hits += 1
        return [hits, len(detected) - hits, len(reference) - hits]

    for record in ("118", "119"):
        clean = wfdb.rdrecord(str(DATA / "mitdb" / record))
        ann = wfdb.rdann(str(DATA / "mitdb" / record), "atr")
        channel = clean.sig_name.index("MLII")
        fs = clean.fs
        beats = ann.sample[np.array([s in beat_symbols for s in ann.symbol])]
        for suffix, nominal_snr in LEVELS.items():
            noisy = wfdb.rdrecord(str(DATA / "nstdb" / f"{record}e{suffix}"))
            nc = noisy.sig_name.index("MLII")
            assert noisy.fs == fs and noisy.sig_len == clean.sig_len
            delta = noisy.p_signal[:int(60 * fs), nc] - clean.p_signal[:int(60 * fs), channel]
            control = {"record": f"{record}e{suffix}", "dc_offset_mv": float(np.median(delta)),
                       "max_residual_after_dc_mv": float(np.max(np.abs(delta - np.median(delta))))}
            assert control["max_residual_after_dc_mv"] < 1e-10, "Temiz kontrol bölümü eşleşmiyor"
            controls.append(control)
            # Resampling, ön filtreleme, genlik normalizasyonu uygulanmaz.
            for start_s in starts:
                a, b = int(start_s * fs), int((start_s + 10) * fs)
                truth, signal = clean.p_signal[a:b, channel], noisy.p_signal[a:b, nc]
                sample = Kayit(sinyal=signal, fs=fs, temiz=truth)
                advice = advisor.tavsiye_et(kayit_olustur(signal, fs))
                scores = kaydi_degerlendir(sample)
                best = max(scores, key=lambda name: scores[name]["kalite_db"])
                quality = scores[advice.yontem_adi]["kalite_db"]
                filtered = yontem_getir(advice.yontem_adi).uygula(sample)
                # QRS değerlendirmesinde iki uçtan 0.5 sn hariç tutulur;
                # bu, projenin kalite skoru penceresinden ayrı bir ölçüttür.
                lo, hi = int(.5 * fs), int(9.5 * fs)
                expected = beats[(beats >= a + lo) & (beats < a + hi)] - a
                counts = {}
                for label, trace in (("ham", signal), ("filtreli", filtered)):
                    detected = r_tepeleri_bul(trace, fs)
                    detected = detected[(detected >= lo) & (detected < hi)]
                    counts[label] = beat_counts(expected, detected, int(.15 * fs))
                rows.append({
                    "record": record, "nominal_snr_db": nominal_snr, "start_s": start_s,
                    "selected": advice.yontem_adi, "oracle": best,
                    "environment": advice.ortam_tahmini, "environment_leaf_frequency": advice.ortam_guveni,
                    "regret_db": scores[best]["kalite_db"] - quality,
                    "gain_over_raw_db": quality - scores["filtresiz"]["kalite_db"],
                    "qrs_counts": counts,
                    "scores": scores,
                })
            print(f"Sınandı: {record} / {nominal_snr} dB", flush=True)

    def summarize(subset):
        regret = np.array([r["regret_db"] for r in subset])
        gain = np.array([r["gain_over_raw_db"] for r in subset])
        summary = {"windows": len(subset), "mean_regret_db": float(regret.mean()),
                   "median_regret_db": float(np.median(regret)), "p95_regret_db": float(np.percentile(regret, 95)),
                   "practical_accuracy": float(np.mean(regret <= .5)),
                   "regret_over_1db_rate": float(np.mean(regret > 1)),
                   "mean_gain_over_raw_db": float(gain.mean()),
                   "worse_than_raw_rate": float(np.mean(gain < -.5)),
                   "selected_counts": {n: sum(r["selected"] == n for r in subset)
                                       for n in sorted({r["selected"] for r in subset})}}
        summary["fixed_baselines"] = {}
        for name in ("filtresiz", "bant_gecirgen", "bant_gecirgen_notch", "medyan_taban_cizgisi", "medyan_notch"):
            values = [r["scores"][r["oracle"]]["kalite_db"] - r["scores"][name]["kalite_db"] for r in subset]
            summary["fixed_baselines"][name] = float(np.mean(values))
        for label in ("ham", "filtreli"):
            tp, fp, fn = np.sum([r["qrs_counts"][label] for r in subset], axis=0)
            summary[f"qrs_{label}_f1"] = float(2 * tp / max(2 * tp + fp + fn, 1))
        return summary

    result = {
        "protocol": {"source_records": ["118", "119"], "lead": "MLII", "fs": 360,
                     "seconds_per_window": 10, "window_starts_s": starts,
                     "reference": "Original MIT-BIH signal, no prefilter or amplitude scaling",
                     "snr_label": "Official NSTDB level, not measured local-window SNR",
                     "quality": "Project SNR - 20 * relative R amplitude error",
                     "qrs": "Project detector vs MIT-BIH beat annotations, +/-150ms, 0.5s edge exclusion",
                     "limitations": "Two source records; correlated repeated noise levels; electrode-motion stress only; exploratory external test, not clinical validation"},
        "model_sha256": hashlib.sha256((ROOT / "ciktilar/model.json").read_bytes()).hexdigest(),
        "runtime": {"python": sys.version.split()[0], "numpy": np.__version__, "wfdb": wfdb.__version__},
        "all": summarize(rows),
        "by_snr": {str(level): summarize([r for r in rows if r["nominal_snr_db"] == level])
                   for level in LEVELS.values()},
        "by_record": {record: summarize([r for r in rows if r["record"] == record]) for record in ("118", "119")},
    }
    (OUT / "nstdb_ozet.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    (OUT / "nstdb_pencereler.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2, allow_nan=False))
    (OUT / "eslesme_kontrolu.json").write_text(json.dumps(controls, ensure_ascii=False, indent=2, allow_nan=False))
    print(json.dumps(result["all"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--indir", action="store_true")
    args = parser.parse_args()
    download() if args.indir else main()
