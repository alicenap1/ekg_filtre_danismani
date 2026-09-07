"""Grup ayrımlı gerçek morfoloji + NSTDB gürültüsü ile kazanç modeli.

--indir yalnızca sabit listeli PhysioNet dosyalarını indirir ve hash doğrular.
Varsayılan çalışma, önce eğitim/doğrulama ile model seçer; ayrılmış test
sonuçlarını ancak seçimden sonra hesaplar. Teste göre model ayarı yapmaz.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = ROOT / "inceleme/veri/physionet"
OUT = ROOT / "ciktilar/yeniden_egitim"
GROUPS = {
    "egitim": ["100", "101", "103", "105", "106", "108", "109", "111", "112", "113", "115", "116"],
    "dogrulama": ["117", "121", "122"],
    "test": ["203", "205", "207"],
}
SEED = 20260907
DATA_SCHEMA = 3


def indir():
    tasks = []
    records = sorted({r for records in GROUPS.values() for r in records} | {"118", "119"})
    files_by_dataset = {
        "mitdb": [f"{r}.{ext}" for r in records for ext in ("hea", "dat", "atr")],
        "nstdb": [f"{r}.{ext}" for r in ("bw", "ma", "em") for ext in ("hea", "dat")]
            + [f"{r}e{s}.{ext}" for r in ("118", "119") for s in ("24", "18", "12", "06", "00", "_6") for ext in ("hea", "dat", "atr")],
    }
    for dataset, files in files_by_dataset.items():
        target = DATA / dataset
        target.mkdir(parents=True, exist_ok=True)
        base = f"https://physionet.org/files/{dataset}/1.0.0/"
        with urllib.request.urlopen(base + "SHA256SUMS.txt", timeout=60) as r:
            checksum_text = r.read().decode()
        sums = {s.split()[1].lstrip("*./"): s.split()[0] for s in checksum_text.splitlines() if len(s.split()) == 2}
        tasks.extend((target, base, name, sums[name]) for name in files)
    def al(task):
        target, base, name, checksum = task
        path = target / name
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
            with urllib.request.urlopen(base + name, timeout=90) as r:
                payload = r.read()
            if hashlib.sha256(payload).hexdigest() != checksum:
                raise ValueError(f"Hash uyuşmazlığı: {name}")
            path.write_bytes(payload)
        return {"name": str(path.relative_to(DATA)), "url": base + name, "sha256": checksum, "bytes": path.stat().st_size}
    results = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for item in pool.map(al, tasks):
            results.append(item)
            print("Doğrulandı:", item["name"], flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "veri_manifest.json").write_text(json.dumps({"groups": GROUPS, "files": results,
        "license": "Open Data Commons Attribution License v1.0",
        "sources": [f"https://physionet.org/content/{dataset}/1.0.0/" for dataset in files_by_dataset]}, indent=2))


def veri_uret(gruplar=GROUPS):
    import numpy as np
    import pandas as pd
    import wfdb
    from scipy.signal import resample_poly
    from math import gcd
    from danisman.sinyal.kayit import Kayit
    from danisman.veri_seti import ornek_olustur
    noises = {name: wfdb.rdrecord(str(DATA / "nstdb" / name)).p_signal[:, 0] for name in ("bw", "ma", "em")}
    rows = []
    for split_i, (split, records) in enumerate(gruplar.items()):
        # Noise source time ranges are disjoint across groups as well.
        # NSTDB eklerinin eğitim blokları 300–900, doğrulama blokları
        # 1020–1620 saniyeleridir; genel karışımlar bunları çaprazlamaz.
        low, high = ((0, 600), (900, 1620), (1620, 1800))[split_i]
        for record in records:
            ecg = wfdb.rdrecord(str(DATA / "mitdb" / record))
            channel = ecg.sig_name.index("MLII") if "MLII" in ecg.sig_name else 0
            kaynak_fs = int(ecg.fs)
            assert kaynak_fs == 360
            rng = np.random.default_rng(np.random.SeedSequence([SEED, int(record)]))
            for start, fs in zip((30, 90, 150, 210, 270, 330), (125, 250, 360, 500, 250, 360)):
                up, down = fs // gcd(fs, kaynak_fs), kaynak_fs // gcd(fs, kaynak_fs)
                source = ecg.p_signal[start * kaynak_fs:(start + 10) * kaynak_fs, channel]
                clean = resample_poly(source, up, down)
                # Özgün morfoloji korunur: referansa ön filtre uygulanmaz.
                clean -= np.median(clean)
                n = len(clean)
                power = float(np.mean(clean ** 2))
                for kind in ("clean", "bw", "ma", "em", "mixed", "mains"):
                    noise_start = int(rng.integers(low * kaynak_fs, (high - 10) * kaynak_fs))
                    if kind == "clean":
                        noise = np.zeros(n)
                    elif kind == "mains":
                        time = np.arange(n) / fs
                        freq = rng.choice([50., 60.]) + rng.uniform(-.2, .2)
                        noise = np.sin(2 * np.pi * freq * time + rng.uniform(0, 6.28))
                        noise += .15 * np.sin(4 * np.pi * freq * time)
                    else:
                        names = ("bw", "ma", "em") if kind == "mixed" else (kind,)
                        parts = [resample_poly(noises[name][noise_start:noise_start+10*kaynak_fs], up, down) for name in names]
                        noise = sum((p - np.mean(p)) / max(np.std(p), 1e-12) for p in parts)
                    for snr in ([None] if kind == "clean" else [0, 6, 12, 18, 24, 36]):
                        if snr is None:
                            observed = clean.copy()
                        else:
                            scaled = (noise - np.mean(noise)) / max(np.std(noise), 1e-12)
                            observed = clean + scaled * np.sqrt(power / 10 ** (snr / 10))
                        row = ornek_olustur(Kayit(sinyal=observed, fs=fs, temiz=clean))
                        row.update({"grup": record, "bolum": split, "baslangic_s": start,
                                    "gurultu_turu": kind, "eklenen_snr": snr, "gurultu_baslangici": noise_start})
                        rows.append(row)
            print("Özellik/skor üretildi:", split, record, flush=True)
    return pd.DataFrame(rows)


def nstdb_ekle():
    """118 erken bloklar eğitim; 119 geç bloklar doğrulama.

    Önceki incelemede görülmüş kayıtlar geliştirme verisidir. Aynı temel
    EKG kaydı ve aynı zaman blokları eğitim/doğrulamada paylaşılmaz.
    """
    import numpy as np
    import pandas as pd
    import wfdb
    from danisman.sinyal.kayit import Kayit
    from danisman.veri_seti import ornek_olustur
    rows = []
    for record, split, starts in (("118", "egitim", range(300, 781, 240)),
                                  ("119", "dogrulama", range(1020, 1501, 240))):
        clean = wfdb.rdrecord(str(DATA / "mitdb" / record)).p_signal[:, 0]
        for suffix, level in (("24",24),("18",18),("12",12),("06",6),("00",0),("_6",-6)):
            signal = wfdb.rdrecord(str(DATA / "nstdb" / f"{record}e{suffix}")).p_signal[:, 0]
            for block in starts:
                for offset in (5, 25, 45, 65, 85, 105):
                    start = block + offset
                    a, b = start * 360, (start + 10) * 360
                    row = ornek_olustur(Kayit(sinyal=signal[a:b], fs=360, temiz=clean[a:b]))
                    row.update({"grup": record, "bolum": split, "baslangic_s": start,
                                "gurultu_turu": "nstdb", "eklenen_snr": level, "gurultu_baslangici": start * 360})
                    rows.append(row)
        print("Resmî stres örnekleri:", record, split, flush=True)
    return pd.DataFrame(rows)


def main():
    import numpy as np
    import pandas as pd
    from sklearn.ensemble import RandomForestRegressor
    from danisman.model.kazanc import KazancModeli, ormani_aktar, dagitim_degerlendir
    from danisman.model.egitim import modeli_egit, model_kaydet
    from danisman.model.kalibrasyon import kalibrasyon_olustur
    from danisman.ozellikler import OZELLIK_ADLARI, ozellik_vektoru
    from danisman.filtreler import YONTEM_SOZLUGU
    from danisman.tavsiye import FiltreDanismani
    from danisman.veri_seti import veri_seti_uret

    OUT.mkdir(parents=True, exist_ok=True)
    cache = OUT / f"egitim_verisi_v{DATA_SCHEMA}.csv"
    if cache.exists():
        data = pd.read_csv(cache)
    else:
        data = pd.concat([veri_uret(), nstdb_ekle()], ignore_index=True)
    if not cache.exists():
        data.to_csv(cache, index=False)
    methods = [name for name, m in YONTEM_SOZLUGU.items() if not m.referans_gerekir]
    quality_cols = ["kalite_" + name for name in methods]
    train = data[data.bolum == "egitim"]
    val = data[data.bolum == "dogrulama"]
    test = data[data.bolum == "test"]
    for split, records in GROUPS.items():
        expected = set(records) | ({"118"} if split == "egitim" else {"119"} if split == "dogrulama" else set())
        frame = data[data.bolum == split]
        if set(frame.grup.astype(str)) != expected or len(frame) != len(records) * 186 + (108 if split != "test" else 0):
            raise ValueError("Önbellek grup/satır şeması uyumsuz; önbelleği yeniden üretin.")
    for a, b in ((train, val), (train, test), (val, test)):
        assert not set(a.grup) & set(b.grup)
    X = train[list(OZELLIK_ADLARI)].to_numpy()
    Y = train[quality_cols].to_numpy() - train[["kalite_filtresiz"]].to_numpy()
    Y = np.clip(Y, -40, 40)
    val_x = val[list(OZELLIK_ADLARI)].to_numpy()
    def evaluate(frame, predictions):
        scores = frame[quality_cols].to_numpy()
        index = np.array([methods.index(p) for p in predictions])
        chosen = scores[np.arange(len(frame)), index]
        regret = scores.max(axis=1) - chosen
        gain = chosen - frame.kalite_filtresiz.to_numpy()
        clean_mask = frame.gurultu_turu.to_numpy() == "clean"
        return {"n": len(frame), "ortalama_pismanlik_db": float(regret.mean()),
                "p95_pismanlik_db": float(np.percentile(regret, 95)),
                "pratik_isabet": float(np.mean(regret <= .5)),
                "hamdan_kotulesme_orani": float(np.mean(gain < -.5)),
                "temizde_filtresiz_orani": float(np.mean(np.array(predictions)[clean_mask] == "filtresiz")) if np.any(clean_mask) else None,
                "secimler": {str(p): int(sum(np.array(predictions) == p)) for p in set(predictions)}}
    candidates = []
    best = None
    for depth, leaf, stress_weight in ((12, 5, 3), (16, 5, 3), (12, 5, 8), (16, 5, 8)):
        forest = RandomForestRegressor(n_estimators=48, max_depth=depth, min_samples_leaf=leaf,
                                       max_features=.8, n_jobs=2, random_state=SEED)
        forest.fit(X, Y, sample_weight=np.where(train.gurultu_turu == "nstdb", stress_weight, 1.))
        exported = ormani_aktar(forest, methods, {})
        runtime = KazancModeli(exported)
        # JSON çıkarımı ile sklearn'in sonuçları aynı olmalı.
        ref = forest.predict(val_x[:10])
        actual = np.array([[runtime.skorlar(x)[m] for m in methods] for x in val_x[:10]])
        np.testing.assert_allclose(ref, actual, rtol=1e-6, atol=1e-6)
        predictions = [runtime.tahmin(x, methods)[0] for x in val_x]
        result = evaluate(val, predictions)
        stress_mask = val.gurultu_turu.to_numpy() == "nstdb"
        stress = evaluate(val[stress_mask], np.array(predictions)[stress_mask])
        general = evaluate(val[~stress_mask], np.array(predictions)[~stress_mask])
        result.update({"depth": depth, "leaf": leaf, "stress_weight": stress_weight,
                       "stres_pismanlik_db": stress["ortalama_pismanlik_db"],
                       "genel_pismanlik_db": general["ortalama_pismanlik_db"]})
        candidates.append(result)
        # Seçim yalnızca doğrulama: hamdan bozulma oranını da cezalandır.
        criterion = .5 * (stress["ortalama_pismanlik_db"] + general["ortalama_pismanlik_db"]) + 2 * result["hamdan_kotulesme_orani"]
        if best is None or criterion < best[0]:
            best = (criterion, exported, runtime, result)
        print("Doğrulama:", result, flush=True)

    exported, runtime, selected = best[1:]
    # Hiperparametre seçimi bitti: ayrılmış test ilk kez burada puanlanır.
    test_x = test[list(OZELLIK_ADLARI)].to_numpy()
    test_predictions = [runtime.tahmin(x, methods)[0] for x in test_x]
    test_result = evaluate(test, test_predictions)
    old = FiltreDanismani.yukle(ROOT / "ciktilar/onceki_model/model.json")
    from danisman.model.kalibrasyon import kalibrasyonlu_tahmin
    old_predictions = [kalibrasyonlu_tahmin(old.agac, old.kalibrasyon, x, methods) for x in test_x]
    old_result = evaluate(test, old_predictions)
    baselines = {m: evaluate(test, [m] * len(test)) for m in ("filtresiz", "medyan_taban_cizgisi", "bant_gecirgen")}
    metadata = {"surum": "2026-09-07-v3", "tohum": SEED,
                "groups": {k: sorted(data[data.bolum == k].grup.astype(str).unique().tolist()) for k in GROUPS},
                "egitim_n": len(train), "dogrulama_n": len(val), "test_n": len(test),
                "gurultu_zaman_ayrimi_s": {"egitim": [0, 900], "dogrulama": [900, 1620], "test": [1620, 1800]},
                "kaynak": "MIT-BIH özgün morfoloji + kontrollü NSTDB gürültüsü; yarı sentetik değerlendirme",
                "fs_secenekleri": [125, 250, 360, 500],
                "sinir": "360 Hz kaynaklardan 125/250/360/500 Hz'e örneklenen referanssız kesitler; klinik doğrulama değildir.",
                "dogrulama_adaylari": candidates, "secilen": selected,
                "test": test_result, "onceki_test": old_result, "sabit_test": baselines}
    metadata["dagitim"] = dagitim_degerlendir(metadata)
    metadata["veri_onbellegi_sha256"] = hashlib.sha256(cache.read_bytes()).hexdigest()
    exported["ustveri"] = metadata
    temporary = ROOT / "ciktilar/kazanc_modeli.tmp"
    temporary.write_text(json.dumps(exported, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    temporary.replace(ROOT / "ciktilar/kazanc_modeli.json")
    (OUT / "sonuc.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2, allow_nan=False))
    print("AYRILMIŞ TEST:", json.dumps(metadata, ensure_ascii=False), flush=True)

    # Değişen spektrum hesabı için referanslı yol ve ortam ağacı da yenilenir.
    synthetic = veri_seti_uret(gerceklem_sayisi=40, tohum=SEED)
    tree = modeli_egit(synthetic, maks_derinlik=2)
    model_kaydet(ROOT / "ciktilar/model.json", tree,
                 {"surum": "2026-09-07-v3", "oznitelik_surumu": 2, "kayit_sayisi": len(synthetic)},
                 kalibrasyon_olustur(tree, synthetic))
    environment = modeli_egit(synthetic, hedef_sutun="ortam", maks_derinlik=8)
    model_kaydet(ROOT / "ciktilar/ortam_modeli.json", environment,
                 {"surum": "2026-09-07-v3", "oznitelik_surumu": 2, "kayit_sayisi": len(synthetic)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--indir", action="store_true")
    args = parser.parse_args()
    indir() if args.indir else main()
