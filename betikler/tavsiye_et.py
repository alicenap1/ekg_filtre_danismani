"""Tek bir kayit icin yontem tavsiyesi alir.

Kullanim:
    # Simule edilmis ortamdan kayit uret ve tavsiye al
    python3 betikler/tavsiye_et.py --ortam ambulans_nakil

    # Gercek EKG morfolojisi uzerinde
    python3 betikler/tavsiye_et.py --ortam holter_ayaktan --gercek-ekg --grafik

    # Kendi kaydiniz (CSV ya da NPY)
    python3 betikler/tavsiye_et.py --dosya olcum.csv --fs 360 --sutun ekg --referans-sutun ivme
"""

import argparse

import _yol  # noqa: F401
import numpy as np
import pandas as pd

from danisman.ayarlar import WELCH_PENCERE_S
from danisman.metrikler import metrikleri_hesapla
from danisman.raporlama import sinyal_karsilastirma_ciz
from danisman.sinyal.ekg_kaynak import gercek_ekg_kesiti
from danisman.sinyal.ortam import ORTAM_ADLARI, ORTAMLAR, kayit_uret
from danisman.tavsiye import FiltreDanismani, kayit_olustur
from danisman.veri_seti import kaydi_degerlendir


def argumanlari_ayristir():
    ayristirici = argparse.ArgumentParser(description="EKG filtre tavsiyesi")
    kaynak = ayristirici.add_mutually_exclusive_group(required=True)
    kaynak.add_argument("--ortam", choices=ORTAM_ADLARI, help="Simule edilecek olcum ortami")
    kaynak.add_argument("--dosya", help="Olculmus kayit dosyasi (.csv veya .npy)")

    ayristirici.add_argument("--gercek-ekg", action="store_true",
                             help="Simulasyonda sentetik yerine gercek EKG morfolojisi kullan")
    ayristirici.add_argument("--tohum", type=int, default=7)
    ayristirici.add_argument("--fs", type=float, help="--dosya ile zorunlu: ornekleme frekansi")
    ayristirici.add_argument("--sutun", default=None, help="CSV'de EKG sutunu adi")
    ayristirici.add_argument("--referans-sutun", default=None, help="CSV'de referans kanal sutunu")
    ayristirici.add_argument("--model", default=str(_yol.CIKTI_DIZINI / "model.json"))
    ayristirici.add_argument("--ortam-modeli", default=str(_yol.CIKTI_DIZINI / "ortam_modeli.json"))
    ayristirici.add_argument("--grafik", action="store_true", help="Karsilastirma grafigi kaydet")
    return ayristirici.parse_args()


def dosyadan_kayit_olustur(argumanlar):
    """Kullanici dosyasini dogrulayarak Kayit'a cevirir."""
    if argumanlar.fs is None or argumanlar.fs <= 0:
        raise SystemExit("--dosya kullanirken gecerli bir --fs degeri vermelisiniz")

    if argumanlar.dosya.endswith(".npy"):
        veri = np.load(argumanlar.dosya)
        sinyal = veri if veri.ndim == 1 else veri[:, 0]
        referans = None if veri.ndim == 1 or veri.shape[1] < 2 else veri[:, 1]
    elif argumanlar.dosya.endswith(".csv"):
        veri_cercevesi = pd.read_csv(argumanlar.dosya)
        sutun = argumanlar.sutun or veri_cercevesi.columns[0]
        if sutun not in veri_cercevesi.columns:
            raise SystemExit(f"CSV'de '{sutun}' sutunu yok. Sutunlar: {list(veri_cercevesi.columns)}")
        sinyal = veri_cercevesi[sutun].to_numpy(dtype=float)
        referans = None
        if argumanlar.referans_sutun:
            if argumanlar.referans_sutun not in veri_cercevesi.columns:
                raise SystemExit(f"CSV'de '{argumanlar.referans_sutun}' sutunu yok")
            referans = veri_cercevesi[argumanlar.referans_sutun].to_numpy(dtype=float)
    else:
        raise SystemExit("Desteklenen dosya bicimleri: .csv, .npy")

    # Oznitelik cikarimi Welch spektrumuna dayanir: taban cizgisi bandini
    # (0.05-0.7 Hz) ayirt edebilmek icin en az bir tam WELCH_PENCERE_S'lik
    # pencere gerekir. Daha kisa kayitlarda taban_cizgisi_orani ve
    # duragansizlik sessizce 0.0 doner ve tavsiye dayanaksiz kalir.
    en_az_ornek = int(np.ceil(WELCH_PENCERE_S * argumanlar.fs))
    if len(sinyal) < en_az_ornek:
        raise SystemExit(
            f"Kayit cok kisa: {len(sinyal)} ornek "
            f"({len(sinyal) / argumanlar.fs:.2f} s). Oznitelik cikarimi icin "
            f"en az {en_az_ornek} ornek ({WELCH_PENCERE_S:.0f} s) gerekir."
        )
    if len(sinyal) < en_az_ornek * 2:
        print(f"Uyari: kayit kisa ({len(sinyal) / argumanlar.fs:.1f} s); "
              f"spektral oznitelikler tek pencereden hesaplanacagi icin "
              f"tavsiye daha az guvenilir olabilir.\n")
    if referans is not None and len(referans) != len(sinyal):
        raise SystemExit(
            f"Referans kanal uzunlugu ({len(referans)}) EKG kanaliyla "
            f"({len(sinyal)}) eslesmiyor"
        )
    return kayit_olustur(sinyal, argumanlar.fs, referans)


