# maker.robotistan.com gönderimi (Türkçe)

Kılavuzun 9. ve 10. adımları: Project Hub'daki içeriğin Türkçesi ve tüm dosyalar tek bir e-postayla gönderilir. Bilgiler Project Hub'a girilenlerle **aynı** olmalı.

`[…]` yerleri doldur.

---

## E-posta

**Konu:**

```
Arduino UNO Q Yarışması – T2ch Core Takımı – Öngörülü Akıllı Ev Asistanı Projesi
```

**Metin:**

```
Arduino UNO Q Türkiye İnovasyon Proje Yarışması kapsamında tamamladığımız projemize ait bilgileri ve maker.robotistan.com üzerinde yayınlanması için gerekli dosyaları iletiyoruz.

Proje Adı: Öngörülü Akıllı Ev Asistanı (T2chCore)
Takım Adı: T2ch Core
Takım Üyeleri: [Ad Soyad, Ad Soyad, Ad Soyad]
Proje Kategorisi: IoT & Ev Otomasyonu
Kısa Proje Açıklaması: Arduino UNO Q üzerinde internetsiz çalışan, mmWave varlık radarlarıyla odadaki hareketsiz kişiyi de algılayan, günlük rutinleri öğrenip otomasyona çeviren, Edge Impulse ile kart üzerinde sesli komut alan ve gaz/deprem/su alarmlarını mikrodenetleyicide çalıştıran akıllı ev sistemi.

Kullanılan Cihaz ve Bileşenler: Arduino UNO Q, Arduino Modulino Movement, MQ-4 gaz sensörü, LDR, su basması (yağmur/su algılama) sensörü, aktif buzzer, S8050 transistör, USB mikrofon, ESP32 DevKitC, HLK-LD2410 mmWave radar, HLK-PM01, röle modülü, kontaktör
Kullanılan Donanım/Araçlar: Havya, multimetre[, 3D yazıcı]
Kullanılan Yazılım ve Platformlar: Arduino App Lab, Arduino CLI, Arduino IDE, Edge Impulse, Python, FastAPI, Docker, Mosquitto (MQTT), llama.cpp, SQLite, GitHub

Projenin detaylı açıklaması, görselleri, videosu, kaynak kodları ve teknik dosyaları ekteki sıkıştırılmış dosya içerisinde yer almaktadır.
Ek Dosya: t2chcore_proje_dosyalari.zip

Arduino Project Hub Proje Linki: [https://projecthub.arduino.cc/...]

T2ch Core Takımı
[Ad Soyad]
E-posta: [e-posta]
Telefon: [telefon]
```

> Bileşen listesini Project Hub'daki "Devices & Components" ile aynı tut. Kullanmadığın parçayı ikisinden de çıkar.

---

## Blog metni

