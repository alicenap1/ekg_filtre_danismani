# EKG Filtre Danışmanı

Yerel çalışan bir EKG inceleme ve filtre karşılaştırma uygulaması. CSV/TXT dosyasındaki kanalları seçer, seçili 10 saniyelik pencerede gerçek filtre çıktısını üretir, ham/filtreli dalga biçimini ve güç spektrumunu gösterir.

**7 Eylül 2026 durumu:** model yeniden eğitildi; ayrılmış testte ham sinyali koruyan temel stratejiyi geçemedi. Otomatik mod bu nedenle sinyali değiştirmez. Deneysel model skorları görülebilir; kullanıcı bir filtre seçtiğinde o filtre gerçekten uygulanır. Referanslı veya eğitim kapsamı dışındaki kayıtlar için de otomatik filtreleme doğrulanmış değildir. Bu davranış bir filtreleme başarısı veya klinik güvenlik garantisi değildir.

## Çalıştırma

Python 3.10 veya üstü ile, proje klasöründe:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Tarayıcıda [yerel uygulamayı açın](http://127.0.0.1:8000). Başka bir port seçilebilir; arayüz API adresini aynı origin üzerinden kullanır. Çalışma sırasında internet bağlantısı gerekmez. Sunucuyu durdurmak için terminalde Ctrl+C kullanın.

Kurulumdan sonraki açılışlarda `./baslat.sh` yeterlidir. `index.html` dosyasını doğrudan açmak analiz hizmetini başlatmaz; bu durumda sayfa çalışan uygulamanın bağlantısını gösterir.

1. Kendi dosyanızı seçin veya **Örnek EKG ile dene** düğmesine basın.
2. Önizlemeden EKG ve varsa zaman sütununu doğrulayın. Zaman saniye cinsinden olmalı; örnekleme hızı ile tutarlılığı denetlenir.
3. EKG birimini, varsa eşzamanlı gürültü sensörü sütununu ve sensör türünü seçin. İkinci EKG derivasyonu gürültü referansı değildir.
4. Kaydın başından itibaren analiz başlangıcını seçin. En fazla 10 saniye, kayıt sonunda en az 4 saniye işlenir.
5. **Yöntem karşılaştırması** listesinden filtre seçerek ham sinyalle karşılaştırın. 2/5/10 saniyelik görünüm ve kaydırma yalnızca grafiği etkiler.
6. CSV, işlenen pencerenin bütün örneklerini indirir; grafik için yapılan seyreltme dosyaya uygulanmaz. Dosyada zaman sütunu varsa zaman değerleri korunur. JSON, yöntem, model kimliği, sütun, birim ve pencere bilgilerini içerir.

## Girdi ve hesaplama sınırları

- UTF-8 CSV/TXT, virgül/noktalı virgül/sekme ayracı, noktalı ondalık sayı; en fazla 8 MB, 300.000 satır ve 32 sütun.
- 100–2000 Hz aralığı; NaN/sonsuz/metin örnekleri, düz çizgi, yetersiz süre ve zaman sütununun EKG olarak seçilmesi reddedilir.
- Referansın uzunluğu ve sayısallığı denetlenir; sabit referans ve EKG ile mutlak korelasyonu en az 0,98 olan kopya/çok benzer kanal reddedilir. Bu basit kontrol bütün EKG sızıntılarını tespit etmez, sensörün fiziksel uygunluğunu ispatlamaz.
- Filtreler çevrimdışı çalışır. Gerçek zamanlı gecikme, filtre kenarları ve pencereler arası süreklilik doğrulanmadı. Tüm uzun kayıt tek seferde filtrelenmez.
- Temiz referans bilinmiyorsa gerçek SNR artışı hesaplanmaz. Ortam sınıfı yalnızca sentetik eğitim sınıflarına benzerliktir; doğrulanmış ölçüm yeri veya kalibre edilmiş güven yüzdesi değildir.

## Model ve değerlendirme

19 öznitelikle, her evrensel filtre için **ham sinyale göre beklenen bileşik kalite farkını** tahmin eden 48 ağaçlı orman eğitildi. Eğitimde sklearn kullanılır; JSON modelinin çalışması için sklearn veya WFDB gerekmez. Spektrumdaki ayrı frekans bantlarının yanlış birleştirilmesi düzeltildi. Buna bağlı sentetik yöntem ve ortam ağaçları da yeniden üretildi.

Yeni değerlendirme, [MIT-BIH Arrhythmia Database](https://physionet.org/content/mitdb/1.0.0/) kayıtlarına [NSTDB](https://physionet.org/content/nstdb/1.0.0/) gürültü kesitleri ekler. Sabit kaynak dosyaları indirilir ve resmî SHA256 değerleriyle kontrol edilir. Bu sürümün manifestinde 102 dosya, 71.006.341 bayt bulunur.

- Eğitim: 2.340 pencere, 13 kaynak kayıt.
- Doğrulama: 666 pencere, 4 kaynak kayıt; yalnızca bu bölümde model seçildi.
- Son test: 558 pencere, ayrı 203/205/207 kayıtları. Aynı kayıttan gelen pencereler bağımsız hasta sayılmaz.
- Kaynak gürültü zaman aralıkları da bölümler arasında ayrıdır. 360 Hz kaynaklar 125/250/360/500 Hz'e yeniden örneklenir.

| Strateji | Ortalama pişmanlık ↓ | Pratik isabet ↑ | Hamdan >0,5 dB kötüleşme ↓ |
|---|---:|---:|---:|
| Önceki model | 11,61 dB | %18,1 | %65,8 |
| Yeniden eğitilen deneysel model | 5,28 dB | %54,1 | %27,6 |
| Ham sinyali koru | **3,30 dB** | **%60,4** | **%0** |

Pişmanlık, adayların en iyi bileşik skoruyla seçilenin skoru arasındaki farktır. Skor `SNR − 20 × R-tepesi bağıl genlik hatası`; pratik isabet bu farkın ≤0,5 dB olmasıdır. Bunlar tanı doğruluğu değildir. Ham sinyali korumak gürültüyü gidermez; yalnızca filtre kaynaklı değişikliği önler.

Kaynak kayıtların kendi gürültüsü olabilir. Referans ön filtrelenmedi; özgün morfolojiye kontrollü gürültü eklendi. Bu nedenle deney **yarı sentetiktir**, temiz klinik referansla doğrulama değildir. Son testte ek gürültü eklenmeyen 18 kesitin yalnızca 11'inde yeni model filtresizi seçti. Bu bulgu da otomatik uygulamaya geçmeme kararını destekledi.

`danisman/model/kazanc.py` içindeki dağıtım kontrolü eksik değerlendirmede kapanır. Bu sürümde ham temelinden düşük ortalama pişmanlık, en fazla %5 kötüleşme ve ek gürültüsüz kesitlerde en az %95 filtresiz seçim koşulları geçilemedi. Bunlar mühendislik eşikleridir; klinik kabul sınırları değildir.

Ayrıntılar: [değişiklik ve doğrulama raporu](inceleme/UYGULAMA_RAPORU.md), [makine okunabilir sonuç](ciktilar/yeniden_egitim/sonuc.json), [kaynak manifesti](ciktilar/yeniden_egitim/veri_manifest.json).

## Yeniden eğitim ve test

```bash
python -m pip install -r requirements-egitim.txt
python betikler/gercek_model_egit.py --indir
python betikler/gercek_model_egit.py
```

Eğitim tohum ve kayıt gruplarını sabit tutar; modeli, değerlendirme sonuçlarını ve dağıtım durumunu birlikte kaydeder. Öznitelik önbelleği `ciktilar/yeniden_egitim/egitim_verisi_v3.csv` altında bulunur. Veri üretimi değişirse şema sürümü artırılmalı veya önbellek yeniden oluşturulmalıdır. Kullanılan kitaplık sürümleri `ciktilar/yeniden_egitim/ortam_surumu.json` içindedir. JSON güncellemesinden sonra sunucuyu yeniden başlatın.

```bash
python -m pip install -r requirements-test.txt
python -m unittest discover -s testler -t .
node --check static/app.js
node testler/test_frontend.cjs
```

Dizinler: `api.py` web servisi; `index.html` ve `static/` arayüz; `danisman/` sinyal işleme ve model; `betikler/` eğitim araçları; `testler/` kontroller. Eski model `ciktilar/onceki_model/`, eski arayüz ve README `inceleme/oncesi/` altında saklandı. Eski inceleme sonuçları tarihsel bulgulardır; yeni sürümün başarı ölçümleri olarak kullanılmamalıdır.

## Sonraki bilimsel adım

Daha fazla örneği aynı tek metriğe göre eğitmek yeterli olmadı. Gürültü etiketi ve bağımsız morfoloji değerlendirmesi olan daha çeşitli kaynaklarla, kayıt gruplarına ayrılmış değerlendirme gerekli. R tepe genliği yanında ST/P/T şekli, QRS zamanlaması ve ritim bazlı sonuçlar incelenmeli. İlk ve son adayın zayıflığı, doğrulama başarısının görülmemiş morfolojiye taşınacağını varsaymamamız gerektiğini gösterdi.

## Veri atfı

MIT-BIH ve NSTDB veri dosyaları PhysioNet üzerinde **Open Data Commons Attribution License v1.0** ile sunulur. Veri kaynakları ve hash değerleri manifestte korunmuştur. Veri atıfları: Moody & Mark, *The impact of the MIT-BIH Arrhythmia Database*, IEEE Engineering in Medicine and Biology, 2001; Moody, Muldrow & Mark, *A noise stress test for arrhythmia detectors*, Computers in Cardiology, 1984. PhysioNet platform atfı ve güncel kullanım bilgisi için bağlantı verilen kaynak sayfalarına bakın.
