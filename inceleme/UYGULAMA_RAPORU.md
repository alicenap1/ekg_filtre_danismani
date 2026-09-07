# Uygulama ve yeniden eğitim raporu

7 Eylül 2026. Bu belge, ilk incelemeden sonra uygulanan değişiklikleri anlatır. Kullanım komutları proje kökündeki [README](../README.md) içindedir.

## Tamamlanan değişiklikler

| İlk bulgu | Uygulanan düzeltme | Doğrulama |
|---|---|---|
| API yalnızca yöntem adı döndürüyordu | Seçili pencereye filtre uygulanıyor; ham/filtreli örnekler ve Welch spektrumu dönüyor | Elle notch + bant geçirgen seçildiğinde farklı ve sonlu çıktı |
| Zaman sütunu EKG sanılıyordu | Önizleme, açık sütun eşleme ve zaman/fs tutarlılık kontrolü | İki sütunlu dosyada belirsiz seçim 422; özgün zaman değerleri korunuyor |
| Düz çizgi ve bozuk sayılar anlamlı öneri üretiyordu | Ortak sinyal doğrulaması, sonluluk, süre, fs ve monoton sütun kontrolleri | Düz çizgi, NaN, inf, kısa kayıt ve geçersiz fs için anlaşılır 422 |
| EKG kopyası ANC referansı olabiliyordu | Sensör türü ve sütunu açık seçiliyor; kopya/çok benzer veya sabit referans reddediliyor | Kopya referans API ve doğrudan Python arayüzünde reddedildi; eşzamanlı sentetik şebeke referansıyla elle RLS çalıştı |
| Yüksek frekans hesabı maskelenen boşlukları da topluyordu | Ayrık Welch frekans kutularının gücü doğrudan toplanıyor | Düz spektrum örneğinde 69,5 birim; maske boşlukları sayılmıyor |
| Arayüz belirli port, CDN ve çalışma dizinine bağımlıydı | Aynı origin API, yerel JS/CSS, mutlak sunucu dosya yolları | HTTP üzerinden sayfa ve statik dosyalar 200; model kimliği diskle aynı |
| Aşırı kesin başarı/ortam anlatımı | Deneysel skor, ölçülmüş kalite ve ortam benzerliği ayrıldı | API temiz referans olmadan ölçülmüş SNR iddiası üretmiyor |

Arayüze 2/5/10 saniye görünümü, kaydırma, uç örnekleri koruyan grafik seyreltmesi, tam pencere CSV ve analiz metaverisi JSON indirme eklendi. Grafik seyreltmesi filtre verisine uygulanmaz. Dosyalar yükleme sırasında bellekte/geçici multipart alanında işlenir; uygulama bunları kalıcı bir hasta arşivine yazmaz.

Dosya boyutu hem Content-Length ile hem bu başlık yokken 8 MB sınırına göre kontrol ediliyor. Statik sunum yalnızca `static/` ile sınırlı; tarayıcıdan farklı origin POST istekleri reddediliyor. Web ve test bağımlılıkları ayrı gereksinim dosyalarında belirtildi.

## Yeniden eğitim sonucu

Sabit tohum: `20260907`. Yeni model, 19 öznitelikten 11 evrensel filtre için ham sinyale göre bileşik kalite farkını tahmin eden 48 ağaçlı ormandır. Doğrulamada seçilen derinlik 16, en küçük yaprak 5, resmî stres örneği ağırlığı 3'tür. JSON tahminleri sklearn çıktılarıyla sayısal olarak karşılaştırıldı. Referanslı yol ve ortam ağacı da düzeltilen öznitelik hesabıyla 320 sentetik örnekte yeniden eğitildi; bu yolun gerçek sensör verisinde başarısı doğrulanmadı.

| Bölüm | Kaynak kayıtlar | Pencere sayısı |
|---|---|---:|
| Eğitim | 100, 101, 103, 105, 106, 108, 109, 111, 112, 113, 115, 116 ve NSTDB kaynak 118 | 2.340 |
| Doğrulama | 117, 121, 122 ve NSTDB kaynak 119 | 666 |
| Son test | 203, 205, 207 | 558 |

Genel karışımlar taban çizgisi, kas, elektrot hareketi, karışık gürültü ve 50/60 Hz girişimi içerir; 0/6/12/18/24/36 dB ekleme düzeyleri ve ek gürültüsüz kesitler bulunur. Resmî NSTDB örnekleri −6…24 dB düzeylerini kapsar. Kaynak sinyaller 360 Hz'den 125/250/360/500 Hz'e yeniden örneklenir. Gürültü zaman aralıkları eğitim/doğrulama/test arasında ayrıldı. Bu bir kayıt ayrımıdır; 558 pencere 558 bağımsız hasta değildir.

| Son test stratejisi | Ortalama pişmanlık | %95 pişmanlık | Pratik isabet | Hamdan >0,5 dB kötüleşme |
|---|---:|---:|---:|---:|
| Önceki ağaç | 11,61 dB | 31,41 dB | %18,1 | %65,8 |
| Yeni deneysel orman | 5,28 dB | 29,35 dB | %54,1 | %27,6 |
| Her zaman ham sinyal | **3,30 dB** | **16,52 dB** | **%60,4** | **%0** |

