"""Klasik IIR filtreler: bant gecirgen ve sebeke notch'u.

Notch frekansi disaridan verilmez; sinyalden kor olarak tespit edilir. Boylece
50 Hz ve 60 Hz bolgelerinde ayni kod calisir.
"""

import numpy as np
from scipy import signal as sp_signal

from ..ayarlar import (
    BANT_GECIRGEN_DERECESI,
    BANT_GECIRGEN_SINIRLARI,
    NOTCH_KALITE_FAKTORU,
)
from ..spektrum import baskin_sebeke_frekansi
from .ortak import sifir_fazli_ba, sifir_fazli_sos


def bant_gecirgen(sinyal, fs, sinirlar=BANT_GECIRGEN_SINIRLARI, derece=BANT_GECIRGEN_DERECESI):
    """Sifir fazli (filtfilt) Butterworth bant gecirgen filtre."""
    nyquist = fs / 2.0
    alt, ust = sinirlar
    ust = min(ust, 0.9 * nyquist)
    if ust <= alt:
        return np.asarray(sinyal, dtype=float)
    sos = sp_signal.butter(derece, [alt, ust], btype="bandpass", fs=fs, output="sos")
    return sifir_fazli_sos(sos, sinyal, fs)


def notch(sinyal, fs, frekans=None, kalite=NOTCH_KALITE_FAKTORU, harmonik_sayisi=2):
    """Sebeke frekansi ve harmoniklerinde dar bantli centik filtre."""
    if frekans is None:
        frekans = baskin_sebeke_frekansi(sinyal, fs)

    cikti = np.asarray(sinyal, dtype=float)
    nyquist = fs / 2.0
    for katsayi in range(1, harmonik_sayisi + 1):
        hedef = frekans * katsayi
        if hedef >= 0.95 * nyquist:
            break
        b, a = sp_signal.iirnotch(hedef, Q=kalite, fs=fs)
        cikti = sifir_fazli_ba(b, a, cikti, fs)
    return cikti


def bant_gecirgen_ve_notch(sinyal, fs, frekans=None):
    """Standart klinik on isleme zinciri: bant gecirgen + sebeke centigi."""
    return notch(bant_gecirgen(sinyal, fs), fs, frekans)
