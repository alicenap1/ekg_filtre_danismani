"""Kor oznitelik cikarimi ve spektral yardimci testleri."""

import unittest

import numpy as np

from danisman.ozellikler import OZELLIK_ADLARI, ozellik_vektoru, ozellikleri_cikar
from danisman.sinyal.ekg_kaynak import sentetik_ekg
from danisman.sinyal.kayit import Kayit
from danisman.spektrum import bant_gucu, baskin_sebeke_frekansi, guc_spektrumu
from danisman.tepe_bulma import kalp_hizi_bpm, r_tepeleri_bul

FS = 250.0
SURE_S = 10.0


def kayit_kur(ek_bilesen=0.0, referans=None, fs=FS):
    t = np.arange(0, SURE_S, 1.0 / fs)
    sinyal = sentetik_ekg(t, 72.0) + ek_bilesen
    return Kayit(sinyal=sinyal, fs=fs, referans=referans), t


class SpektrumTesti(unittest.TestCase):
    def test_dar_bant_gucu_eksik_olculmez(self):
        """Taban cizgisi bandi gibi dar bantlar bin toplamiyla olculmelidir."""
        # Arrange
        t = np.arange(0, SURE_S, 1.0 / FS)
        sinyal = np.sin(2 * np.pi * 0.25 * t)

        # Act
        frekanslar, psd = guc_spektrumu(sinyal, FS)
        taban = bant_gucu(frekanslar, psd, 0.05, 0.7)
        yuksek = bant_gucu(frekanslar, psd, 5.0, 40.0)

        # Assert
        self.assertGreater(taban, 100 * yuksek)

    def test_sebeke_frekansi_dogru_secilir(self):
        for hedef in (50.0, 60.0):
            with self.subTest(sebeke=hedef):
                # Arrange
                t = np.arange(0, SURE_S, 1.0 / FS)
                sinyal = sentetik_ekg(t, 70.0) + 0.4 * np.sin(2 * np.pi * hedef * t)

                # Act / Assert
                self.assertEqual(baskin_sebeke_frekansi(sinyal, FS), hedef)


class TepeBulmaTesti(unittest.TestCase):
    def test_kalp_hizi_tahmini_dogru(self):
        # Arrange
        t = np.arange(0, SURE_S, 1.0 / FS)
        sinyal = sentetik_ekg(t, 72.0)

        # Act
        hiz = kalp_hizi_bpm(sinyal, FS)

        # Assert
        self.assertAlmostEqual(hiz, 72.0, delta=4.0)

    def test_duz_sinyalde_tepe_bulunmaz(self):
        self.assertEqual(len(r_tepeleri_bul(np.zeros(1000), FS)), 0)


class OznitelikTesti(unittest.TestCase):
    def test_vektor_uzunlugu_ve_sonlulugu(self):
        # Arrange
        kayit, _ = kayit_kur()

        # Act
        ozellikler = ozellikleri_cikar(kayit)
        vektor = ozellik_vektoru(ozellikler)

        # Assert
        self.assertEqual(len(vektor), len(OZELLIK_ADLARI))
        self.assertTrue(np.all(np.isfinite(vektor)))

    def test_sebeke_girisimi_orani_artar(self):
        # Arrange
        _, t = kayit_kur()
        temiz_kayit, _ = kayit_kur()
        gurultulu_kayit, _ = kayit_kur(ek_bilesen=0.5 * np.sin(2 * np.pi * 50.0 * t))

        # Act
        temiz_oran = ozellikleri_cikar(temiz_kayit)["sebeke_orani"]
        gurultulu_oran = ozellikleri_cikar(gurultulu_kayit)["sebeke_orani"]

        # Assert
        self.assertGreater(gurultulu_oran, 10 * temiz_oran)

    def test_taban_cizgisi_kaymasi_oranı_artar(self):
        # Arrange
        _, t = kayit_kur()
        temiz_kayit, _ = kayit_kur()
        kaymali_kayit, _ = kayit_kur(ek_bilesen=0.6 * np.sin(2 * np.pi * 0.2 * t))

        # Act
        temiz = ozellikleri_cikar(temiz_kayit)
        kaymali = ozellikleri_cikar(kaymali_kayit)

        # Assert
        self.assertGreater(kaymali["taban_cizgisi_orani"], temiz["taban_cizgisi_orani"])
        self.assertGreater(kaymali["taban_kayma_orani"], temiz["taban_kayma_orani"])

    def test_emg_gurultusu_yuksek_frekans_oranini_artirir(self):
        # Arrange
        rng = np.random.default_rng(3)
        _, t = kayit_kur()
        temiz_kayit, _ = kayit_kur()
        emg_kayit, _ = kayit_kur(ek_bilesen=rng.normal(0, 0.2, size=t.shape))

        # Act
        temiz = ozellikleri_cikar(temiz_kayit)["yuksek_frekans_orani"]
        emgli = ozellikleri_cikar(emg_kayit)["yuksek_frekans_orani"]

        # Assert
        self.assertGreater(emgli, temiz)

    def test_referans_yoksa_referans_oznitelikleri_sifir(self):
        # Arrange
        kayit, _ = kayit_kur()

        # Act
        ozellikler = ozellikleri_cikar(kayit)

        # Assert
        self.assertEqual(ozellikler["referans_var"], 0.0)
        self.assertEqual(ozellikler["referans_korelasyon"], 0.0)
        self.assertEqual(ozellikler["referans_sebeke_orani"], 0.0)

    def test_sebeke_referansi_hareket_referansindan_ayirt_edilir(self):
        # Arrange
        _, t = kayit_kur()
        sebeke = 0.4 * np.sin(2 * np.pi * 50.0 * t)
        hareket = 0.4 * np.sin(2 * np.pi * 1.5 * t)
        sebeke_kaydi, _ = kayit_kur(ek_bilesen=sebeke, referans=sebeke)
        hareket_kaydi, _ = kayit_kur(ek_bilesen=hareket, referans=hareket)

        # Act
        sebeke_orani = ozellikleri_cikar(sebeke_kaydi)["referans_sebeke_orani"]
        hareket_orani = ozellikleri_cikar(hareket_kaydi)["referans_sebeke_orani"]

        # Assert
        self.assertGreater(sebeke_orani, 0.5)
        self.assertLess(hareket_orani, 0.05)


if __name__ == "__main__":
    unittest.main()
