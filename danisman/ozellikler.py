"""Kor (blind) oznitelik cikarimi: ortamin gurultu parmak izi.

Buradaki hicbir oznitelik temiz sinyali kullanmaz; hepsi sahada olculen
gurultulu kayittan (ve varsa referans kanaldan) hesaplanir. Sistem ortami ve
uygun yontemi bu vektore bakarak kavrar.
"""

import numpy as np
from scipy import signal as sp_signal
from scipy import stats

from .filtreler.ortak import sifir_fazli_sos
from .ayarlar import (
    KISA_PENCERE_S,
    QRS_BANDI,
    SEBEKE_YARI_BANT,
    TABAN_CIZGISI_BANDI,
    YUKSEK_FREKANS_ALT_SINIRI,
)
from .spektrum import (
    bant_gucu,
    baskin_sebeke_frekansi,
    guc_spektrumu,
    sebeke_bant_gucu,
    spektral_duzluk,
    spektral_kenar_frekansi,
    toplam_guc,
)
from .tepe_bulma import kalp_hizi_bpm, qrs_belirginligi

EPSILON = 1e-12
IMPULSIVITE_KESIM_HZ = 25.0
TABAN_KAYMA_KESIM_HZ = 0.7

# Karar gerekcelerini insan diline cevirmek icin kisa aciklamalar
OZELLIK_ACIKLAMALARI = {
    "taban_cizgisi_orani": "taban cizgisi bandindaki (0.05-0.7 Hz) guc orani",
    "sebeke_orani": "sebeke frekansindaki guc orani",
    "sebeke_harmonik_orani": "sebeke harmoniginin temel bilesene orani",
    "sebeke_frekansi": "tespit edilen sebeke frekansi (Hz)",
    "yuksek_frekans_orani": "EMG/yuksek frekans bandindaki guc orani",
    "qrs_bandi_orani": "QRS bandindaki (5-20 Hz) guc orani",
    "spektral_duzluk": "spektral duzluk (1'e yakin = genis bantli gurultu)",
    "spektral_kenar_orani": "spektral kenar frekansinin Nyquist'e orani",
    "impulsivite": "yuksek frekans bileseninin impulsivitesi (basiklik)",
    "duragansizlik": "kisa pencere RMS degisim katsayisi (duragansizlik)",
    "taban_kayma_orani": "taban cizgisi kaymasinin sinyal genligine orani",
    "tahmini_snr_db": "kor SNR tahmini (dB)",
    "kalp_hizi_bpm": "tahmini kalp hizi (vuru/dak)",
    "qrs_belirginligi": "QRS tepelerinin arka plana gore belirginligi",
    "sifir_gecis_orani": "sifir gecis orani",
    "referans_var": "referans kanalin varligi",
    "referans_korelasyon": "referans kanalin ana kanalla korelasyonu",
    "referans_sebeke_orani": "referans gucunun sebeke frekansinda toplanma orani",
    "ornekleme_frekansi": "ornekleme frekansi (Hz)",
}

OZELLIK_ADLARI = (
    "taban_cizgisi_orani",
    "sebeke_orani",
    "sebeke_harmonik_orani",
    "sebeke_frekansi",
    "yuksek_frekans_orani",
    "qrs_bandi_orani",
    "spektral_duzluk",
    "spektral_kenar_orani",
    "impulsivite",
    "duragansizlik",
    "taban_kayma_orani",
    "tahmini_snr_db",
    "kalp_hizi_bpm",
    "qrs_belirginligi",
    "sifir_gecis_orani",
    "referans_var",
    "referans_korelasyon",
    "referans_sebeke_orani",
    "ornekleme_frekansi",
)


def _yuksek_gecirgen(sinyal, fs, kesim):
    nyquist = fs / 2.0
    kesim = min(kesim, 0.8 * nyquist)
    if kesim <= 0:
        return np.asarray(sinyal, dtype=float)
    sos = sp_signal.butter(4, kesim, btype="highpass", fs=fs, output="sos")
    return sifir_fazli_sos(sos, sinyal, fs)


