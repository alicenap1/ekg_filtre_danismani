"""Uzman kural tabanli temel (baseline) secici.

Sinyal isleme literaturunun klasik "bu gurultu icin su filtre" kabullerini
dogrudan kodlar. Karar agaci bu temele gore olculur: ogrenilen model, elle
yazilmis kurallardan gercekten daha iyi mi?
"""

# Kural esikleri (oznitelik biriminde)
SEBEKE_BASKIN_ESIGI = 0.05        # sebeke bandindaki guc orani
TABAN_BASKIN_ESIGI = 0.35         # taban cizgisi bandindaki guc orani
KAYMA_BASKIN_ESIGI = 3.0          # taban kaymasi / sinyal genligi orani
YUKSEK_FREKANS_ESIGI = 0.15       # EMG bandindaki guc orani
REFERANS_KORELASYON_ESIGI = 0.30  # referans kanal kullanilabilirlik esigi
HAREKET_REFERANSI_ESIGI = 0.15    # referans gucunun sebekede toplanma orani
DURAGANSIZLIK_ESIGI = 0.30        # kisa pencere RMS degisim katsayisi


def _kurallar(ozellikler):
    """(kosul, yontem, gerekce) uclulerinden olusan sirali kural listesi."""
    referans_kullanilabilir = (
        ozellikler["referans_var"] >= 1.0
        and ozellikler["referans_korelasyon"] >= REFERANS_KORELASYON_ESIGI
    )
    hareket_referansi = ozellikler["referans_sebeke_orani"] < HAREKET_REFERANSI_ESIGI
    duragansiz = ozellikler["duragansizlik"] >= DURAGANSIZLIK_ESIGI
    sebeke_baskin = ozellikler["sebeke_orani"] >= SEBEKE_BASKIN_ESIGI
    taban_baskin = (
        ozellikler["taban_cizgisi_orani"] >= TABAN_BASKIN_ESIGI
        or ozellikler["taban_kayma_orani"] >= KAYMA_BASKIN_ESIGI
    )
    yuksek_frekans_baskin = ozellikler["yuksek_frekans_orani"] >= YUKSEK_FREKANS_ESIGI

    return (
        (
            referans_kullanilabilir and hareket_referansi and duragansiz,
            "rls_bant_gecirgen",
            "Hareketle korelasyonlu referans kanal var ve sinyal duragan degil: "
            "hareket artefakti QRS bandiyla ortustugu icin ancak adaptif iptalle "
            "ayiklanabilir.",
        ),
        (
            referans_kullanilabilir and not hareket_referansi and sebeke_baskin,
            "rls_bant_gecirgen",
            "Sebeke referansi mevcut ve sebeke girisimi baskin: adaptif iptal "
            "frekans kaymasindan etkilenmeden girisimi bastirir.",
        ),
        (
            taban_baskin and sebeke_baskin,
            "medyan_notch",
            "Hem taban cizgisi kaymasi hem sebeke girisimi baskin: medyan taban "
            "cizgisi giderme + centik filtre.",
        ),
        (
            taban_baskin,
            "medyan_taban_cizgisi",
            "Taban cizgisi kaymasi baskin: medyan filtre adaydir; morfolojinin "
            "korundugu ayrica kontrol edilmelidir.",
        ),
        (
            yuksek_frekans_baskin,
            "medyan_wavelet_dongusel",
            "Genis bantli EMG/kas gurultusu baskin: dogrusal filtre bandi "
            "temizleyemez, dalgacik esikleme gerekir.",
        ),
        (
            sebeke_baskin,
            "bant_gecirgen_notch",
            "Sebeke girisimi baskin, diger bilesenler ilimli: klasik bant "
            "gecirgen + centik zinciri yeterli.",
        ),
        (
            True,
            "bant_gecirgen",
            "Belirgin bir gurultu bileseni one cikmiyor: en dusuk maliyetli "
            "standart bant gecirgen filtre yeterli.",
        ),
    )


def kural_tabanli_tavsiye(ozellikler, uygun_yontem_adlari):
    """Kurallari sirayla degerlendirir; ilk saglanan ve cihazda uygulanabilir olani secer."""
    for kosul, yontem, gerekce in _kurallar(ozellikler):
        if kosul and yontem in uygun_yontem_adlari:
            return yontem, gerekce
    return "filtresiz", "Uygulanabilir bir yontem bulunamadi."
