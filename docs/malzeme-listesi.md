# Malzeme listesi

Devre şemaları: `docs/semalar/A–I*.png` ve `docs/devre-semalari.html`. Harf sütunu ilgili şemayı gösterir.

## 1. UNO Q sensör kartı

| # | Malzeme | Adet | Bağlantı | Şema | Not |
|---|---|---|---|---|---|
| 1 | Arduino UNO Q | 1 | — | — | |
| 2 | 5 V / 3 A USB-C adaptör | 1 | Kart beslemesi | — | MQ-4 ısıtıcısı ~150 mA çeker; zayıf adaptör kullanma |
| 3 | MQ-4 gaz sensörü modülü (AO çıkışlı) | 1 | A0 | A | 5 V ile beslenir |
| 4 | 10 kΩ direnç (R1) | 1 | MQ-4 bölücüsü | A | |
| 5 | 20 kΩ direnç (R2) | 1 | MQ-4 bölücüsü | A | 5 V'u 3.3 V'a indirir |
| 6 | GL5528 LDR | 1 | A1 | B | |
| 7 | 10 kΩ direnç | 1 | LDR bölücüsü | B | |
| 8 | Su basması sensörü: yağmur/su algılama plakası + LM393 modülü (DO çıkışlı) | 2 | D2, D3 | C | Plaka zemine konur, modül 3.3 V ile beslenir |
| 9 | Arduino Modulino Movement | 1 | Qwiic (Wire1) | D | Deprem ivmeölçeri; Qwiic kablosu kutudan çıkar |
| 10 | 5 V aktif buzzer | 1 | D6 üzerinden | E | Kendi osilatörü olan aktif tip |
| 11 | S8050 NPN transistör (2N2222 / BC337 de olur) | 1 | Buzzer sürücüsü | E | |
| 12 | 1 kΩ direnç (R5) | 1 | Transistör bazı | E | |
| 13 | Push buton | 1 | D7 | E | Alarm susturma |
| 14 | 1N4148 diyot | 1 | Buzzer uçları | E | Yalnızca manyetik tip buzzer alınırsa |
| 15 | USB mikrofon (veya mikrofonlu USB webcam) | 1 | USB | — | Sesli komut: Edge Impulse anahtar kelime modeli kartta çalışır |
| 16 | Güç geçişli (PD) USB-C hub, USB-A çıkışlı | 1 | UNO Q USB-C | — | Kartı beslerken mikrofonu takmak için |

Toplam direnç: 2 × 10 kΩ, 1 × 20 kΩ, 1 × 1 kΩ.

## 2. ESP32 düğümleri

| # | Malzeme | Işık (F) | Kombi (G) | Priz (H) | Varlık (I) | Toplam |
|---|---|---|---|---|---|---|
| 1 | ESP32 DevKitC | 1 | 1 | 1 | 1 | 4 |
| 2 | HLK-PM01 (220 V AC → 5 V DC) | 1 | 1 | 1 | — | 3 |
| 3 | 5 V röle modülü, 1 kanal, 10 A, 3.3 V ile tetiklenebilen | 1 | 1 | 1 | — | 3 |
| 4 | Sigorta ve yuvası | 1 A | 1 A | 16 A | — | 3 |
| 5 | Push buton (GPIO27) | 1 (duvar butonu) | — | 1 (isteğe bağlı) | — | 2 |
| 6 | 25 A modüler kontaktör, 230 V bobinli (KM1) | — | — | 1 | — | 1 |
| 7 | HLK-LD2410 24 GHz mmWave varlık radarı | — | — | — | 1 | 1 |
| 8 | 5 V USB adaptör ve kablo | — | — | — | 1 | 1 |
| 9 | Yalıtımlı proje kutusu | 1 | 1 | 1 | 1 | 4 |
| 10 | Vidalı klemens | birkaç | birkaç | birkaç | — | — |

- **Kombi:** röle, kombinin oda termostatı klemensine kuru kontak olarak bağlanır. Sıcaklık sensörü veya başka parça gerekmez.
- **Priz:** küçük yükler (lamba, şarj aleti) için kontaktöre gerek yoktur, F şemasındaki röle yeterlidir. 2 kW üstü sürekli yükte (ısıtıcı, termosifon) kontaktör şarttır. Yük hattı en az 2,5 mm² kabloyla çekilir.
- **Varlık düğümü:** 220 V'a dokunmaz, USB'den beslenir. Her odaya bir tane konursa rutinler oda oda öğrenilir. LD2410'un pin aralığı 1.27 mm'dir; hazır kablolu ya da adaptör kartlı (LD2410C) sürümü almak lehimi kolaylaştırır.
- **Röle modülü:** IN girişinin 3.3 V ile tetiklenebildiğini almadan önce kontrol et. Optokuplörlü modüllerin çoğu uygundur.

## 3. Genel sarf malzemesi

- Breadboard veya delikli pertinaks (UNO Q tarafı)
- Jumper kablo (erkek-erkek, erkek-dişi)
- Lehim, makaron, izole bant
- ESP32'leri programlamak için USB kablo

## Güvenlik

- MQ-4 yalnızca ek bir uyarı katmanıdır. Asıl koruma EN 50194 sertifikalı bir gaz dedektörü ve selenoid vana olmalıdır.
- F, G ve H şemalarında 220 V vardır. Montajı sigortalı, kapalı ve yalıtımlı kutuda, sigortayı indirerek yap. Emin olmadığın noktayı bir elektrikçiye kontrol ettir.
