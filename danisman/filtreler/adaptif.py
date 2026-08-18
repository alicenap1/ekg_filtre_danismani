"""Adaptif gurultu iptali: LMS, NLMS ve RLS.

Bu yontemler ana kanaldaki gurultuyle korelasyonlu bir referans kanal ister.
Referansi olmayan cihazlarda (Holter, giyilebilir, tek kanalli ev cihazi)
kullanilamazlar; danisman bu kisiti aday listesini olustururken uygular.
"""

import numpy as np

from ..ayarlar import (
    ADAPTIF_TAP_SAYISI,
    LMS_ADIM_BOYUTU,
    NLMS_ADIM_BOYUTU,
    RLS_BASLANGIC_KOVARYANSI,
    RLS_UNUTMA_FAKTORU,
)

SAYISAL_KORUMA = 1e-8


def gecikme_hatti(referans, tap_sayisi):
    """Her satiri [x(n), x(n-1), ..., x(n-M+1)] olan gecikme hatti matrisi."""
    referans = np.asarray(referans, dtype=float)
    dolgulu = np.concatenate([np.zeros(tap_sayisi - 1), referans])
    pencereler = np.lib.stride_tricks.sliding_window_view(dolgulu, tap_sayisi)
    return pencereler[:, ::-1]


def lms_iptal(ana, referans, tap_sayisi=ADAPTIF_TAP_SAYISI, adim_boyutu=LMS_ADIM_BOYUTU):
    """Klasik LMS: sabit adim boyutu, dusuk hesap maliyeti."""
    return _adaptif_dongu(ana, referans, tap_sayisi, "lms", adim_boyutu)


def nlms_iptal(ana, referans, tap_sayisi=ADAPTIF_TAP_SAYISI, adim_boyutu=NLMS_ADIM_BOYUTU):
    """Normalize LMS: giris gucune bolerek genlik degisimlerine dayanikli."""
    return _adaptif_dongu(ana, referans, tap_sayisi, "nlms", adim_boyutu)


def _adaptif_dongu(ana, referans, tap_sayisi, tur, adim_boyutu):
    ana = np.asarray(ana, dtype=float)
    x_matrisi = gecikme_hatti(referans, tap_sayisi)
    agirliklar = np.zeros(tap_sayisi)
    cikti = np.zeros_like(ana)
    kare_hata = np.zeros_like(ana)

    for n in range(len(ana)):
        x = x_matrisi[n]
        hata = ana[n] - agirliklar @ x
        bolen = (x @ x + SAYISAL_KORUMA) if tur == "nlms" else 1.0
        agirliklar = agirliklar + (adim_boyutu / bolen) * hata * x
        cikti[n] = hata
        kare_hata[n] = hata * hata

    return cikti, kare_hata


def rls_iptal(ana, referans, tap_sayisi=ADAPTIF_TAP_SAYISI,
              unutma_faktoru=RLS_UNUTMA_FAKTORU,
              baslangic_kovaryansi=RLS_BASLANGIC_KOVARYANSI):
    """Ozyinelemeli en kucuk kareler: en hizli yakinsama, en yuksek maliyet."""
    ana = np.asarray(ana, dtype=float)
    x_matrisi = gecikme_hatti(referans, tap_sayisi)
    agirliklar = np.zeros(tap_sayisi)
    kovaryans = np.eye(tap_sayisi) * baslangic_kovaryansi
    cikti = np.zeros_like(ana)
    kare_hata = np.zeros_like(ana)

    for n in range(len(ana)):
        x = x_matrisi[n]
        pi = kovaryans @ x
        kazanc = pi / (unutma_faktoru + x @ pi)
        hata = ana[n] - agirliklar @ x
        agirliklar = agirliklar + kazanc * hata
        kovaryans = (kovaryans - np.outer(kazanc, pi)) / unutma_faktoru
        cikti[n] = hata
        kare_hata[n] = hata * hata

    return cikti, kare_hata