Bu bölüm `t2chcore_blog` dosyası olarak gönderilir (Word/PDF'e çevirip ya da e-postaya yapıştırarak). Fotoğraf ve video yerleri işaretli.

### Problem

Bugünkü akıllı evlerin çoğu reaktif: biri butona basmadan ya da komut vermeden hiçbir şey olmuyor. Kullandıkları PIR hareket sensörleri yalnızca hareketi görüyor. Kitap okumak için hareketsiz oturduğunuzda ya da uyuduğunuzda oda "boş" sayılıyor, ışık sönüyor, ısıtma duruyor. Butona basma derdini çözen sesli asistanlar ise evde konuşulanları buluttaki sunuculara gönderiyor, internete muhtaç ve gecikmeli çalışıyor.

Bir de güvenlik boşluğu var: gaz kaçağı ya da deprem, akıllı evin en çok işe yaraması gereken an. Aynı zamanda Wi-Fi'ın ya da sunucunun çökebileceği an.

### Çözüm

T2chCore tamamen tek bir **Arduino UNO Q** üzerinde, buluta bağlanmadan çalışan bir akıllı ev:

- **Hareketsiz olsanız da odada olduğunuzu bilir.** ESP32 düğümlerindeki mmWave radarlar (HLK-LD2410) nefes almaya kadar küçük hareketleri algılar. Kitap okuyan ya da uyuyan kişi "odada" sayılır.
- **Rutinleri öğrenir ve uygular.** Her oda girişi kaydedilir. Biri çoğu sabah 08.05 civarında yatak odasına giriyorsa sistem bunu fark eder ve otomasyona çevirmeyi önerir: odaya girince ışığı yak ya da kombiyi 30 dakika önceden çalıştır.
- **İnternetsiz dinler.** Edge Impulse ile eğitilen anahtar kelime modeli doğrudan UNO Q'da çalışır. Uyanma kelimesi "Uyanma modu"nu başlatır, "İyi geceler" ışıkları kapatır. Ses karttan dışarı çıkmaz.
- **Evi mikrodenetleyicide korur.** Gaz (MQ-4), deprem (ivmeölçer, STA/LTA) ve su basması alarmlarına STM32 karar verir. Linux, Docker ya da ağ çökse bile buzzer çalar. Gaz ya da deprem alarmında kombi ve priz kapatılır, hiçbir cihaz açılamaz.
- **Türkçe cevap verir.** Yerel bir dil modeli (Qwen2.5-1.5B, llama.cpp) UNO Q'da sohbet eder. Cihaz kontrolü ve sensör cevapları kurallı kod ile verilir; model yanlışlıkla bir ısıtıcıyı açamaz.

[VİDEO: demo]

### Çalışma prensibi

[GÖRSEL: mimari diyagram]

**UNO Q aynı anda iki işi yapar:**

| Taraf | Görevi |
|---|---|
| **STM32U585 mikrodenetleyici** (Zephyr sketch) | Gaz sensörü, LDR, iki su basması sensörü ve Modulino Movement ivmeölçerini (100 Hz) okur. Gaz, deprem ve su alarmlarına karar verir, buzzer desenlerini çalar, susturma butonunu yönetir. |
| **QRB2210 mikroişlemci** (Linux) | App Lab köprüsü (Router Bridge → MQTT), Edge Impulse anahtar kelime algılama, Mosquitto MQTT sunucusu, SQLite'lı FastAPI arka ucu, rutin öğrenme, otomasyonlar, llama.cpp dil modeli ve web paneli. |

İki taraf **Router Bridge** ile konuşur: sketch ölçümleri `Bridge.notify` ile gönderir, Python alarmı susturmak ya da buzzer testi için `Bridge.call` kullanır.

**Tüm cihazlar aynı MQTT sözleşmesini kullanır:** `home/<oda>/<kimlik>/state` (durum), `.../availability` (çevrimiçi/çevrimdışı), `.../set` (komut), `.../event` (tek seferlik olay). ESP32 düğümleri (ışık, kombi, priz, varlık radarı) Wi-Fi ile UNO Q'daki sunucuya bağlanır.

**Deprem algılama.** Sketch yavaş bir filtreyle yerçekimini çıkarır, sonra sarsıntının kısa süreli ortalamasını (≈0,1 s) uzun süreli ortalamasıyla (≈5 s) karşılaştırır. Oran yarım saniye boyunca 4'ün üstünde kalırsa alarm başlar. Sismometrelerin kullandığı bu STA/LTA yöntemi yavaş eğilmeleri ve tek vuruşları yok sayar.

**Rutin öğrenme.** Arka uç her oda için son 14 günün girişlerine bakar. ±20 dakika içinde en az 4 farklı günde ve verinin olduğu günlerin en az yarısında tekrar eden saatleri bulur. Tipik saat, her günün ilk girişinin ortancasıdır. Yalnızca hafta içi görülen rutinler "hafta içi" olarak işaretlenir.

**Varlık otomasyonları.** Radar biri girdiğini bildirince ışık hemen yanar (istenirse yalnızca hava karanlıksa). Oda N dakika boş kalınca söner. Çalışan radarı olmayan bir odada ışık körlemesine kapatılmaz.

**Tek ve korumalı komut yolu.** Panel, asistan, otomasyonlar, sahneler ve sesli komutlar aynı fonksiyondan geçer. Gaz alarmında hiçbir cihazı açtırmaz, deprem alarmında kombi ve prizi açtırmaz. Köprü de alarm sürdükçe bu cihazlara her 30 saniyede bir "kapat" gönderir.

### Yapım aşamaları

1. **UNO Q sensör kartı.** [FOTOĞRAF] MQ-4, 10 k/20 k bölücüyle A0'a (modül 5 V'a kadar çıkış verir, MCU pinleri 3,3 V). LDR bölücüsü A1'e. İki su basması sensörü modülü (LM393, algılama plakaları zeminde) D2/D3'e. Modulino Movement Qwiic'e. Buzzer S8050 transistörle D6'ya, susturma butonu D7'ye.
2. **ESP32 röle düğümleri.** [FOTOĞRAF] Her düğüm HLK-PM01 ile şebekeden beslenir ve bir röle sürer: ışık, kombinin oda termostatı klemensi (kuru kontak, kombi kendi kontrolünü korur) ve ağır yükler için 25 A kontaktörlü priz.
3. **Varlık düğümü.** [FOTOĞRAF] LD2410, ESP32'nin 5 V pininden beslenir, OUT ucu GPIO25'e. Yerden 1–1,5 m yükseğe, odayı görecek şekilde monte edilir.
4. **Ses merkezi.** [FOTOĞRAF] USB mikrofon, USB-C hub üzerinden UNO Q'ya.
5. **Maket.** [FOTOĞRAF]

