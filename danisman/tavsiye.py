"""Girdiyi doğrular, deneysel filtre skorlarını ve otomatik uygulama durumunu verir.

Referanssız kapsamda kazanç ormanı, diğer kayıtlarda sentetik karar ağacı
aday üretir. Bağımsız değerlendirme ve kapsam kontrolü geçilmediyse
filtrele() ham sinyali korur; aday skorları karşılaştırma için sunulur.
"""

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .filtreler import YONTEM_SOZLUGU, uygun_yontemler, yontem_getir
from .model.egitim import model_yukle
from .model.kalibrasyon import kalibrasyonlu_tahmin, yaprak_siralamasi
from .model.kural_tabanli import kural_tabanli_tavsiye
from .ozellikler import OZELLIK_ACIKLAMALARI, ozellik_vektoru, ozellikleri_cikar
from .sinyal.kayit import Kayit
from .dogrulama import kaydi_dogrula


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
    skor_turu: str = "beklenen_kalite"
    model_kaynagi: str = "karar_agaci"
    deneysel_yontem_adi: str | None = None
    otomatik_secim_dogrulandi: bool = False

    def ozet(self):
        satirlar = [
            f"Onerilen yontem : {self.yontem_adi}  ({self.yontem_aciklamasi})",
        ]
        if self.ortam_tahmini:
            satirlar.append(
                f"Ortam benzerliği: {self.ortam_tahmini} (sentetik sınıf, doğrulanmış ölçüm yeri değil)"
            )
        satirlar.append("Gerekce:")
        satirlar.extend(f"  - {madde}" for madde in self.gerekce)
        if self.alternatifler:
            ad = "ham sinyale göre beklenen kazanç" if self.skor_turu == "beklenen_kazanc" else "beklenen kalite"
            satirlar.append(f"Deneysel alternatifler ({ad}, dB):")
            satirlar.extend(
                f"  {sira}. {ad:26s} {skor:6.2f}"
                for sira, (ad, skor) in enumerate(self.alternatifler, start=1)
            )
        return "\n".join(satirlar)


def kayit_olustur(sinyal, fs, referans=None, referans_turu=None):
    """Disaridan gelen olcumu Kayit yapisina sarar (temiz sinyal bilinmez)."""
    return Kayit(
        sinyal=np.asarray(sinyal, dtype=float),
        fs=float(fs),
        referans=None if referans is None else np.asarray(referans, dtype=float),
        ek_bilgi={"referans_turu": referans_turu},
    )


