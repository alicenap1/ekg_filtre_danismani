# EKG Gürültü Filtreleme Danışmanı

Gürültülü bir EKG kaydına bakıp **hangi ortamda ölçüldüğünü** kör olarak tanıyan ve
**o kayıt için hangi gürültü giderme yönteminin kullanılması gerektiğini** öneren
karar destek sistemi.

Önceki simülasyon çalışması (`../ecg_denoising_simulation.py`, `../noise_scenarios.py`)
"hangi filtre daha iyi?" sorusunu tek bir senaryo için yanıtlıyordu. Bu proje soruyu
tersine çevirir: **eldeki kayda bakarak, o kayıt için doğru filtreyi seçmek.**
Çünkü tek bir kazanan yöntem yoktur — ambulansta kazanan yöntem poliklinikte kaybeder.

---

## 1. Problem

Gerçek hayatta EKG şu kısıtlarla ölçülür:

- **Baskın gürültü tipi ortama göre değişir:** poliklinikte şebeke girişimi, Holter'da
  taban çizgisi kayması, efor testinde EMG, ambulansta elektrot hareketi.
- **Cihaz kısıtları farklıdır:** LMS/RLS gibi adaptif yöntemler *referans kanal*
  gerektirir. Tek kanallı bir ev cihazında bu yöntemler fiziksel olarak uygulanamaz.
- **Referans kanalın türü de değişir:** sabit tesiste besleme hattından alınan
  *şebeke referansı*, giyilebilir/mobil cihazda ivmeölçer tabanlı *hareket referansı*.
  İkisi farklı gürültüleri iptal eder.
- **Hesap bütçesi sınırlıdır:** iki yöntem aynı kaliteyi veriyorsa ucuz olan tercih edilir.

Sistem bu üç kısıtı da karara dahil eder.

---

## 2. Sistem mimarisi

```
ekg_filtre_danismani/
├── danisman/
│   ├── ayarlar.py              # tüm eşikler ve bant sınırları
│   ├── sinyal/
│   │   ├── ekg_kaynak.py       # sentetik EKG + gerçek kayıt kesitleri (scipy MIT-BIH)
│   │   ├── gurultu.py          # şebeke, taban çizgisi, EMG, elektrot hareketi, impuls
│   │   ├── ortam.py            # 8 gerçek hayat ölçüm ortamının parametrik tanımı
│   │   └── kayit.py            # değişmez (immutable) Kayit yapısı
│   ├── filtreler/
│   │   ├── iir.py              # bant geçirgen + kör şebeke tespitli notch
│   │   ├── taban_cizgisi.py    # iki aşamalı medyan taban çizgisi giderme
│   │   ├── wavelet.py          # Haar DWT + döngüsel kaydırmalı (öteleme-değişmez) sürüm
│   │   ├── adaptif.py          # LMS / NLMS / RLS
│   │   ├── ortak.py            # sıfır fazlı filtreleme yardımcıları (dolgu/DC yönetimi)
│   │   └── kayit_defteri.py    # 13 aday yöntemin ortak arayüzlü kaydı
│   ├── spektrum.py             # Welch PSD, bant gücü, şebeke frekansı tespiti
│   ├── tepe_bulma.py           # basitleştirilmiş Pan-Tompkins R tepesi tespiti
│   ├── ozellikler.py           # 19 kör öznitelik (gürültü parmak izi)
│   ├── metrikler.py            # SNR, korelasyon, QRS bozulması, bileşik kalite skoru
│   ├── veri_seti.py            # etiketli veri seti üretimi
│   ├── model/
│   │   ├── karar_agaci.py      # sıfırdan CART (gini) + Türkçe kural dışa aktarımı
│   │   ├── kalibrasyon.py      # yaprak başına beklenen kalite tablosu
│   │   ├── kural_tabanli.py    # uzman kural tabanı (karşılaştırma temeli)
│   │   └── egitim.py           # çapraz doğrulama, pişmanlık metriği, kaydet/yükle
│   ├── tavsiye.py              # FiltreDanismani: uçtan uca öneri + gerekçe
│   └── raporlama.py            # grafikler
├── betikler/                   # komut satırı araçları
├── testler/                    # 55 birim/entegrasyon testi
└── ciktilar/                   # üretilen veri seti, model, grafikler, rapor
```

Ek bağımlılık yoktur: **numpy, scipy, pandas, matplotlib** yeterlidir. Karar ağacı,
dalgacık dönüşümü ve adaptif filtreler dahil her şey bu projede yazılmıştır.

---

