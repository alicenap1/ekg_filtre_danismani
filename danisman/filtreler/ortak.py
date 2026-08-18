"""Sifir fazli IIR filtreleme icin ortak yardimcilar.

filtfilt/sosfiltfilt varsayilan dolgu uzunlugu (padlen) filtre derecesine gore
belirlenir ve 0.5 Hz'lik bir yuksek gecirgen icin fazlasiyla kisadir: sinyalin
DC ofseti kenarlarda bir basamak gibi davranip saniyelerce suren bir gecici
rejim uretir. Bu, gercek EKG kayitlarinda filtrenin sinyali bozuyormus gibi
gorunmesine yol acar. Cozum: filtreleme oncesi ofseti ayirmak ve dolguyu
filtrenin oturma suresine gore secmek.
"""

import numpy as np
from scipy import signal as sp_signal

DOLGU_SURESI_S = 3.0


def dolgu_uzunlugu(fs, ornek_sayisi):
    return int(min(max(ornek_sayisi - 1, 0), DOLGU_SURESI_S * fs))


def sifir_fazli_sos(sos, sinyal, fs, ofset_geri_ekle=False):
    """SOS bicimli filtreyi sifir fazli uygular; DC ofseti ayrica ele alir."""
    sinyal = np.asarray(sinyal, dtype=float)
    ofset = float(np.mean(sinyal))
    cikti = sp_signal.sosfiltfilt(
        sos, sinyal - ofset, padlen=dolgu_uzunlugu(fs, len(sinyal))
    )
    return cikti + ofset if ofset_geri_ekle else cikti


def sifir_fazli_ba(b, a, sinyal, fs):
    """(b, a) bicimli filtreyi sifir fazli uygular (ofset korunur)."""
    sinyal = np.asarray(sinyal, dtype=float)
    ofset = float(np.mean(sinyal))
    cikti = sp_signal.filtfilt(
        b, a, sinyal - ofset, padlen=dolgu_uzunlugu(fs, len(sinyal))
    )
    return cikti + ofset
