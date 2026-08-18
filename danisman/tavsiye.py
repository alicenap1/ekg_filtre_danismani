"""Danisman: gurultulu bir EKG kaydina bakip yontem oneren ust duzey arayuz.

Akis:
    1. Kayittan kor oznitelikler cikarilir (ortamin gurultu parmak izi).
    2. Ortam siniflandirici, kaydin hangi gercek hayat ortamina benzedigini soyler.
    3. Yontem secici agac ilgili yapraga iner; yapraktaki beklenen kalite
       tablosundan cihazda uygulanabilir en iyi yontem secilir.
    4. Karar yolu ve alternatiflerle birlikte gerekce uretilir, istenirse filtre
       uygulanip temizlenmis sinyal dondurulur.
"""

from dataclasses import dataclass, field

import numpy as np

from .filtreler import YONTEM_SOZLUGU, uygun_yontemler, yontem_getir
from .model.egitim import model_yukle
from .model.kalibrasyon import kalibrasyonlu_tahmin, yaprak_siralamasi
from .model.kural_tabanli import kural_tabanli_tavsiye
from .ozellikler import OZELLIK_ACIKLAMALARI, ozellik_vektoru, ozellikleri_cikar
from .sinyal.kayit import Kayit


@dataclass(frozen=True)
class Tavsiye:
    yontem_adi: str
    yontem_aciklamasi: str
    ortam_tahmini: str | None
    ortam_guveni: float
    gerekce: tuple
    alternatifler: tuple
    karar_yolu: tuple
    ozellikler: dict = field(default_factory=dict)

    def ozet(self):
        satirlar = [
            f"Onerilen yontem : {self.yontem_adi}  ({self.yontem_aciklamasi})",
        ]
        if self.ortam_tahmini:
            satirlar.append(
                f"Tahmini ortam   : {self.ortam_tahmini}  (guven: {self.ortam_guveni:.0%})"
            )
        satirlar.append("Gerekce:")
        satirlar.extend(f"  - {madde}" for madde in self.gerekce)
        if self.alternatifler:
            satirlar.append("Alternatifler (beklenen kalite, dB):")
            satirlar.extend(
                f"  {sira}. {ad:26s} {skor:6.2f}"
                for sira, (ad, skor) in enumerate(self.alternatifler, start=1)
            )
        return "\n".join(satirlar)


def kayit_olustur(sinyal, fs, referans=None):
    """Disaridan gelen olcumu Kayit yapisina sarar (temiz sinyal bilinmez)."""
    return Kayit(
        sinyal=np.asarray(sinyal, dtype=float),
        fs=float(fs),
        referans=None if referans is None else np.asarray(referans, dtype=float),
    )


class FiltreDanismani:
    """Egitilmis modelleri kullanarak yontem oneren danisman."""

    def __init__(self, agac, kalibrasyon, ortam_agaci=None):
        self.agac = agac
        self.kalibrasyon = kalibrasyon
        self.ortam_agaci = ortam_agaci

    @classmethod
    def yukle(cls, model_yolu, ortam_model_yolu=None):
        agac, kalibrasyon, _ = model_yukle(model_yolu)
        ortam_agaci = None
        if ortam_model_yolu is not None:
            ortam_agaci, _, _ = model_yukle(ortam_model_yolu)
        return cls(agac, kalibrasyon, ortam_agaci)

    # --- Ana arayuz --------------------------------------------------------
    def tavsiye_et(self, kayit):
        ozellikler = ozellikleri_cikar(kayit)
        x = ozellik_vektoru(ozellikler)
        uygun_adlar = tuple(yontem.ad for yontem in uygun_yontemler(kayit))

        yontem_adi = kalibrasyonlu_tahmin(self.agac, self.kalibrasyon, x, uygun_adlar)
        alternatifler = tuple(
            yaprak_siralamasi(self.agac, self.kalibrasyon, x, uygun_adlar, ilk_n=3)
        )
        karar_yolu, _ = self.agac.karar_yolu(x)
        ortam_tahmini, ortam_guveni = self.ortami_tahmin_et(x)

        return Tavsiye(
            yontem_adi=yontem_adi,
            yontem_aciklamasi=YONTEM_SOZLUGU[yontem_adi].aciklama,
            ortam_tahmini=ortam_tahmini,
            ortam_guveni=ortam_guveni,
            gerekce=self._gerekce_uret(ozellikler, karar_yolu, yontem_adi, uygun_adlar, kayit),
            alternatifler=alternatifler,
            karar_yolu=tuple(karar_yolu),
            ozellikler=ozellikler,
        )

    def filtrele(self, kayit):
        """Onerilen yontemi uygular; (temizlenmis sinyal, tavsiye) dondurur."""
        tavsiye = self.tavsiye_et(kayit)
        cikti = yontem_getir(tavsiye.yontem_adi).uygula(kayit)
        return cikti, tavsiye

    # --- Yardimcilar -------------------------------------------------------
    def ortami_tahmin_et(self, x):
        """Oznitelik vektorunden (ortam adi, guven) tahmini dondurur."""
        if self.ortam_agaci is None:
            return None, 0.0
        dagilim = self.ortam_agaci.olasilik_dagilimi(x)
        if not dagilim:
            return None, 0.0
        ortam, olasilik = max(dagilim.items(), key=lambda ikili: ikili[1])
        return ortam, float(olasilik)

    def _gerekce_uret(self, ozellikler, karar_yolu, yontem_adi, uygun_adlar, kayit):
        maddeler = []
        for adim in karar_yolu:
            aciklama = OZELLIK_ACIKLAMALARI.get(adim["oznitelik"], adim["oznitelik"])
            maddeler.append(
                f"{aciklama} = {adim['deger']:.3g} "
                f"({adim['karsilastirma']} {adim['esik']:.3g} esigi)"
            )

        if not kayit.referans_var:
            maddeler.append(
                "Cihazda referans kanal yok: adaptif (LMS/RLS) yontemler aday "
                "listesinden cikarildi."
            )
        elif YONTEM_SOZLUGU[yontem_adi].referans_gerekir:
            maddeler.append(
                f"Referans kanal ana sinyalle {ozellikler['referans_korelasyon']:.2f} "
                "korelasyonlu: adaptif gurultu iptali uygulanabilir."
            )

        kural_yontemi, kural_gerekcesi = kural_tabanli_tavsiye(ozellikler, uygun_adlar)
        uyum = "ayni yontemi" if kural_yontemi == yontem_adi else f"'{kural_yontemi}' yontemini"
        maddeler.append(f"Uzman kural tabani {uyum} oneriyor: {kural_gerekcesi}")
        return tuple(maddeler)
