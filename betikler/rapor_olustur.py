"""Egitim veri setinden ozet grafikleri ve metin raporunu uretir.

Kullanim:
    python3 betikler/rapor_olustur.py
"""

import argparse

import _yol  # noqa: F401
import numpy as np
import pandas as pd

from danisman.model.egitim import (
    capraz_dogrula,
    karisiklik_matrisi,
    kural_tabanli_tahminler,
    model_yukle,
    pismanlik_db,
)
from danisman.raporlama import (
    karisiklik_matrisi_ciz,
    ortam_yontem_haritasi_ciz,
    oznitelik_onem_ciz,
    pismanlik_karsilastirma_ciz,
)

SABIT_STRATEJILER = ("bant_gecirgen", "bant_gecirgen_notch", "medyan_notch")


def argumanlari_ayristir():
    ayristirici = argparse.ArgumentParser(description="Ozet rapor ureteci")
    ayristirici.add_argument("--veri", default=str(_yol.CIKTI_DIZINI / "veri_seti.csv"))
    ayristirici.add_argument("--model", default=str(_yol.CIKTI_DIZINI / "model.json"))
    return ayristirici.parse_args()


def rapor_metni(veri_cercevesi, agac, ustveri, pismanliklar):
    satirlar = [
        "EKG GURULTU FILTRELEME DANISMANI - OZET RAPOR",
        "=" * 60,
        f"Egitim kaydi sayisi      : {len(veri_cercevesi)}",
        f"Ortam sayisi             : {veri_cercevesi['ortam'].nunique()}",
        f"Farkli en-iyi yontem     : {veri_cercevesi['en_iyi_yontem'].nunique()}",
        f"Secilen agac derinligi   : {ustveri.get('secilen_derinlik')}",
        "",
        "IC ICE CAPRAZ DOGRULAMA (5 kat, yansiz):",
    ]
    ic_ice = ustveri.get("ic_ice_capraz_dogrulama", {})
    capraz = ustveri.get("capraz_dogrulama", {})
    satirlar += [
        f"  Dogruluk               : {ic_ice.get('dogruluk', float('nan')):.3f}",
        f"  Pratik isabet (<=0.5dB): {ic_ice.get('pratik_isabet', float('nan')):.3f}",
        f"  Ortalama pismanlik     : {ic_ice.get('ortalama_pismanlik_db', float('nan')):.3f} dB",
        f"  1 dB ustu hata orani   : {ic_ice.get('kotu_secim_orani', float('nan')):.1%}",
        f"  Kat basina secilen derinlik: {ic_ice.get('kat_derinlikleri')}",
        "",
        "SABIT DERINLIKTE CAPRAZ DOGRULAMA (karsilastirma icin; derinlik ayni",
        "katlarda secildigi icin secim yanliligi tasir, manset rakam degildir):",
        f"  Dogruluk               : {capraz.get('dogruluk', float('nan')):.3f}",
        f"  Pratik isabet (<=0.5dB): {capraz.get('pratik_isabet', float('nan')):.3f}",
        f"  Ortalama pismanlik     : {capraz.get('ortalama_pismanlik_db', float('nan')):.3f} dB",
        f"  1 dB ustu hata orani   : {capraz.get('kotu_secim_orani', float('nan')):.1%}",
        "",
        "STRATEJI KARSILASTIRMASI (ortalama pismanlik, dB):",
    ]
    satirlar += [f"  {ad:28s} {deger:6.3f}" for ad, deger in pismanliklar.items()]

    satirlar += ["", "ORTAM BASINA EN IYI YONTEM:"]
    capraz_tablo = pd.crosstab(veri_cercevesi["ortam"], veri_cercevesi["en_iyi_yontem"])
    for ortam in capraz_tablo.index:
        sirali = capraz_tablo.loc[ortam].sort_values(ascending=False)
        baskin = ", ".join(
            f"{yontem} ({sayi})" for yontem, sayi in sirali.items() if sayi > 0
        )
        satirlar.append(f"  {ortam:28s} {baskin}")

    satirlar += ["", "OZNITELIK ONEMLERI:"]
    for ad, onem in sorted(agac.oznitelik_onemleri().items(), key=lambda i: -i[1]):
        if onem > 0:
            satirlar.append(f"  {ad:28s} {onem:.3f}")

    satirlar += ["", "KARAR KURALLARI:", agac.kurallar_metni()]
    return "\n".join(satirlar)


def main():
    argumanlar = argumanlari_ayristir()
    veri_cercevesi = pd.read_csv(argumanlar.veri)
    agac, _, ustveri = model_yukle(argumanlar.model)

    derinlik = ustveri.get("secilen_derinlik", 4)
    sonuc = capraz_dogrula(veri_cercevesi, maks_derinlik=derinlik)
    kural_tahminleri = kural_tabanli_tahminler(veri_cercevesi)

    pismanliklar = {
        "Karar agaci (CV)": float(np.nanmean(pismanlik_db(veri_cercevesi, sonuc["tahminler"]))),
        "Uzman kurallari": float(np.nanmean(pismanlik_db(veri_cercevesi, kural_tahminleri))),
    }
    for strateji in SABIT_STRATEJILER:
        sabit = np.array([strateji] * len(veri_cercevesi), dtype=object)
        pismanliklar[f"Sabit: {strateji}"] = float(
            np.nanmean(pismanlik_db(veri_cercevesi, sabit))
        )
    pismanliklar["Kahin"] = 0.0

    siniflar = sorted(set(veri_cercevesi["en_iyi_yontem"]) | set(sonuc["tahminler"]))
    matris = karisiklik_matrisi(
        veri_cercevesi["en_iyi_yontem"].to_numpy(dtype=object), sonuc["tahminler"], siniflar
    )

    ciktilar = [
        ortam_yontem_haritasi_ciz(
            pd.crosstab(veri_cercevesi["ortam"], veri_cercevesi["en_iyi_yontem"]),
            _yol.CIKTI_DIZINI / "ortam_yontem_haritasi.png",
        ),
        karisiklik_matrisi_ciz(
            matris, siniflar, _yol.CIKTI_DIZINI / "karisiklik_matrisi.png",
            "Capraz dogrulama: yontem tahmini karisiklik matrisi",
        ),
        pismanlik_karsilastirma_ciz(pismanliklar, _yol.CIKTI_DIZINI / "pismanlik_karsilastirma.png"),
        oznitelik_onem_ciz(agac.oznitelik_onemleri(), _yol.CIKTI_DIZINI / "oznitelik_onemleri.png"),
    ]

    rapor_yolu = _yol.CIKTI_DIZINI / "rapor.txt"
    rapor_yolu.write_text(
        rapor_metni(veri_cercevesi, agac, ustveri, pismanliklar) + "\n", encoding="utf-8"
    )

    print(rapor_metni(veri_cercevesi, agac, ustveri, pismanliklar))
    print(f"\nRapor kaydedildi: {rapor_yolu}")
    for yol in ciktilar:
        print(f"Grafik kaydedildi: {yol}")


if __name__ == "__main__":
    main()
