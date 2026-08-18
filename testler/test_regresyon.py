"""Kod incelemesinde bulunan hatalarin geri donmesini engelleyen testler.

Her test, duzeltilen bir bulguya karsilik gelir; test adlari bulgunun ozunu
anlatir. Bu dosyadaki testler davranisi degil, *olcum dogrulugunu* korur.
"""

import unittest

import numpy as np

from danisman.ayarlar import KALITE_TOLERANSI_DB
from danisman.filtreler import YONTEM_SOZLUGU
from danisman.model.egitim import (
    kural_tabanli_tahminler,
    pismanlik_db,
    pismanlik_ozeti,
    ulasilabilir_en_iyi_kalite,
)
from danisman.model.kalibrasyon import kalibrasyon_olustur
from danisman.model import modeli_egit
from danisman.ozellikler import OZELLIK_ADLARI, ozellikleri_cikar
from danisman.sinyal.ortam import ORTAMLAR, kayit_uret
from danisman.tavsiye import kayit_olustur
from danisman.tepe_bulma import qrs_vurgula
from danisman.veri_seti import (
    KALITE_SUTUN_ONEKI,
    gerceklem_uretecleri,
    veri_seti_uret,
)

ORTAMLAR_TEST = ("klinik_dinlenme", "holter_ayaktan", "ambulans_nakil")
SURE_S = 6.0


class PismanlikTesti(unittest.TestCase):
    """Pismanlik, etiketin kalitesine degil ulasilabilir en iyiye gore olculur."""

    @classmethod
    def setUpClass(cls):
        cls.veri = veri_seti_uret(
            gerceklem_sayisi=4, ortam_adlari=ORTAMLAR_TEST, tohum=23, sure_s=SURE_S
        )

    def test_pismanlik_asla_negatif_olmaz(self):
        # Arrange
        tahminler = kural_tabanli_tahminler(self.veri)

        # Act
        pismanliklar = pismanlik_db(self.veri, tahminler)

        # Assert
        sonlu = pismanliklar[np.isfinite(pismanliklar)]
        self.assertGreater(sonlu.size, 0)
        self.assertGreaterEqual(float(sonlu.min()), 0.0)

    def test_referans_etiketin_kalitesi_degil_satir_maksimumudur(self):
        # Arrange
        sutunlar = [s for s in self.veri.columns if s.startswith(KALITE_SUTUN_ONEKI)]

        # Act
        ulasilabilir = ulasilabilir_en_iyi_kalite(self.veri)
        satir_maks = self.veri[sutunlar].max(axis=1).to_numpy(dtype=float)

        # Assert
        np.testing.assert_allclose(ulasilabilir, satir_maks)
        # Etiketin kalitesi tolerans kadar geride kalabilir; bu fark tam olarak
        # eski hatanin negatif pismanlik uretmesine yol aciyordu.
        fark = ulasilabilir - self.veri["en_iyi_kalite_db"].to_numpy(dtype=float)
        self.assertGreaterEqual(float(fark.min()), -1e-9)
        self.assertLessEqual(float(fark.max()), KALITE_TOLERANSI_DB + 1e-9)

    def test_kahin_tahmininin_pismanligi_sifirdir(self):
        # Arrange: her kayitta gercekten en iyi olan yontemi seç
        sutunlar = [s for s in self.veri.columns if s.startswith(KALITE_SUTUN_ONEKI)]
        kahin = [
            self.veri[sutunlar].iloc[i].idxmax()[len(KALITE_SUTUN_ONEKI):]
            for i in range(len(self.veri))
        ]

        # Act
        pismanliklar = pismanlik_db(self.veri, kahin)

        # Assert
        np.testing.assert_allclose(pismanliklar, 0.0, atol=1e-9)


class PismanlikOzetiTesti(unittest.TestCase):
    """NaN satirlar her olcutten tutarli bicimde cikarilir."""

    def test_nan_satirlar_tum_olcutlerden_ayni_sekilde_cikarilir(self):
        # Arrange: biri gecersiz (NaN) uc kayit
        pismanliklar = np.array([0.2, 2.0, np.nan])

        # Act
        ozet = pismanlik_ozeti(pismanliklar)

        # Assert: oranlar 2 gecerli kayit uzerinden, NaN ayrica raporlanir
        self.assertAlmostEqual(ozet["pratik_isabet"], 0.5)
        self.assertAlmostEqual(ozet["kotu_secim_orani"], 0.5)
        self.assertAlmostEqual(ozet["gecersiz_tahmin_orani"], 1 / 3)
        self.assertAlmostEqual(ozet["ortalama_pismanlik_db"], 1.1)

    def test_tamami_gecersizse_olcutler_nan_olur(self):
        # Act
        ozet = pismanlik_ozeti(np.array([np.nan, np.nan]))

        # Assert
        self.assertTrue(np.isnan(ozet["ortalama_pismanlik_db"]))
        self.assertAlmostEqual(ozet["gecersiz_tahmin_orani"], 1.0)


