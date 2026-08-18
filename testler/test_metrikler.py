"""Metrikler, etiketleme ve veri seti uretimi testleri."""

import unittest

import numpy as np

from danisman.metrikler import (
    degerlendirme_dilimi,
    en_iyi_yontemi_sec,
    korelasyon,
    metrikleri_hesapla,
    r_genlik_hatasi,
    snr_db,
)
from danisman.ozellikler import OZELLIK_ADLARI
from danisman.sinyal.ekg_kaynak import sentetik_ekg
from danisman.sinyal.ortam import ORTAMLAR, kayit_uret
from danisman.veri_seti import KALITE_SUTUN_ONEKI, ornek_olustur, veri_seti_uret

FS = 250.0
SURE_S = 6.0


class MetrikTesti(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(0, SURE_S, 1.0 / FS)
        self.temiz = sentetik_ekg(self.t, 70.0)

    def test_ayni_sinyalde_snr_yuksek(self):
        self.assertGreater(snr_db(self.temiz, self.temiz.copy()), 50.0)

    def test_gurultu_arttikca_snr_duser(self):
        # Arrange
        rng = np.random.default_rng(0)
        az = self.temiz + rng.normal(0, 0.02, size=self.t.shape)
        cok = self.temiz + rng.normal(0, 0.2, size=self.t.shape)

        # Act / Assert
        self.assertGreater(snr_db(self.temiz, az), snr_db(self.temiz, cok))

    def test_korelasyon_sabit_sinyalde_sifir(self):
        self.assertEqual(korelasyon(self.temiz, np.ones_like(self.temiz)), 0.0)

    def test_qrs_duzlestirilmesi_cezalandirilir(self):
        # Arrange: R tepelerini yariya indiren bir "filtre" ciktisi
        bozuk = self.temiz.copy()
        bozuk[bozuk > 0.5] *= 0.5

        # Act
        hata = r_genlik_hatasi(self.temiz, bozuk, FS)
        metrikler = metrikleri_hesapla(self.temiz, bozuk, FS)

        # Assert
        self.assertGreater(hata, 0.1)
        self.assertLess(metrikler["kalite_db"], metrikler["snr_db"])

    def test_degerlendirme_dilimi_yakinsama_bolgesini_atlar(self):
        # Act
        dilim = degerlendirme_dilimi(int(SURE_S * FS), FS)

        # Assert
        self.assertGreaterEqual(dilim.start, int(0.4 * FS))
        self.assertLess(dilim.stop, int(SURE_S * FS))

    def test_esitlikte_ucuz_yontem_secilir(self):
        # Arrange: iki yontem tolerans icinde esdeger
        skorlar = {"ucuz": 10.0, "pahali": 10.3}
        maliyetler = {"ucuz": 1.0, "pahali": 6.0}

        # Act / Assert
        self.assertEqual(en_iyi_yontemi_sec(skorlar, maliyetler), "ucuz")

    def test_belirgin_farkta_iyi_yontem_secilir(self):
        # Arrange
        skorlar = {"ucuz": 10.0, "pahali": 14.0}
        maliyetler = {"ucuz": 1.0, "pahali": 6.0}

        # Act / Assert
        self.assertEqual(en_iyi_yontemi_sec(skorlar, maliyetler), "pahali")

    def test_bos_skor_hata_verir(self):
        with self.assertRaises(ValueError):
            en_iyi_yontemi_sec({}, {})


class VeriSetiTesti(unittest.TestCase):
    def test_ornek_satiri_beklenen_alanlari_icerir(self):
        # Arrange
        rng = np.random.default_rng(1)
        kayit = kayit_uret(ORTAMLAR["klinik_dinlenme"], rng, sure_s=SURE_S)

        # Act
        satir = ornek_olustur(kayit)

        # Assert
        for ad in OZELLIK_ADLARI:
            self.assertIn(ad, satir)
        self.assertIn(satir["en_iyi_yontem"], [
            anahtar[len(KALITE_SUTUN_ONEKI):]
            for anahtar in satir if anahtar.startswith(KALITE_SUTUN_ONEKI)
        ])
        self.assertGreaterEqual(satir["kazanc_db"], 0.0)

    def test_referanssiz_ortamda_adaptif_etiket_uretilmez(self):
        # Arrange
        rng = np.random.default_rng(2)
        kayit = kayit_uret(ORTAMLAR["holter_ayaktan"], rng, sure_s=SURE_S)

        # Act
        satir = ornek_olustur(kayit)

        # Assert
        self.assertNotIn(satir["en_iyi_yontem"], ("lms", "nlms", "rls", "rls_bant_gecirgen"))
        self.assertNotIn(f"{KALITE_SUTUN_ONEKI}rls", satir)

    def test_veri_seti_uretimi_tekrarlanabilir(self):
        # Arrange / Act
        birinci = veri_seti_uret(gerceklem_sayisi=2, ortam_adlari=("yogun_bakim",),
                                  tohum=5, sure_s=SURE_S)
        ikinci = veri_seti_uret(gerceklem_sayisi=2, ortam_adlari=("yogun_bakim",),
                                 tohum=5, sure_s=SURE_S)

        # Assert
        self.assertEqual(len(birinci), 2)
        self.assertEqual(list(birinci["en_iyi_yontem"]), list(ikinci["en_iyi_yontem"]))
        np.testing.assert_allclose(
            birinci["tahmini_snr_db"].to_numpy(), ikinci["tahmini_snr_db"].to_numpy()
        )

    def test_temiz_sinyalsiz_degerlendirme_hata_verir(self):
        # Arrange
        from danisman.sinyal.kayit import Kayit
        from danisman.veri_seti import kaydi_degerlendir

        kayit = Kayit(sinyal=np.zeros(1000), fs=FS)

        # Act / Assert
        with self.assertRaises(ValueError):
            kaydi_degerlendir(kayit)


if __name__ == "__main__":
    unittest.main()
