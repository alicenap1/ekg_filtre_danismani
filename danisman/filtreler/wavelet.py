"""Kutuphane gerektirmeyen cok seviyeli Haar DWT ve esikleme ile gurultu giderme.

Yapisal sinir: Haar tabaninda taban cizgisi kaymasi gibi cok dusuk frekansli
bilesenler yalnizca en kaba yaklasim katsayisinda tasinir; esikleme sadece detay
katsayilarina uygulandigi icin bu bilesen ayiklanmaz. Bu nedenle taban cizgisinin
baskin oldugu ortamlarda dalgacik tek basina yetersiz kalir, medyan/bant gecirgen
on isleme ile birlestirilmesi gerekir.
"""

import numpy as np

MIN_SEVIYE = 3
MAKS_SEVIYE = 8
EN_KABA_DETAY_HEDEFI_HZ = 4.0  # en ince olcekten en kabaya inilecek alt sinir
VARSAYILAN_KAYDIRMA_SAYISI = 8  # dongusel kaydirma (cycle spinning) adedi


def uygun_seviye(fs):
    """Ornekleme frekansina gore ayrisma seviyesi secer."""
    seviye = int(np.floor(np.log2(max(fs, 2.0) / EN_KABA_DETAY_HEDEFI_HZ)))
    return int(np.clip(seviye, MIN_SEVIYE, MAKS_SEVIYE))


def haar_ayristir(sinyal, seviye):
    """[cA_en_kaba, cD_en_kaba, ..., cD_en_ince] listesini dondurur."""
    katsayilar = []
    yaklasim = np.asarray(sinyal, dtype=float)
    for _ in range(seviye):
        if len(yaklasim) % 2 == 1:
            yaklasim = np.append(yaklasim, yaklasim[-1])
        cift, tek = yaklasim[0::2], yaklasim[1::2]
        detay = (cift - tek) / np.sqrt(2)
        yaklasim = (cift + tek) / np.sqrt(2)
        katsayilar.append(detay)
    katsayilar.append(yaklasim)
    return katsayilar[::-1]


def haar_geri_olustur(katsayilar, cikti_uzunlugu):
    yaklasim = katsayilar[0]
    for detay in katsayilar[1:]:
        yaklasim = yaklasim[:len(detay)]
        cift = (yaklasim + detay) / np.sqrt(2)
        tek = (yaklasim - detay) / np.sqrt(2)
        birlesik = np.empty(2 * len(detay))
        birlesik[0::2], birlesik[1::2] = cift, tek
        yaklasim = birlesik
    return yaklasim[:cikti_uzunlugu]


def gurultu_sigmasi(detay_katsayilari):
    """Medyan mutlak sapma (MAD) tabanli gurultu standart sapmasi tahmini."""
    return float(np.median(np.abs(detay_katsayilari)) / 0.6745)


def evrensel_esik(sigma, ornek_sayisi):
    return sigma * np.sqrt(2 * np.log(max(ornek_sayisi, 2)))


def yumusak_esikle(katsayilar, esik):
    return np.sign(katsayilar) * np.maximum(np.abs(katsayilar) - esik, 0.0)


def sert_esikle(katsayilar, esik):
    cikti = katsayilar.copy()
    cikti[np.abs(cikti) < esik] = 0.0
    return cikti


ESIK_FONKSIYONLARI = {"yumusak": yumusak_esikle, "sert": sert_esikle}


def dwt_gurultu_azalt(sinyal, fs, mod="yumusak", seviye=None, seviye_bagimli=True):
    """Cok seviyeli Haar DWT + evrensel esikleme ile gurultu azaltma.

    Gurultu standart sapmasi yalnizca en ince olcekten (cD1) tahmin edilir;
    kaba olceklerde MAD'i EKG'nin kendi enerjisi belirledigi icin oradan
    tahmin etmek esigi sisirir ve QRS'i yok eder.

    seviye_bagimli=True ise esik her olcekte o olcegin katsayi sayisiyla
    olceklenir (lambda_j = sigma * sqrt(2 ln N_j)); kaba olceklerde daha
    kucuk esik uygulanarak QRS morfolojisi korunur.
    """
    if mod not in ESIK_FONKSIYONLARI:
        raise ValueError(f"Bilinmeyen esikleme modu: {mod}")

    sinyal = np.asarray(sinyal, dtype=float)
    seviye = uygun_seviye(fs) if seviye is None else seviye
    katsayilar = haar_ayristir(sinyal, seviye)
    esikle = ESIK_FONKSIYONLARI[mod]

    sigma = gurultu_sigmasi(katsayilar[-1])
    temizlenmis = [katsayilar[0]]
    for detay in katsayilar[1:]:
        ornek_sayisi = len(detay) if seviye_bagimli else len(sinyal)
        temizlenmis.append(esikle(detay, evrensel_esik(sigma, ornek_sayisi)))

    return haar_geri_olustur(temizlenmis, len(sinyal))


def dongusel_kaydirmali_gurultu_azalt(sinyal, fs, mod="yumusak", seviye=None,
                                       kaydirma_sayisi=VARSAYILAN_KAYDIRMA_SAYISI):
    """Dongusel kaydirma (cycle spinning) ile oteleme-degismez dalgacik filtresi.

    Ayrik dalgacik donusumu oteleme-degismez degildir: QRS'in orneklem izgarasina
    denk gelme sekli sonucu degistirir ve Haar tabaninda basamakli (blok)
    artefakt olusturur. Sinyal birkac ornek kaydirilarak islenip geri kaydirilir
    ve sonuclarin ortalamasi alinirsa bu artefakt buyuk olcude sonumlenir;
    bedeli kaydirma sayisi kadar artan hesap maliyetidir.
    """
    sinyal = np.asarray(sinyal, dtype=float)
    toplam = np.zeros_like(sinyal)
    for kaydirma in range(kaydirma_sayisi):
        kaydirilmis = np.roll(sinyal, -kaydirma)
        temizlenmis = dwt_gurultu_azalt(kaydirilmis, fs, mod, seviye)
        toplam = toplam + np.roll(temizlenmis, kaydirma)
    return toplam / kaydirma_sayisi
