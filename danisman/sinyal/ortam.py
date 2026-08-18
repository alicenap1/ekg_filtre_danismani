"""Gercek hayattaki EKG olcum ortamlarinin parametrik tanimlari.

Her ortam; hakim gurultu tipini, ornekleme frekansini, sebeke bolgesini
(50/60 Hz) ve cihazda adaptif filtre icin referans kanal bulunup bulunmadigini
belirler. Bir ortamdan uretilen her kayit, aralik icinden rastgele ornekleme
yapildigi icin farklidir; boylece model ortam kimligini degil, sinyalin
olculebilir gurultu parmak izini ogrenir.
"""

from dataclasses import dataclass

import numpy as np

from ..ayarlar import VARSAYILAN_SURE_S
from . import gurultu
from .ekg_kaynak import sentetik_ekg
from .kayit import Kayit


# Referans kanal turleri: sabit tesislerde besleme hattindan alinan sebeke
# referansi, mobil/giyilebilir cihazlarda ivmeolcer tabanli hareket referansi.
REFERANS_SEBEKE = "sebeke"
REFERANS_HAREKET = "hareket"

SEBEKE_FREKANS_SAPMASI = (-0.3, 0.3)  # Hz; sebeke frekansi tam sabit degildir


@dataclass(frozen=True)
class Ortam:
    ad: str
    aciklama: str
    fs: float
    sebeke_frekansi: float
    sebeke_genlik: tuple
    sebeke_harmonik_orani: tuple
    taban_genlik: tuple
    emg_genlik: tuple
    emg_patlama_olasiligi: float
    elektrot_genlik: tuple
    impuls_genlik: tuple
    beyaz_genlik: tuple
    kalp_hizi_bpm: tuple
    referans_turu: str | None = None
    referans_kazanc: tuple = (0.8, 1.2)
    referans_gecikme_s: tuple = (0.0, 0.002)
    referans_sensor_std: tuple = (0.01, 0.03)
    # Ayni ortamda farkli cihaz modelleri farkli ornekleme frekanslari kullanir;
    # model ortami fs'ten "ezberlemesin" diye her gerceklemede biri secilir.
    fs_secenekleri: tuple = ()

    @property
    def referans_var(self):
        return self.referans_turu is not None

    def fs_ornekle(self, rng):
        secenekler = self.fs_secenekleri or (self.fs,)
        return float(secenekler[int(rng.integers(len(secenekler)))])