class KalibrasyonKarsilastirilabilirligiTesti(unittest.TestCase):
    """Bir yaprak-grup tablosundaki tum yontemler ayni kayitlar uzerinden ortalanir."""

    @classmethod
    def setUpClass(cls):
        cls.veri = veri_seti_uret(
            gerceklem_sayisi=5, ortam_adlari=ORTAMLAR_TEST, tohum=31, sure_s=SURE_S
        )
        cls.agac = modeli_egit(cls.veri, maks_derinlik=3)
        cls.kalibrasyon = kalibrasyon_olustur(cls.agac, cls.veri)

    def test_referanssiz_grup_adaptif_yontem_icermez(self):
        # Assert
        for anahtar, tablo in self.kalibrasyon.items():
            if not anahtar.endswith("#ref0"):
                continue
            adaptifler = [ad for ad in tablo if YONTEM_SOZLUGU[ad].referans_gerekir]
            self.assertEqual(adaptifler, [], f"{anahtar} adaptif yontem icermemeli")

    def test_referansli_grup_tum_yontemleri_icerir(self):
        # Assert: referansli grupta adaptif yontemler de tanimli olmali
        referansli = [a for a in self.kalibrasyon if a.endswith("#ref1")]
        self.assertTrue(referansli)
        for anahtar in referansli:
            tablo = self.kalibrasyon[anahtar]
            self.assertTrue(
                any(YONTEM_SOZLUGU[ad].referans_gerekir for ad in tablo),
                f"{anahtar} adaptif yontem icermeli",
            )


class DuragansizlikOfsetTesti(unittest.TestCase):
    """Hicbir oznitelik DC ofsetten etkilenmemelidir."""

    def test_tum_oznitelikler_dc_ofsete_karsi_degismezdir(self):
        # Arrange
        rng = np.random.default_rng(3)
        kayit = kayit_uret(ORTAMLAR["ambulans_nakil"], rng, sure_s=SURE_S)
        taban = ozellikleri_cikar(kayit)

        for ofset in (10.0, 100.0):
            with self.subTest(ofset=ofset):
                # Act
                kaydirilmis = kayit_olustur(
                    np.asarray(kayit.sinyal, dtype=float) + ofset, kayit.fs, kayit.referans
                )
                oz = ozellikleri_cikar(kaydirilmis)

                # Assert
                for ad in OZELLIK_ADLARI:
                    self.assertAlmostEqual(
                        oz[ad], taban[ad], places=6, msg=f"{ad} ofsete duyarli"
                    )

    def test_duragansizlik_ofsetle_sifira_cokmez(self):
        # Arrange
        rng = np.random.default_rng(3)
        kayit = kayit_uret(ORTAMLAR["ambulans_nakil"], rng, sure_s=SURE_S)

        # Act
        kaydirilmis = kayit_olustur(
            np.asarray(kayit.sinyal, dtype=float) + 100.0, kayit.fs, kayit.referans
        )

        # Assert
        self.assertGreater(ozellikleri_cikar(kaydirilmis)["duragansizlik"], 0.01)


class KisaSinyalTesti(unittest.TestCase):
    """Tepe bulma, projedeki diger filtreler gibi kisa girdileri tolere eder."""

    def test_qrs_vurgula_kisa_sinyalde_hata_vermez(self):
        rng = np.random.default_rng(0)
        for uzunluk in (2, 8, 15, 16, 40):
            with self.subTest(uzunluk=uzunluk):
                # Act
                cikti = qrs_vurgula(rng.normal(size=uzunluk), 360.0)

                # Assert
                self.assertEqual(len(cikti), uzunluk)
                self.assertTrue(np.all(np.isfinite(cikti)))


class TohumBagimsizligiTesti(unittest.TestCase):
    """Ortam x gercekleme akislari, gercekleme sayisi 1000'i assa da cakismaz."""

    def test_binden_fazla_gerceklemde_akislar_cakismaz(self):
        # Arrange
        ortam_sayisi, gerceklem_sayisi = 3, 1200

        # Act
        uretecler = gerceklem_uretecleri(20260805, ortam_sayisi, gerceklem_sayisi)
        ilk_degerler = [
            float(uretecler[o][g].random())
            for o in range(ortam_sayisi)
            for g in range(gerceklem_sayisi)
        ]

        # Assert
        self.assertEqual(len(set(ilk_degerler)), ortam_sayisi * gerceklem_sayisi)

    def test_ayni_tohum_ayni_akisi_verir(self):
        # Act
        a = gerceklem_uretecleri(7, 2, 3)[1][2].random()
        b = gerceklem_uretecleri(7, 2, 3)[1][2].random()

        # Assert
        self.assertEqual(float(a), float(b))


if __name__ == "__main__":
    unittest.main()
