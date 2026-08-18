"""Gercek hayattaki EKG olcum ortamlarinda gorulen gurultu bilesenleri.

Her uretec, temiz EKG'nin R tepesi 1 mV kabul edilerek olceklenmis bir
bilesen dondurur. Fonksiyonlar saf (pure) tutulmustur: girdi dizilerini
degistirmez, yeni dizi doner.
"""

import numpy as np
from scipy import signal as sp_signal

from ..filtreler.ortak import sifir_fazli_sos

SOLUNUM_FREKANS_ARALIGI = (0.15, 0.45)   # Hz, solunum kaynakli salinim
SOLUNUM_BILESEN_SAYISI = 2
YAVAS_KAYMA_KESIM_HZ = 0.35              # rastgele yuruyus kaymasinin bandi
EMG_BANDI = (20.0, 150.0)
ELEKTROT_OLAY_BANDI = (1.0, 6.0)         # elektrot hareketi gecici salinimi
ELEKTROT_SONUM_S = 0.6
IMPULS_SURESI_S = 0.006
SEBEKE_GENLIK_MODULASYONU = 0.15         # sebeke genligindeki yavas dalgalanma


def _tepe_normalize(dizi, hedef_tepe):
    tepe = np.max(np.abs(dizi))
    if tepe <= 0:
        return np.zeros_like(dizi)
    return dizi * (hedef_tepe / tepe)


def taban_cizgisi_uret(t, fs, tepe_genlik, rng):
    """Solunum salinimi + yavas rastgele yuruyus kaymasi."""
    if tepe_genlik <= 0:
        return np.zeros_like(t)

    salinim = np.zeros_like(t)
    for _ in range(SOLUNUM_BILESEN_SAYISI):
        frekans = rng.uniform(*SOLUNUM_FREKANS_ARALIGI)
        salinim = salinim + rng.uniform(0.5, 1.0) * np.sin(
            2 * np.pi * frekans * t + rng.uniform(0, 2 * np.pi)
        )

    sos = sp_signal.butter(2, YAVAS_KAYMA_KESIM_HZ, btype="lowpass", fs=fs, output="sos")
    kayma = sifir_fazli_sos(sos, rng.normal(size=t.shape), fs)

    birlesim = _tepe_normalize(salinim, 1.0) + _tepe_normalize(kayma, 0.8)
    return _tepe_normalize(birlesim, tepe_genlik)


def sebeke_uret(t, tepe_genlik, frekans, harmonik_orani, rng):
    """Sebeke (mains) girisimi: temel bilesen + harmonikler + yavas genlik modulasyonu."""
    if tepe_genlik <= 0:
        return np.zeros_like(t)

    faz = rng.uniform(0, 2 * np.pi)
    sinyal = np.sin(2 * np.pi * frekans * t + faz)
    for harmonik in (2, 3):
        sinyal = sinyal + (harmonik_orani ** (harmonik - 1)) * np.sin(
            2 * np.pi * harmonik * frekans * t + rng.uniform(0, 2 * np.pi)
        )

    modulasyon = 1.0 + SEBEKE_GENLIK_MODULASYONU * np.sin(
        2 * np.pi * rng.uniform(0.05, 0.3) * t + rng.uniform(0, 2 * np.pi)
    )
    return tepe_genlik * sinyal * modulasyon


def emg_uret(t, fs, std_genlik, rng, patlama_olasiligi=0.0):
    """Kas aktivitesi (EMG): bant sinirli genis bantli gurultu, istege bagli patlamalar."""
    if std_genlik <= 0:
        return np.zeros_like(t)

    nyquist = fs / 2.0
    ust_sinir = min(EMG_BANDI[1], 0.9 * nyquist)
    if ust_sinir <= EMG_BANDI[0]:
        gurultu = rng.normal(size=t.shape)
    else:
        sos = sp_signal.butter(
            4, [EMG_BANDI[0], ust_sinir], btype="bandpass", fs=fs, output="sos"
        )
        gurultu = sifir_fazli_sos(sos, rng.normal(size=t.shape), fs)

    if patlama_olasiligi > 0.0:
        zarf = np.ones_like(t)
        pencere_uzunlugu = max(1, int(0.5 * fs))
        for baslangic in range(0, len(t), pencere_uzunlugu):
            if rng.random() < patlama_olasiligi:
                zarf[baslangic:baslangic + pencere_uzunlugu] *= rng.uniform(2.0, 4.0)
        gurultu = gurultu * zarf

    mevcut_std = np.std(gurultu)
    if mevcut_std <= 0:
        return np.zeros_like(t)
    return gurultu * (std_genlik / mevcut_std)


