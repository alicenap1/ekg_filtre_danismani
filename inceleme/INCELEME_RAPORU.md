> Bu belge değişikliklerden önceki tarihsel incelemedir. Uygulanan düzeltmeler ve yeni testler için [uygulama raporuna](UYGULAMA_RAPORU.md) bakın.

# EKG Filtre Danışmanı — kod, arayüz ve dış veri incelemesi

Tarih: 7 Eylül 2026. Kapsam: yerel HTML/FastAPI arayüzü, filtreler, öznitelikler,
model seçimi ve değerlendirme yöntemi. Mevcut uygulama ve model dosyaları
değiştirilmedi; bu klasöre tekrar çalıştırılabilir inceleme betikleri, açık veriler
ve sonuçlar eklendi.

## Değerlendirme

Projenin açıklanabilir öneri, cihaz kısıtları ve pişmanlık ölçütü yaklaşımı
korunmalı. En büyük geliştirme fırsatı, gerçek veride filtre seçiminin yararını
kanıtlamak ve geçersiz girdilere öneri üretmeyi engellemek. Mevcut haliyle genel
gerçek yaşam başarısı iddiasını destekleyen kanıt yetersiz; **değişiklik gerekli**.

Mevcut 67 birim/entegrasyon testi geçti. Tarayıcıdaki ilk ekran ve çalışan
API incelendi. Sekiz ek HTTP senaryosu, bir referans kanalı deneyi ve 288
pencerelik dış stres testi çalıştırıldı. Mevcut testlerin geçmesi, aşağıdaki
giriş ve genelleme problemlerini kapsamıyor.

## Öncelikli bulgular

| Öncelik | Konum | Doğrulanan davranış ve önerilen düzeltme |
|---|---|---|
| P1 | `api.py:58–69`, `danisman/tavsiye.py:49` | Giriş doğrulaması eksik. 2500 sıfır örneği başarılı sonuç ve `%100 Holter` üretiyor; tek örnek, `fs=0`, NaN ve başlıklı CSV HTTP 500 veriyor. Sayısallık, sonluluk, boyut, süre, geçerli fs, sabit sinyal ve referans uzunluğu denetlenmeli; kullanıcı hataları anlaşılır 4xx yanıtlarına dönüşmeli. Sabit sinyal durumuna kalite yetersiz sonucu verilmeli. |
| P1 | `api.py:60–66` | `time,ecg` dosyasında zaman sütunu EKG kabul ediliyor ve başarılı öneri üretiliyor. Referans işaretlenip ikinci sütun bulunmadığında da sessizce devam ediliyor. Sütun eşleme/önizleme eklenmeli; eksik referans açık hata olmalı. |
| P1 | `danisman/filtreler/kayit_defteri.py:127–132`, `danisman/tavsiye.py:134–137` | Sadece ikinci kanalın bulunması ANC uygunluğu sayılıyor. Sentetik EKG'nin kopyası referans verildiğinde `rls_bant_gecirgen` seçildi; ilk saniye sonrası çıkış RMS'i girişin yalnızca **%0,245'i** kaldı. Bu uç örnek, EKG içeren ikinci kanalın sinyali iptal ettirebildiğini gösteriyor; tüm ikinci derivasyonların aynı sonucu vereceği iddiası değildir. Referansın şebeke/hareket sensörü türü, eşzamanlılığı ve EKG sızıntısı denetlenmeli. Korelasyon tek başına uygunluk kanıtı sayılmamalı. |
| P2 | `index.html:25–27`, `danisman/tavsiye.py:110–118` | Başlıkta sentetik CV ortam doğruluğu ile ayrı gerçek-morfoloji deneyinin pişmanlığı birlikte ve bağlamsız yazıyor. Ortam güveni, yapraktaki sınıf oranı; dış veride kalibre edilmiş başarı olasılığı değil. Deney adları/sürümleri gösterilmeli, örnek bazlı güven ayrı doğrulanmalı ve bilinmeyen/yetersiz sinyal durumu eklenmeli. |
| P2 | `danisman/sinyal/ekg_kaynak.py:98–142` | “Gerçek EKG” testindeki referans önce medyan ve 0,7–45 Hz filtreden geçiyor, ardından aday kesitlerin en sakini seçiliyor. Bu, gerçek hasta popülasyonunu temsil eden temiz bir dış test değil; tercih edilen filtre ailesi ve kolay kesitler lehine değerlendirme yanlılığı doğurabilir. Kaynak kod da ilk yanlılığı kabul ediyor. |
| P2 | `danisman/ozellikler.py:136–150` | Şebeke bantları çıkarıldıktan sonra `trapezoid` kalan uzak noktaların arasını birleştirerek çıkarılan boşlukları da entegre ediyor. 250 Hz, 0,25 Hz bin aralıklı düz PSD deneyinde 69,5 yerine 73,75 elde edildi. Diğer bant ölçümleriyle tutarlı bin toplamı veya kesintisiz blok bazlı integral kullanılmalı. Öznitelik değişince model yeniden eğitilmeli. |
| P2 | `requirements.txt:3–10`, `index.html:145`, `api.py:22–36` | Web bağımlılıkları (`fastapi`, `uvicorn`, `python-multipart`) listelenmemiş. NumPy alt sınırı 1.24 iken kullanılan `np.trapezoid` 2.0 ile geldi. API URL'si belirli porta sabit, model/HTML yolları çalışma dizinine bağlı. Web kurulumu belgelenmeli, NumPy gereksinimi uyumlu hale gelmeli, aynı origin üzerinde `/api/tavsiye` ve dosya tabanlı mutlak yollar kullanılmalı. |

