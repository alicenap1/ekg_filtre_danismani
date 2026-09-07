"""Gerçek HTTP sözleşmesi: yükleme, eşleme, analiz, hatalı girişler."""
import io
import unittest
import numpy as np
from fastapi.testclient import TestClient

from api import app
from danisman.sinyal.ekg_kaynak import sentetik_ekg
from danisman.tavsiye import FiltreDanismani, kayit_olustur
from danisman.web_girdi import csv_oku
from danisman.ozellikler import _yuksek_frekans_gucu


def csv_text(array, header=None, delimiter=","):
    buffer = io.StringIO()
    np.savetxt(buffer, array, delimiter=delimiter)
    return (header + "\n" if header else "") + buffer.getvalue()


class WebTesti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.client.__enter__()
        cls.t = np.arange(7500) / 250
        cls.ecg = sentetik_ekg(cls.t, 72)
        cls.noisy = cls.ecg + .12 * np.sin(2 * np.pi * 50 * cls.t)

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def post(self, array=None, body=None, **fields):
        return self.client.post("/api/tavsiye", data={"fs":250, **fields},
            files={"file": ("sample.csv", body if body is not None else csv_text(self.noisy if array is None else array), "text/csv")})

    def test_gercek_filtre_ciktisi_ve_pencere_birimleri(self):
        response = self.post(yontem="bant_gecirgen_notch", baslangic_s=10)
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data["kayit"]["baslangic_s"], 10)
        self.assertEqual(data["kayit"]["bitis_s"], 20)
        self.assertEqual(len(data["grafik"]["ham"]), 2500)
        self.assertAlmostEqual(data["grafik"]["zaman_s"][0], 10)
        self.assertFalse(np.allclose(data["grafik"]["ham"], data["grafik"]["filtreli"]))
        for key in ("ham_db", "filtreli_db"):
            self.assertTrue(np.all(np.isfinite(data["spektrum"][key])))
        self.assertEqual(data["tavsiye"]["uygulanan_yontem"], "bant_gecirgen_notch")

    def test_baslikli_csv_ve_zaman_eslemesi(self):
        body = csv_text(np.column_stack([self.t, self.noisy]), "time_s,ecg_mV")
        preview = self.client.post("/api/onizle", files={"file": ("X.CSV", body, "text/csv")})
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.json()["ekg_adayi"], 1)
        self.assertEqual(preview.json()["zaman_adayi"], 0)
        self.assertEqual(self.post(body=body, ekg_sutunu=1, zaman_sutunu=0).status_code, 200)

    def test_sessiz_zaman_sutunu_secimi_engellenir(self):
        array = np.column_stack([self.t, self.noisy])
        self.assertEqual(self.post(array).status_code, 422)
        self.assertEqual(self.post(array, ekg_sutunu=0).status_code, 422)

    def test_zaman_fs_uyusmazligi(self):
        response = self.post(np.column_stack([self.t, self.noisy]), ekg_sutunu=1, zaman_sutunu=0, fs=360)
        self.assertEqual(response.status_code, 422)
        self.assertIn("250", response.json()["detail"])

    def test_dosyadaki_zaman_degerleri_korunur(self):
        time = self.t + 123.5
        response = self.post(np.column_stack([time, self.noisy]), ekg_sutunu=1, zaman_sutunu=0, baslangic_s=10)
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        np.testing.assert_allclose(data["grafik"]["zaman_s"], time[2500:5000], rtol=0, atol=1e-12)
        self.assertEqual(data["kayit"]["zaman_baslangici_s"], 123.5)

    def test_hatalı_sayisal_girdiler_4xx(self):
        cases = [("flat", np.zeros(2500)), ("one", np.ones(1)),
                 ("nan", np.r_[np.nan, self.noisy[1:]]),
                 ("inf", np.r_[np.inf, self.noisy[1:]])]
        for name, array in cases:
            with self.subTest(name=name):
                self.assertEqual(self.post(array).status_code, 422)
        for fs in (0, -5, 99, 2001, "nan", "inf"):
            with self.subTest(fs=fs):
                self.assertEqual(self.post(fs=fs).status_code, 422)

    def test_eksik_ve_kopya_referans_engellenir(self):
        self.assertEqual(self.post(referans_var=True).status_code, 422)
        response = self.post(np.column_stack([self.noisy, self.noisy]),
            ekg_sutunu=0, referans_sutunu=1, referans_turu="hareket")
        self.assertEqual(response.status_code, 422)
        self.assertIn("kopyası", response.json()["detail"])

    def test_gecerli_sensor_referansiyla_adaptif_filtre(self):
        ref = .12 * np.sin(2 * np.pi * 50 * self.t)
        response = self.post(np.column_stack([self.noisy, ref]), ekg_sutunu=0,
            referans_sutunu=1, referans_turu="sebeke", yontem="rls")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["tavsiye"]["uygulanan_yontem"], "rls")

    def test_uygunsuz_manuel_yontem(self):
        for method in ("rls", "yok", "../../model"):
            self.assertEqual(self.post(yontem=method).status_code, 422)

    def test_son_pencere_ve_kayit_disi_baslangic(self):
        self.assertEqual(self.post(baslangic_s=26).status_code, 200)
        for start in (-1, 28, 31, "nan", 1e308):
            self.assertEqual(self.post(baslangic_s=start).status_code, 422)

    def test_mv_uv_donusumu(self):
        a = self.post(yontem="filtresiz").json()
        b = self.post(self.noisy * 1000, birim="uV", yontem="filtresiz").json()
        np.testing.assert_allclose(a["grafik"]["filtreli"], b["grafik"]["filtreli"])
        self.assertEqual(b["kayit"]["birim"], "mV")

    def test_cok_buyuk_dosya(self):
        response = self.client.post("/api/onizle", content=b"0" * (8 * 1024 * 1024 + 65537),
                                    headers={"Content-Type":"application/octet-stream"})
        self.assertEqual(response.status_code, 413)

    def test_content_length_olmadan_yukleme_siniri(self):
        def chunks():
            yield b'--ekg\r\nContent-Disposition: form-data; name="file"; filename="large.csv"\r\nContent-Type: text/csv\r\n\r\n'
            for _ in range(130):
                yield b'1\n' * 32768
            yield b'\r\n--ekg--\r\n'
        response = self.client.post("/api/onizle", content=chunks(),
                                    headers={"Content-Type": "multipart/form-data; boundary=ekg"})
        self.assertEqual(response.status_code, 413, response.text)

    def test_dogrulanmamis_otomatik_secim_ham_sinyali_korur(self):
        for fields in ({}, {"fs": 128}, {"baslangic_s": 26}):
            with self.subTest(fields=fields):
                response = self.post(**fields)
                self.assertEqual(response.status_code, 200, response.text)
                data = response.json()
                self.assertFalse(data["tavsiye"]["otomatik_secim_dogrulandi"])
                self.assertEqual(data["tavsiye"]["uygulanan_yontem"], "filtresiz")
                self.assertEqual(data["grafik"]["ham"], data["grafik"]["filtreli"])
                self.assertIn(data["tavsiye"]["deneysel_yontem_adi"], [m["ad"] for m in data["yontemler"]])
        self.assertFalse(self.client.get("/api/durum").json()["otomatik_secim"]["onaylandi"])

    def test_ayni_origin_ve_statigin_erisim_siniri(self):
        response = self.client.post("/api/onizle", headers={"Origin":"https://example.com"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get("/static/app.js").status_code, 200)
        self.assertEqual(self.client.get("/static/../ciktilar/model.json").status_code, 404)
        self.assertIn("default-src 'self'", self.client.get("/").headers["content-security-policy"])

    def test_ornek_ve_model_bilgisi(self):
        response = self.client.get("/api/ornek")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.text.startswith("time_s,ecg_mV"))
        self.assertIn("model_id", self.client.get("/api/durum").json())