## 3. Ölçüm ortamları

| Ortam | Baskın gürültü | Referans kanal | Örnekleme (Hz) |
|---|---|---|---|
| `klinik_dinlenme` | şebeke (50 Hz) | şebeke | 250 / 500 / 1000 |
| `yogun_bakim` | şebeke + harmonikler, hafif hareket | şebeke | 125 / 250 / 500 |
| `holter_ayaktan` | taban çizgisi kayması, elektrot hareketi | **yok** | 128 / 180 / 250 |
| `efor_testi` | EMG (kas), hızlı solunum | şebeke | 250 / 500 / 1000 |
| `ambulans_nakil` | elektrot hareketi, impuls, invertör | **ivmeölçer** | 125 / 250 / 360 |
| `giyilebilir_kuru_elektrot` | geniş bantlı gürültü, hareket (60 Hz bölgesi) | **ivmeölçer** | 125 / 128 / 250 |
| `ameliyathane_elektrokoter` | güçlü impulsif girişim + şebeke | şebeke | 250 / 500 / 1000 |
| `ev_tipi_tek_kanal` | şebeke (60 Hz) | **yok** | 125 / 250 / 360 / 500 |

Her kayıtta genlikler, kalp hızı, şebeke frekansı sapması ve örnekleme frekansı
ortamın aralıklarından rastgele çekilir. Aynı ortam farklı kayıtlarda farklı yöntem
gerektirebilir; model ortam etiketini değil, **ölçülebilir gürültü parmak izini** öğrenir.

---

## 4. Aday yöntemler

`filtresiz`, `bant_gecirgen`, `bant_gecirgen_notch`, `medyan_taban_cizgisi`,
`medyan_notch`, `wavelet_yumusak`, `wavelet_sert`, `notch_wavelet`, `medyan_wavelet`,
`wavelet_dongusel`, `medyan_wavelet_dongusel`, `lms`, `nlms`, `rls`, `rls_bant_gecirgen`.

Her yöntem `(Kayit) -> filtrelenmiş sinyal` arayüzünü uygular; ayrıca *referans gerektirip
gerektirmediği* ve *bağıl hesap maliyeti* kayıtlıdır. Yeni bir yöntem eklemek için
`filtreler/kayit_defteri.py` içine tek satır yeterlidir.

---

## 5. Etiketleme: hangi yöntem "en iyi"?

Her kayıtta uygulanabilir tüm yöntemler çalıştırılır ve şu bileşik skorla ölçülür:

```
kalite_dB = SNR_dB - 20 × (R tepelerindeki bağıl genlik hatası)
```

SNR tek başına yeterli değildir: QRS'i aşırı yumuşatan bir yöntem gürültüyü bastırıp
yüksek SNR verebilir ama tanısal bilgiyi yok eder. Ceza terimi bunu yakalar.

- Tüm yöntemler **aynı değerlendirme penceresinde** karşılaştırılır (adaptif filtrelerin
  yakınsama geçişi ve sıfır fazlı filtrelerin kenar etkileri dışarıda bırakılır).
- **0.5 dB toleransı:** bu farkın altındaki yöntemler pratikte eşdeğer sayılır, aralarından
  hesap maliyeti düşük olan etiketlenir.

---

## 6. Kör öznitelikler (19 adet)

Hiçbiri temiz sinyali kullanmaz — hepsi sahada ölçülen kayıttan hesaplanır:
bant güç oranları (taban çizgisi / şebeke / EMG / QRS), şebeke harmonik oranı, tespit
edilen şebeke frekansı, spektral düzlük ve kenar frekansı, impulsivite (basıklık),
durağansızlık (kısa pencere RMS değişimi), taban kayma oranı, kör SNR tahmini, kalp hızı,
QRS belirginliği, sıfır geçiş oranı, referans kanal varlığı/korelasyonu/türü, örnekleme frekansı.

---

## 7. Model

**İki aşamalı karar:**

1. **Ortam sınıflandırıcı** (CART, derinlik 8): kaydın hangi gerçek hayat ortamına
   benzediğini söyler — kullanıcıya bağlam sunar.
2. **Yöntem seçici** (CART + yaprak kalibrasyonu): agaç ilgili yaprağa iner, yaprakta
   saklanan **beklenen kalite tablosundan** cihazda uygulanabilir en iyi yöntem seçilir.

Yaprak kalibrasyonu neden gerekli: gini ölçütü "hangi yöntem en sık kazanıyor" sorusuna
göre böler, ancak birbirine 0.2 dB yakın iki yöntem arasında oy çokluğu anlamsızdır.
Kalibrasyon tablosu kararı doğrudan **beklenen kaliteye** bağlar ve referans kanalı
olmayan cihazlarda adaptif yöntemleri elemeyi doğal kılar.

