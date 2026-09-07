"""CSV önizleme ve kullanıcı tarafından seçilen kanalların okunması."""

import csv
import io

import numpy as np
import pandas as pd

MAKS_DOSYA_BAYT = 8 * 1024 * 1024
MAKS_ORNEK = 300_000
MAKS_SUTUN = 32


def csv_oku(icerik, dosya_adi):
    if not dosya_adi or not dosya_adi.lower().endswith((".csv", ".txt")):
        raise ValueError("CSV veya TXT dosyası seçin.")
    if not icerik:
        raise ValueError("Dosya boş.")
    if len(icerik) > MAKS_DOSYA_BAYT:
        raise ValueError("Dosya en fazla 8 MB olabilir.")
    try:
        metin = icerik.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Dosyayı UTF-8 kodlamasında CSV olarak kaydedin.") from exc
    try:
        ayirac = csv.Sniffer().sniff(metin[:8192], delimiters=",;\t").delimiter
    except csv.Error:
        ayirac = ","
    try:
        ilk_satir = next(csv.reader(io.StringIO(metin), delimiter=ayirac))
        if len(ilk_satir) > MAKS_SUTUN:
            raise ValueError("Dosya en fazla 32 sütun içermeli.")
    except (csv.Error, StopIteration) as exc:
        raise ValueError("CSV satırı okunamadı.") from exc
    try:
        df = pd.read_csv(io.StringIO(metin), sep=ayirac, header=None, dtype=str,
                         nrows=MAKS_ORNEK + 2, keep_default_na=False)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise ValueError("Dosya okunamadı. Satırlardaki sütun sayıları ve ayraç tutarlı olmalı.") from exc
    if len(df) < 2 or not 1 <= df.shape[1] <= MAKS_SUTUN:
        raise ValueError("Dosya en az iki satır ve en fazla 32 sütun içermeli.")

    def baslik_mi(deger):
        # NaN / inf gibi bozuk sayıları başlık sanıp ilk örneği atlamayın.
        if not str(deger).strip():
            return False
        if str(deger).strip().casefold() in ("null", "none", "na", "n/a"):
            return False
        try:
            float(deger)
            return False
        except ValueError:
            return True

    baslik_var = any(baslik_mi(v) for v in df.iloc[0])
    adlar = [str(v).strip() for v in df.iloc[0]] if baslik_var else [f"Sütun {i + 1}" for i in range(df.shape[1])]
    if baslik_var:
        df = df.iloc[1:].reset_index(drop=True)
    if len(df) > MAKS_ORNEK:
        raise ValueError("Dosyada en fazla 300.000 örnek olabilir. Daha kısa bir kesit yükleyin.")
    sayilar = df.apply(pd.to_numeric, errors="coerce")
    return sayilar, adlar, baslik_var


def zaman_fs(degerler):
    t = np.asarray(degerler, dtype=float)
    if not np.all(np.isfinite(t)) or len(t) < 2:
        return None
    dt = np.diff(t)
    medyan = float(np.median(dt))
    if medyan <= 0 or np.any(dt <= 0) or np.max(np.abs(dt - medyan)) > .02 * medyan:
        return None
    fs = 1.0 / medyan
    return fs if np.isfinite(fs) else None


def sutun_onizle(df, adlar, baslik_var):
    sutunlar = []
    zaman_adayi = -1
    ekg_adayi = None
    for i, ad in enumerate(adlar):
        degerler = df.iloc[:, i].to_numpy(dtype=float)
        sonlu = np.isfinite(degerler)
        fs = zaman_fs(degerler)
        zaman_gibi = fs is not None
        if zaman_gibi and zaman_adayi < 0:
            zaman_adayi = i
        if ad.casefold() in ("ekg", "ecg", "mlii", "lead_ii", "signal", "sinyal"):
            ekg_adayi = i
        sutunlar.append({"indeks": i, "ad": ad, "eksik_sayisi": int(np.sum(~sonlu)),
                         "zaman_gibi": zaman_gibi, "fs_tahmini": fs})
    adaylar = [s["indeks"] for s in sutunlar if not s["zaman_gibi"]]
    if ekg_adayi is None and len(adaylar) == 1:
        ekg_adayi = adaylar[0]
    ornekler = [[float(v) if np.isfinite(v) else None for v in satir] for satir in df.head(5).to_numpy()]
    return {"satir_sayisi": len(df), "sutunlar": sutunlar, "ornekler": ornekler,
            "baslik_var": baslik_var, "ekg_adayi": ekg_adayi, "zaman_adayi": zaman_adayi}


def kanallari_sec(df, ekg_sutunu, zaman_sutunu, referans_sutunu, fs):
    if zaman_sutunu < -1 or referans_sutunu < -1:
        raise ValueError("Sütun belirtilmediğinde -1 kullanın; diğer indeksler sıfır veya pozitif olmalı.")
    if ekg_sutunu is None:
        if df.shape[1] != 1:
            raise ValueError("Birden fazla sütun var. Önizlemeden EKG sütununu açıkça seçin.")
        ekg_sutunu = 0
    indeksler = [ekg_sutunu] + [s for s in (zaman_sutunu, referans_sutunu) if s >= 0]
    if len(set(indeksler)) != len(indeksler) or any(s < 0 or s >= df.shape[1] for s in indeksler):
        raise ValueError("EKG, zaman ve referans için farklı ve geçerli sütunlar seçin.")
    if zaman_sutunu >= 0:
        olculen = zaman_fs(df.iloc[:, zaman_sutunu])
        if olculen is None:
            raise ValueError("Zaman sütunu saniye cinsinden, artan ve eşit aralıklı olmalı.")
        if not np.isclose(olculen, fs, rtol=.02):
            raise ValueError(f"Zaman sütunu yaklaşık {olculen:.3f} Hz gösteriyor. Örnekleme frekansını düzeltin.")
    sinyal = df.iloc[:, ekg_sutunu].to_numpy(dtype=float)
    referans = None if referans_sutunu < 0 else df.iloc[:, referans_sutunu].to_numpy(dtype=float)
    # Pencere dışındaki eksik veriler de sessizce saklanmasın.
    for dizi in (sinyal, referans):
        if dizi is not None and not np.all(np.isfinite(dizi)):
            raise ValueError("Seçilen kanalda eksik, metin, NaN veya sonsuz değer var.")
    return sinyal, referans, ekg_sutunu
