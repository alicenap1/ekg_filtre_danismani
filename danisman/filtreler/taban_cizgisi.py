"""Medyan filtre tabanli taban cizgisi kaymasi giderme.

Klinik cihazlarda yaygin olan iki asamali medyan yaklasimidir: once QRS
genisligi kadar bir pencere ile QRS bastirilir, ardindan T dalgasi genisligi
kadar bir pencere ile taban cizgisi tahmini elde edilip cikarilir. Yuksek gecirgen
IIR filtrelerin aksine ST segmentini bozmaz.
"""

import numpy as np
from scipy import signal as sp_signal

from ..ayarlar import BANT_GECIRGEN_SINIRLARI
from .ortak import sifir_fazli_sos

QRS_MEDYAN_PENCERE_S = 0.20
T_MEDYAN_PENCERE_S = 0.60


def _tek_uzunluk(ornek_sayisi):
    return ornek_sayisi if ornek_sayisi % 2 == 1 else ornek_sayisi + 1


def taban_cizgisini_tahmin_et(sinyal, fs):
    """Iki asamali medyan filtre ile taban cizgisi bilesenini tahmin eder."""
    ilk_pencere = _tek_uzunluk(max(3, int(QRS_MEDYAN_PENCERE_S * fs)))
    ikinci_pencere = _tek_uzunluk(max(3, int(T_MEDYAN_PENCERE_S * fs)))
    asama1 = sp_signal.medfilt(np.asarray(sinyal, dtype=float), kernel_size=ilk_pencere)
    return sp_signal.medfilt(asama1, kernel_size=ikinci_pencere)


def medyan_taban_cizgisi_gider(sinyal, fs, ust_kesim=BANT_GECIRGEN_SINIRLARI[1]):
    """Taban cizgisini medyanla cikarir, ardindan yuksek frekansi sinirlar."""
    temizlenmis = np.asarray(sinyal, dtype=float) - taban_cizgisini_tahmin_et(sinyal, fs)
    nyquist = fs / 2.0
    kesim = min(ust_kesim, 0.9 * nyquist)
    if kesim <= 0:
        return temizlenmis
    sos = sp_signal.butter(4, kesim, btype="lowpass", fs=fs, output="sos")
    return sifir_fazli_sos(sos, temizlenmis, fs, ofset_geri_ekle=True)