Kalibrasyon tablosu **referans kanalın varlığına göre ayrı gruplarda** tutulur: adaptif
yöntemler referanssız kayıtlarda tanımsız olduğundan, hepsi tek havuzda ortalanırsa
adaptif yöntemler yalnızca referanslı alt küme, evrensel yöntemler ise tüm kayıtlar
üzerinden ortalanır ve iki sayı karşılaştırılamaz hale gelir. Bir yaprakta bir grubun
örneği `MIN_GRUP_ORNEGI`'nin altında kalırsa o grubun genel tablosu kullanılır.

**Asıl başarı ölçütü doğruluk değil, pişmanlıktır (regret):** seçilen yöntemin kalitesi
ile o kayıtta ulaşılabilecek en iyi kalite arasındaki dB farkı. İki yöntem eşdeğerse
"yanlış" olanı seçmek zarar vermez; doğruluk bunu göremez, pişmanlık görür.

---

## 8. Sonuçlar

**Sentetik morfoloji, 480 kayıt, 5 kat çapraz doğrulama:**

| Strateji | Doğruluk | Pratik isabet (≤0.5 dB) | Ortalama pişmanlık | >1 dB hata |
|---|---|---|---|---|
| **Karar ağacı (iç içe CV, yansız)** | 0.485 | **0.773** | **0.478 dB** | 13.8% |
| Karar ağacı (sabit derinlik CV)¹ | 0.483 | 0.779 | 0.456 dB | 12.5% |
| Uzman kuralları | 0.223 | 0.617 | 0.952 dB | 27.3% |
| Sabit `medyan_notch` | — | — | 1.567 dB | — |
| Sabit `bant_gecirgen_notch` | — | — | 1.961 dB | — |
| Sabit `bant_gecirgen` | — | — | 2.815 dB | — |
| Kâhin (oracle) | 1.000 | 1.000 | 0.000 dB | 0% |

¹ Ağaç derinliği bu satırda skorun ölçüldüğü katlarda seçilmiştir, dolayısıyla
seçim yanlılığı taşır ve yalnızca karşılaştırma için verilmiştir. Manşet rakam,
derinlik seçimini her dış katın *içinde* yeniden yapan iç içe çapraz doğrulamadır.

**Gerçek EKG morfolojisi üzerinde (model bu morfolojiyi hiç görmedi), 160 kayıt:**

| Strateji | Doğruluk | Pratik isabet | Ortalama pişmanlık | >1 dB hata |
|---|---|---|---|---|
| **Karar ağacı** | 0.594 | **0.838** | **0.247 dB** | 7.5% |
| Uzman kuralları | 0.325 | 0.675 | 0.724 dB | 22.5% |
| Sabit `bant_gecirgen_notch` | 0.138 | 0.450 | 1.665 dB | 42.5% |
| Sabit `bant_gecirgen` | 0.312 | 0.312 | 2.433 dB | 55.0% |
| Sabit `medyan_notch` | 0.044 | 0.237 | 2.527 dB | 57.5% |

Ortam tanıma doğruluğu: **%92.7** (sentetik CV), **%92.5** (gerçek EKG).

Kısacası: model gerçek EKG'ye taşındığında bozulmuyor (0.478 dB yansız sentetik →
0.247 dB gerçek EKG) ve en iyi sabit stratejiden **6 kat**, uzman kural tabanından
**3 kat** daha düşük pişmanlık veriyor.

**Öğrenilen karar kuralları** (`ciktilar/karar_kurallari.txt`):

```
referans_korelasyon <= 0.3605 ?
  EVET: spektral_duzluk <= 0.0386 ?
    EVET: => medyan_taban_cizgisi      (dar bantlı/taban çizgisi ağırlıklı gürültü)
    HAYIR: => bant_gecirgen            (geniş bantlı gürültü)
  HAYIR: referans_sebeke_orani <= 0.0284 ?
    EVET: => rls_bant_gecirgen         (ivmeölçer referansı: hareket artefaktı iptali)
    HAYIR: => bant_gecirgen_notch      (şebeke referansı)
```

Yani sistemin öğrendiği fizik: **kullanılabilir bir referans kanal varsa adaptif iptal,
yoksa gürültünün spektral konumuna göre medyan veya bant geçirgen.** Bu, sinyal işleme
literatürünün söylediğiyle örtüşür — ama sistem bunu kurallardan değil veriden çıkardı
ve eşiklerini kendi belirledi.

