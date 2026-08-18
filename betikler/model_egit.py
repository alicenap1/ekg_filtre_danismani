"""Karar agacini egitir, capraz dogrular ve temel yaklasimlarla karsilastirir.

Kullanim:
    python3 betikler/model_egit.py
"""

import argparse
import json

import _yol  # noqa: F401
import numpy as np
import pandas as pd

from danisman.filtreler import YONTEM_ADLARI
from danisman.model.egitim import (
    PRATIK_ESDEGERLIK_DB,
    capraz_dogrula,
    derinlik_tara,
    en_iyi_derinlik,
    ic_ice_capraz_dogrula,
    kural_tabanli_tahminler,
    model_kaydet,
    modeli_egit,
    pismanlik_db,
    pismanlik_ozeti,
)
from danisman.model.kalibrasyon import kalibrasyon_olustur

SABIT_STRATEJILER = ("bant_gecirgen", "bant_gecirgen_notch", "medyan_notch")


def argumanlari_ayristir():
    ayristirici = argparse.ArgumentParser(description="Yontem secici model egitimi")
    ayristirici.add_argument("--veri", default=str(_yol.CIKTI_DIZINI / "veri_seti.csv"))
    ayristirici.add_argument("--model", default=str(_yol.CIKTI_DIZINI / "model.json"))
    ayristirici.add_argument("--ortam_modeli", default=str(_yol.CIKTI_DIZINI / "ortam_modeli.json"))
    return ayristirici.parse_args()


def sabit_strateji_pismanligi(veri_cercevesi, yontem_adi):
    """Her kayda ayni yontemi uygulayan sabit stratejinin ortalama pismanligi."""
    if yontem_adi not in YONTEM_ADLARI:
        raise ValueError(f"Bilinmeyen yontem: {yontem_adi}")
    tahminler = np.array([yontem_adi] * len(veri_cercevesi), dtype=object)
    return float(np.nanmean(pismanlik_db(veri_cercevesi, tahminler)))


