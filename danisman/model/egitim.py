"""Model egitimi, capraz dogrulama ve basarim olcumu.

Dogruluk (accuracy) tek basina yaniltici bir olcuttur: iki yontem birbirine 0.2 dB
yakinsa yanlis olani secmek pratikte zarar vermez. Bu yuzden asil olcut
"pismanlik" (regret): secilen yontemin kalite skoru ile o kayitta ulasilabilecek
en iyi kalite skoru arasindaki dB farki.
"""

import json

import numpy as np

from ..ayarlar import (
    AGAC_MAKS_DERINLIK,
    AGAC_MIN_YAPRAK_ORNEGI,
    CAPRAZ_DOGRULAMA_KAT_SAYISI,
    VARSAYILAN_TOHUM,
)
from ..filtreler import YONTEM_SOZLUGU
from ..ozellikler import OZELLIK_ADLARI
from ..veri_seti import KALITE_SUTUN_ONEKI, oznitelik_matrisi
from .kalibrasyon import kalibrasyon_olustur, kalibrasyonlu_tahmin
from .karar_agaci import KararAgaci
from .kural_tabanli import kural_tabanli_tavsiye

PRATIK_ESDEGERLIK_DB = 0.5  # bu farkin altindaki secim pratikte "dogru" sayilir


def uygun_yontem_adlari(referans_var):
    """Cihazda referans kanal yoksa adaptif yontemler aday listesinden cikar."""
    return tuple(
        ad for ad, yontem in YONTEM_SOZLUGU.items()
        if not yontem.referans_gerekir or referans_var
    )


def kural_tabanli_tahminler(veri_cercevesi):
    tahminler = []
    for _, satir in veri_cercevesi.iterrows():
        ozellikler = {ad: float(satir[ad]) for ad in OZELLIK_ADLARI}
        uygunlar = uygun_yontem_adlari(satir["referans_var"] >= 1.0)
        yontem, _ = kural_tabanli_tavsiye(ozellikler, uygunlar)
        tahminler.append(yontem)
    return np.array(tahminler, dtype=object)


def ulasilabilir_en_iyi_kalite(veri_cercevesi):
    """Her kayitta *ulasilabilecek* en yuksek kalite skoru (dB).

    `en_iyi_kalite_db` sutunu bu is icin kullanilamaz: `en_iyi_yontemi_sec`,
    KALITE_TOLERANSI_DB icindeki yontemler arasinda bilerek daha ucuz olani
    secer, dolayisiyla o sutun satirin maksimumu degil "etiketlenen" yontemin
    kalitesidir. Aradaki fark (tolerans kadar) pismanligin negatif cikmasina,
    yani olcutun tanim geregi imkansiz degerler uretmesine yol acar.

    Tanimsiz (NaN) kalite sutunlari o kayitta calistirilamayan yontemlere aittir
    ve dogal olarak maksimumun disinda kalir.
    """
    sutunlar = [s for s in veri_cercevesi.columns if s.startswith(KALITE_SUTUN_ONEKI)]
    if not sutunlar:
        return np.full(len(veri_cercevesi), np.nan)
    return veri_cercevesi[sutunlar].max(axis=1, skipna=True).to_numpy(dtype=float)


def pismanlik_db(veri_cercevesi, tahminler):
    """Her kayit icin: ulasilabilecek en iyi kalite - secilen yontemin kalitesi (dB).

    Tanim geregi negatif olamaz; tahmin edilen yontem o kayitta
    calistirilamiyorsa NaN dondurulur.
    """
    en_iyiler = ulasilabilir_en_iyi_kalite(veri_cercevesi)
    degerler = []
    for (_, satir), tahmin, en_iyi in zip(veri_cercevesi.iterrows(), tahminler, en_iyiler):
        sutun = f"{KALITE_SUTUN_ONEKI}{tahmin}"
        if sutun not in veri_cercevesi.columns or not np.isfinite(satir.get(sutun, np.nan)):
            degerler.append(np.nan)
            continue
        degerler.append(float(en_iyi - satir[sutun]))
    return np.array(degerler, dtype=float)


def karisiklik_matrisi(gercek, tahmin, siniflar):
    indeksler = {sinif: i for i, sinif in enumerate(siniflar)}
    matris = np.zeros((len(siniflar), len(siniflar)), dtype=int)
    for gercek_etiket, tahmin_etiketi in zip(gercek, tahmin):
        if gercek_etiket in indeksler and tahmin_etiketi in indeksler:
            matris[indeksler[gercek_etiket], indeksler[tahmin_etiketi]] += 1
    return matris