def _alcak_gecirgen(sinyal, fs, kesim):
    nyquist = fs / 2.0
    kesim = min(kesim, 0.8 * nyquist)
    sos = sp_signal.butter(2, kesim, btype="lowpass", fs=fs, output="sos")
    return sifir_fazli_sos(sos, sinyal, fs, ofset_geri_ekle=True)


def _saglam_genlik(sinyal):
    """Aykiri degerlere dayanikli genlik olcegi (IQR)."""
    return float(np.percentile(sinyal, 75) - np.percentile(sinyal, 25)) + EPSILON


def _duragansizlik(sinyal, fs):
    """Kisa pencere RMS degerlerinin degisim katsayisi.

    Hareket artefakti ve EMG patlamalari sinyali duragan olmaktan cikarir;
    bu, sabit katsayili filtrelerin yetersiz kalacaginin gostergesidir.

    RMS her blogun *kendi ortalamasi cikarildiktan sonra* olculur (yani blok
    standart sapmasi). Ham RMS kullanilsaydi elektrot kaynakli bir DC ofset tum
    pencerelerin RMS'ini esit oranda sisirip degisim katsayisini sifira
    yaklastirirdi: 10 mV'luk tipik bir ofset bu ozniteligi 0.20'den 0.02'ye
    dusurur ve hareket artefakti kurali (DURAGANSIZLIK_ESIGI) hic tetiklenemezdi.
    Diger tum oznitelikler ofsetten bagimsizdir; bu da oyle olmalidir.
    """
    pencere = max(1, int(KISA_PENCERE_S * fs))
    pencere_sayisi = len(sinyal) // pencere
    if pencere_sayisi < 2:
        return 0.0
    bloklar = np.asarray(sinyal[:pencere_sayisi * pencere], dtype=float).reshape(
        pencere_sayisi, pencere
    )
    rms_degerleri = np.std(bloklar, axis=1)
    ortalama = float(np.mean(rms_degerleri))
    if ortalama <= 0:
        return 0.0
    return float(np.std(rms_degerleri) / ortalama)


def _sifir_gecis_orani(sinyal):
    merkezli = np.asarray(sinyal, dtype=float) - np.median(sinyal)
    isaretler = np.sign(merkezli)
    isaretler[isaretler == 0] = 1
    return float(np.mean(isaretler[1:] != isaretler[:-1]))


def _yuksek_frekans_gucu(frekanslar, psd, fs, sebeke_frekansi):
    """Sebeke tepelerini disarida birakarak EMG bandinin gucunu toplar."""
    nyquist = fs / 2.0
    ust = 0.95 * nyquist
    if ust <= YUKSEK_FREKANS_ALT_SINIRI:
        return 0.0
    maske = (frekanslar >= YUKSEK_FREKANS_ALT_SINIRI) & (frekanslar <= ust)
    for harmonik in (1, 2, 3):
        hedef = sebeke_frekansi * harmonik
        maske &= ~(
            (frekanslar >= hedef - SEBEKE_YARI_BANT) & (frekanslar <= hedef + SEBEKE_YARI_BANT)
        )
    if not np.any(maske):
        return 0.0
    # Çıkarılmış şebeke bantlarının iki ucunu birleştirip boşluğu tekrar
    # entegre etmeyin. Welch'in eşit aralıklı binlerini diğer bantlar gibi topla.
    return float(np.sum(psd[maske]) * (frekanslar[1] - frekanslar[0]))


def _referans_oznitelikleri(kayit, sinyal, fs, sebeke_frekansi):
    """Referans kanalin ana kanalla iliskisi ve turu (sebeke mi hareket mi).

    Referansin gucu sebeke frekansinda toplanmissa besleme hatti referansidir;
    genis bantli ve dusuk frekansliysa ivmeolcer (hareket) referansidir. Bu ayrim,
    adaptif filtrenin hangi gurultuyu iptal edebilecegini belirler.
    """
    if not kayit.referans_var:
        return 0.0, 0.0

    referans = np.asarray(kayit.referans, dtype=float)
    korelasyon = 0.0
    if np.std(referans) > 0 and np.std(sinyal) > 0:
        korelasyon = abs(float(np.corrcoef(sinyal, referans)[0, 1]))

    referans_frekanslar, referans_psd = guc_spektrumu(referans, fs)
    sebeke_orani = sebeke_bant_gucu(referans_frekanslar, referans_psd, sebeke_frekansi) / (
        toplam_guc(referans_frekanslar, referans_psd)
    )
    return korelasyon, float(sebeke_orani)