---

## 9. Kullanım

Kurulum (proje kökünde):

```bash
pip install -r requirements.txt
```

Etiketli veri setini üret (~40 s):

```bash
python3 betikler/veri_seti_olustur.py --gerceklem 60
```

Modeli eğit ve çapraz doğrula:

```bash
python3 betikler/model_egit.py
```

Tek bir kayıt için tavsiye al (simülasyon):

```bash
python3 betikler/tavsiye_et.py --ortam ambulans_nakil --grafik
```

Kendi kaydınız için tavsiye al:

```bash
python3 betikler/tavsiye_et.py --dosya olcum.csv --fs 360 --sutun ekg --referans-sutun ivme
```

Gerçek EKG üzerinde doğrulama ve özet rapor:

```bash
python3 betikler/gercek_ekg_dogrula.py --gerceklem 20
```

```bash
python3 betikler/rapor_olustur.py
```

Testler:

```bash
python3 -m unittest discover -s testler -t .
```

Python API:

```python
from danisman import FiltreDanismani, kayit_olustur

danisman = FiltreDanismani.yukle("ciktilar/model.json", "ciktilar/ortam_modeli.json")
temiz, tavsiye = danisman.filtrele(kayit_olustur(sinyal, fs=360, referans=ivme))
print(tavsiye.ozet())
```

---

## 10. Sınırlar ve dürüst notlar

- **Gürültü modelleri sentetiktir.** Şebeke, EMG, elektrot hareketi ve impuls bileşenleri
  parametrik olarak üretilir; MIT-BIH Noise Stress Test veritabanı gibi *kaydedilmiş*
  gerçek gürültü kullanılmamıştır (çevrimdışı çalışabilmesi için). Gerçek gürültü
  kayıtlarıyla yeniden eğitilmesi, sistemin en değerli sonraki adımıdır.
- **Gerçek EKG testinde "temiz referans" bir varsayımdır.** scipy'nin kaydı da gürültüsüzdür
  denemez; kesitler ground truth olarak kullanılmadan önce medyan taban çizgisi giderme +
  8. derece 0.7–45 Hz bant geçirgenle ön temizlenir (bkz. `sinyal/ekg_kaynak.py`).
  Bu zincir aday yöntemlerin hiçbiriyle aynı değildir ama bant geçirgen/medyan ailesine bir
  miktar avantaj sağlar. Ön temizleme yapılmazsa kaydın kendi taban çizgisi kayması
  referansın enerjisine hâkim olur ve doğru filtreleme yapan yöntemler cezalandırılır.
- **Tek bir gerçek kayıt** (scipy'nin sağladığı tek hasta) kullanılmıştır; morfoloji
  çeşitliliği sınırlıdır.
- **Dalgacık ailesi yalnızca Haar tabanlıdır.** Döngüsel kaydırma blok artefaktını büyük
  ölçüde bastırsa da, db4/sym4 gibi tabanlar QRS'i daha iyi korurdu. Bu nedenle mevcut
  sonuçlarda dalgacık yöntemleri nadiren kazanır — bu bir taban seçimi sınırıdır, dalgacık
  eşiklemenin genel bir yargısı değildir.
- **Kayıtlar 10 saniyeliktir.** Uzun kayıtlarda gürültü karakteri değişir; pratikte pencere
  bazlı yeniden karar (her 10 s'de bir tavsiye) gerekir — mimari buna uygundur, ama
  bu çalışmada ölçülmemiştir.
- **Doğruluk düşük görünür (~0.5)** çünkü yöntemler sık sık birbirine 0.5 dB'den yakındır.
  Bu yüzden asıl ölçüt pişmanlıktır; pratik isabet oranı yansız iç içe CV'de 0.77,
  görülmemiş gerçek EKG morfolojisinde 0.84'tür.
- **Pişmanlık, etiketin kalitesine göre değil satırda *ulaşılabilen en yüksek* kaliteye
  göre ölçülür.** Etiket, 0.5 dB tolerans içinde bilerek daha ucuz yönteme kaydığı için
  etiketin kalitesi satırın maksimumu değildir; referans olarak o alınsaydı pişmanlık
  negatif değerler üretir ve ölçüt sistematik olarak iyimser çıkardı.
- **Seçilen ağaç sığdır (derinlik 2).** Kararın ağırlığı yaprak kalibrasyon tablosundadır;
  daha derin ağaçlar çapraz doğrulamada pişmanlığı düşürmedi.