def katmanli_katlar(etiketler, kat_sayisi=CAPRAZ_DOGRULAMA_KAT_SAYISI, tohum=VARSAYILAN_TOHUM):
    """Sinif dagilimini koruyan k-kat bolme (indeks listeleri dondurur)."""
    rng = np.random.default_rng(tohum)
    katlar = [[] for _ in range(kat_sayisi)]
    for sinif in np.unique(etiketler):
        indeksler = np.flatnonzero(etiketler == sinif)
        rng.shuffle(indeksler)
        for sira, indeks in enumerate(indeksler):
            katlar[sira % kat_sayisi].append(int(indeks))
    return [np.array(sorted(kat), dtype=int) for kat in katlar]


def capraz_dogrula(veri_cercevesi, hedef_sutun="en_iyi_yontem",
                    kat_sayisi=CAPRAZ_DOGRULAMA_KAT_SAYISI,
                    maks_derinlik=AGAC_MAKS_DERINLIK,
                    min_yaprak_ornegi=AGAC_MIN_YAPRAK_ORNEGI,
                    kalibrasyon_kullan=True):
    """Katmanli k-kat capraz dogrulama; dogruluk ve pismanlik dondurur.

    kalibrasyon_kullan=True yalnizca yontem secimi hedefi icin anlamlidir; ortam
    siniflandirma gibi hedeflerde tahmin dogrudan agactan alinir.
    """
    X = oznitelik_matrisi(veri_cercevesi)
    y = veri_cercevesi[hedef_sutun].to_numpy(dtype=object)
    referans_bayraklari = veri_cercevesi["referans_var"].to_numpy(dtype=float)
    katlar = katmanli_katlar(y, kat_sayisi)

    tum_tahminler = np.empty(len(y), dtype=object)
    for kat in katlar:
        egitim_maskesi = np.ones(len(y), dtype=bool)
        egitim_maskesi[kat] = False
        agac = KararAgaci(OZELLIK_ADLARI, maks_derinlik, min_yaprak_ornegi)
        agac.egit(X[egitim_maskesi], y[egitim_maskesi])

        if not kalibrasyon_kullan:
            tum_tahminler[kat] = agac.tahmin_et(X[kat])
            continue

        kalibrasyon = kalibrasyon_olustur(agac, veri_cercevesi[egitim_maskesi])
        tum_tahminler[kat] = [
            kalibrasyonlu_tahmin(agac, kalibrasyon, X[indeks],
                                 uygun_yontem_adlari(referans_bayraklari[indeks] >= 1.0))
            for indeks in kat
        ]

    dogruluk = float(np.mean(tum_tahminler == y))
    sonuc = {"dogruluk": dogruluk, "tahminler": tum_tahminler}
    if "en_iyi_kalite_db" in veri_cercevesi.columns and hedef_sutun == "en_iyi_yontem":
        pismanliklar = pismanlik_db(veri_cercevesi, tum_tahminler)
        sonuc.update(pismanlik_ozeti(pismanliklar))
    return sonuc


def pismanlik_ozeti(pismanliklar):
    """Pismanlik dizisinden ozet olcutler.

    NaN satirlar (tahmin edilen yontem o kayitta calistirilamiyor) her olcutten
    tutarli bicimde cikarilir ve ayrica `gecersiz_tahmin_orani` olarak
    raporlanir. `np.nanmean(pismanliklar > 1.0)` gibi bir kullanim yanlis olurdu:
    karsilastirma NaN'dan once degerlendirildigi icin `nan > 1.0` da
    `nan <= 0.5` de False olur; ayni satir hem "kotu secim degil" (olcutu
    iyilestirir) hem "pratik isabet degil" (olcutu kotulestirir) sayilir.
    """
    pismanliklar = np.asarray(pismanliklar, dtype=float)
    sonlu = np.isfinite(pismanliklar)
    gecerli = pismanliklar[sonlu]
    if gecerli.size == 0:
        return {
            "ortalama_pismanlik_db": float("nan"),
            "medyan_pismanlik_db": float("nan"),
            "kotu_secim_orani": float("nan"),
            "pratik_isabet": float("nan"),
            "gecersiz_tahmin_orani": float(np.mean(~sonlu)) if sonlu.size else 0.0,
        }
    return {
        "ortalama_pismanlik_db": float(np.mean(gecerli)),
        "medyan_pismanlik_db": float(np.median(gecerli)),
        "kotu_secim_orani": float(np.mean(gecerli > 1.0)),
        "pratik_isabet": float(np.mean(gecerli <= PRATIK_ESDEGERLIK_DB)),
        "gecersiz_tahmin_orani": float(np.mean(~sonlu)),
    }


