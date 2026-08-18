"""Basitlestirilmis Pan-Tompkins mantigiyla R tepesi tespiti.

Hem oznitelik cikariminda (kalp hizi, QRS belirginligi) hem de metriklerde
(R genlik bozulmasi) kullanilir.
"""

import numpy as np
from scipy import signal as sp_signal

from .ayarlar import KALP_HIZI_ARALIGI_BPM, QRS_BANDI, R_TEPE_MIN_ARALIK_S
from .filtreler.ortak import sifir_fazli_sos

ENTEGRASYON_PENCERESI_S = 0.10
ESIK_KATSAYISI = 0.35


def qrs_vurgula(sinyal, fs):
    """QRS bandina odaklanip enerji zarfini cikarir."""
    nyquist = fs / 2.0
    ust = min(QRS_BANDI[1], 0.9 * nyquist)
    if ust <= QRS_BANDI[0]:
        vurgulanmis = np.asarray(sinyal, dtype=float)
    else:
        sos = sp_signal.butter(2, [QRS_BANDI[0], ust], btype="bandpass", fs=fs, output="sos")
        # Projenin ortak yardimcisi uzerinden: cikplak sosfiltfilt varsayilan
        # padlen ile kisa kayitlarda ValueError firlatir (n <= 15).
        vurgulanmis = sifir_fazli_sos(sos, sinyal, fs)

    turev = np.gradient(vurgulanmis)
    # Pencere sinyalden uzun olamaz: np.convolve(..., "same") cikti uzunlugunu
    # max(len(sinyal), len(cekirdek)) yapar, yani kisa kayitlarda zarf sinyalden
    # uzun doner ve r_tepeleri_bul sinyal disina dusen indeks uretebilir.
    pencere = max(1, min(int(ENTEGRASYON_PENCERESI_S * fs), len(turev)))
    cekirdek = np.ones(pencere) / pencere
    return np.convolve(turev ** 2, cekirdek, mode="same")


def r_tepeleri_bul(sinyal, fs):
    """R tepelerinin ornek indekslerini dondurur."""
    zarf = qrs_vurgula(sinyal, fs)
    if np.max(zarf) <= 0:
        return np.array([], dtype=int)

    esik = ESIK_KATSAYISI * np.mean(zarf) + ESIK_KATSAYISI * np.std(zarf)
    min_mesafe = max(1, int(R_TEPE_MIN_ARALIK_S * fs))
    tepeler, _ = sp_signal.find_peaks(zarf, height=esik, distance=min_mesafe)

    # Zarf tepesi civarindaki gercek sinyal ekstremumuna hizala
    pencere = max(1, int(0.05 * fs))
    hizalanmis = []
    for tepe in tepeler:
        alt = max(0, tepe - pencere)
        ust = min(len(sinyal), tepe + pencere + 1)
        yerel = np.abs(sinyal[alt:ust] - np.median(sinyal))
        hizalanmis.append(alt + int(np.argmax(yerel)))
    return np.unique(np.array(hizalanmis, dtype=int))


def kalp_hizi_bpm(sinyal, fs):
    """R-R araliklarinin medyanindan kalp hizi tahmini (bulunamazsa 0)."""
    tepeler = r_tepeleri_bul(sinyal, fs)
    if len(tepeler) < 2:
        return 0.0
    rr_araliklari = np.diff(tepeler) / fs
    medyan_rr = float(np.median(rr_araliklari))
    if medyan_rr <= 0:
        return 0.0
    hiz = 60.0 / medyan_rr
    alt, ust = KALP_HIZI_ARALIGI_BPM
    return float(np.clip(hiz, alt, ust))


def qrs_belirginligi(sinyal, fs):
    """R tepelerinin arka plana gore ne kadar belirgin oldugu (tespit edilebilirlik).

    Yuksek deger: QRS'ler gurultuden net ayrisiyor. Dusuk deger: sinyal
    artefaktla dolu, tepe tespiti guvenilmez.
    """
    tepeler = r_tepeleri_bul(sinyal, fs)
    if len(tepeler) == 0:
        return 0.0
    dagilim = float(np.median(np.abs(sinyal - np.median(sinyal))))
    if dagilim <= 0:
        return 0.0
    tepe_genlikleri = np.abs(sinyal[tepeler] - np.median(sinyal))
    return float(np.median(tepe_genlikleri) / dagilim)
