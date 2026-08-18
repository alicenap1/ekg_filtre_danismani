"""Spektral yardimcilar: guc spektrumu, bant gucu ve sebeke frekansi tespiti."""

import numpy as np
from scipy import signal as sp_signal

from .ayarlar import SEBEKE_ADAYLARI, SEBEKE_YARI_BANT, WELCH_PENCERE_S


def guc_spektrumu(sinyal, fs, pencere_s=WELCH_PENCERE_S):
    """Welch yontemiyle tek yanli guc spektral yogunlugu."""
    pencere_uzunlugu = min(len(sinyal), max(64, int(pencere_s * fs)))
    frekanslar, psd = sp_signal.welch(
        sinyal, fs=fs, nperseg=pencere_uzunlugu, noverlap=pencere_uzunlugu // 2
    )
    return frekanslar, psd


def bant_gucu(frekanslar, psd, alt_hz, ust_hz):
    """Belirtilen bandin gucu (bant disi ise 0).

    Integrasyon yamuk kurali yerine bin toplamiyla yapilir: taban cizgisi bandi
    (0.05-0.7 Hz) gibi cok dar bantlar yalnizca birkac bine dustugu icin yamuk
    kurali guclerini sistematik olarak eksik olcer ve taban cizgisi kaymasi
    gorunmez hale gelir.
    """
    nyquist = frekanslar[-1]
    ust_hz = min(ust_hz, nyquist)
    if ust_hz <= alt_hz:
        return 0.0
    maske = (frekanslar >= alt_hz) & (frekanslar <= ust_hz)
    if not np.any(maske):
        return 0.0
    bin_araligi = float(frekanslar[1] - frekanslar[0])
    return float(np.sum(psd[maske]) * bin_araligi)


def toplam_guc(frekanslar, psd):
    bin_araligi = float(frekanslar[1] - frekanslar[0])
    return float(np.sum(psd) * bin_araligi) or 1e-15


def sebeke_bant_gucu(frekanslar, psd, sebeke_frekansi, yari_bant=SEBEKE_YARI_BANT):
    return bant_gucu(
        frekanslar, psd, sebeke_frekansi - yari_bant, sebeke_frekansi + yari_bant
    )


def baskin_sebeke_frekansi(sinyal, fs):
    """Sinyaldeki sebeke girisiminin 50 mi 60 Hz mi oldugunu kor olarak belirler.

    Nyquist sinirinin altinda kalan adaylar arasindan bant gucu en yuksek olani
    secilir; hicbiri olculebilir degilse en yakin aday dondurulur.
    """
    frekanslar, psd = guc_spektrumu(sinyal, fs)
    nyquist = fs / 2.0
    adaylar = [f for f in SEBEKE_ADAYLARI if f + SEBEKE_YARI_BANT < nyquist]
    if not adaylar:
        return min(SEBEKE_ADAYLARI)
    gucler = [sebeke_bant_gucu(frekanslar, psd, f) for f in adaylar]
    return float(adaylar[int(np.argmax(gucler))])


def spektral_duzluk(psd):
    """Wiener entropisi: 1'e yakin = genis bantli, 0'a yakin = tonal (dar bantli)."""
    pozitif = psd[psd > 0]
    if len(pozitif) == 0:
        return 0.0
    geometrik = np.exp(np.mean(np.log(pozitif)))
    aritmetik = np.mean(pozitif)
    return float(geometrik / aritmetik) if aritmetik > 0 else 0.0


def spektral_kenar_frekansi(frekanslar, psd, oran=0.95):
    """Toplam gucun verilen oranini iceren en dusuk frekans."""
    kumulatif = np.cumsum(psd)
    if kumulatif[-1] <= 0:
        return 0.0
    normalize = kumulatif / kumulatif[-1]
    indeks = int(np.searchsorted(normalize, oran))
    indeks = min(indeks, len(frekanslar) - 1)
    return float(frekanslar[indeks])
