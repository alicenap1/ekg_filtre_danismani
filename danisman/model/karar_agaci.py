"""Sifirdan yazilmis CART karar agaci siniflandiricisi.

Neden hazir bir kutuphane degil: (1) proje ek bagimlilik istemeden numpy/scipy
ile calisir, (2) karar agaci klinik bir karar destek sisteminde aciklanabilir
olmak zorundadir - burada her tahmin, insanin okuyabildigi bir kural zincirine
donusturulebilir.
"""

from dataclasses import dataclass

import numpy as np

from ..ayarlar import AGAC_MAKS_DERINLIK, AGAC_MIN_YAPRAK_ORNEGI

MAKS_ESIK_ADAYI = 32
MIN_SAFSIZLIK_AZALMASI = 1e-7


@dataclass(frozen=True)
class Dugum:
    tahmin: str
    dagilim: dict
    ornek_sayisi: int
    safsizlik: float
    oznitelik_indeksi: int | None = None
    oznitelik_adi: str | None = None
    esik: float | None = None
    sol: "Dugum | None" = None
    sag: "Dugum | None" = None

    @property
    def yaprak_mi(self):
        return self.oznitelik_indeksi is None


def gini(etiketler):
    """Gini safsizligi: 0 = tek sinif, 1'e yaklastikca karisik."""
    if len(etiketler) == 0:
        return 0.0
    _, sayimlar = np.unique(etiketler, return_counts=True)
    oranlar = sayimlar / len(etiketler)
    return float(1.0 - np.sum(oranlar ** 2))


def _dagilim(etiketler):
    siniflar, sayimlar = np.unique(etiketler, return_counts=True)
    return {str(sinif): int(sayi) for sinif, sayi in zip(siniflar, sayimlar)}


def _cogunluk_sinifi(etiketler):
    siniflar, sayimlar = np.unique(etiketler, return_counts=True)
    return str(siniflar[int(np.argmax(sayimlar))])


def _esik_adaylari(degerler):
    """Bolme icin aday esikler: benzersiz degerlerin orta noktalari (nicelik sinirli)."""
    benzersiz = np.unique(degerler)
    if len(benzersiz) < 2:
        return np.array([])
    if len(benzersiz) > MAKS_ESIK_ADAYI:
        benzersiz = np.quantile(benzersiz, np.linspace(0, 1, MAKS_ESIK_ADAYI))
        benzersiz = np.unique(benzersiz)
    return (benzersiz[:-1] + benzersiz[1:]) / 2.0


def _en_iyi_bolme(X, y, min_yaprak):
    """Agirlikli gini azalmasini en cok dusuren (oznitelik, esik) ikilisini bulur."""
    ana_safsizlik = gini(y)
    en_iyi = None
    en_iyi_azalma = MIN_SAFSIZLIK_AZALMASI

    for oznitelik_indeksi in range(X.shape[1]):
        degerler = X[:, oznitelik_indeksi]
        for esik in _esik_adaylari(degerler):
            sol_maske = degerler <= esik
            sol_sayi = int(np.sum(sol_maske))
            sag_sayi = len(y) - sol_sayi
            if sol_sayi < min_yaprak or sag_sayi < min_yaprak:
                continue
            agirlikli = (
                sol_sayi * gini(y[sol_maske]) + sag_sayi * gini(y[~sol_maske])
            ) / len(y)
            azalma = ana_safsizlik - agirlikli
            if azalma > en_iyi_azalma:
                en_iyi_azalma = azalma
                en_iyi = (oznitelik_indeksi, float(esik), sol_maske, azalma)

    return en_iyi