def elektrot_hareketi_uret(t, fs, tepe_genlik, rng, olay_hizi_hz=0.8):
    """Elektrot-deri temasinin bozulmasi: seyrek, sonumlu dusuk frekansli gecici olaylar.

    Bu bilesen QRS bandiyla ortustugu icin klasik bant-gecirgen filtreyle
    ayiklanamaz; yontem secimini en cok zorlastiran artefakt tipidir.
    """
    if tepe_genlik <= 0:
        return np.zeros_like(t)

    sure = t[-1] - t[0] if len(t) > 1 else 0.0
    olay_sayisi = max(1, int(rng.poisson(max(olay_hizi_hz * sure, 0.5))))
    artefakt = np.zeros_like(t)

    for _ in range(olay_sayisi):
        baslangic = rng.uniform(t[0], t[-1])
        frekans = rng.uniform(*ELEKTROT_OLAY_BANDI)
        sonum = rng.uniform(0.5, 1.5) * ELEKTROT_SONUM_S
        gecen_sure = np.maximum(t - baslangic, 0.0)
        maske = (t >= baslangic).astype(float)
        artefakt = artefakt + maske * rng.uniform(0.5, 1.0) * np.exp(
            -gecen_sure / sonum
        ) * np.sin(2 * np.pi * frekans * gecen_sure + rng.uniform(0, 2 * np.pi))

    return _tepe_normalize(artefakt, tepe_genlik)


def impuls_uret(t, fs, tepe_genlik, rng, olay_hizi_hz=2.0):
    """Elektrokoter / kontak kivilcimi benzeri seyrek, cok kisa impulslar."""
    if tepe_genlik <= 0:
        return np.zeros_like(t)

    sure = t[-1] - t[0] if len(t) > 1 else 0.0
    olay_sayisi = max(1, int(rng.poisson(max(olay_hizi_hz * sure, 0.5))))
    impuls_uzunlugu = max(1, int(IMPULS_SURESI_S * fs))
    artefakt = np.zeros_like(t)

    for _ in range(olay_sayisi):
        indeks = rng.integers(0, max(1, len(t) - impuls_uzunlugu))
        isaret = rng.choice([-1.0, 1.0])
        artefakt[indeks:indeks + impuls_uzunlugu] += isaret * rng.uniform(0.5, 1.0)

    return _tepe_normalize(artefakt, tepe_genlik)


def beyaz_gurultu_uret(t, std_genlik, rng):
    """Termal / kuantalama kaynakli genis bantli gurultu."""
    if std_genlik <= 0:
        return np.zeros_like(t)
    return rng.normal(0.0, std_genlik, size=t.shape)


def referans_kanal_uret(t, fs, bilesenler, kazanc, gecikme_s, sensor_std, rng):
    """Adaptif gurultu iptali (ANC) icin ikinci kanal.

    Cihaza gore iki farkli referans turu simule edilir:
      * sebeke referansi : besleme hattindan alinan sinyal (sebeke + taban cizgisi)
      * hareket referansi: giyilebilir/mobil cihazlardaki ivmeolcer (elektrot
        hareketi + solunum kaynakli taban cizgisi)

    Referans, ana kanaldaki ilgili gurultuyle korelasyonludur; ancak bilinmeyen
    bir kazanc, gecikme ve kendi sensor gurultusune sahiptir, EKG bileseni
    icermez.
    """
    gecikme_ornek = int(round(gecikme_s * fs))
    def _kaydir(dizi):
        if gecikme_ornek == 0:
            return dizi
        kaydirilmis = np.zeros_like(dizi)
        if gecikme_ornek > 0:
            kaydirilmis[gecikme_ornek:] = dizi[:len(dizi) - gecikme_ornek]
        else:
            kaydirilmis[:gecikme_ornek] = dizi[-gecikme_ornek:]
        return kaydirilmis

    referans = np.zeros_like(t)
    for bilesen in bilesenler:
        referans = referans + kazanc * _kaydir(np.asarray(bilesen, dtype=float))
    return referans + rng.normal(0.0, sensor_std, size=t.shape)
