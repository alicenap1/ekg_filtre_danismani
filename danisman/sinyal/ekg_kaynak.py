"""Temiz EKG kaynaklari: parametrik sentetik morfoloji ve gercek kayit kesiti.

Sentetik kaynak egitim veri setini uretmek, gercek kayit (scipy'nin MIT-BIH
tabanli ornegi) modeli hic gormedigi morfoloji uzerinde sinamak icin kullanilir.
"""

import numpy as np
from scipy import signal as sp_signal

from ..ayarlar import TABAN_CIZGISI_BANDI, YUKSEK_FREKANS_ALT_SINIRI
from ..spektrum import bant_gucu, guc_spektrumu, toplam_guc

GERCEK_KAYIT_FS = 360.0  # scipy.datasets.electrocardiogram ornekleme frekansi
GERCEK_KAYIT_SURESI_S = 300.0
VARSAYILAN_ADAY_SAYISI = 12
REFERANS_BANT = (0.7, 45.0)      # ground truth on isleme bandi
REFERANS_FILTRE_DERECESI = 8

# (genlik, merkez_offset_s, genislik_s) - P, Q, R, S, T dalgalari
VARSAYILAN_DALGALAR = (
    (0.10, -0.20, 0.025),
    (-0.10, -0.05, 0.008),
    (1.00, 0.00, 0.008),
    (-0.20, 0.05, 0.008),
    (0.20, 0.30, 0.040),
)

MORFOLOJI_JITTER = 0.25  # dalga parametrelerine uygulanan bagil rastgelelik


def sentetik_ekg(t, kalp_hizi_bpm, rng=None, jitter=0.0):
    """Gauss dalgalarindan olusan sentetik EKG uretir.

    jitter > 0 verildiginde dalga genlik/genislikleri rastgele oynatilir; bu,
    veri setinde tek bir morfolojiye asiri uyum saglanmasini engeller.
    """
    vurus_periyodu = 60.0 / kalp_hizi_bpm
    vurus_fazi = np.mod(t, vurus_periyodu) - vurus_periyodu / 2.0

    dalgalar = VARSAYILAN_DALGALAR
    if jitter > 0.0:
        if rng is None:
            raise ValueError("jitter > 0 icin rng verilmelidir")
        dalgalar = tuple(
            (
                genlik * (1.0 + rng.uniform(-jitter, jitter)),
                merkez * (1.0 + rng.uniform(-jitter, jitter)),
                genislik * (1.0 + rng.uniform(-jitter, jitter)),
            )
            for genlik, merkez, genislik in dalgalar
        )

    ekg = np.zeros_like(t)
    for genlik, merkez, genislik in dalgalar:
        ekg = ekg + genlik * np.exp(-((vurus_fazi - merkez) ** 2) / (2 * genislik ** 2))
    return ekg


def gercek_ekg_kesiti(fs_hedef, baslangic_s=15.0, sure_s=10.0, on_temizle=True):
    """scipy'nin gercek EKG kaydindan bir kesit alir, hedef fs'e yeniden orneklenir.

    Kayit 5 dakikalik, 360 Hz'lik tek kanalli gercek bir insan EKG'sidir.
    DC bileseni cikarilir ve R tepesi ~1 mV olacak sekilde olceklenir; boylece
    sentetik sinyallerle ayni genlik referansinda calisilir.

    on_temizle=True (varsayilan): kesit "temiz referans" olarak kullanilmadan
    once kaydin kendi taban cizgisi kaymasi ve bant disi gurultusu ayiklanir.
    Bu sart olmadan referansin enerjisinin buyuk kismi kendi artefaktindan gelir
    ve gurultuyu dogru temizleyen yontemler cezalandirilir. Kullanilan on isleme
    zinciri (medyan taban cizgisi + yuksek dereceli 0.7-45 Hz bant gecirgen)
    aday yontemlerin hicbiriyle ayni degildir; yine de bu bir varsayimdir ve
    dogrudan bant gecirgen/medyan ailesine bir miktar avantaj saglar.
    """
    from scipy.datasets import electrocardiogram

    kayit = electrocardiogram()
    baslangic = int(baslangic_s * GERCEK_KAYIT_FS)
    bitis = baslangic + int(sure_s * GERCEK_KAYIT_FS)
    if bitis > len(kayit):
        raise ValueError("Istenen kesit kayit uzunlugunu asiyor")

    kesit = kayit[baslangic:bitis]
    kesit = kesit - np.median(kesit)

    if not np.isclose(fs_hedef, GERCEK_KAYIT_FS):
        hedef_uzunluk = int(round(sure_s * fs_hedef))
        kesit = sp_signal.resample(kesit, hedef_uzunluk)

    if on_temizle:
        kesit = _referans_olarak_temizle(kesit, fs_hedef)

    tepe_genlik = np.percentile(np.abs(kesit), 99.9)
    if tepe_genlik > 0:
        kesit = kesit / tepe_genlik
    return kesit


def _referans_olarak_temizle(kesit, fs):
    """Gercek kaydin kendi artefaktlarini ayiklar (ground truth hazirligi)."""
    from ..filtreler.ortak import sifir_fazli_sos
    from ..filtreler.taban_cizgisi import taban_cizgisini_tahmin_et

    kesit = np.asarray(kesit, dtype=float)
    kesit = kesit - taban_cizgisini_tahmin_et(kesit, fs)

    ust = min(REFERANS_BANT[1], 0.9 * fs / 2)
    if ust <= REFERANS_BANT[0]:
        return kesit
    sos = sp_signal.butter(
        REFERANS_FILTRE_DERECESI, [REFERANS_BANT[0], ust],
        btype="bandpass", fs=fs, output="sos",
    )
    return sifir_fazli_sos(sos, kesit, fs)


def kesit_gurultu_skoru(kesit, fs):
    """Kesitin kendi gurultusunun kaba olcusu (taban cizgisi + yuksek frekans orani).

    Gercek kayit da mukemmel temiz degildir. Referans (ground truth) olarak
    kullanilacak kesitler bu skora gore secilirse, olculen basarim eklenen
    gurultuyu yansitir; kaydin kendi artefaktlari etiketleri bozmaz.
    """
    frekanslar, psd = guc_spektrumu(kesit, fs)
    toplam = toplam_guc(frekanslar, psd)
    taban_orani = bant_gucu(frekanslar, psd, *TABAN_CIZGISI_BANDI) / toplam
    yuksek_orani = bant_gucu(
        frekanslar, psd, YUKSEK_FREKANS_ALT_SINIRI, 0.95 * fs / 2
    ) / toplam
    return float(taban_orani + yuksek_orani)


def sakin_gercek_ekg_kesiti(fs_hedef, rng, sure_s=10.0, aday_sayisi=VARSAYILAN_ADAY_SAYISI):
    """Rastgele adaylar arasindan kendi gurultusu en dusuk olan kesiti secer."""
    en_iyi_kesit, en_iyi_skor = None, np.inf
    ust_sinir = GERCEK_KAYIT_SURESI_S - sure_s - 1.0
    for _ in range(aday_sayisi):
        baslangic = float(rng.uniform(1.0, ust_sinir))
        kesit = gercek_ekg_kesiti(fs_hedef, baslangic_s=baslangic, sure_s=sure_s)
        skor = kesit_gurultu_skoru(kesit, fs_hedef)
        if skor < en_iyi_skor:
            en_iyi_kesit, en_iyi_skor = kesit, skor
    return en_iyi_kesit
