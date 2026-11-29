# T2chCore ESP32 düğümleri

Işık, kombi ve akıllı priz için ESP32 yazılımları. Her düğüm Wi-Fi üzerinden UNO Q'daki Mosquitto'ya bağlanır ve dashboard'un kullandığı MQTT sözleşmesine uyar:

| Topic | İçerik |
|---|---|
| `home/<oda>/<kimlik>/state` | Durum, JSON, retained. Her zaman `"state"` alanı var. |
| `home/<oda>/<kimlik>/availability` | `online` / `offline`, retained. Bağlantı koparsa broker `offline` yazar. |
| `home/<oda>/<kimlik>/set` | Komutlar, ör. `{"state":"ON"}`. Düz `ON` / `OFF` da kabul edilir. |

Röle, buton ve termostat ağdan bağımsız çalışır. Wi-Fi ya da MQTT koparsa cihaz yerel olarak çalışmaya devam eder, bağlantı geri gelince durumunu yeniden yayınlar.

## Klasörler

| Klasör | Cihaz | Şema | Varsayılan kimlik |
|---|---|---|---|
| `isik_dugumu/` | Lamba rölesi ve duvar butonu | F | `living-room/living-room-light` |
| `kombi_dugumu/` | Kombi termostatı ve SHT31 | G | `living-room/kombi-termostat` |
| `akilli_priz/` | Kontaktörlü priz ve isteğe bağlı buton | H | `kitchen/kitchen-plug` |
| `libraries/T2chNode/` | Ortak Wi-Fi, MQTT ve OTA kodu, röle ve buton sınıfları | | |

Şemalar `docs/semalar/` klasöründe.

## Gerekenler

- **ESP32 Arduino çekirdeği 3.x:** Boards Manager'da `esp32` (Espressif).
- **Kütüphaneler:** `PubSubClient` (2.8+), `ArduinoJson` (7.x). Kombi için ayrıca `Adafruit SHT31 Library`.
- **Ortak kütüphane:** bu klasördeki `libraries/T2chNode`.

```bash
arduino-cli core install esp32:esp32
arduino-cli lib install PubSubClient ArduinoJson "Adafruit SHT31 Library"
```

## Kurulum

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

### Kombi termostatı
- **`"state"` termostat modunu gösterir, brülörü değil.** Brülörün o an çalışıp çalışmadığı `"heating"` alanında.
- Komutlar: `{"state":"ON"}`, `{"state":"OFF"}`, `{"setpoint":22}`. İkisi aynı mesajda gönderilebilir. Hedef sıcaklık 5–28 °C arasına sınırlanır.
- **Isıtma aralığı:** hedefin 0,3 °C altında ısıtmaya başlar, 0,3 °C üstünde durur.
- **Kısa çevrim koruması:** termostat röleyi 3 dakikadan sık açıp kapatmaz. Kullanıcı kapattığında ya da sensör arızasında kombi hemen durur.
- **Sensör arızası:** SHT31'den 60 saniye geçerli okuma gelmezse ısıtma durur.
- **Donma koruması:** termostat kapalıyken oda 5 °C'ye düşerse 7 °C'ye kadar ısıtır.
- **Kalıcılık:** mod ve hedef sıcaklık elektrik kesintisinden sonra korunur.
- Wi-Fi yokken de son hedef sıcaklıkla çalışmaya devam eder.
- Durum mesajı:

  ```json
  {"state":"ON","heating":true,"setpoint":21.5,"temperature":20.9,"humidity":44,"sensor_ok":true,"frost_protection":false}
  ```

> ⚠️ Röle kontakları kombinin **oda termostatı klemensine** bağlanır. Kombinin iç elektroniğine ve gaz tarafına dokunma. Klemensin gerilimini ve yerini kombinin kılavuzundan doğrula.
