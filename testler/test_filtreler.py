"""Filtre katmani testleri."""

import unittest

import numpy as np

from danisman.filtreler import YONTEMLER, uygun_yontemler
from danisman.filtreler.adaptif import gecikme_hatti, lms_iptal, nlms_iptal, rls_iptal
from danisman.filtreler.iir import bant_gecirgen, notch
from danisman.filtreler.taban_cizgisi import medyan_taban_cizgisi_gider
from danisman.filtreler.wavelet import (
    dongusel_kaydirmali_gurultu_azalt,
    dwt_gurultu_azalt,
    haar_ayristir,
    haar_geri_olustur,
    uygun_seviye,
)
from danisman.sinyal.ekg_kaynak import sentetik_ekg
from danisman.sinyal.kayit import Kayit

FS = 250.0
SURE_S = 8.0


def zaman_ekseni(fs=FS, sure_s=SURE_S):
    return np.arange(0, sure_s, 1.0 / fs)


def guc_orani_db(hedef, referans):
    return 10 * np.log10(np.mean(hedef ** 2) / np.mean(referans ** 2))


class HaarDonusumuTesti(unittest.TestCase):
    def test_mukemmel_yeniden_yapilanma(self):
        # Arrange
        rng = np.random.default_rng(0)

        for uzunluk in (1, 997, 4999, 5000):
            with self.subTest(uzunluk=uzunluk):
                sinyal = rng.normal(size=uzunluk)

                # Act
                geri = haar_geri_olustur(haar_ayristir(sinyal, 4), uzunluk)

                # Assert
                self.assertLess(np.max(np.abs(geri - sinyal)), 1e-9)

    def test_seviye_ornekleme_frekansiyla_artar(self):
        self.assertLessEqual(uygun_seviye(128.0), uygun_seviye(1000.0))

    def test_esikleme_gurultuyu_azaltir(self):
        # Arrange
        rng = np.random.default_rng(1)
        t = zaman_ekseni()
        temiz = np.sin(2 * np.pi * 2.0 * t)
        gurultulu = temiz + rng.normal(0, 0.3, size=t.shape)

        # Act
        temizlenmis = dwt_gurultu_azalt(gurultulu, FS, "yumusak")

        # Assert
        self.assertLess(
            np.mean((temizlenmis - temiz) ** 2), np.mean((gurultulu - temiz) ** 2)
        )

    def test_dongusel_kaydirma_hatayi_dusurur(self):
        # Arrange
        rng = np.random.default_rng(2)
        t = zaman_ekseni()
        temiz = sentetik_ekg(t, 70.0)
        gurultulu = temiz + rng.normal(0, 0.1, size=t.shape)

        # Act
        tekil = dwt_gurultu_azalt(gurultulu, FS, "yumusak")
        dongusel = dongusel_kaydirmali_gurultu_azalt(gurultulu, FS, "yumusak")

        # Assert
        self.assertLess(
            np.mean((dongusel - temiz) ** 2), np.mean((tekil - temiz) ** 2)
        )

    def test_bilinmeyen_mod_hata_verir(self):
        with self.assertRaises(ValueError):
            dwt_gurultu_azalt(np.zeros(64), FS, "bilinmeyen")


class IirFiltreTesti(unittest.TestCase):
    def test_bant_ici_gecer_bant_disi_bastirilir(self):
        # Arrange
        t = zaman_ekseni()
        bant_ici = np.sin(2 * np.pi * 10.0 * t)
        bant_disi = np.sin(2 * np.pi * 90.0 * t)
        dilim = slice(int(FS), len(t) - int(FS))

        # Act
        gecen = bant_gecirgen(bant_ici, FS)
        bastirilan = bant_gecirgen(bant_disi, FS)

        # Assert
        self.assertGreater(guc_orani_db(gecen[dilim], bant_ici[dilim]), -1.0)
        self.assertLess(guc_orani_db(bastirilan[dilim], bant_disi[dilim]), -20.0)

    def test_notch_sebeke_tonunu_siler(self):
        # Arrange
        t = zaman_ekseni()
        sebeke = 0.5 * np.sin(2 * np.pi * 50.0 * t)
        ekg = sentetik_ekg(t, 70.0)
        dilim = slice(int(FS), len(t) - int(FS))

        # Act
        cikti = notch(ekg + sebeke, FS)

        # Assert: sebeke artiklari orijinalin cok altinda
        artik = cikti[dilim] - ekg[dilim]
        self.assertLess(guc_orani_db(artik, sebeke[dilim]), -15.0)

    def test_dc_ofset_gecici_rejim_uretmez(self):
        """Buyuk DC ofsetli sinyalde filtfilt dolgusu yeterli olmalidir."""
        # Arrange
        t = zaman_ekseni()
        ekg = sentetik_ekg(t, 70.0)
        dilim = slice(int(FS), len(t) - int(FS))

        # Act
        ofsetsiz = bant_gecirgen(ekg, FS)
        ofsetli = bant_gecirgen(ekg + 5.0, FS)

        # Assert
        self.assertLess(np.max(np.abs(ofsetli[dilim] - ofsetsiz[dilim])), 1e-6)