def main():
    argumanlar = argumanlari_ayristir()
    danisman = FiltreDanismani.yukle(argumanlar.model, argumanlar.ortam_modeli)

    if argumanlar.ortam:
        ortam = ORTAMLAR[argumanlar.ortam]
        rng = np.random.default_rng(argumanlar.tohum)
        fs = ortam.fs_ornekle(rng)
        temiz = gercek_ekg_kesiti(fs) if argumanlar.gercek_ekg else None
        kayit = kayit_uret(ortam, rng, temiz=temiz, fs=fs)
        baslik_kaynagi = f"ortam={argumanlar.ortam}"
    else:
        kayit = dosyadan_kayit_olustur(argumanlar)
        baslik_kaynagi = f"dosya={argumanlar.dosya}"

    cikti, tavsiye = danisman.filtrele(kayit)

    print(f"Kayit: {baslik_kaynagi}, fs={kayit.fs:.0f} Hz, sure={kayit.sure_s:.1f} s, "
          f"referans kanal={'var' if kayit.referans_var else 'yok'}\n")
    print(tavsiye.ozet())

    if kayit.temiz is not None:
        metrikler = metrikleri_hesapla(kayit.temiz, cikti, kayit.fs)
        ham_metrikler = metrikleri_hesapla(kayit.temiz, kayit.sinyal, kayit.fs)
        skorlar = {ad: deger["kalite_db"] for ad, deger in kaydi_degerlendir(kayit).items()}
        en_iyi_ad = max(skorlar, key=skorlar.get)
        print("\nDogrulama (simulasyonda temiz sinyal bilindigi icin):")
        print(f"  Ham kayit           : {ham_metrikler['kalite_db']:6.2f} dB")
        print(f"  Onerilen yontem     : {metrikler['kalite_db']:6.2f} dB "
              f"(SNR {metrikler['snr_db']:.2f} dB, korelasyon {metrikler['korelasyon']:.3f})")
        print(f"  Ulasilabilecek en iyi: {skorlar[en_iyi_ad]:6.2f} dB  ({en_iyi_ad})")
        print(f"  Pismanlik           : {skorlar[en_iyi_ad] - metrikler['kalite_db']:6.2f} dB")

    if argumanlar.grafik:
        yol = _yol.CIKTI_DIZINI / "tavsiye_ornegi.png"
        sinyal_karsilastirma_ciz(
            kayit, cikti,
            f"{baslik_kaynagi} -> {tavsiye.yontem_adi}", yol, temiz=kayit.temiz,
        )
        print(f"\nGrafik kaydedildi: {yol}")


if __name__ == "__main__":
    main()