Pişmanlık, tüm uygulanabilir adaylar arasında ulaşılabilen en yüksek bileşik kalite ile seçilenin kalitesi arasındaki farktır. Bileşik skor `SNR − 20 × R-tepesi bağıl genlik hatası` olarak hesaplanır; ≤0,5 dB fark pratik isabettir. Bu ölçüler klinik tanı doğruluğu değildir.

**Yeni model eski modelden daha iyi olsa da ham temelini geçmedi.** Ayrıca ek gürültü içermeyen 18 test kesitinin 7'sinde gereksiz filtre seçti. Bu nedenle otomatik uygulamaya geçirilmedi. Varsayılan otomatik yol `filtresiz` döndürür ve nedenini gösterir. Deneysel aday ve skorları korunur; kullanıcı filtreyi elle uygulayabilir. Eğitim kapsamı dışındaki örnekleme hızları, pencere uzunlukları ve referanslı kayıtlar da doğrulanmış otomatik filtreleme sayılmaz.

Dağıtım kontrolü, test eksikliğinde kapanır; ham temelinden düşük pişmanlık, en fazla %5 kötüleşme ve ek gürültüsüz kesitlerde en az %95 filtresiz seçim arar. Bu sürüm için eklenen mühendislik kontrolüdür; tıbbi güvenlik garantisi veya önceden kaydedilmiş klinik protokol değildir.

İlk aday 123/124/200 kayıtları üzerinde değerlendirilmiş, ayrıca NSTDB stres denemesinde zayıflamıştır. Bu kayıtlar artık görülmemiş test diye sunulmadı. Son adayın parametreleri doğrulama bölümünde seçildi, ardından 203/205/207 test edildi; son test görüldükten sonra model ağırlıkları veya seçim parametreleri ayarlanmadı. İlk adayın sonuçları `ciktilar/yeniden_egitim/ilk_aday/` altında tarihsel kayıt olarak tutuldu.

## Kanıt ve sınırlar

90 Python testi, JavaScript sözdizimi kontrolü ve grafik/CSV veri eşleşmesi kontrolü çalıştırıldı. Canlı yerel HTTP denemesinde sayfa, statik dosyalar, örnek üretimi, önizleme, otomatik ham koruması ve elle filtreleme doğrulandı. İlk sürümde tarayıcı etkileşim testi yapılmamıştı. Sonraki düğme düzeltmesinde örnek EKG açılması ve başlangıcın 5 saniyeye değiştirilmesinden sonra Analiz et düğmesine tek tıklamayla 5–15 saniyelik sonuç alınması tarayıcıda doğrulandı. TestClient, kurulu Starlette sürümünün httpx için kullanım dışı bırakma uyarısını veriyor; test başarısızlığı oluşturmuyor.

Dosyadan açılışta kaynak yollarının yüklenmemesi ve analiz sunucusunun kapalı kalması giderildi: göreli JS/CSS yolları, dosya önizlemesinde çalışan uygulamaya bağlantı ve `baslat.sh` eklendi. Ayrıca sayısal alan düzenlendikten sonra sonuç alanının ilk tıklama sırasında kapanması önlendi. Node kontrolü, dosya önizlemesinde kaynakların bulunduğunu, bağlantının gösterildiğini ve API çağrısı yapılmadığını doğruluyor. 20 web API testi yeniden geçti.

Temiz referans olarak kullanılan özgün kayıtların kendi gürültüsü olabilir. Aday filtrelerden biriyle ön temizleme yapılmadı; deney özgün kayda sonradan eklenen gürültüyü gidermeyi ölçer. Bu **yarı sentetik** bir değerlendirmedir. R tepesi genlik cezası ST/P/T morfolojisi veya ritim korunumu değerlendirmesinin yerini tutmaz. Mevcut veriyle yeni modelin klinik kullanım veya tüm gerçek kayıtlarda iyileşme iddiası desteklenmiyor.

Referans kopyası kontrolü tüm ikinci derivasyonları veya EKG sızıntılarını saptamaz. Çok baskın ortak gürültü içeren uygun bir sensörü de reddedebilir. Eşzamanlılık ve sensör türü kullanıcıdan alınır; bağımsız fiziksel ölçümle doğrulanmaz. Uzun kaydın tamamına filtreleme, pencereler arası geçiş, WFDB web yüklemesi ve gerçek zamanlı işlem bu değişikliğe dahil değildir.

Deneyin tekrarlanabilir çıktıları:

- `ciktilar/yeniden_egitim/sonuc.json`: bütün adaylar, son test, temel stratejiler ve dağıtım kontrolü.
- `ciktilar/yeniden_egitim/veri_manifest.json`: 102 kaynak dosyanın URL, boyut ve resmî SHA256 bilgisi.
- `ciktilar/yeniden_egitim/ortam_surumu.json`: kullanılan kitaplık sürümleri.
- `ciktilar/yeniden_egitim/http_dogrulama.json`: çalışan sunucunun model kimliği ve HTTP kontrolleri.
- `ciktilar/onceki_model/`, `inceleme/oncesi/`: eski model ve uygulama yedekleri.

Kaynaklar: [MIT-BIH Arrhythmia Database v1.0.0](https://physionet.org/content/mitdb/1.0.0/) ve [MIT-BIH Noise Stress Test Database v1.0.0](https://physionet.org/content/nstdb/1.0.0/). İki veri kaynağı da Open Data Commons Attribution License v1.0 ile sunulur; atıflar README'de yer alır.