ORTAMLAR = {
    "klinik_dinlenme": Ortam(
        ad="klinik_dinlenme",
        aciklama="Poliklinikte dinlenme halinde 12 derivasyonlu cekim; hasta hareketsiz, "
                 "cihaz sebekeden besleniyor.",
        fs=500.0,
        sebeke_frekansi=50.0,
        sebeke_genlik=(0.12, 0.35),
        sebeke_harmonik_orani=(0.10, 0.30),
        taban_genlik=(0.03, 0.12),
        emg_genlik=(0.005, 0.020),
        emg_patlama_olasiligi=0.0,
        elektrot_genlik=(0.00, 0.03),
        impuls_genlik=(0.0, 0.0),
        beyaz_genlik=(0.005, 0.020),
        kalp_hizi_bpm=(55.0, 85.0),
        referans_turu=REFERANS_SEBEKE,
        referans_sensor_std=(0.005, 0.020),
        fs_secenekleri=(250.0, 500.0, 1000.0),
    ),
    "yogun_bakim": Ortam(
        ad="yogun_bakim",
        aciklama="Yogun bakim monitorizasyonu; cok sayida sebekeden beslenen cihaz, "
                 "yatak ici kucuk hareketler.",
        fs=250.0,
        sebeke_frekansi=50.0,
        sebeke_genlik=(0.20, 0.50),
        sebeke_harmonik_orani=(0.25, 0.50),
        taban_genlik=(0.08, 0.25),
        emg_genlik=(0.010, 0.040),
        emg_patlama_olasiligi=0.1,
        elektrot_genlik=(0.02, 0.10),
        impuls_genlik=(0.0, 0.0),
        beyaz_genlik=(0.010, 0.030),
        kalp_hizi_bpm=(60.0, 115.0),
        referans_turu=REFERANS_SEBEKE,
        referans_sensor_std=(0.010, 0.040),
        fs_secenekleri=(125.0, 250.0, 500.0),
    ),
    "holter_ayaktan": Ortam(
        ad="holter_ayaktan",
        aciklama="24 saatlik ayaktan Holter; pil ile calisir (sebeke girisimi zayif), "
                 "gunluk yasam hareketleri taban cizgisini surukler.",
        fs=250.0,
        sebeke_frekansi=50.0,
        sebeke_genlik=(0.01, 0.06),
        sebeke_harmonik_orani=(0.05, 0.20),
        taban_genlik=(0.20, 0.55),
        emg_genlik=(0.015, 0.060),
        emg_patlama_olasiligi=0.15,
        elektrot_genlik=(0.08, 0.30),
        impuls_genlik=(0.0, 0.02),
        beyaz_genlik=(0.008, 0.025),
        kalp_hizi_bpm=(50.0, 105.0),
        referans_turu=None,
        fs_secenekleri=(128.0, 180.0, 250.0),
    ),
    "efor_testi": Ortam(
        ad="efor_testi",
        aciklama="Kosu bandinda efor testi; yogun kas aktivitesi ve hizli solunum, "
                 "cihaz sebekeye bagli.",
        fs=500.0,
        sebeke_frekansi=50.0,
        sebeke_genlik=(0.05, 0.20),
        sebeke_harmonik_orani=(0.10, 0.30),
        taban_genlik=(0.15, 0.40),
        emg_genlik=(0.10, 0.30),
        emg_patlama_olasiligi=0.35,
        elektrot_genlik=(0.04, 0.15),
        impuls_genlik=(0.0, 0.0),
        beyaz_genlik=(0.010, 0.030),
        kalp_hizi_bpm=(110.0, 175.0),
        referans_turu=REFERANS_SEBEKE,
        referans_sensor_std=(0.010, 0.040),
        fs_secenekleri=(250.0, 500.0, 1000.0),
    ),
    "ambulans_nakil": Ortam(
        ad="ambulans_nakil",
        aciklama="Hareket halindeki ambulansta nakil; arac titresimi, invertor kaynakli "
                 "sebeke girisimi, sik elektrot temas bozulmasi.",
        fs=250.0,
        sebeke_frekansi=50.0,
        sebeke_genlik=(0.08, 0.30),
        sebeke_harmonik_orani=(0.20, 0.45),
        taban_genlik=(0.15, 0.45),
        emg_genlik=(0.04, 0.15),
        emg_patlama_olasiligi=0.25,
        elektrot_genlik=(0.15, 0.45),
        impuls_genlik=(0.05, 0.30),
        beyaz_genlik=(0.015, 0.040),
        kalp_hizi_bpm=(70.0, 135.0),
        referans_turu=REFERANS_HAREKET,
        referans_sensor_std=(0.02, 0.06),
        fs_secenekleri=(125.0, 250.0, 360.0),
    ),
    "giyilebilir_kuru_elektrot": Ortam(
        ad="giyilebilir_kuru_elektrot",
        aciklama="Akilli saat / gogus bandi tipi kuru elektrot; dusuk ornekleme frekansi, "
                 "yuksek genis bantli gurultu, 60 Hz bolgesi.",
        fs=128.0,
        sebeke_frekansi=60.0,
        sebeke_genlik=(0.03, 0.12),
        sebeke_harmonik_orani=(0.05, 0.20),
        taban_genlik=(0.15, 0.45),
        emg_genlik=(0.05, 0.15),
        emg_patlama_olasiligi=0.2,
        elektrot_genlik=(0.10, 0.35),
        impuls_genlik=(0.0, 0.05),
        beyaz_genlik=(0.050, 0.130),
        kalp_hizi_bpm=(55.0, 105.0),
        referans_turu=REFERANS_HAREKET,
        referans_sensor_std=(0.02, 0.06),
        fs_secenekleri=(125.0, 128.0, 250.0),
    ),
    "ameliyathane_elektrokoter": Ortam(
        ad="ameliyathane_elektrokoter",
        aciklama="Ameliyathanede elektrokoter kullanimi; cok guclu impulsif girisim ve "
                 "baskin sebeke bileseni.",
        fs=500.0,
        sebeke_frekansi=50.0,
        sebeke_genlik=(0.20, 0.55),
        sebeke_harmonik_orani=(0.30, 0.60),
        taban_genlik=(0.05, 0.18),
        emg_genlik=(0.03, 0.12),
        emg_patlama_olasiligi=0.2,
        elektrot_genlik=(0.02, 0.10),
        impuls_genlik=(0.40, 1.20),
        beyaz_genlik=(0.010, 0.030),
        kalp_hizi_bpm=(60.0, 105.0),
        referans_turu=REFERANS_SEBEKE,
        referans_sensor_std=(0.010, 0.030),
        fs_secenekleri=(250.0, 500.0, 1000.0),
    ),
    "ev_tipi_tek_kanal": Ortam(
        ad="ev_tipi_tek_kanal",
        aciklama="Evde kullanilan tek kanalli EKG cihazi; sarj adaptoru kaynakli guclu "
                 "60 Hz girisim, referans kanal yok.",
        fs=360.0,
        sebeke_frekansi=60.0,
        sebeke_genlik=(0.15, 0.45),
        sebeke_harmonik_orani=(0.15, 0.40),
        taban_genlik=(0.05, 0.22),
        emg_genlik=(0.015, 0.070),
        emg_patlama_olasiligi=0.1,
        elektrot_genlik=(0.02, 0.12),
        impuls_genlik=(0.0, 0.03),
        beyaz_genlik=(0.010, 0.035),
        kalp_hizi_bpm=(55.0, 95.0),
        referans_turu=None,
        fs_secenekleri=(125.0, 250.0, 360.0, 500.0),
    ),
}