def main():
    argumanlar = argumanlari_ayristir()
    veri_cercevesi = pd.read_csv(argumanlar.veri)
    print(f"Veri seti: {len(veri_cercevesi)} kayit, "
          f"{veri_cercevesi['en_iyi_yontem'].nunique()} farkli en-iyi yontem\n")

    print("Derinlik taramasi (5 kat capraz dogrulama):")
    tarama = derinlik_tara(veri_cercevesi)
    for satir in tarama:
        print(f"  derinlik={satir['maks_derinlik']:2d}  dogruluk={satir['dogruluk']:.3f}  "
              f"ortalama pismanlik={satir['ortalama_pismanlik_db']:.3f} dB")
    secilen_derinlik = en_iyi_derinlik(tarama)
    print(f"  -> secilen derinlik: {secilen_derinlik}\n")

    # Yansiz basarim tahmini: derinlik secimi her dis katin *icinde* yeniden
    # yapilir. Yukaridaki tarama yalnizca nihai modelin derinligini belirlemek ve
    # egriyi gostermek icindir; ayni katlar uzerinden raporlanan skor secim
    # yanliligi tasir, o yuzden manset rakam olarak ic ice CV kullanilir.
    ic_ice = ic_ice_capraz_dogrula(veri_cercevesi)
    sonuc = capraz_dogrula(veri_cercevesi, maks_derinlik=secilen_derinlik)
    print(f"Ic ice CV (yansiz)      : dogruluk={ic_ice['dogruluk']:.3f}  "
          f"pratik isabet={ic_ice['pratik_isabet']:.3f}  "
          f"ortalama pismanlik={ic_ice['ortalama_pismanlik_db']:.3f} dB  "
          f"kat derinlikleri={ic_ice['kat_derinlikleri']}\n")

    kural_tahminleri = kural_tabanli_tahminler(veri_cercevesi)
    kural_pismanligi = pismanlik_db(veri_cercevesi, kural_tahminleri)
    kural_ozeti = pismanlik_ozeti(kural_pismanligi)
    kural_dogrulugu = float(
        np.mean(kural_tahminleri == veri_cercevesi["en_iyi_yontem"].to_numpy(dtype=object))
    )

    print("Karsilastirma (dusuk pismanlik = iyi):")
    print(f"  Karar agaci (ic ice CV): dogruluk={ic_ice['dogruluk']:.3f}  "
          f"pratik isabet={ic_ice['pratik_isabet']:.3f}  "
          f"ortalama pismanlik={ic_ice['ortalama_pismanlik_db']:.3f} dB  "
          f"1 dB ustu hata orani={ic_ice['kotu_secim_orani']:.1%}")
    print(f"  Karar agaci (CV)      : dogruluk={sonuc['dogruluk']:.3f}  "
          f"pratik isabet={sonuc['pratik_isabet']:.3f}  "
          f"ortalama pismanlik={sonuc['ortalama_pismanlik_db']:.3f} dB  "
          f"1 dB ustu hata orani={sonuc['kotu_secim_orani']:.1%}")
    print(f"  Uzman kurallari       : dogruluk={kural_dogrulugu:.3f}  "
          f"pratik isabet={kural_ozeti['pratik_isabet']:.3f}  "
          f"ortalama pismanlik={kural_ozeti['ortalama_pismanlik_db']:.3f} dB  "
          f"1 dB ustu hata orani={kural_ozeti['kotu_secim_orani']:.1%}")
    for strateji in SABIT_STRATEJILER:
        ortalama = sabit_strateji_pismanligi(veri_cercevesi, strateji)
        print(f"  Sabit '{strateji}'{' ' * max(0, 15 - len(strateji))}: "
              f"ortalama pismanlik={ortalama:.3f} dB")
    print(f"  Kahin (oracle)        : ortalama pismanlik=0.000 dB\n")

    agac = modeli_egit(veri_cercevesi, maks_derinlik=secilen_derinlik)
    kalibrasyon = kalibrasyon_olustur(agac, veri_cercevesi)
    ustveri = {
        "kayit_sayisi": int(len(veri_cercevesi)),
        # Manset (yansiz) rakam: derinlik secimi dis katlarin icine alinmistir.
        "ic_ice_capraz_dogrulama": {
            "dogruluk": ic_ice["dogruluk"],
            "pratik_isabet": ic_ice["pratik_isabet"],
            "ortalama_pismanlik_db": ic_ice["ortalama_pismanlik_db"],
            "medyan_pismanlik_db": ic_ice["medyan_pismanlik_db"],
            "kotu_secim_orani": ic_ice["kotu_secim_orani"],
            "kat_derinlikleri": ic_ice["kat_derinlikleri"],
        },
        # Sabit derinlikte CV: derinlik ayni katlarda secildigi icin iyimser
        # yanlidir, yalnizca karsilastirma amaciyla saklanir.
        "capraz_dogrulama": {
            "dogruluk": sonuc["dogruluk"],
            "pratik_isabet": sonuc["pratik_isabet"],
            "ortalama_pismanlik_db": sonuc["ortalama_pismanlik_db"],
            "medyan_pismanlik_db": sonuc["medyan_pismanlik_db"],
            "kotu_secim_orani": sonuc["kotu_secim_orani"],
            "not": "derinlik ayni katlarda secildi; secim yanliligi tasir",
        },
        "kural_tabanli": {
            "dogruluk": kural_dogrulugu,
            "ortalama_pismanlik_db": kural_ozeti["ortalama_pismanlik_db"],
            "pratik_isabet": kural_ozeti["pratik_isabet"],
        },
        "secilen_derinlik": secilen_derinlik,
    }
    model_kaydet(argumanlar.model, agac, ustveri, kalibrasyon)
    print(f"Model kaydedildi: {argumanlar.model}")

    kural_yolu = _yol.CIKTI_DIZINI / "karar_kurallari.txt"
    kural_yolu.write_text(agac.kurallar_metni() + "\n", encoding="utf-8")
    print(f"Karar kurallari kaydedildi: {kural_yolu}")

    onemler = sorted(agac.oznitelik_onemleri().items(), key=lambda ikili: -ikili[1])
    print("\nEn onemli oznitelikler:")
    for ad, onem in onemler[:8]:
        if onem > 0:
            print(f"  {ad:26s} {onem:.3f}")

    ortam_sonuc = capraz_dogrula(veri_cercevesi, hedef_sutun="ortam", maks_derinlik=8,
                                  kalibrasyon_kullan=False)
    ortam_agaci = modeli_egit(veri_cercevesi, hedef_sutun="ortam", maks_derinlik=8)
    model_kaydet(argumanlar.ortam_modeli, ortam_agaci,
                 {"capraz_dogrulama_dogrulugu": ortam_sonuc["dogruluk"]})
    print(f"\nOrtam siniflandirici CV dogrulugu: {ortam_sonuc['dogruluk']:.3f}")
    print(f"Ortam modeli kaydedildi: {argumanlar.ortam_modeli}")

    ozet_yolu = _yol.CIKTI_DIZINI / "egitim_ozeti.json"
    ozet_yolu.write_text(
        json.dumps(
            {
                "derinlik_taramasi": tarama,
                **ustveri,
                "ortam_siniflandirici_dogrulugu": ortam_sonuc["dogruluk"],
            },
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Egitim ozeti kaydedildi: {ozet_yolu}")


if __name__ == "__main__":
    main()
