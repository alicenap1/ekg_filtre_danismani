# EKG Filtre Danışmanı

Yerel çalışan bir EKG inceleme ve filtre karşılaştırma uygulaması. CSV/TXT dosyasındaki kanalları seçer, seçili 10 saniyelik pencerede gerçek filtre çıktısını üretir, ham/filtreli dalga biçimini ve güç spektrumunu gösterir.

## İlk kez çalıştıracaklar için

Bu depoyu bilgisayarınıza indirip Python sunucusunu başlattıktan sonra uygulamayı tarayıcınızda kullanabilirsiniz. **GitHub depo sayfası uygulamanın çalışan sitesi değildir.** Aşağıdaki `127.0.0.1` adresi, uygulamayı başlattığınız bilgisayarı gösterir.

Hazır modeller depoda bulunur. İlk kullanım için yeniden eğitim, PhysioNet veri indirme, Node.js veya GitHub hesabı gerekmez. İlk kurulumda paketleri indirmek için internet gerekir; kurulumdan sonra örnek EKG ve yerel dosya analizi çevrimdışı çalışır.

### 1. Gerekli programları hazırlayın

- **Python 3.10 veya üstü:** [Python indirme sayfası](https://www.python.org/downloads/).
- **Git (isteğe bağlı):** [Git indirme sayfası](https://git-scm.com/downloads/). Git kurmak istemiyorsanız aşağıdaki ZIP yöntemini kullanabilirsiniz.
- Bir web tarayıcısı ve terminal. Windows'ta **PowerShell**, Linux/macOS'ta **Terminal** açın.

Python'un kurulu olduğunu kontrol edin:

**Windows / PowerShell:**

```powershell
python --version
```

**Linux / macOS:**

```bash
python3 --version
```

Çıktıda `Python 3.10` veya daha yeni bir sürüm görünmeli. Windows'ta `python` bulunamıyorsa Python kurulumunu kontrol edip terminali yeniden açın. `py --version` çalışıyorsa Windows adımlarındaki ilk `python -m venv .venv` komutunu `py -m venv .venv` olarak kullanabilirsiniz.

### 2. Projeyi bilgisayarınıza indirin

**Git ile:** Terminalde projeyi saklamak istediğiniz klasöre geçip bu iki komutu sırayla çalıştırın:

```bash
git clone https://github.com/alicenap1/ekg_filtre_danismani.git
cd ekg_filtre_danismani
```

**Git kullanmadan ZIP ile:**

1. [Depo sayfasını](https://github.com/alicenap1/ekg_filtre_danismani) açın.
2. **Code → Download ZIP** seçeneğine tıklayın.
3. ZIP dosyasını bir klasöre çıkarın. Uygulamayı ZIP'in içinden açmayın.
4. Çıkarılan `ekg_filtre_danismani-main` klasöründe terminal açın. Windows'ta klasöre girip adres çubuğuna `powershell` yazarak Enter'a basabilirsiniz.

**Bundan sonraki bütün komutlar `api.py`, `README.md` ve `requirements.txt` dosyalarının bulunduğu proje klasöründe çalıştırılmalı.** Git ile indirdiyseniz klasör adı `ekg_filtre_danismani`, ZIP ile indirdiyseniz genellikle `ekg_filtre_danismani-main` olur.

### 3. Python ortamını oluşturun ve paketleri kurun

İşletim sisteminize uygun komutları **sırayla** çalıştırın. Paket kurulumu birkaç dakika sürebilir; komut tamamlanıp terminal yeniden giriş bekleyene kadar bekleyin.

**Windows / PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**Linux / macOS:**

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
```

`.venv`, projenin Python paketlerini ayrı tutan klasördür. Komutlar bu klasördeki Python'u doğrudan kullandığı için ayrıca ortam etkinleştirme komutu veya PowerShell yürütme politikası değişikliği gerekmez. [Python sanal ortam belgesi](https://docs.python.org/3/library/venv.html).

### 4. Uygulamayı başlatın

**Windows / PowerShell:**

```powershell
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

**Linux / macOS:**

```bash
./.venv/bin/python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Terminalde şu satırları gördüğünüzde uygulama hazırdır:

```text
Application startup complete.
Uvicorn running on http://127.0.0.1:8000
```

**Bu terminali açık bırakın.** Sunucu çalışırken terminalin yeni komut beklememesi normaldir.

### 5. Siteyi açın ve ilk analizi yapın

1. Sunucuyu başlattığınız bilgisayarda tarayıcıyı açın.
2. Adres çubuğuna **http://127.0.0.1:8000** yazın veya [uygulamayı aç](http://127.0.0.1:8000) bağlantısına tıklayın.
3. Soldaki **Örnek EKG ile dene** düğmesine basın. Kendi EKG dosyanız olmadan örnek veriyle analiz yapılır.
4. **Analiz tamamlandı.** mesajını, ham/filtreli EKG grafiğini ve frekans içeriğini gördüğünüzde kurulum başarılıdır.
5. **Yöntem karşılaştırması → Uygulanacak yöntem** listesinden örneğin `bant gecirgen notch` seçerek filtrenin etkisini inceleyin.

**Otomatik modda iki çizginin aynı olması beklenen davranıştır:** mevcut model otomatik filtre seçimi için doğrulamayı geçmediğinden ham sinyal korunur. Bir filtreyi elle seçtiğinizde o filtre gerçekten uygulanır. Ayrıntılar aşağıdaki model değerlendirmesindedir.

`index.html` dosyasına çift tıklamak Python sunucusunu başlatmaz. Analiz için yukarıdaki HTTP adresini kullanın.

### 6. Kendi EKG dosyanızı analiz edin

1. **EKG dosyası** alanından CSV/TXT dosyanızı seçin. Dosya önizlemesinin yüklenmesini bekleyin; ardından **Analiz et** düğmesi etkinleşir.
2. **EKG sütunu** alanında sinyalin bulunduğu sütunu seçin. Varsa **Zaman sütunu** alanında saniye cinsindeki zaman sütununu seçin; yoksa `Yok` olarak bırakın.
3. **Örnekleme (Hz)** alanına kaydın gerçek örnekleme hızını girin. Zaman sütunu seçilirse hız tahmin edilir; yine de kontrol edin. EKG birimini `mV`, `µV`, `V` veya bilinmiyorsa `a.u.` olarak belirtin.
4. Eşzamanlı şebeke/hareket sensörü ölçümünüz yoksa **Gürültü referansı** alanını `Yok` olarak bırakın. İkinci EKG derivasyonunu gürültü referansı olarak seçmeyin.
5. **Analiz başlangıcı** için örneğin `0` yazıp **Analiz et** düğmesine basın. Seçilen başlangıçtan itibaren en fazla 10 saniye işlenir; en az 4 saniyelik veri gerekir.
6. Filtreyi yöntem listesinden seçin. Grafikte 2/5/10 saniyelik görünüm ve kaydırmayı kullanarak değişimi inceleyin.
7. **Seçili pencereyi indir · CSV** ile ham/filtreli örnekleri, **Analiz kaydını indir · JSON** ile yöntem ve ölçüm bilgilerini kaydedin. CSV tüm kaydı değil, işlenen pencereyi içerir; grafik seyreltmesi dosyaya uygulanmaz.

### 7. Durdurun ve daha sonra yeniden açın

Durdurmak için sunucunun çalıştığı terminalde **Ctrl+C** tuşlarına basın.

Bir sonraki kullanımda paketleri tekrar kurmanız gerekmez. Proje klasöründe terminal açıp **4. adımdaki işletim sisteminize uygun başlatma komutunu** çalıştırın; ardından tarayıcıdan aynı adrese gidin.

Linux/macOS'ta kısa yol olarak şunu da kullanabilirsiniz:

```bash
bash baslat.sh
```

Bu betik varsa projenin `.venv` ortamını kullanır. `bash` ile çalıştırmak, ZIP ile indirilmiş dosyada çalıştırma izni gerektirmez.

## Sık karşılaşılan sorunlar

| Sorun | Çözüm |
|---|---|
| Sayfa açılmıyor / bağlantı reddedildi | 4. adımdaki sunucu komutunu çalıştırın. Terminalde `Application startup complete` görünmeli. Terminali kapattıysanız sunucuyu yeniden başlatın. |
| Adres `file:///.../index.html` ile başlıyor | Sunucuyu başlatıp tarayıcıda `http://127.0.0.1:8000` adresine geçin. |
| Analiz et düğmesi pasif | Önce bir dosya seçip önizlemenin yüklenmesini bekleyin veya **Örnek EKG ile dene** düğmesini kullanın. Gösterilen hata varsa önce onu düzeltin. |
| `No module named uvicorn` | 3. adımdaki paket kurulumunu tamamlayın ve başlatırken `.venv` içindeki Python'u kullanın. |
| `requirements.txt` bulunamadı / `Could not import module "api"` | Yanlış klasördesiniz. Terminalde `api.py` ve `requirements.txt` bulunan proje klasörüne geçin. |
| `.venv` oluşturulurken `venv` veya `ensurepip` bulunamadı | Python kurulumunuzun sanal ortam desteği eksik. İşletim sisteminizin Python/venv paketini kurduktan sonra 3. adımı tekrar uygulayın. |
| `Address already in use` / port 8000 kullanımda | Önce mevcut `http://127.0.0.1:8000` adresini kontrol edin; uygulama zaten açık olabilir. Farklı port gerekiyorsa başlatma komutundaki `--port 8000` bölümünü `--port 8001` yapıp `http://127.0.0.1:8001` adresini açın. |
| Zaman sütunu ile örnekleme hızı uyuşmuyor | Zamanın saniye cinsinden olduğunu kontrol edin ve kaydın gerçek Hz değerini girin. |
| Ham ve filtreli grafik aynı | Otomatik mod ham sinyali korur. Etkiyi görmek için **Uygulanacak yöntem** listesinden bir filtreyi elle seçin. |

Sorun sürerse kullandığınız işletim sistemini, Python sürümünü ve terminaldeki hata mesajını [GitHub Issues](https://github.com/alicenap1/ekg_filtre_danismani/issues) üzerinden paylaşabilirsiniz. Kişisel EKG dosyalarını herkese açık hata bildirimine eklemeyin.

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

Bu bölüm geliştiriciler içindir; siteyi kullanmak için gerekli değildir. Aşağıdaki komutlarda `python` yerine Windows'ta `.\.venv\Scripts\python.exe`, Linux/macOS'ta `./.venv/bin/python` kullanın. JavaScript kontrolleri için ayrıca Node.js kurulu olmalıdır.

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
