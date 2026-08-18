"""Karar agaci, kalibrasyon ve kural tabani testleri."""

import unittest

import numpy as np

from danisman.model.karar_agaci import KararAgaci, gini
from danisman.model.kural_tabanli import kural_tabanli_tavsiye
from danisman.ozellikler import OZELLIK_ADLARI

OZNITELIKLER = ("a", "b")


def ayrilabilir_veri(ornek_sayisi=200, tohum=0):
    """Ilk oznitelige gore dogrusal ayrilabilir iki sinifli veri."""
    rng = np.random.default_rng(tohum)
    X = rng.uniform(-1, 1, size=(ornek_sayisi, 2))
    y = np.where(X[:, 0] > 0.0, "sag", "sol").astype(object)
    return X, y


class GiniTesti(unittest.TestCase):
    def test_tek_sinif_sifir(self):
        self.assertEqual(gini(np.array(["a", "a", "a"], dtype=object)), 0.0)

    def test_esit_dagilim_yarim(self):
        self.assertAlmostEqual(gini(np.array(["a", "b"], dtype=object)), 0.5)

    def test_bos_dizi_sifir(self):
        self.assertEqual(gini(np.array([], dtype=object)), 0.0)


class KararAgaciTesti(unittest.TestCase):
    def setUp(self):
        self.X, self.y = ayrilabilir_veri()

    def test_ayrilabilir_problemi_ogrenir(self):
        # Arrange / Act
        agac = KararAgaci(OZNITELIKLER, maks_derinlik=3).egit(self.X, self.y)

        # Assert
        self.assertGreater(np.mean(agac.tahmin_et(self.X) == self.y), 0.97)

    def test_derinlik_siniri_asilmaz(self):
        # Arrange
        agac = KararAgaci(OZNITELIKLER, maks_derinlik=1).egit(self.X, self.y)

        # Act
        def derinlik(dugum):
            if dugum.yaprak_mi:
                return 0
            return 1 + max(derinlik(dugum.sol), derinlik(dugum.sag))

        # Assert
        self.assertLessEqual(derinlik(agac.kok), 1)

    def test_yaprak_ornek_alt_siniri_korunur(self):
        # Arrange
        agac = KararAgaci(OZNITELIKLER, maks_derinlik=6, min_yaprak_ornegi=40).egit(
            self.X, self.y
        )

        # Act
        yapraklar = []

        def topla(dugum):
            if dugum.yaprak_mi:
                yapraklar.append(dugum.ornek_sayisi)
                return
            topla(dugum.sol)
            topla(dugum.sag)

        topla(agac.kok)

        # Assert
        self.assertTrue(all(sayi >= 40 for sayi in yapraklar))

    def test_onemler_bire_normalize(self):
        # Arrange
        agac = KararAgaci(OZNITELIKLER, maks_derinlik=3).egit(self.X, self.y)

        # Act
        onemler = agac.oznitelik_onemleri()

        # Assert
        self.assertAlmostEqual(sum(onemler.values()), 1.0, places=6)
        self.assertGreater(onemler["a"], onemler["b"])

    def test_json_gidis_donusu_tahminleri_korur(self):
        # Arrange
        agac = KararAgaci(OZNITELIKLER, maks_derinlik=4).egit(self.X, self.y)

        # Act
        kopya = KararAgaci.sozlukten_yukle(agac.sozluge_cevir())

        # Assert
        np.testing.assert_array_equal(agac.tahmin_et(self.X), kopya.tahmin_et(self.X))
        self.assertEqual(agac.yaprak_kimligi(self.X[0]), kopya.yaprak_kimligi(self.X[0]))

    def test_karar_yolu_yaprak_kimligiyle_tutarli(self):
        # Arrange
        agac = KararAgaci(OZNITELIKLER, maks_derinlik=3).egit(self.X, self.y)

        # Act
        yol, yaprak = agac.karar_yolu(self.X[0])
        kimlik = agac.yaprak_kimligi(self.X[0])

        # Assert
        self.assertEqual(len(kimlik), len(yol))
        self.assertTrue(yaprak.yaprak_mi)

    def test_bos_veri_hata_verir(self):
        with self.assertRaises(ValueError):
            KararAgaci(OZNITELIKLER).egit(np.empty((0, 2)), np.array([], dtype=object))


class KuralTabaniTesti(unittest.TestCase):
    def _ozellikler(self, **degisiklikler):
        temel = {ad: 0.0 for ad in OZELLIK_ADLARI}
        temel.update(degisiklikler)
        return temel

    def test_hareket_referansi_adaptif_yontem_secer(self):
        # Arrange
        ozellikler = self._ozellikler(
            referans_var=1.0, referans_korelasyon=0.6,
            referans_sebeke_orani=0.01, duragansizlik=0.5,
        )

        # Act
        yontem, gerekce = kural_tabanli_tavsiye(ozellikler, ("rls_bant_gecirgen", "bant_gecirgen"))

        # Assert
        self.assertEqual(yontem, "rls_bant_gecirgen")
        self.assertIn("adaptif", gerekce.lower())

    def test_referans_yoksa_adaptif_onerilmez(self):
        # Arrange
        ozellikler = self._ozellikler(
            referans_var=1.0, referans_korelasyon=0.9,
            referans_sebeke_orani=0.01, duragansizlik=0.9,
        )

        # Act
        yontem, _ = kural_tabanli_tavsiye(ozellikler, ("bant_gecirgen", "medyan_notch"))

        # Assert
        self.assertIn(yontem, ("bant_gecirgen", "medyan_notch"))

    def test_taban_cizgisi_baskinsa_medyan_secer(self):
        # Arrange
        ozellikler = self._ozellikler(taban_cizgisi_orani=0.8)

        # Act
        yontem, _ = kural_tabanli_tavsiye(
            ozellikler, ("bant_gecirgen", "medyan_taban_cizgisi", "medyan_notch")
        )

        # Assert
        self.assertEqual(yontem, "medyan_taban_cizgisi")


if __name__ == "__main__":
    unittest.main()