class TabanCizgisiTesti(unittest.TestCase):
    def test_yavas_kayma_giderilir(self):
        # Arrange
        t = zaman_ekseni()
        ekg = sentetik_ekg(t, 70.0)
        kayma = 0.8 * np.sin(2 * np.pi * 0.2 * t)
        dilim = slice(int(FS), len(t) - int(FS))

        # Act
        cikti = medyan_taban_cizgisi_gider(ekg + kayma, FS)

        # Assert
        oncesi = np.mean((ekg[dilim] + kayma[dilim] - ekg[dilim]) ** 2)
        sonrasi = np.mean((cikti[dilim] - np.median(cikti[dilim]) - ekg[dilim]) ** 2)
        self.assertLess(sonrasi, 0.25 * oncesi)


class AdaptifFiltreTesti(unittest.TestCase):
    def test_gecikme_hatti_bicimi(self):
        # Arrange / Act
        matris = gecikme_hatti(np.array([1.0, 2.0, 3.0, 4.0]), 3)

        # Assert
        self.assertEqual(matris.shape, (4, 3))
        np.testing.assert_allclose(matris[3], [4.0, 3.0, 2.0])
        np.testing.assert_allclose(matris[0], [1.0, 0.0, 0.0])

    def test_adaptif_filtreler_korelasyonlu_gurultuyu_iptal_eder(self):
        # Arrange
        rng = np.random.default_rng(5)
        t = zaman_ekseni()
        temiz = sentetik_ekg(t, 70.0)
        girisim = 0.6 * np.sin(2 * np.pi * 50.0 * t + 0.4)
        ana = temiz + girisim
        referans = girisim + rng.normal(0, 0.01, size=t.shape)
        dilim = slice(int(FS), len(t) - int(FS))

        for ad, fonksiyon in (("lms", lms_iptal), ("nlms", nlms_iptal), ("rls", rls_iptal)):
            with self.subTest(yontem=ad):
                # Act
                cikti, kare_hata = fonksiyon(ana, referans)

                # Assert
                self.assertEqual(len(cikti), len(ana))
                self.assertEqual(len(kare_hata), len(ana))
                self.assertLess(
                    np.mean((cikti[dilim] - temiz[dilim]) ** 2),
                    0.2 * np.mean((ana[dilim] - temiz[dilim]) ** 2),
                )


class KayitDefteriTesti(unittest.TestCase):
    def setUp(self):
        t = zaman_ekseni()
        self.temiz = sentetik_ekg(t, 70.0)
        self.gurultulu = self.temiz + 0.2 * np.sin(2 * np.pi * 50.0 * t)

    def test_tum_yontemler_ayni_uzunlukta_cikti_uretir(self):
        # Arrange
        kayit = Kayit(sinyal=self.gurultulu, fs=FS, referans=np.zeros_like(self.gurultulu))

        for yontem in YONTEMLER:
            with self.subTest(yontem=yontem.ad):
                # Act
                cikti = yontem.uygula(kayit)

                # Assert
                self.assertEqual(len(cikti), len(self.gurultulu))
                self.assertTrue(np.all(np.isfinite(cikti)))

    def test_referanssiz_kayitta_adaptif_yontemler_elenir(self):
        # Arrange
        kayit = Kayit(sinyal=self.gurultulu, fs=FS)

        # Act
        adlar = [yontem.ad for yontem in uygun_yontemler(kayit)]

        # Assert
        self.assertNotIn("rls", adlar)
        self.assertNotIn("lms", adlar)
        self.assertIn("bant_gecirgen", adlar)


if __name__ == "__main__":
    unittest.main()
