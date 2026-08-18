"""Aday gurultu giderme yontemlerinin kayit defteri.

Her yontem ayni arayuzu uygular: Kayit -> filtrelenmis sinyal. Boylece veri seti
ureteci, model ve danisman yontemleri tek tip muamele eder; yeni bir yontem
eklemek icin buraya bir satir eklemek yeterlidir.
"""

from dataclasses import dataclass
from typing import Callable

import numpy as np

from . import adaptif, iir, taban_cizgisi, wavelet


@dataclass(frozen=True)
class Yontem:
    ad: str
    aciklama: str
    uygula: Callable
    referans_gerekir: bool = False
    maliyet: float = 1.0  # bagil hesap maliyeti (esitlik bozucu olarak kullanilir)


def _filtresiz(kayit):
    return np.asarray(kayit.sinyal, dtype=float)


def _bant_gecirgen(kayit):
    return iir.bant_gecirgen(kayit.sinyal, kayit.fs)


def _bant_gecirgen_notch(kayit):
    return iir.bant_gecirgen_ve_notch(kayit.sinyal, kayit.fs)


def _medyan_taban_cizgisi(kayit):
    return taban_cizgisi.medyan_taban_cizgisi_gider(kayit.sinyal, kayit.fs)


def _medyan_notch(kayit):
    ara = taban_cizgisi.medyan_taban_cizgisi_gider(kayit.sinyal, kayit.fs)
    return iir.notch(ara, kayit.fs)


def _wavelet_yumusak(kayit):
    return wavelet.dwt_gurultu_azalt(kayit.sinyal, kayit.fs, "yumusak")


def _wavelet_sert(kayit):
    return wavelet.dwt_gurultu_azalt(kayit.sinyal, kayit.fs, "sert")


def _notch_wavelet(kayit):
    ara = iir.notch(kayit.sinyal, kayit.fs)
    return wavelet.dwt_gurultu_azalt(ara, kayit.fs, "yumusak")


def _medyan_wavelet(kayit):
    ara = taban_cizgisi.medyan_taban_cizgisi_gider(kayit.sinyal, kayit.fs)
    return wavelet.dwt_gurultu_azalt(ara, kayit.fs, "yumusak")


def _wavelet_dongusel(kayit):
    return wavelet.dongusel_kaydirmali_gurultu_azalt(kayit.sinyal, kayit.fs, "yumusak")


def _medyan_wavelet_dongusel(kayit):
    ara = taban_cizgisi.medyan_taban_cizgisi_gider(kayit.sinyal, kayit.fs)
    return wavelet.dongusel_kaydirmali_gurultu_azalt(ara, kayit.fs, "yumusak")


def _lms(kayit):
    cikti, _ = adaptif.lms_iptal(kayit.sinyal, kayit.referans)
    return cikti


def _nlms(kayit):
    cikti, _ = adaptif.nlms_iptal(kayit.sinyal, kayit.referans)
    return cikti


def _rls(kayit):
    cikti, _ = adaptif.rls_iptal(kayit.sinyal, kayit.referans)
    return cikti


def _rls_bant_gecirgen(kayit):
    cikti, _ = adaptif.rls_iptal(kayit.sinyal, kayit.referans)
    return iir.bant_gecirgen(cikti, kayit.fs)


YONTEMLER = (
    Yontem("filtresiz", "Ham sinyal (filtre uygulanmaz)", _filtresiz, maliyet=0.0),
    Yontem("bant_gecirgen", "0.5-40 Hz Butterworth bant gecirgen", _bant_gecirgen, maliyet=1.0),
    Yontem("bant_gecirgen_notch", "Bant gecirgen + sebeke centigi (klasik klinik zincir)",
           _bant_gecirgen_notch, maliyet=1.4),
    Yontem("medyan_taban_cizgisi", "Iki asamali medyan ile taban cizgisi giderme + alcak gecirgen",
           _medyan_taban_cizgisi, maliyet=2.0),
    Yontem("medyan_notch", "Medyan taban cizgisi giderme + sebeke centigi",
           _medyan_notch, maliyet=2.4),
    Yontem("wavelet_yumusak", "Haar DWT, yumusak esikleme", _wavelet_yumusak, maliyet=2.0),
    Yontem("wavelet_sert", "Haar DWT, sert esikleme", _wavelet_sert, maliyet=2.0),
    Yontem("notch_wavelet", "Sebeke centigi + Haar DWT yumusak esikleme",
           _notch_wavelet, maliyet=2.6),
    Yontem("medyan_wavelet", "Medyan taban cizgisi giderme + Haar DWT yumusak esikleme",
           _medyan_wavelet, maliyet=3.2),
    Yontem("wavelet_dongusel", "Dongusel kaydirmali (oteleme-degismez) dalgacik esikleme",
           _wavelet_dongusel, maliyet=4.0),
    Yontem("medyan_wavelet_dongusel",
           "Medyan taban cizgisi giderme + dongusel kaydirmali dalgacik esikleme",
           _medyan_wavelet_dongusel, maliyet=5.2),
    Yontem("lms", "LMS adaptif gurultu iptali (referans kanal gerekir)",
           _lms, referans_gerekir=True, maliyet=3.0),
    Yontem("nlms", "Normalize LMS adaptif gurultu iptali (referans kanal gerekir)",
           _nlms, referans_gerekir=True, maliyet=3.2),
    Yontem("rls", "RLS adaptif gurultu iptali (referans kanal gerekir)",
           _rls, referans_gerekir=True, maliyet=6.0),
    Yontem("rls_bant_gecirgen", "RLS + bant gecirgen (artik bant disi gurultu icin)",
           _rls_bant_gecirgen, referans_gerekir=True, maliyet=7.0),
)

YONTEM_SOZLUGU = {yontem.ad: yontem for yontem in YONTEMLER}
YONTEM_ADLARI = tuple(yontem.ad for yontem in YONTEMLER)


def uygun_yontemler(kayit):
    """Kaydin donanim kisitlarina gore calistirilabilir yontemleri dondurur."""
    return tuple(
        yontem for yontem in YONTEMLER
        if not yontem.referans_gerekir or kayit.referans_var
    )


def yontem_getir(ad):
    if ad not in YONTEM_SOZLUGU:
        raise KeyError(f"Bilinmeyen yontem: {ad}")
    return YONTEM_SOZLUGU[ad]