ORTAM_ADLARI = tuple(ORTAMLAR.keys())


def _aralikta_ornekle(aralik, rng):
    alt, ust = aralik
    if ust <= alt:
        return float(alt)
    return float(rng.uniform(alt, ust))


def ortam_parametrelerini_ornekle(ortam, rng):
    """Ortam araliklarindan tek bir gerceklemenin somut parametrelerini secer."""
    return {
        "sebeke_genlik": _aralikta_ornekle(ortam.sebeke_genlik, rng),
        "sebeke_harmonik_orani": _aralikta_ornekle(ortam.sebeke_harmonik_orani, rng),
        "taban_genlik": _aralikta_ornekle(ortam.taban_genlik, rng),
        "emg_genlik": _aralikta_ornekle(ortam.emg_genlik, rng),
        "elektrot_genlik": _aralikta_ornekle(ortam.elektrot_genlik, rng),
        "impuls_genlik": _aralikta_ornekle(ortam.impuls_genlik, rng),
        "beyaz_genlik": _aralikta_ornekle(ortam.beyaz_genlik, rng),
        "kalp_hizi_bpm": _aralikta_ornekle(ortam.kalp_hizi_bpm, rng),
        "sebeke_frekansi": ortam.sebeke_frekansi + _aralikta_ornekle(SEBEKE_FREKANS_SAPMASI, rng),
    }


def kayit_uret(ortam, rng, sure_s=VARSAYILAN_SURE_S, temiz=None, morfoloji_jitter=0.2, fs=None):
    """Verilen ortamdan tek bir gurultulu EKG kaydi uretir.

    temiz=None ise sentetik EKG uretilir; disaridan gercek bir EKG kesiti
    verilirse (modelin gormedigi morfoloji) ayni gurultu modeli onun uzerine
    uygulanir. Bu durumda kesitin ornekleme frekansi fs ile bildirilmelidir.
    """
    fs = ortam.fs_ornekle(rng) if fs is None else float(fs)
    t = np.arange(0, sure_s, 1.0 / fs)
    parametreler = ortam_parametrelerini_ornekle(ortam, rng)
    parametreler["fs"] = fs

    if temiz is None:
        temiz_sinyal = sentetik_ekg(t, parametreler["kalp_hizi_bpm"], rng, morfoloji_jitter)
    else:
        temiz_sinyal = np.asarray(temiz, dtype=float)[:len(t)]
        t = t[:len(temiz_sinyal)]

    taban = gurultu.taban_cizgisi_uret(t, fs, parametreler["taban_genlik"], rng)
    sebeke = gurultu.sebeke_uret(
        t, parametreler["sebeke_genlik"], parametreler["sebeke_frekansi"],
        parametreler["sebeke_harmonik_orani"], rng,
    )
    emg = gurultu.emg_uret(
        t, fs, parametreler["emg_genlik"], rng, ortam.emg_patlama_olasiligi
    )
    elektrot = gurultu.elektrot_hareketi_uret(t, fs, parametreler["elektrot_genlik"], rng)
    impuls = gurultu.impuls_uret(t, fs, parametreler["impuls_genlik"], rng)
    beyaz = gurultu.beyaz_gurultu_uret(t, parametreler["beyaz_genlik"], rng)

    gurultulu = temiz_sinyal + taban + sebeke + emg + elektrot + impuls + beyaz

    referans_bilesenleri = {
        REFERANS_SEBEKE: (sebeke, taban),      # besleme hattindan alinan referans
        REFERANS_HAREKET: (elektrot, taban),   # ivmeolcer: hareket + solunum
    }

    referans = None
    if ortam.referans_var:
        referans = gurultu.referans_kanal_uret(
            t, fs, referans_bilesenleri[ortam.referans_turu],
            kazanc=_aralikta_ornekle(ortam.referans_kazanc, rng),
            gecikme_s=_aralikta_ornekle(ortam.referans_gecikme_s, rng),
            sensor_std=_aralikta_ornekle(ortam.referans_sensor_std, rng),
            rng=rng,
        )

    return Kayit(
        sinyal=gurultulu,
        fs=fs,
        referans=referans,
        temiz=temiz_sinyal,
        ortam_adi=ortam.ad,
        ek_bilgi={"parametreler": parametreler, "referans_turu": ortam.referans_turu},
    )
