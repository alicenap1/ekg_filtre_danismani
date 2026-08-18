"""Modeli gercek EKG morfolojisi uzerinde (gorulmemis test) dogrular.

Egitim veri seti tamamen sentetik EKG morfolojisiyle uretilmistir. Burada ayni
gurultu ortamlari, scipy'nin gercek insan EKG kaydindan (MIT-BIH tabanli, 360 Hz)
alinan kesitlerin uzerine uygulanir. Model bu morfolojiyi hic gormedigi icin bu,
gercek bir genelleme sinavidir.

Kullanim:
    python3 betikler/gercek_ekg_dogrula.py --gerceklem 20
"""

import argparse

import _yol  # noqa: F401
import numpy as np
import pandas as pd

from danisman.model.egitim import (
    kural_tabanli_tahminler,
    pismanlik_db,
    pismanlik_ozeti,
)
from danisman.ozellikler import OZELLIK_ADLARI, ozellik_vektoru
from danisman.raporlama import (
    karisiklik_matrisi_ciz,
    ortam_yontem_haritasi_ciz,
    pismanlik_karsilastirma_ciz,
    sinyal_karsilastirma_ciz,
)
from danisman.model.egitim import karisiklik_matrisi, uygun_yontem_adlari
from danisman.model.kalibrasyon import kalibrasyonlu_tahmin
from danisman.sinyal.ekg_kaynak import sakin_gercek_ekg_kesiti
from danisman.sinyal.ortam import ORTAMLAR, kayit_uret
from danisman.tavsiye import FiltreDanismani
from danisman.veri_seti import veri_seti_uret

KAYIT_SURESI_S = 10.0
SABIT_STRATEJILER = ("bant_gecirgen", "bant_gecirgen_notch", "medyan_notch")


def argumanlari_ayristir():
    ayristirici = argparse.ArgumentParser(description="Gercek EKG uzerinde dogrulama")
    ayristirici.add_argument("--gerceklem", type=int, default=20,
                             help="Her ortam icin gercek EKG kesiti sayisi")
    ayristirici.add_argument("--tohum", type=int, default=999)
    ayristirici.add_argument("--model", default=str(_yol.CIKTI_DIZINI / "model.json"))
    ayristirici.add_argument("--ortam-modeli", default=str(_yol.CIKTI_DIZINI / "ortam_modeli.json"))
    return ayristirici.parse_args()


def gercek_ekg_saglayici(ortam, rng, fs):
    """Gercek kayittan, kendi gurultusu dusuk bir 10 saniyelik kesit dondurur."""
    return sakin_gercek_ekg_kesiti(fs, rng, sure_s=KAYIT_SURESI_S)


def model_tahminleri(danisman, veri_cercevesi):
    tahminler = []
    for _, satir in veri_cercevesi.iterrows():
        x = ozellik_vektoru({ad: satir[ad] for ad in OZELLIK_ADLARI})
        uygunlar = uygun_yontem_adlari(satir["referans_var"] >= 1.0)
        tahminler.append(kalibrasyonlu_tahmin(danisman.agac, danisman.kalibrasyon, x, uygunlar))
    return np.array(tahminler, dtype=object)


def strateji_ozeti(veri_cercevesi, tahminler):
    pismanliklar = pismanlik_db(veri_cercevesi, tahminler)
    gercek = veri_cercevesi["en_iyi_yontem"].to_numpy(dtype=object)
    # NaN satirlarin her olcutten tutarli bicimde cikarilmasi icin ortak ozetleyici.
    return {
        "dogruluk": float(np.mean(tahminler == gercek)),
        **pismanlik_ozeti(pismanliklar),
    }