### Bağlantılar

Tüm devre şemaları ekteki dosyalarda ve depoda (`docs/semalar/`, A–I şemaları).

| Pin | Bağlantı |
|---|---|
| A0 | MQ-4 analog çıkışı, 10 kΩ / 20 kΩ bölücü |
| A1 | LDR / 10 kΩ bölücü |
| D2 / D3 | Su basması sensörü modülleri (DO, su varken LOW) |
| D6 | Buzzer sürücü transistör (1 kΩ baz direnci) |
| D7 | Susturma butonu, GND'ye |
| Qwiic | Modulino Movement (LSM6DSOX) |
| ESP32 GPIO26 / 27 | Röle girişi / yerel buton |
| ESP32 GPIO25 | LD2410 OUT |

### Yazılım

- **Sketch (`sketch/`):** bloklamayan döngü, histerezisli alarm mantığı, gaz sensörü için 3 dakikalık ısınma, önceliğe göre buzzer desenleri (gaz > deprem > su basması), 5 dakikalık susturma.
- **App Lab köprüsü (`python/main.py`):** Bridge raporlarını MQTT'ye aktarır, 20 s veri gelmeyen sensörü çevrimdışı yapar, güvenlik kapatmasını yürütür, anahtar kelime algılamayı başlatır.
- **Arka uç (`python/api/`):** FastAPI, SQLite, MQTT istemcisi, WebSocket ile anlık güncelleme, otomasyon motoru, rutin öğrenme, sahneler, olay geçmişi, Türkçe asistan.
- **ESP32 (`esp32/`):** Wi-Fi, son vasiyetli (LWT) MQTT, 60 s durum yayını ve kablosuz güncelleme için ortak `T2chNode` kütüphanesi. Röle ve butonlar Wi-Fi olmadan da çalışır.
- **Panel:** derleme adımı ve CDN olmadan saf JavaScript, internet olmadan yerel ağda çalışır.

[GÖRSEL: panel ekran görüntüsü]

### Testler

- **Otomatik testler:** 56 arka uç testi (güvenlik kilitleri, varlık ve rutin otomasyonları, rutin öğrenme, sahneler, sesli komut, asistan cevapları) ve köprü testlerinin hepsi geçiyor.
- **Donanım testleri:** [Doldur]
- **Rutin öğrenme:** [Doldur]

### Sonuç

T2chCore, UNO Q'yu evin içinde kalan bir akıllı ev merkezine dönüştürüyor: insanlar hareket etmese de odada olduklarını fark ediyor, genellikle ne zaman geldiklerini öğreniyor, internetsiz sesli komutlara cevap veriyor ve güvenlik alarmlarını bir yazılım çökmesinin etkileyemeyeceği mikrodenetleyicide tutuyor. Her şey tek kartta, tek evde, bulut olmadan çalışıyor.

**Sonraki adımlar:** daha fazla komut içeren Türkçe anahtar kelime modeli, her odaya bir varlık radarı, rutin verisinin yedeklenmesi.

---

## Dosya adları

Kılavuz tüm dosyaların takım adıyla başlamasını, Türkçe karakter, büyük harf ve boşluk içermemesini istiyor. `python3 scripts/paketle.py` bunları `dist/` klasörüne üretir. Fotoğraf ve videoları `dist/medya/` klasörüne şu adlarla koyup komutu tekrar çalıştır:

| Dosya | İçerik |
|---|---|
| `t2chcore_kapak.jpg` | Kapak görseli |
| `t2chcore_proje.jpg` | Tamamlanmış proje |
| `t2chcore_yapim_1.jpg`, `_2`, … | Yapım aşamaları |
| `t2chcore_video.mp4` | Demo videosu |
| `t2chcore_blog.docx` | Bu blog metni |

Komut her şeyi `dist/t2chcore_proje_dosyalari.zip` içinde toplar.
