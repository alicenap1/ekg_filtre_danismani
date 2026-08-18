"""Etiketli veri seti uretimi.

Her gercekleme icin: ortamdan gurultulu kayit uretilir, calistirilabilir tum
aday yontemler uygulanir, temiz sinyale gore skorlanir ve en iyi yontem etiket
olarak yazilir. Ogrenme problemi boylece "gurultunun parmak izinden en uygun
yontemi kestirme" problemine donusur.
"""

import numpy as np
import pandas as pd

from .ayarlar import VARSAYILAN_SURE_S, VARSAYILAN_TOHUM
from .filtreler import uygun_yontemler
from .metrikler import degerlendirme_dilimi, en_iyi_yontemi_sec, metrikleri_hesapla
from .ozellikler import OZELLIK_ADLARI, ozellikleri_cikar
from .sinyal.ortam import ORTAM_ADLARI, ORTAMLAR, kayit_uret

KALITE_SUTUN_ONEKI = "kalite_"


def kaydi_degerlendir(kayit):
    """Kayda uygulanabilen tum yontemleri calistirip metriklerini dondurur."""
    if kayit.temiz is None:
        raise ValueError("Degerlendirme icin temiz (ground truth) sinyal gereklidir")

    dilim = degerlendirme_dilimi(len(kayit.sinyal), kayit.fs)
    sonuclar = {}
    for yontem in uygun_yontemler(kayit):
        cikti = yontem.uygula(kayit)
        sonuclar[yontem.ad] = {
            **metrikleri_hesapla(kayit.temiz, cikti, kayit.fs, dilim),
            "maliyet": yontem.maliyet,
        }
    return sonuclar


def ornek_olustur(kayit):
    """Bir kayittan tek satirlik egitim ornegi (oznitelikler + etiket) uretir."""
    sonuclar = kaydi_degerlendir(kayit)
    skorlar = {ad: metrik["kalite_db"] for ad, metrik in sonuclar.items()}
    maliyetler = {ad: metrik["maliyet"] for ad, metrik in sonuclar.items()}
    en_iyi = en_iyi_yontemi_sec(skorlar, maliyetler)

    satir = dict(ozellikleri_cikar(kayit))
    satir.update({f"{KALITE_SUTUN_ONEKI}{ad}": skor for ad, skor in skorlar.items()})
    satir["ortam"] = kayit.ortam_adi
    satir["en_iyi_yontem"] = en_iyi
    # Dikkat: en_iyi_kalite_db, *etiketlenen* yontemin kalitesidir. Tolerans
    # icinde ucuz yontem tercih edildigi icin satirin maksimumu olmayabilir;
    # pismanlik olcumu icin ulasilabilir_en_iyi_kalite_db kullanilmalidir.
    satir["en_iyi_kalite_db"] = skorlar[en_iyi]
    satir["ulasilabilir_en_iyi_kalite_db"] = max(skorlar.values())
    satir["filtresiz_kalite_db"] = skorlar.get("filtresiz", np.nan)
    satir["kazanc_db"] = satir["en_iyi_kalite_db"] - satir["filtresiz_kalite_db"]
    return satir


def gerceklem_uretecleri(tohum, ortam_sayisi, gerceklem_sayisi):
    """Ortam x gercekleme icin cakismasiz bagimsiz rastgele sayi uretecleri.

    Elle "tohum + 1000 * ortam_indeksi + gerceklem" aritmetigi, gerceklem_sayisi
    1000'i asinca komsu ortamlarla ayni tohumu uretir (ortam 0 / gercekleme 1200
    ile ortam 1 / gercekleme 200 ayni olurdu) ve veri setinin dayandigi
    bagimsizlik varsayimi sessizce bozulurdu. SeedSequence.spawn bunu yapisal
    olarak, gerceklem sayisindan bagimsiz bicimde onler.
    """
    ortam_dizileri = np.random.SeedSequence(tohum).spawn(ortam_sayisi)
    return [
        [np.random.default_rng(dizi) for dizi in ortam_dizisi.spawn(gerceklem_sayisi)]
        for ortam_dizisi in ortam_dizileri
    ]


def veri_seti_uret(gerceklem_sayisi=40, ortam_adlari=ORTAM_ADLARI,
                   tohum=VARSAYILAN_TOHUM, sure_s=VARSAYILAN_SURE_S,
                   temiz_saglayici=None, ilerleme_geri_cagrisi=None):
    """Ortam x gercekleme carpimindan etiketli veri seti uretir.

    temiz_saglayici(ortam, rng, fs) verilirse temiz EKG onun uzerinden alinir
    (ornegin gercek kayit kesitleri); verilmezse sentetik morfoloji uretilir.
    """
    uretecler = gerceklem_uretecleri(tohum, len(ortam_adlari), gerceklem_sayisi)

    satirlar = []
    for ortam_indeksi, ortam_adi in enumerate(ortam_adlari):
        ortam = ORTAMLAR[ortam_adi]
        for gerceklem in range(gerceklem_sayisi):
            rng = uretecler[ortam_indeksi][gerceklem]
            fs = ortam.fs_ornekle(rng)
            temiz = None if temiz_saglayici is None else temiz_saglayici(ortam, rng, fs)
            kayit = kayit_uret(ortam, rng, sure_s=sure_s, temiz=temiz, fs=fs)
            satirlar.append(ornek_olustur(kayit))
            if ilerleme_geri_cagrisi is not None:
                ilerleme_geri_cagrisi(ortam_adi, gerceklem)
    return pd.DataFrame(satirlar)


def kalite_sutunlari(veri_cercevesi):
    return [s for s in veri_cercevesi.columns if s.startswith(KALITE_SUTUN_ONEKI)]


def oznitelik_matrisi(veri_cercevesi):
    return veri_cercevesi[list(OZELLIK_ADLARI)].to_numpy(dtype=float)
