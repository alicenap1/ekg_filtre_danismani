"""Gorsellestirme: sinyal karsilastirmalari, karar analizleri ve ozet grafikler."""

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from .spektrum import guc_spektrumu

CIZIM_PENCERESI_S = 4.0
SEKIL_COZUNURLUGU = 150


def _pencere_dilimi(fs, ornek_sayisi, pencere_s=CIZIM_PENCERESI_S):
    return slice(0, min(ornek_sayisi, int(pencere_s * fs)))


def sinyal_karsilastirma_ciz(kayit, cikti, baslik, yol, temiz=None):
    """Gurultulu giris, filtre cikisi ve spektrum karsilastirmasi."""
    fs = kayit.fs
    dilim = _pencere_dilimi(fs, len(kayit.sinyal))
    t = np.arange(len(kayit.sinyal))[dilim] / fs

    fig, eksenler = plt.subplots(3, 1, figsize=(12, 9))

    eksenler[0].plot(t, kayit.sinyal[dilim], color="#7f7f7f", linewidth=0.9,
                     label="Gurultulu giris")
    if temiz is not None:
        eksenler[0].plot(t, temiz[dilim], color="black", linewidth=1.2, label="Temiz EKG")
    eksenler[0].set_title(baslik)
    eksenler[0].set_ylabel("Genlik (mV)")
    eksenler[0].legend(fontsize=8, loc="upper right")

    eksenler[1].plot(t, cikti[dilim], color="#1f77b4", linewidth=1.0, label="Filtre cikisi")
    if temiz is not None:
        eksenler[1].plot(t, temiz[dilim], color="black", linewidth=1.0, alpha=0.7,
                         label="Temiz EKG")
    eksenler[1].set_ylabel("Genlik (mV)")
    eksenler[1].set_xlabel("Zaman (s)")
    eksenler[1].legend(fontsize=8, loc="upper right")

    for sinyal, renk, etiket in (
        (kayit.sinyal, "#7f7f7f", "Gurultulu"),
        (cikti, "#1f77b4", "Filtrelenmis"),
    ):
        frekanslar, psd = guc_spektrumu(sinyal, fs)
        eksenler[2].semilogy(frekanslar, psd + 1e-15, color=renk, linewidth=1.0, label=etiket)
    eksenler[2].set_xlim(0, min(120.0, fs / 2))
    eksenler[2].set_xlabel("Frekans (Hz)")
    eksenler[2].set_ylabel("Guc spektral yogunlugu")
    eksenler[2].set_title("Spektrum: filtreleme oncesi / sonrasi")
    eksenler[2].legend(fontsize=8)
    eksenler[2].grid(alpha=0.3)

    fig.tight_layout()
    fig.savefig(yol, dpi=SEKIL_COZUNURLUGU)
    plt.close(fig)
    return yol


def karisiklik_matrisi_ciz(matris, siniflar, yol, baslik="Karisiklik matrisi"):
    fig, eksen = plt.subplots(figsize=(9, 7.5))
    normalize = matris / np.maximum(matris.sum(axis=1, keepdims=True), 1)
    goruntu = eksen.imshow(normalize, cmap="Blues", vmin=0, vmax=1)

    eksen.set_xticks(range(len(siniflar)), siniflar, rotation=45, ha="right", fontsize=8)
    eksen.set_yticks(range(len(siniflar)), siniflar, fontsize=8)
    eksen.set_xlabel("Tahmin edilen")
    eksen.set_ylabel("Gercek (en iyi) yontem")
    eksen.set_title(baslik)

    for satir in range(len(siniflar)):
        for sutun in range(len(siniflar)):
            if matris[satir, sutun] > 0:
                eksen.text(sutun, satir, int(matris[satir, sutun]), ha="center", va="center",
                           fontsize=7, color="white" if normalize[satir, sutun] > 0.5 else "black")

    fig.colorbar(goruntu, ax=eksen, label="Satir icinde oran")
    fig.tight_layout()
    fig.savefig(yol, dpi=SEKIL_COZUNURLUGU)
    plt.close(fig)
    return yol


def pismanlik_karsilastirma_ciz(pismanliklar, yol, baslik="Ortalama pismanlik (dusuk = iyi)"):
    """pismanliklar: {strateji adi: ortalama pismanlik dB}."""
    adlar = list(pismanliklar.keys())
    degerler = [pismanliklar[ad] for ad in adlar]
    renkler = ["#2ca02c" if deger <= min(degerler) + 1e-9 else "#1f77b4" for deger in degerler]

    fig, eksen = plt.subplots(figsize=(10, 5))
    cubuklar = eksen.bar(adlar, degerler, color=renkler)
    eksen.bar_label(cubuklar, fmt="%.2f dB", fontsize=8, padding=3)
    eksen.set_ylabel("Ortalama pismanlik (dB)")
    eksen.set_title(baslik)
    eksen.tick_params(axis="x", rotation=20)
    for etiket in eksen.get_xticklabels():
        etiket.set_ha("right")
    eksen.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(yol, dpi=SEKIL_COZUNURLUGU)
    plt.close(fig)
    return yol


def oznitelik_onem_ciz(onemler, yol, ilk_n=12):
    siralanmis = sorted(onemler.items(), key=lambda ikili: ikili[1], reverse=True)[:ilk_n]
    adlar = [ad for ad, _ in siralanmis][::-1]
    degerler = [deger for _, deger in siralanmis][::-1]

    fig, eksen = plt.subplots(figsize=(9, 6))
    eksen.barh(adlar, degerler, color="#ff7f0e")
    eksen.set_xlabel("Bagil onem (gini azalmasi)")
    eksen.set_title("Yontem secimini belirleyen oznitelikler")
    eksen.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(yol, dpi=SEKIL_COZUNURLUGU)
    plt.close(fig)
    return yol


def ortam_yontem_haritasi_ciz(capraz_tablo, yol):
    """Ortam x en-iyi-yontem sayim tablosunu isi haritasi olarak cizer."""
    matris = capraz_tablo.to_numpy(dtype=float)
    oranlar = matris / np.maximum(matris.sum(axis=1, keepdims=True), 1)

    fig, eksen = plt.subplots(figsize=(11, 6))
    goruntu = eksen.imshow(oranlar, cmap="YlGnBu", vmin=0, vmax=1)
    eksen.set_xticks(range(len(capraz_tablo.columns)), capraz_tablo.columns,
                     rotation=45, ha="right", fontsize=8)
    eksen.set_yticks(range(len(capraz_tablo.index)), capraz_tablo.index, fontsize=8)
    eksen.set_title("Ortamlara gore en iyi yontem dagilimi")

    for satir in range(matris.shape[0]):
        for sutun in range(matris.shape[1]):
            if matris[satir, sutun] > 0:
                eksen.text(sutun, satir, int(matris[satir, sutun]), ha="center", va="center",
                           fontsize=7, color="white" if oranlar[satir, sutun] > 0.5 else "black")

    fig.colorbar(goruntu, ax=eksen, label="Ortam icinde oran")
    fig.tight_layout()
    fig.savefig(yol, dpi=SEKIL_COZUNURLUGU)
    plt.close(fig)
    return yol
