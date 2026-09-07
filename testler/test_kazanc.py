"""Model aktarımı ve başarısız değerlendirmede otomatik seçimin kapanması."""
import copy
import unittest
import numpy as np

from danisman.model.kazanc import KazancModeli, dagitim_degerlendir
from danisman.ozellikler import OZELLIK_ADLARI


class KazancTesti(unittest.TestCase):
    def test_json_agac_esigi_ve_skor_toleransi(self):
        model = KazancModeli({"oznitelikler": list(OZELLIK_ADLARI), "oznitelik_surumu": 2,
            "yontemler": ["filtresiz", "bant_gecirgen"], "agaclar": [
                {"sol": [1, -1, -1], "sag": [2, -1, -1], "ozellik": [0, -2, -2],
                 "esik": [1., -2., -2.], "deger": [[0, 1], [0, .4], [0, 3.]]}], "ustveri": {}})
        x = np.zeros(len(OZELLIK_ADLARI))
        x[0] = 1.
        self.assertEqual(model.tahmin(x, model.yontemler)[0], "filtresiz")
        x[0] = 2.
        self.assertEqual(model.skorlar(x)["bant_gecirgen"], 3.)
        self.assertEqual(model.tahmin(x, model.yontemler)[0], "bant_gecirgen")
        self.assertEqual(model.tahmin(x, ["filtresiz"])[0], "filtresiz")

    def test_uyumsuz_oznitelik_surumu(self):
        with self.assertRaises(ValueError):
            KazancModeli({"oznitelikler": list(OZELLIK_ADLARI), "oznitelik_surumu": 1})

    def test_dagitim_eksik_ve_kotu_testte_kapali(self):
        self.assertFalse(dagitim_degerlendir({})["onaylandi"])
        good = {"test": {"n": 100, "ortalama_pismanlik_db": 1., "hamdan_kotulesme_orani": .02,
                         "temizde_filtresiz_orani": 1.},
                "sabit_test": {"filtresiz": {"ortalama_pismanlik_db": 2.}},
                "groups": {"test": ["203", "205", "207"]}}
        self.assertTrue(dagitim_degerlendir(good)["onaylandi"])
        for key, value in (("ortalama_pismanlik_db", 3.), ("hamdan_kotulesme_orani", .2),
                           ("temizde_filtresiz_orani", .5), ("ortalama_pismanlik_db", np.nan)):
            bad = copy.deepcopy(good)
            bad["test"][key] = value
            self.assertFalse(dagitim_degerlendir(bad)["onaylandi"])


if __name__ == "__main__":
    unittest.main()
