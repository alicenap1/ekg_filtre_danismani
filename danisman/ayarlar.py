"""Proje genelinde kullanilan sabitler.

Tum esikler ve bant sinirlari burada toplanir; kod icinde sihirli sayi
kullanilmaz.
"""

# --- Sinyal uretimi ---------------------------------------------------------
VARSAYILAN_SURE_S = 10.0
VARSAYILAN_TOHUM = 20260805

# --- Bant sinirlari (Hz) ----------------------------------------------------
TABAN_CIZGISI_BANDI = (0.05, 0.7)      # solunum + yavas kayma
QRS_BANDI = (5.0, 20.0)                # QRS enerjisinin yogunlastigi bant
YUKSEK_FREKANS_ALT_SINIRI = 45.0       # EMG / termal gurultu bandinin basi
SEBEKE_ADAYLARI = (50.0, 60.0)         # bolgesel sebeke frekanslari
SEBEKE_YARI_BANT = 1.0                 # sebeke tepesi cevresinde +/- Hz

# --- Filtre varsayilanlari --------------------------------------------------
BANT_GECIRGEN_SINIRLARI = (0.5, 40.0)
BANT_GECIRGEN_DERECESI = 4
NOTCH_KALITE_FAKTORU = 30.0
MEDYAN_PENCERE_S = 0.2                 # taban cizgisi tahmini icin medyan penceresi
WAVELET_SEVIYE = 5

ADAPTIF_TAP_SAYISI = 8
LMS_ADIM_BOYUTU = 0.02
NLMS_ADIM_BOYUTU = 0.2
RLS_UNUTMA_FAKTORU = 0.9995
RLS_BASLANGIC_KOVARYANSI = 100.0
YAKINSAMA_ATLAMA_S = 0.5               # adaptif filtrelerin gecis suresi

# --- Etiketleme / skorlama --------------------------------------------------
R_BOZULMA_CEZA_KATSAYISI = 20.0        # dB / birim bagil R genlik hatasi
KALITE_TOLERANSI_DB = 0.5              # bu farkin altindaki yontemler "esit"
MIN_ANLAMLI_KAZANC_DB = 0.5            # filtresiz secenegin kazanmasi icin marj

# --- Oznitelik cikarimi -----------------------------------------------------
WELCH_PENCERE_S = 4.0  # 0.25 Hz cozunurluk: taban cizgisi bandini ayirt edebilmek icin
KISA_PENCERE_S = 0.5                   # duragansizlik olcumu icin
R_TEPE_MIN_ARALIK_S = 0.25             # 240 bpm ustu fizyolojik degil
KALP_HIZI_ARALIGI_BPM = (30.0, 220.0)

# --- Model ------------------------------------------------------------------
AGAC_MAKS_DERINLIK = 6
AGAC_MIN_YAPRAK_ORNEGI = 5
CAPRAZ_DOGRULAMA_KAT_SAYISI = 5
