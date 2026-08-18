"""Filtre basarim metrikleri ve bilesik kalite skoru.

Tum yontemler ayni degerlendirme penceresinde karsilastirilir: adaptif
filtrelerin yakinsama gecisi ve sifir-fazli filtrelerin kenar etkileri disarida
birakilir. Karsilastirma oncesi her iki sinyalden medyan (izoelektrik hat)
cikarilir; DC ofset tanisal bir bilgi tasimadigi icin yontemleri bu yuzden
cezalandirmak yaniltici olurdu.
"""

import numpy as np

from .ayarlar import (
    KALITE_TOLERANSI_DB,
    R_BOZULMA_CEZA_KATSAYISI,
    YAKINSAMA_ATLAMA_S,
)
from .tepe_bulma import r_tepeleri_bul

KENAR_ATLAMA_S = 0.1
EN_DUSUK_SNR_DB = -60.0


def degerlendirme_dilimi(ornek_sayisi, fs):
    """Tum yontemler icin ortak degerlendirme penceresi."""
    bas = min(int(YAKINSAMA_ATLAMA_S * fs), ornek_sayisi // 4)
    son = max(bas + 1, ornek_sayisi - int(KENAR_ATLAMA_S * fs))
    return slice(bas, son)


def _merkezle(dizi):
    return np.asarray(dizi, dtype=float) - np.median(dizi)


def snr_db(temiz, tahmin):
    """Sinyal-gurultu orani (dB); tahmin hatasi gurultu kabul edilir."""
    hata_gucu = float(np.mean((temiz - tahmin) ** 2))
    sinyal_gucu = float(np.mean(temiz ** 2))
    if sinyal_gucu <= 0:
        return EN_DUSUK_SNR_DB
    if hata_gucu <= 0:
        return -EN_DUSUK_SNR_DB
    return float(max(10 * np.log10(sinyal_gucu / hata_gucu), EN_DUSUK_SNR_DB))


def korelasyon(temiz, tahmin):
    if np.std(temiz) <= 0 or np.std(tahmin) <= 0:
        return 0.0
    return float(np.corrcoef(temiz, tahmin)[0, 1])


def r_genlik_hatasi(temiz, tahmin, fs):
    """Temiz sinyalin R tepelerinde olculen bagil genlik kaybi/artisi.

    QRS morfolojisini duzleyen (asiri yumusatan) yontemleri yakalar; SNR tek
    basina bu bozulmayi yeterince cezalandirmaz.
    """
    tepeler = r_tepeleri_bul(temiz, fs)
    if len(tepeler) == 0:
        return 0.0
    temiz_genlikler = np.abs(temiz[tepeler])
    tahmin_genlikler = np.abs(tahmin[tepeler])
    olcek = float(np.median(temiz_genlikler))
    if olcek <= 0:
        return 0.0
    return float(np.median(np.abs(temiz_genlikler - tahmin_genlikler)) / olcek)


def kalite_skoru(snr, r_hatasi):
    """Bilesik skor (dB): SNR'den QRS bozulma cezasi dusulur."""
    return float(snr - R_BOZULMA_CEZA_KATSAYISI * r_hatasi)


def metrikleri_hesapla(temiz, tahmin, fs, dilim=None):
    """Bir tahmin sinyali icin tum metrikleri hesaplar."""
    if dilim is None:
        dilim = degerlendirme_dilimi(len(temiz), fs)
    temiz_p = _merkezle(temiz[dilim])
    tahmin_p = _merkezle(np.asarray(tahmin, dtype=float)[dilim])

    snr = snr_db(temiz_p, tahmin_p)
    r_hatasi = r_genlik_hatasi(temiz_p, tahmin_p, fs)
    return {
        "snr_db": snr,
        "mse": float(np.mean((temiz_p - tahmin_p) ** 2)),
        "korelasyon": korelasyon(temiz_p, tahmin_p),
        "r_genlik_hatasi": r_hatasi,
        "kalite_db": kalite_skoru(snr, r_hatasi),
    }


def en_iyi_yontemi_sec(skorlar, maliyetler, tolerans_db=KALITE_TOLERANSI_DB):
    """En yuksek kalite skorunu veren yontemi secer.

    Tolerans araligindaki yontemler pratikte esdegerdir; bu durumda hesap
    maliyeti dusuk olan tercih edilir (gomulu cihazlarda belirleyici olan kriter).
    """
    if not skorlar:
        raise ValueError("Skor sozlugu bos olamaz")
    en_yuksek = max(skorlar.values())
    adaylar = [ad for ad, skor in skorlar.items() if skor >= en_yuksek - tolerans_db]
    return min(adaylar, key=lambda ad: (maliyetler[ad], -skorlar[ad]))