def derinlik_tara(veri_cercevesi, derinlikler=(2, 3, 4, 5, 6, 8), hedef_sutun="en_iyi_yontem"):
    """Asiri uyumu onlemek icin agac derinligini capraz dogrulamayla secer."""
    satirlar = []
    for derinlik in derinlikler:
        sonuc = capraz_dogrula(veri_cercevesi, hedef_sutun, maks_derinlik=derinlik)
        satirlar.append({
            "maks_derinlik": derinlik,
            "dogruluk": sonuc["dogruluk"],
            "ortalama_pismanlik_db": sonuc.get("ortalama_pismanlik_db", np.nan),
        })
    return satirlar


def ic_ice_capraz_dogrula(veri_cercevesi, derinlikler=(2, 3, 4, 5, 6, 8),
                           hedef_sutun="en_iyi_yontem",
                           kat_sayisi=CAPRAZ_DOGRULAMA_KAT_SAYISI):
    """Derinlik secimini dis dongunun icine alan ic ice capraz dogrulama.

    `derinlik_tara` ile derinligi secip ayni katlar uzerinde `capraz_dogrula`
    calistirmak iyimser yanli bir sayi uretir: derinligi seçen bilgi test
    katlarindan gelmistir, dolayisiyla sonuc held-out bir tahmin degildir. Burada
    her dis kat icin derinlik yalnizca o katin egitim bolumunde, ayri bir ic
    capraz dogrulamayla secilir; test kati secime hic katilmaz.
    """
    X = oznitelik_matrisi(veri_cercevesi)
    y = veri_cercevesi[hedef_sutun].to_numpy(dtype=object)
    referans_bayraklari = veri_cercevesi["referans_var"].to_numpy(dtype=float)
    katlar = katmanli_katlar(y, kat_sayisi)

    tum_tahminler = np.empty(len(y), dtype=object)
    secilen_derinlikler = []
    for kat in katlar:
        egitim_maskesi = np.ones(len(y), dtype=bool)
        egitim_maskesi[kat] = False
        ic_veri = veri_cercevesi[egitim_maskesi]

        derinlik = en_iyi_derinlik(derinlik_tara(ic_veri, derinlikler, hedef_sutun))
        secilen_derinlikler.append(derinlik)

        agac = KararAgaci(OZELLIK_ADLARI, derinlik, AGAC_MIN_YAPRAK_ORNEGI)
        agac.egit(X[egitim_maskesi], y[egitim_maskesi])
        kalibrasyon = kalibrasyon_olustur(agac, ic_veri)
        tum_tahminler[kat] = [
            kalibrasyonlu_tahmin(agac, kalibrasyon, X[indeks],
                                 uygun_yontem_adlari(referans_bayraklari[indeks] >= 1.0))
            for indeks in kat
        ]

    sonuc = {
        "dogruluk": float(np.mean(tum_tahminler == y)),
        "tahminler": tum_tahminler,
        "kat_derinlikleri": secilen_derinlikler,
    }
    if "en_iyi_kalite_db" in veri_cercevesi.columns and hedef_sutun == "en_iyi_yontem":
        sonuc.update(pismanlik_ozeti(pismanlik_db(veri_cercevesi, tum_tahminler)))
    return sonuc


def en_iyi_derinlik(tarama_satirlari):
    """Pismanligi en dusuk derinlik; esitlikte daha sig (yorumlanabilir) agac."""
    return min(
        tarama_satirlari,
        key=lambda satir: (round(satir["ortalama_pismanlik_db"], 3), satir["maks_derinlik"]),
    )["maks_derinlik"]


def modeli_egit(veri_cercevesi, hedef_sutun="en_iyi_yontem", maks_derinlik=AGAC_MAKS_DERINLIK):
    X = oznitelik_matrisi(veri_cercevesi)
    y = veri_cercevesi[hedef_sutun].to_numpy(dtype=object)
    return KararAgaci(OZELLIK_ADLARI, maks_derinlik).egit(X, y)


def model_kaydet(yol, agac, ustveri=None, kalibrasyon=None):
    icerik = {
        "agac": agac.sozluge_cevir(),
        "kalibrasyon": kalibrasyon or {},
        "ustveri": ustveri or {},
    }
    with open(yol, "w", encoding="utf-8") as dosya:
        json.dump(icerik, dosya, ensure_ascii=False, indent=2)
    return yol


def model_yukle(yol):
    """(agac, kalibrasyon, ustveri) uclusunu dondurur."""
    with open(yol, encoding="utf-8") as dosya:
        icerik = json.load(dosya)
    return (
        KararAgaci.sozlukten_yukle(icerik["agac"]),
        icerik.get("kalibrasyon", {}),
        icerik.get("ustveri", {}),
    )
