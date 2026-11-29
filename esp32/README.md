# T2chCore ESP32 düğümleri

Işık, kombi, akıllı priz ve mmWave varlık sensörü için ESP32 yazılımları. İlk üçü basit aç/kapa cihazıdır, varlık düğümü yalnızca durum bildirir. Her düğüm Wi-Fi üzerinden UNO Q'daki Mosquitto'ya bağlanır ve dashboard'un kullandığı MQTT sözleşmesine uyar:

| Topic | İçerik |
|---|---|
| `home/<oda>/<kimlik>/state` | Durum, JSON, retained. Her zaman `"state"` alanı var. |
| `home/<oda>/<kimlik>/availability` | `online` / `offline`, retained. Bağlantı koparsa broker `offline` yazar. |
| `home/<oda>/<kimlik>/set` | Komutlar, ör. `{"state":"ON"}`. Düz `ON` / `OFF` da kabul edilir. |

Röle ve buton ağdan bağımsız çalışır. Wi-Fi ya da MQTT koparsa cihaz yerel olarak çalışmaya devam eder, bağlantı geri gelince durumunu yeniden yayınlar.

## Klasörler

| Klasör | Cihaz | Şema | Varsayılan kimlik |
|---|---|---|---|
| `isik_dugumu/` | Lamba rölesi ve duvar butonu | F | `living-room/living-room-light` |
| `kombi_dugumu/` | Kombi aç/kapa rölesi | G | `kitchen/kombi` |
| `akilli_priz/` | Kontaktörlü priz ve isteğe bağlı buton | H | `kitchen/kitchen-plug` |
| `varlik_dugumu/` | HLK-LD2410 mmWave varlık radarı | I | `living-room/living-room-presence` |
| `libraries/T2chNode/` | Ortak Wi-Fi, MQTT ve OTA kodu, röle ve buton sınıfları | | |

Şemalar `docs/semalar/` klasöründe.

## Gerekenler

- **ESP32 Arduino çekirdeği 3.x:** Boards Manager'da `esp32` (Espressif).
- **Kütüphaneler:** `PubSubClient` (2.8+), `ArduinoJson` (7.x).
- **Ortak kütüphane:** bu klasördeki `libraries/T2chNode`.

```bash
arduino-cli core install esp32:esp32
arduino-cli lib install PubSubClient ArduinoJson
```

## Kurulum

0. **Cihazı önce dashboard'a kaydet.** Kimlik ve oda sketch'teki `DEVICE_ID` ve `ROOM` ile aynı olmalı. Tür olarak lamba için "Aydınlatma", kombi ve priz için "Anahtar / priz", varlık düğümü için "Varlık sensörü (mmWave)" seç. Kaydedilmemiş bir cihaz ilk mesajında "Diğer" türüyle kendiliğinden oluşur, asistan da bu türdeki cihazlara sesli komut vermez.
1. **Şifreleri gir.** Sketch klasöründeki `secrets.example.h` dosyasını aynı klasöre `secrets.h` adıyla kopyala ve doldur: Wi-Fi bilgileri, UNO Q'nun IP adresi, MQTT kullanıcı adı/şifresi, OTA şifresi. `secrets.h` git'e girmez.
2. **Sketch'in başındaki ayarlara bak:**
   - `ROOM` ve `DEVICE_ID` dashboard'daki cihazla aynı olmalı.
   - **`RELAY_ACTIVE_HIGH`:** röle modülün IN girişi LOW olunca çekiyorsa ("low level trigger") `false` yap.
     - Bazı 5 V röle modülleri ESP32'nin 3.3 V sinyaliyle tam bırakmaz. Mümkünse "high level trigger" modül ya da JD-VCC jumper'lı optokuplörlü modül kullan.
   - Akıllı prizde istersen `AUTO_OFF_MINUTES` ile otomatik kapanma süresi ver.
3. **Derle ve USB'den yükle:**

   ```bash
   arduino-cli compile -b esp32:esp32:esp32 --library esp32/libraries/T2chNode esp32/isik_dugumu
   ```

   ```bash
   arduino-cli upload -b esp32:esp32:esp32 -p /dev/ttyUSB0 esp32/isik_dugumu
   ```

   Arduino IDE kullanıyorsan `libraries/T2chNode` klasörünü Arduino kütüphane klasörüne (`Belgeler/Arduino/libraries/`) kopyala, sonra sketch'i aç ve yükle.