class FiltreDanismani:
    """Egitilmis modelleri kullanarak yontem oneren danisman."""

    def __init__(self, agac, kalibrasyon, ortam_agaci=None, kazanc_modeli=None, ustveri=None):
        self.agac = agac
        self.kalibrasyon = kalibrasyon
        self.ortam_agaci = ortam_agaci
        self.kazanc_modeli = kazanc_modeli
        self.ustveri = ustveri or {}

    @classmethod
    def yukle(cls, model_yolu, ortam_model_yolu=None, kazanc_model_yolu=None):
        agac, kalibrasyon, ustveri = model_yukle(model_yolu)
        ortam_agaci = None
        if ortam_model_yolu is not None:
            ortam_agaci, _, _ = model_yukle(ortam_model_yolu)
        kazanc_modeli = None
        if kazanc_model_yolu is None:
            komsu = Path(model_yolu).parent / "kazanc_modeli.json"
            if komsu.exists():
                kazanc_model_yolu = komsu
        if kazanc_model_yolu is not None:
            from .model.kazanc import KazancModeli
            kazanc_modeli = KazancModeli.yukle(kazanc_model_yolu)
        return cls(agac, kalibrasyon, ortam_agaci, kazanc_modeli, ustveri)

    # --- Ana arayuz --------------------------------------------------------
    def tavsiye_et(self, kayit):
        kaydi_dogrula(kayit)
        ozellikler = ozellikleri_cikar(kayit)
        x = ozellik_vektoru(ozellikler)
        if not np.all(np.isfinite(x)):
            raise ValueError("Sinyalden geçerli öznitelikler çıkarılamadı. Kanalı ve sinyal kalitesini kontrol edin.")
        uygun_adlar = tuple(yontem.ad for yontem in uygun_yontemler(kayit))

        yontem_adi = kalibrasyonlu_tahmin(self.agac, self.kalibrasyon, x, uygun_adlar)
        alternatifler = tuple(
            yaprak_siralamasi(self.agac, self.kalibrasyon, x, uygun_adlar, ilk_n=3)
        )
        karar_yolu, _ = self.agac.karar_yolu(x)
        ortam_tahmini, ortam_guveni = self.ortami_tahmin_et(x)
        skor_turu, model_kaynagi = "beklenen_kalite", "karar_agaci"
        gerekce = self._gerekce_uret(ozellikler, karar_yolu, yontem_adi, uygun_adlar, kayit)
        otomatik_dogrulandi = False
        if (self.kazanc_modeli is not None and not kayit.referans_var
                and any(np.isclose(kayit.fs, fs) for fs in self.kazanc_modeli.veri["ustveri"].get("fs_secenekleri", [360]))):
            yontem_adi, siralama = self.kazanc_modeli.tahmin(x, uygun_adlar)
            alternatifler = tuple(siralama[:5])
            karar_yolu = []
            skor_turu, model_kaynagi = "beklenen_kazanc", "kazanc_ormani"
            from .model.kazanc import dagitim_degerlendir
            otomatik_dogrulandi = (dagitim_degerlendir(self.kazanc_modeli.veri["ustveri"])["onaylandi"]
                                    and np.isclose(len(kayit.sinyal) / kayit.fs, 10))
            gerekce = (
                "Her aday için ham sinyale göre beklenen bileşik kalite kazancı karşılaştırıldı.",
                "0,5 dB içinde benzer sonuç beklenen seçeneklerden hesap maliyeti düşük olan seçildi.",
                "Beklenen kazanç, bu kayıtta ölçülmüş SNR artışı değildir.",
                "Referans kanal yok; adaptif yöntemler karşılaştırmaya alınmadı.",
            )

        deneysel_yontem = yontem_adi
        if not otomatik_dogrulandi:
            yontem_adi = "filtresiz"
            # Aday skorları karşılaştırma için kalır; modelin başarısız testini
            # yüksek bir noktasal tahminle örtüp sinyale filtre uygulamayın.
            gerekce = (
                "Otomatik filtre seçimi bu kapsamda doğrulamayı geçmedi; ham sinyal korundu.",
                f"Deneysel modelin adayı: {deneysel_yontem}. Bu öneri otomatik uygulanmadı.",
                "Filtreleri elle seçerek aynı pencerenin dalga biçimi ve spektrumuyla karşılaştırabilirsiniz.",
                "Aday skorları eğitimden tahmindir; bu kayıtta ölçülmüş kalite kazancı değildir.",
            )
            karar_yolu = []

        return Tavsiye(
            yontem_adi=yontem_adi,
            yontem_aciklamasi=YONTEM_SOZLUGU[yontem_adi].aciklama,
            ortam_tahmini=ortam_tahmini,
            ortam_guveni=ortam_guveni,
            gerekce=gerekce,
            alternatifler=alternatifler,
            karar_yolu=tuple(karar_yolu),
            ozellikler=ozellikler,
            skor_turu=skor_turu,
            model_kaynagi=model_kaynagi,
            deneysel_yontem_adi=deneysel_yontem,
            otomatik_secim_dogrulandi=otomatik_dogrulandi,
        )

    def filtrele(self, kayit):
        """Onerilen yontemi uygular; (temizlenmis sinyal, tavsiye) dondurur."""
        tavsiye = self.tavsiye_et(kayit)
        cikti = yontem_getir(tavsiye.yontem_adi).uygula(kayit)
        if not np.all(np.isfinite(cikti)):
            raise ValueError("Filtre sayısal olarak kararlı bir sonuç üretemedi. Farklı bir yöntem seçin.")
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