class GirdiRegresyonTesti(unittest.TestCase):
    def test_bom_ve_noktali_virgul(self):
        df, names, header = csv_oku(b"\xef\xbb\xbftime;ecg\n0;1.2\n0.004;2.3\n", "sample.csv")
        self.assertTrue(header)
        self.assertEqual(names, ["time", "ecg"])
        self.assertEqual(df.shape, (2, 2))

    def test_ilk_nan_baslik_sayilmaz(self):
        for value in ("NaN", "null", "inf"):
            df, _, header = csv_oku(f"{value}\n1\n2\n".encode(), "sample.csv")
            self.assertFalse(header)
            self.assertEqual(len(df), 3)

    def test_hf_bant_bosluklarini_toplamaz(self):
        f = np.arange(0, 125.01, .25)
        self.assertAlmostEqual(_yuksek_frekans_gucu(f, np.ones_like(f), 250, 50), 69.5)

    def test_danisman_kopya_referansi_dogrudan_da_reddeder(self):
        time = np.arange(2500) / 250
        signal = sentetik_ekg(time, 72)
        advisor = FiltreDanismani(None, {})
        with self.assertRaisesRegex(ValueError, "kopyası"):
            advisor.filtrele(kayit_olustur(signal, 250, signal))


if __name__ == "__main__":
    unittest.main()