4. **Sonraki güncellemeleri kablosuz (OTA) yap.** Cihaz duvara ya da kutuya monte edildikten sonra USB gerekmez: IDE'de port listesinde cihazın adı görünür.

   ```bash
   arduino-cli upload -b esp32:esp32:esp32 -p <cihaz-ip> --protocol network --upload-field password=<OTA_PASSWORD> esp32/isik_dugumu
   ```

5. **Seri monitörden bağlantıyı izle** (115200 baud). `[t2ch] MQTT connected` satırını görmen gerekir.

## MQTT kullanıcısı

En kolayı `.env` dosyasındaki MQTT kullanıcısını kullanmak. Her cihaza ayrı kullanıcı istersen şifre dosyasına ekle ve Mosquitto'yu yeniden başlat:

```bash
docker run --rm -v "$PWD/.secrets/mosquitto:/m" eclipse-mosquitto:2 mosquitto_passwd -b /m/passwd isik-salon <sifre>
```

```bash
docker compose restart mosquitto
```

## Elle deneme

Dashboard yokken komutu doğrudan broker'a gönderebilirsin:

```bash
docker exec smart-home-mosquitto sh -c 'mosquitto_pub -u "$MQTT_USERNAME" -P "$MQTT_PASSWORD" -t home/living-room/living-room-light/set -m "{\"state\":\"ON\"}"'
```

## Cihazların davranışı

### Işık ve akıllı priz
- Elektrik kesilip gelince **kapalı** başlar. Hiçbir yük kendiliğinden açılmaz.
- Butona basmak durumu değiştirir. Wi-Fi olmadan da çalışır.
- Komutlar: `{"state":"ON"}`, `{"state":"OFF"}`, `"TOGGLE"`.
- Durum mesajı: `{"state":"ON","source":"button"}`. `source` değerinin karşılıkları:
  - `boot`: cihaz yeni açıldı.
  - `mqtt`: dashboard ya da asistan.
  - `button`: duvar butonu.
  - `auto-off`: priz otomatik kapattı.

### Kombi
- Röle kontağı kombinin oda termostatı klemensine bağlanır. Kontak kapalıyken kombi ısıtır, açıkken durur. Su sıcaklığını ve brülörü kombinin kendi kontrolü yönetir.
- Komutlar ve durum mesajı ışık ve prizle aynı: `{"state":"ON"}`, `{"state":"OFF"}`, `"TOGGLE"`.
- **Elektrik kesilip gelince son durumuna döner.** Açıksa ısıtmaya devam eder, böylece evde kimse yokken de kombi kapalı kalmaz. Son durum geri yüklendiğinde `source` alanı `restored` olur. Her açılışta kapalı başlamasını istersen sketch'te `RESTORE_LAST_STATE = false` yap.

> ⚠️ Röle kontakları kombinin **oda termostatı klemensine** bağlanır. Kombinin iç elektroniğine ve gaz tarafına dokunma. Klemensin gerilimini ve yerini kombinin kılavuzundan doğrula.

### Varlık sensörü (mmWave)
- HLK-LD2410 radarının OUT ucu odada biri olduğu sürece HIGH kalır. PIR'dan farkı: hareketsiz oturan, kitap okuyan ya da uyuyan kişiyi de (nefes alması yeterli) algılar.
- Durum mesajı: `{"state":"OCCUPIED","since_s":12}` ya da `{"state":"EMPTY",...}`. Komut almaz.
- Oda, radar 30 s boyunca kimseyi görmeyince boş sayılır (`EMPTY_HOLD_MS`). 1.5 s'den kısa sinyaller yok sayılır (`OCCUPIED_CONFIRM_MS`).
- Radarı, kontrol edeceği lambayla **aynı odaya** kaydet. API her odaya girişi kaydeder ve bunlardan rutin öğrenir; "Odada biri varken" otomasyonu da cihazın odasındaki radara bakar.