NumPy sürüm bulgusu için [resmî API belgesi](https://numpy.org/doc/2.3/reference/generated/numpy.trapezoid.html).
SciPy örneğinin kendisi, MIT-BIH 208 kaydının MLII kanalından beş dakikadır ve
artefaktlar içerir; çok sayıda hasta yerine bu tek kayıttan örneklenmesi dış
geçerliliği sınırlar. [SciPy veri açıklaması](https://docs.scipy.org/doc/scipy-1.15.0/reference/generated/scipy.datasets.electrocardiogram.html).

## İndirilen veriler ve bağımsız stres testi

PhysioNet'ten **48 dosya / 35.818.726 bayt** indirildi; her dosyanın SHA256 değeri
kaynağın listesiyle doğrulandı. Kaynak/versiyon/lisans ve hash bilgileri
`veri/physionet/manifest.json` içinde. MIT-BIH 118 ve 119 kayıtları; bunların
altı gürültü düzeyindeki NSTDB sürümleri; `bw`, `ma`, `em` gürültü kayıtları alındı.

NSTDB'nin hazır EKG çiftleri elektrot hareketi gürültüsü eklenerek oluşturulmuştur.
Gürültü ilk beş dakikadan sonra iki dakikalık aralıklarda eklenir. Nominal SNR
düzeyleri −6, 0, 6, 12, 18 ve 24 dB'dir.
[Veri seti ve üretim protokolü](https://physionet.org/content/nstdb/1.0.0/).

Testte MLII kanalı, 360 Hz, her düzeyde 48 adet on saniyelik pencere kullanıldı.
Referans, özgün MIT-BIH kaydıdır; ön filtreleme, yeniden örnekleme ve genlik
normalizasyonu uygulanmadı. Gürültüsüz ilk 60 saniyede dosyalar arasındaki
−5,12 mV sabit DC farkı dışında sinyal eşleşmesi doğrulandı; kalan hata
9×10⁻¹⁶ mV altındaydı. Projenin kalite metriği zaten iki sinyali ayrı ayrı
medyan merkezliyor. ANC referans kanalı verilmedi.

Model yeniden eğitilmedi. Tüm uygulanabilir 11 yöntem aynı pencerelerde
karşılaştırıldı. Nominal SNR etiketi kısa pencerenin ölçülmüş SNR'si değildir.

| Ölçüt | Bu dış testte ölçülen |
|---|---:|
| Toplam pencere | 288 |
| Kaynak kayıt | 2 |
| Pratik isabet: en iyi yönteme en fazla 0,5 dB kayıp | %66,3 |
| Ortalama pişmanlık | 0,752 dB |
| Pişmanlığın 95. yüzdeliği | 3,663 dB |
| 1 dB'den büyük yanlış seçim kaybı | %21,5 |
| Ham sinyalden 0,5 dB'den fazla kötüleşme | %13,2 |
| Ham sinyale göre ortalama bileşik kalite kazancı | +4,544 dB |
| Seçilen yöntem | 288/288 `medyan_taban_cizgisi` |
| Aynı medyan yöntemini sürekli kullanmanın pişmanlığı | 0,752 dB |
| Sabit bant geçirgenin pişmanlığı | 2,301 dB |
| Sabit medyan+notch pişmanlığı | 0,754 dB |
| R tepesi F1: ham → filtreli | 0,77868 → 0,77859 |

Bileşik kalite, projenin **SNR − 20 × bağıl R genlik hatası** ölçütüdür;
`+4,544 dB` doğrudan SNR artışı değildir. R tepesi F1 ayrı hesaplandı:
MIT-BIH vuru anotasyonları, ±150 ms eşleme, her uçtan 0,5 saniye hariç.
Mevcut dedektör filtre öncesinde de QRS bant süzmesi kullandığından bu F1
sonucu bütün olası dedektörlere genellenemez.

| Nominal SNR | Ortalama pişmanlık | Pratik isabet | Hamdan kötüleşme >0,5 dB |
|---|---:|---:|---:|
| 24 dB | 1,571 dB | %43,8 | %47,9 |
| 18 dB | 0,347 dB | %79,2 | %12,5 |
| 12 dB | 0,230 dB | %79,2 | %0,0 |
| 6 dB | 0,351 dB | %72,9 | %4,2 |
| 0 dB | 0,556 dB | %68,8 | %4,2 |
| −6 dB | 1,458 dB | %54,2 | %10,4 |

Yorum: filtreleme ortalamada yararlı; ancak bu testte danışmanın yöntem seçimi,
tek bir sabit medyan filtreden ek yarar sağlamadı. En temiz düzeyde gereksiz
filtrelemenin bedeli belirgin. Gürültüyü azaltma ile R tepesi başarısının aynı
şey olmadığı da görülüyor.

Bu **iki kaynak kayıtla sınırlı keşif testidir**. Aynı EKG pencerelerinin farklı
gürültü düzeyleri ilişkili gözlemlerdir; 288 bağımsız hasta/kayıt gibi
yorumlanamaz. Başlıktaki 0,247 dB ile deney koşulları aynı değildir; fark
yalnızca modelin kötüleşmesi olarak açıklanamaz. Gerçek hastalarda klinik
doğrulama veya bütün gürültü türlerinin testi tamamlanmış değildir.

## Sitede yapılması gerekenler

1. **Yükleme sihirbazı:** dosyanın ilk satırlarını göster; EKG, zaman ve gürültü
   referansı sütunlarını seçtir. Başlık/ayraç ve birimleri açıklaştır. WFDB
   `.hea/.dat` desteğinde fs ve kanal adlarını başlıktan al. Örnek dosya ekle.
2. **Kalite kontrolü:** eksik/kırpılmış/sabit sinyal, uygunsuz süre ve referans
   uyumsuzluğu için okunabilir sonuç üret. Karar ağacına girmeden önce durumu
   yakala; düşük kaliteli her sinyali “temizlenebilir” varsayma.
3. **Gerçek filtre çıktısı:** şu an `api.py:72` sadece `tavsiye_et` çağırıyor.
   Mevcut `FiltreDanismani.filtrele` işlevini doğrulamalardan sonra bağla.
   Ham ve filtreli sinyali aynı zaman/genlik ölçeğinde göster; kaldırılan
   bileşeni “tahmini artık” olarak sun. Saniye ekseni, zoom ve pencere seçimi ekle.
4. **Karşılaştırma:** ham/filtreli PSD, baskın girişim bantları ve denenebilir
   alternatifler göster. Temiz hedef bilinmiyorsa gerçek SNR kazancı veya
   gerçek pişmanlık hesaplandığını iddia etme. Yaprak ortalamaları olan
   “beklenen kalite”yi bu kayıtta ölçülmüş başarıdan ayır.
5. **Çıktı ve izlenebilirlik:** filtreli dosyayı indir; model sürümü, fs, seçilen
   kanal, yöntem/parametreler ve analiz penceresini rapora ekle. Kullanıcı
   yöntem değiştirdiğinde grafik güncellensin.
6. **Yerel kullanım sağlamlığı:** dış CDN bağımlılıklarını yerelleştir;
   dosya boyutu/örnek sayısı sınırı koy. Uzun senkron hesaplamayı `async`
   endpoint içinde olay döngüsünü bloke edecek şekilde çalıştırma; uygun
   işçi veya görev mekanizması kullan. Aynı origin servisinde gereksiz açık
   CORS yerine dar kapsam kullan.

## Daha iyi sonuç verebilecek araştırma planı

**Önce veri ve ayrım protokolü.** Eğitimi farklı hastalar, derivasyonlar,
örnekleme hızları, gürültü düzeyleri ve temiz kayıtlarla genişlet. MIT-BIH
48 kayıt/47 kişi içerir; aynı kişiye ait kayıtları da birlikte tut.
[MIT-BIH açıklaması](https://physionet.org/content/mitdb/1.0.0/).
Gerçek EKG'lere indirilen `bw`, `ma`, `em` örneklerini ve kontrollü 50/60 Hz
girişimini farklı oranlarda karıştır. Bu yeni karışım deneyi, bu turda
çalıştırılan hazır elektrot-hareketi testinden ayrı tutulmalı.

Eğitim/doğrulama/test ayrımını pencere üretmeden önce hasta/kaynak kayıt düzeyinde
yap; aynı gürültü kesitini veya üst üste binen pencereleri farklı bölümlere
koyma. Grup ayrımını iç içe çapraz doğrulamanın hem iç hem dış döngüsüne uygula.
[GroupKFold](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GroupKFold.html).
Bu turda incelenen 118/119 kayıtlarını nihai tarafsız test diye tekrar kullanmak
yerine artık geliştirme verisi olarak işaretle ve yeni bir kilitli test ayır.

**Kaliteyi ve morfolojiyi ayrıca ölç.** Mevcut bileşik skoru koruyup yanına
SNR/PRD, anotasyonlu R tepesi duyarlılığı/pozitif kestirim/F1, zamanlama hatası,
QRS genişliği ve P–T dalga bozulmasını koy. “Tanısal morfoloji koruma” ve
“ritim takibi” amaçlarını ayrı değerlendir; her ikisine aynı filtre bandını
otomatik uygun sayma. QT Database seçili vuruşlar için P/QRS/T sınır anotasyonları
sağlar; bunların elle belirlenmiş olanlarını kullanmak gerekir.
[QT Database](https://physionet.org/content/qtdb/1.0.0/).

**Güven ve referans kanalı.** BUT QDB, günlük yaşamda kaydedilmiş tek derivasyon
EKG, üç eksenli ivmeölçer ve kalite anotasyonlarıyla sinyalin kullanılabilirliğini
sınamak için uygundur. EKG 1000 Hz, ivmeölçer 100 Hz olduğundan zaman hizalama
gerektirir. Eşleşmiş temiz hedef sağlamadığı için bu veriyle doğrudan denoising
SNR'si hesaplanmamalıdır. Bu veri seti bu turda indirilmedi.
[BUT QDB](https://physionet.org/content/butqdb/1.0.0/).

**Model karşılaştırması.** Mevcut açıklanabilir ağacı temel model olarak tut.
Her filtrenin ham sinyale göre beklenen kalite kazancını öğrenen regresyon veya
sıralama modelini karşılaştır; ortalama ve 95. yüzdelik pişmanlık ile hamdan
kötüleşme oranına göre seç. “Filtre uygulama” örneklerini eğitimde artır.
Belirsizliği ayrı doğrulama kümesinde kalibre et; tek bir yaprak oranını
güvenilirlik ölçütü sayma. Karmaşık model ancak sabit medyan ve mevcut ağacı
aynı dış testte anlamlı biçimde geçerse kullanılmalı.

**Filtre adayları.** Haar seçeneklerinin yanına db4/sym4 gibi tabanlarla SWT
ve seviye bazlı eşikleme eklemek ölçülebilir bir deneydir. SWT'nin kaydırmaya
duyarsız yapısı bu karşılaştırmayı gerekçelendirir, EKG'de üstünlüğünü garanti
etmez. Mevcut projede döngüsel kaydırmalı Haar zaten var; onunla da karşılaştır.
[PyWavelets SWT belgesi](https://pywavelets.readthedocs.io/en/latest/ref/swt-stationary-wavelet-transform.html).

**Uzun kayıtlar.** Mevcut eğitim on saniyelik kayıtlara dayanıyor. Uzun dosyaya
tek global öneri yerine aynı süreli örtüşen pencerelerde öneri ve kalite
zaman çizelgesi üret. Yöntem değişimlerinde geçişleri yumuşat, filtre sınır
etkilerini ölç. Gerçek zamanlı kullanım düşünülürse sıfır fazlı çevrimdışı
filtreleri ayrı bir çalışma modu olarak tut ve gecikmeyi ölç.

## Uygulama sırası ve kabul ölçütleri

| Aşama | Yapılacak iş | Tamamlanma ölçütü |
|---|---|---|
| 1 | Giriş doğrulaması, sütun seçimi, referans türü | Yanlış sütunla sessiz başarı yok; bozuk girdiler anlaşılır yanıt alıyor; düz çizgiye kesin ortam iddiası yok. |
| 2 | Ham/filtreli grafik, PSD, indirme, model bilgisi | API gerçek filtre çıktısını veriyor; indirilen örnekler grafikle ve fs ile uyuşuyor. |
| 3 | Grup bazlı veri üretimi ve değerlendirme | Hasta/kaynak/gürültü ayrımları kaydedilmiş; test verisine göre ayar yapılmıyor; aynı protokolde tüm temel yöntemler ölçülüyor. |
| 4 | Kazanç öğrenen model, yeni filtre adayları, kalibrasyon | Kilitli dış testte sabit medyan ve mevcut ağaca karşı ek yarar; kötüleşme ve morfoloji sonuçları birlikte raporlanıyor. |

## Tekrar çalıştırma ve dosyalar

Proje kökünden, mevcut uygulamanın çalışma bağımlılıklarına ek olarak
`inceleme/requirements.txt` içindeki inceleme bağımlılıkları gerekir.
Bu oturumda WFDB geçici `/tmp/ekg-review-deps` klasörüne kuruldu.

```bash
python -m unittest discover -s testler
python inceleme/cekirdek_sina.py
python inceleme/physionet_dogrula.py --indir
PYTHONPATH=/tmp/ekg-review-deps python inceleme/physionet_dogrula.py
python inceleme/grafik_olustur.py
```

API senaryoları için uygulama `127.0.0.1:8000` üzerinde çalışırken
`python inceleme/api_sina.py` kullanılır. Ağ kısıtlı çalışma ortamlarında
yerel bağlantı/indirme için ayrıca ortam izni gerekebilir.

Temel çıktı dosyaları:

- `sonuclar/nstdb_ozet.json`: protokol, model hash'i, çalışma sürümleri ve özetler.
- `sonuclar/nstdb_pencereler.json`: her pencere için bütün filtre skorları.
- `sonuclar/eslesme_kontrolu.json`: temiz bölümlerde dosya eşleşmesi kontrolü.
- `sonuclar/api_sinamalari.json`: sekiz HTTP senaryosunun sonuçları.
- `sonuclar/referans_sinamasi.json`: EKG kopyasını referans vermenin etkisi.
- `sonuclar/nstdb_inceleme.png`: SNR düzeyi bazında sonuç grafiği.

Ham veri klasörleri yerel olarak tutulur ve inceleme `.gitignore` dosyasıyla
Git dışında bırakılır; indirme betiği ve manifest tekrar elde etmeyi sağlar.
