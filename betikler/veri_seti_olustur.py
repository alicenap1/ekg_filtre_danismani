"""Etiketli egitim veri setini uretir.

Kullanim:
    python3 betikler/veri_seti_olustur.py --gerceklem 50
"""

import argparse
import time

import _yol  # noqa: F401  (proje kokunu sys.path'e ekler)
import pandas as pd

from danisman.ayarlar import VARSAYILAN_TOHUM
from danisman.sinyal.ortam import ORTAM_ADLARI
from danisman.veri_seti import veri_seti_uret


def argumanlari_ayristir():
    ayristirici = argparse.ArgumentParser(description="EKG gurultu veri seti ureteci")
    ayristirici.add_argument("--gerceklem", type=int, default=50,
                             help="Her ortam icin uretilecek kayit sayisi")
    ayristirici.add_argument("--tohum", type=int, default=VARSAYILAN_TOHUM)
    ayristirici.add_argument("--sure", type=float, default=10.0,
                             help="Kayit suresi (saniye)")
    ayristirici.add_argument("--cikti", default=str(_yol.CIKTI_DIZINI / "veri_seti.csv"))
    return ayristirici.parse_args()


def main():
    argumanlar = argumanlari_ayristir()
    toplam = argumanlar.gerceklem * len(ORTAM_ADLARI)
    sayac = {"islenen": 0}
    baslangic = time.time()

    def ilerleme(ortam_adi, gerceklem):
        sayac["islenen"] += 1
        if sayac["islenen"] % 25 == 0 or sayac["islenen"] == toplam:
            gecen = time.time() - baslangic
            print(f"  {sayac['islenen']:4d}/{toplam}  ({gecen:5.1f} s)  son ortam: {ortam_adi}")

    print(f"{len(ORTAM_ADLARI)} ortam x {argumanlar.gerceklem} gercekleme = {toplam} kayit")
    veri_cercevesi = veri_seti_uret(
        gerceklem_sayisi=argumanlar.gerceklem,
        tohum=argumanlar.tohum,
        sure_s=argumanlar.sure,
        ilerleme_geri_cagrisi=ilerleme,
    )
    veri_cercevesi.to_csv(argumanlar.cikti, index=False, float_format="%.6f")

    print(f"\nVeri seti kaydedildi: {argumanlar.cikti}")
    print("\nOrtam basina en iyi yontem dagilimi:")
    with pd.option_context("display.width", 200, "display.max_columns", 50):
        print(pd.crosstab(veri_cercevesi["ortam"], veri_cercevesi["en_iyi_yontem"]))
    print("\nEtiket dagilimi:")
    print(veri_cercevesi["en_iyi_yontem"].value_counts().to_string())


if __name__ == "__main__":
    main()