class KararAgaci:
    """Gini olcutlu, ikili bolmeli karar agaci."""

    def __init__(self, oznitelik_adlari, maks_derinlik=AGAC_MAKS_DERINLIK,
                 min_yaprak_ornegi=AGAC_MIN_YAPRAK_ORNEGI):
        self.oznitelik_adlari = tuple(oznitelik_adlari)
        self.maks_derinlik = maks_derinlik
        self.min_yaprak_ornegi = min_yaprak_ornegi
        self.kok = None
        self.siniflar = ()
        self._onem_toplami = None

    # --- Egitim ------------------------------------------------------------
    def egit(self, X, y):
        X = np.asarray(X, dtype=float)
        y = np.asarray(y, dtype=object)
        if len(X) != len(y):
            raise ValueError("X ve y ayni uzunlukta olmalidir")
        if len(X) == 0:
            raise ValueError("Bos veri ile egitim yapilamaz")

        self.siniflar = tuple(sorted({str(etiket) for etiket in y}))
        self._onem_toplami = np.zeros(X.shape[1])
        self.kok = self._dugum_olustur(X, y, derinlik=0, toplam_ornek=len(y))
        return self

    def _dugum_olustur(self, X, y, derinlik, toplam_ornek):
        dugum_bilgisi = {
            "tahmin": _cogunluk_sinifi(y),
            "dagilim": _dagilim(y),
            "ornek_sayisi": len(y),
            "safsizlik": gini(y),
        }

        durdur = (
            derinlik >= self.maks_derinlik
            or len(y) < 2 * self.min_yaprak_ornegi
            or dugum_bilgisi["safsizlik"] <= 0.0
        )
        if durdur:
            return Dugum(**dugum_bilgisi)

        bolme = _en_iyi_bolme(X, y, self.min_yaprak_ornegi)
        if bolme is None:
            return Dugum(**dugum_bilgisi)

        oznitelik_indeksi, esik, sol_maske, azalma = bolme
        self._onem_toplami[oznitelik_indeksi] += azalma * len(y) / toplam_ornek

        return Dugum(
            **dugum_bilgisi,
            oznitelik_indeksi=oznitelik_indeksi,
            oznitelik_adi=self.oznitelik_adlari[oznitelik_indeksi],
            esik=esik,
            sol=self._dugum_olustur(X[sol_maske], y[sol_maske], derinlik + 1, toplam_ornek),
            sag=self._dugum_olustur(X[~sol_maske], y[~sol_maske], derinlik + 1, toplam_ornek),
        )

    # --- Tahmin ------------------------------------------------------------
    def _yaprak_bul(self, x):
        dugum = self.kok
        yol = []
        while not dugum.yaprak_mi:
            sola_git = x[dugum.oznitelik_indeksi] <= dugum.esik
            yol.append({
                "oznitelik": dugum.oznitelik_adi,
                "deger": float(x[dugum.oznitelik_indeksi]),
                "esik": dugum.esik,
                "karsilastirma": "<=" if sola_git else ">",
            })
            dugum = dugum.sol if sola_git else dugum.sag
        return dugum, yol

    def yaprak_kimligi(self, x):
        """Ornegin dustugu yapragi tanimlayan kararli anahtar ("SSG" gibi).

        Yaprak basina kalibrasyon tablolari bu anahtarla saklanir; model JSON'a
        yazilip geri yuklendiginde de ayni anahtar uretilir.
        """
        _, yol = self._yaprak_bul(np.asarray(x, dtype=float))
        return "".join("S" if adim["karsilastirma"] == "<=" else "G" for adim in yol) or "KOK"

    def tahmin_et(self, X):
        X = np.atleast_2d(np.asarray(X, dtype=float))
        return np.array([self._yaprak_bul(x)[0].tahmin for x in X], dtype=object)

    def olasilik_dagilimi(self, x):
        """Tek ornek icin yaprak dugumdeki sinif olasiliklari."""
        yaprak, _ = self._yaprak_bul(np.asarray(x, dtype=float))
        toplam = sum(yaprak.dagilim.values()) or 1
        return {sinif: sayi / toplam for sinif, sayi in yaprak.dagilim.items()}

    def karar_yolu(self, x):
        """Tek ornek icin karar zinciri (aciklanabilirlik)."""
        yaprak, yol = self._yaprak_bul(np.asarray(x, dtype=float))
        return yol, yaprak

    # --- Yorumlama ---------------------------------------------------------
    def oznitelik_onemleri(self):
        if self._onem_toplami is None:
            raise RuntimeError("Once egit() cagrilmalidir")
        toplam = float(np.sum(self._onem_toplami))
        if toplam <= 0:
            return {ad: 0.0 for ad in self.oznitelik_adlari}
        return {
            ad: float(onem / toplam)
            for ad, onem in zip(self.oznitelik_adlari, self._onem_toplami)
        }

    def kurallar_metni(self):
        """Agaci insan tarafindan okunabilir kural metnine cevirir."""
        satirlar = []

        def yaz(dugum, girinti, on_ek):
            if dugum.yaprak_mi:
                oran = max(dugum.dagilim.values()) / max(dugum.ornek_sayisi, 1)
                satirlar.append(
                    f"{'  ' * girinti}{on_ek}=> {dugum.tahmin} "
                    f"(n={dugum.ornek_sayisi}, saflik={oran:.0%})"
                )
                return
            satirlar.append(
                f"{'  ' * girinti}{on_ek}{dugum.oznitelik_adi} <= {dugum.esik:.4g} ?"
            )
            yaz(dugum.sol, girinti + 1, "EVET: ")
            yaz(dugum.sag, girinti + 1, "HAYIR: ")

        yaz(self.kok, 0, "")
        return "\n".join(satirlar)

    # --- Kalicilik ---------------------------------------------------------
    def sozluge_cevir(self):
        def dugum_sozlugu(dugum):
            if dugum.yaprak_mi:
                return {
                    "tahmin": dugum.tahmin,
                    "dagilim": dugum.dagilim,
                    "ornek_sayisi": dugum.ornek_sayisi,
                    "safsizlik": dugum.safsizlik,
                }
            return {
                "tahmin": dugum.tahmin,
                "dagilim": dugum.dagilim,
                "ornek_sayisi": dugum.ornek_sayisi,
                "safsizlik": dugum.safsizlik,
                "oznitelik_indeksi": dugum.oznitelik_indeksi,
                "oznitelik_adi": dugum.oznitelik_adi,
                "esik": dugum.esik,
                "sol": dugum_sozlugu(dugum.sol),
                "sag": dugum_sozlugu(dugum.sag),
            }

        return {
            "oznitelik_adlari": list(self.oznitelik_adlari),
            "maks_derinlik": self.maks_derinlik,
            "min_yaprak_ornegi": self.min_yaprak_ornegi,
            "siniflar": list(self.siniflar),
            "oznitelik_onemleri": self.oznitelik_onemleri(),
            "kok": dugum_sozlugu(self.kok),
        }

    @classmethod
    def sozlukten_yukle(cls, sozluk):
        agac = cls(
            sozluk["oznitelik_adlari"],
            maks_derinlik=sozluk["maks_derinlik"],
            min_yaprak_ornegi=sozluk["min_yaprak_ornegi"],
        )
        agac.siniflar = tuple(sozluk["siniflar"])
        onemler = sozluk.get("oznitelik_onemleri", {})
        agac._onem_toplami = np.array(
            [onemler.get(ad, 0.0) for ad in agac.oznitelik_adlari], dtype=float
        )

        def dugum_olustur(dugum_sozlugu):
            if "sol" not in dugum_sozlugu:
                return Dugum(
                    tahmin=dugum_sozlugu["tahmin"],
                    dagilim=dugum_sozlugu["dagilim"],
                    ornek_sayisi=dugum_sozlugu["ornek_sayisi"],
                    safsizlik=dugum_sozlugu["safsizlik"],
                )
            return Dugum(
                tahmin=dugum_sozlugu["tahmin"],
                dagilim=dugum_sozlugu["dagilim"],
                ornek_sayisi=dugum_sozlugu["ornek_sayisi"],
                safsizlik=dugum_sozlugu["safsizlik"],
                oznitelik_indeksi=dugum_sozlugu["oznitelik_indeksi"],
                oznitelik_adi=dugum_sozlugu["oznitelik_adi"],
                esik=dugum_sozlugu["esik"],
                sol=dugum_olustur(dugum_sozlugu["sol"]),
                sag=dugum_olustur(dugum_sozlugu["sag"]),
            )

        agac.kok = dugum_olustur(sozluk["kok"])
        return agac
