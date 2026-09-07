"""JSON'a aktarılmış çok çıktılı ormanla kalite kazancı tahmini.

Eğitimde sklearn kullanılır; tahmin tarafında yalnızca NumPy gerekir.
Değerler ham sinyale göre beklenen bileşik kalite farkıdır, ölçülmüş SNR değil.
"""

import json
import numpy as np

from ..filtreler import YONTEM_SOZLUGU
from ..metrikler import en_iyi_yontemi_sec
from ..ozellikler import OZELLIK_ADLARI


def dagitim_degerlendir(ustveri):
    """Deneysel modelin otomatik seçime geçmesi için mühendislik kontrolü.

    Bu eşikler klinik güvenlik sınırı değildir. Test eksikse veya ham sinyal
    temelinden kötü sonuç varsa modeli otomatik filtrelemeye geçirmez.
    """
    try:
        sonuc = ustveri["test"]
        ham = ustveri["sabit_test"]["filtresiz"]
        kontroller = {
            "hamdan_dusuk_pismanlik": sonuc["ortalama_pismanlik_db"] < ham["ortalama_pismanlik_db"],
            "kotulesme_en_fazla_yuzde_5": sonuc["hamdan_kotulesme_orani"] <= .05,
            "ek_gurultusuz_kesit_korunumu_en_az_yuzde_95": sonuc["temizde_filtresiz_orani"] >= .95,
            "ayrilmis_test_var": sonuc["n"] > 0 and len(ustveri["groups"]["test"]) >= 3,
        }
    except (KeyError, TypeError):
        return {"onaylandi": False, "kontroller": {}, "neden": "Bağımsız test sonucu eksik."}
    return {"onaylandi": bool(all(kontroller.values())), "kontroller": kontroller,
            "neden": "Mühendislik eşikleri; klinik doğrulama veya güven olasılığı değildir."}


class KazancModeli:
    def __init__(self, veri):
        if veri["oznitelikler"] != list(OZELLIK_ADLARI) or veri.get("oznitelik_surumu") != 2:
            raise ValueError("Kazanç modelinin öznitelik sürümü uyumsuz.")
        self.veri = veri
        self.yontemler = veri["yontemler"]
        self.agaclar = veri["agaclar"]

    @classmethod
    def yukle(cls, yol):
        with open(yol, encoding="utf-8") as dosya:
            return cls(json.load(dosya))

    def skorlar(self, x):
        # sklearn ağaç tahmininde girdiyi float32'ye çevirir; eşik kararları
        # JSON sürümünde de eğitim kitaplığıyla aynı kalmalı.
        x = np.asarray(x, dtype=np.float32)
        tahminler = []
        for agac in self.agaclar:
            i = 0
            while agac["sol"][i] != -1:
                i = agac["sol"][i] if x[agac["ozellik"][i]] <= agac["esik"][i] else agac["sag"][i]
            tahminler.append(agac["deger"][i])
        sonuc = dict(zip(self.yontemler, np.mean(tahminler, axis=0).tolist()))
        sonuc["filtresiz"] = 0.0
        return sonuc

    def tahmin(self, x, uygun_adlar):
        skorlar = {ad: skor for ad, skor in self.skorlar(x).items() if ad in uygun_adlar}
        maliyetler = {ad: YONTEM_SOZLUGU[ad].maliyet for ad in skorlar}
        secim = en_iyi_yontemi_sec(skorlar, maliyetler)
        return secim, sorted(skorlar.items(), key=lambda v: -v[1])


def ormani_aktar(model, yontemler, ustveri):
    agaclar = []
    for estimator in model.estimators_:
        t = estimator.tree_
        agaclar.append({"sol": t.children_left.tolist(), "sag": t.children_right.tolist(),
                       "ozellik": t.feature.tolist(), "esik": t.threshold.tolist(),
                       "deger": t.value[:, :, 0].tolist()})
    return {"oznitelik_surumu": 2, "oznitelikler": list(OZELLIK_ADLARI),
            "yontemler": list(yontemler), "agaclar": agaclar, "ustveri": ustveri}