def ozellikleri_cikar(kayit):
    """Kayittan oznitelik sozlugu uretir (anahtarlar OZELLIK_ADLARI sirasinda)."""
    sinyal = np.asarray(kayit.sinyal, dtype=float)
    fs = kayit.fs
    frekanslar, psd = guc_spektrumu(sinyal, fs)
    toplam = toplam_guc(frekanslar, psd)

    sebeke_frekansi = baskin_sebeke_frekansi(sinyal, fs)
    sebeke_guc = sebeke_bant_gucu(frekanslar, psd, sebeke_frekansi)
    harmonik_guc = sebeke_bant_gucu(frekanslar, psd, 2 * sebeke_frekansi)

    taban_guc = bant_gucu(frekanslar, psd, *TABAN_CIZGISI_BANDI)
    qrs_guc = bant_gucu(frekanslar, psd, *QRS_BANDI)
    hf_guc = _yuksek_frekans_gucu(frekanslar, psd, fs, sebeke_frekansi)

    gurultu_guc = taban_guc + sebeke_guc + harmonik_guc + hf_guc + EPSILON
    tahmini_snr = 10.0 * np.log10((qrs_guc + EPSILON) / gurultu_guc)

    yuksek_frekans_bileseni = _yuksek_gecirgen(sinyal, fs, IMPULSIVITE_KESIM_HZ)
    taban_bileseni = _alcak_gecirgen(sinyal, fs, TABAN_KAYMA_KESIM_HZ)
    kayma_araligi = float(np.max(taban_bileseni) - np.min(taban_bileseni))

    referans_korelasyon, referans_sebeke_orani = _referans_oznitelikleri(
        kayit, sinyal, fs, sebeke_frekansi
    )

    return {
        "taban_cizgisi_orani": taban_guc / toplam,
        "sebeke_orani": sebeke_guc / toplam,
        "sebeke_harmonik_orani": harmonik_guc / (sebeke_guc + EPSILON),
        "sebeke_frekansi": sebeke_frekansi,
        "yuksek_frekans_orani": hf_guc / toplam,
        "qrs_bandi_orani": qrs_guc / toplam,
        "spektral_duzluk": spektral_duzluk(psd),
        "spektral_kenar_orani": spektral_kenar_frekansi(frekanslar, psd) / (fs / 2.0),
        "impulsivite": float(stats.kurtosis(yuksek_frekans_bileseni, fisher=True)),
        "duragansizlik": _duragansizlik(sinyal, fs),
        "taban_kayma_orani": kayma_araligi / _saglam_genlik(sinyal),
        "tahmini_snr_db": float(tahmini_snr),
        "kalp_hizi_bpm": kalp_hizi_bpm(sinyal, fs),
        "qrs_belirginligi": qrs_belirginligi(sinyal, fs),
        "sifir_gecis_orani": _sifir_gecis_orani(sinyal),
        "referans_var": 1.0 if kayit.referans_var else 0.0,
        "referans_korelasyon": referans_korelasyon,
        "referans_sebeke_orani": referans_sebeke_orani,
        "ornekleme_frekansi": float(fs),
    }


def ozellik_vektoru(ozellikler):
    """Oznitelik sozlugunu sabit siralı numpy vektorune cevirir."""
    return np.array([float(ozellikler[ad]) for ad in OZELLIK_ADLARI], dtype=float)


def ozellik_matrisi(ozellik_listesi):
    return np.vstack([ozellik_vektoru(ozellikler) for ozellikler in ozellik_listesi])