def main():
    argumanlar = argumanlari_ayristir()
    danisman = FiltreDanismani.yukle(argumanlar.model, argumanlar.ortam_modeli)

    print("Gercek EKG kesitleri uzerinde test veri seti uretiliyor...")
    test_cercevesi = veri_seti_uret(
        gerceklem_sayisi=argumanlar.gerceklem,
        tohum=argumanlar.tohum,
        sure_s=KAYIT_SURESI_S,
        temiz_saglayici=gercek_ekg_saglayici,
    )
    test_yolu = _yol.CIKTI_DIZINI / "gercek_ekg_test_seti.csv"
    test_cercevesi.to_csv(test_yolu, index=False, float_format="%.6f")
    print(f"Test seti: {len(test_cercevesi)} kayit -> {test_yolu}\n")

    model_tahmin = model_tahminleri(danisman, test_cercevesi)
    kural_tahmin = kural_tabanli_tahminler(test_cercevesi)

    ozetler = {
        "Karar agaci": strateji_ozeti(test_cercevesi, model_tahmin),
        "Uzman kurallari": strateji_ozeti(test_cercevesi, kural_tahmin),
    }
    for strateji in SABIT_STRATEJILER:
        sabit = np.array([strateji] * len(test_cercevesi), dtype=object)
        ozetler[f"Sabit: {strateji}"] = strateji_ozeti(test_cercevesi, sabit)

    print("GERCEK EKG UZERINDE SONUCLAR (model bu morfolojiyi hic gormedi):")
    print(f"{'Strateji':24s} {'dogruluk':>9s} {'pratik':>8s} {'pismanlik':>10s} {'>1 dB':>7s}")
    for ad, ozet in ozetler.items():
        print(f"{ad:24s} {ozet['dogruluk']:9.3f} {ozet['pratik_isabet']:8.3f} "
              f"{ozet['ortalama_pismanlik_db']:9.3f} dB {ozet['kotu_secim_orani']:6.1%}")
    print(f"{'Kahin (oracle)':24s} {1.0:9.3f} {1.0:8.3f} {0.0:9.3f} dB {0.0:6.1%}")

    ortam_dogrulugu = float(
        np.mean([
            danisman.ortami_tahmin_et(
                ozellik_vektoru({ad: satir[ad] for ad in OZELLIK_ADLARI})
            )[0] == satir["ortam"]
            for _, satir in test_cercevesi.iterrows()
        ])
    )
    print(f"\nOrtam tanima dogrulugu (gercek EKG): {ortam_dogrulugu:.3f}")

    # --- Grafikler ---------------------------------------------------------
    siniflar = sorted(set(test_cercevesi["en_iyi_yontem"]) | set(model_tahmin))
    matris = karisiklik_matrisi(
        test_cercevesi["en_iyi_yontem"].to_numpy(dtype=object), model_tahmin, siniflar
    )
    karisiklik_matrisi_ciz(
        matris, siniflar, _yol.CIKTI_DIZINI / "gercek_ekg_karisiklik.png",
        "Gercek EKG testi: yontem tahmini karisiklik matrisi",
    )
    pismanlik_karsilastirma_ciz(
        {ad: ozet["ortalama_pismanlik_db"] for ad, ozet in ozetler.items()} | {"Kahin": 0.0},
        _yol.CIKTI_DIZINI / "gercek_ekg_pismanlik.png",
        "Gercek EKG testi: stratejilerin ortalama pismanligi",
    )
    ortam_yontem_haritasi_ciz(
        pd.crosstab(test_cercevesi["ortam"], test_cercevesi["en_iyi_yontem"]),
        _yol.CIKTI_DIZINI / "gercek_ekg_ortam_haritasi.png",
    )

    ornek_ortam = "ambulans_nakil"
    rng = np.random.default_rng(argumanlar.tohum)
    fs = ORTAMLAR[ornek_ortam].fs_ornekle(rng)
    ornek_kayit = kayit_uret(
        ORTAMLAR[ornek_ortam], rng, sure_s=KAYIT_SURESI_S,
        temiz=sakin_gercek_ekg_kesiti(fs, rng, sure_s=KAYIT_SURESI_S), fs=fs,
    )
    ornek_cikti, ornek_tavsiye = danisman.filtrele(ornek_kayit)
    sinyal_karsilastirma_ciz(
        ornek_kayit, ornek_cikti,
        f"Gercek EKG + {ornek_ortam} gurultusu -> {ornek_tavsiye.yontem_adi}",
        _yol.CIKTI_DIZINI / "gercek_ekg_ornek.png", temiz=ornek_kayit.temiz,
    )

    ozet_yolu = _yol.CIKTI_DIZINI / "gercek_ekg_ozet.csv"
    pd.DataFrame(ozetler).T.to_csv(ozet_yolu, float_format="%.4f")
    print(f"\nOzet tablo: {ozet_yolu}")
    print(f"Grafikler: {_yol.CIKTI_DIZINI}/gercek_ekg_*.png")


if __name__ == "__main__":
    main()
