# Kazık mı? mobil

Expo SDK 58, React Native ve TypeScript ile iOS ve Android için ortak uygulama.
Fiyatlar, risk uyarıları ve piyasa verileri web sitesinin FastAPI servisinden gelir.
Yeni sorgular bağlantı gerektirir. Analizler ve takip listesi cihazdaki AsyncStorage
alanında tutulur. Web tarayıcısıyla veya başka bir telefonla eşitlenmez.

## Expo Go ile telefonda deneyin

Komutları proje kökünde çalıştırın. Node.js 22.13+ ve npm, projenin Python
bağımlılıklarını içeren `.venv` ve [referans verisi](../README.md) gerekir.
İlk kurulumda `npm ci --prefix mobile` çalıştırın.

**Fiziksel iPhone** için Mac'te ve Expo Go'da [aynı ücretsiz Expo
hesabıyla oturum açın](https://docs.expo.dev/troubleshooting/expo-go-sign-in-required/).
Mac'te proje kökünden `(cd mobile && npx expo login --browser)` çalıştırın.
iPhone'da Expo Go'nun sağ üstündeki hesap simgesine dokunup aynı hesabı seçin.
Apple Developer üyeliği gerekmez.

Mac ve telefonu aynı güvenilir Wi-Fi ağına bağlayın. Proje kökünden çalıştırın.

```bash
npm run phone --prefix mobile
```

iPhone’da Kamera ile, Android’de Expo Go içinden terminaldeki QR kodunu okutun.
Aynı kod `mobile/dist/expo-go.png` dosyasına da yazılır. Expo Go için yerel ağ
erişimini etkinleştirin. Expo Go sürümünün SDK 58 ile uyumlu olması gerekir.
Yalnızca bu test sırasında geliştirme sunucusu 8082 portunda ve uygulamanın
kullandığı sekiz API yolu yerel ağ adresinin 8000 portunda açılır.
Terminali açık tutun. Ctrl+C ile API, Expo ve veri kontrolünü birlikte durdurabilirsiniz.

iPhone yükleme ekranında kalırsa Mac'te `(cd mobile && npx expo whoami)`
ile hesabı kontrol edin. İlk kez giriş yaptıktan sonra Expo Go'da **Try Again**
düğmesine dokunun. Mac'te farklı bir hesaba geçtiyseniz sunucuyu yeniden başlatın.

Wi-Fi arayüzü en0 değilse IP adresini elle belirtebilirsiniz.
Örneğin `PHONE_HOST=192.168.1.25 npm run phone --prefix mobile` komutunda
örnek adresi bilgisayarınızın yerel IPv4 adresiyle değiştirin.

## Tarayıcıda önizleme

```bash
npm run preview --prefix mobile
```

[Yerel önizlemeyi açın](http://127.0.0.1:8123/). **Analiz** sekmesinde **Örnek doldur** ile başlayıp
iki kez **Devam et** seçin. Hasar bilgilerini düzenleyin ve **Fiyatı analiz et**
düğmesine dokunun. Önizleme, mobil ekranların web sürümünü ve API'yi tek
süreçte çalıştırır. Yalnızca bu süreçte tanıtım modu devre dışı kalır.
Durdurmak için Ctrl+C kullanın. Kod değiştiğinde komutu tekrar çalıştırın.

## Android ve iOS

Önizlemeden bağımsız olarak yerel API'yi bir terminalde başlatın.

```bash
API_COMING_SOON=false .venv/bin/python -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

İkinci terminalde `cd mobile` ile uygulama klasörüne geçin. Hedefe uygun komutu seçin.

| Hedef | Komut | Gerekenler |
| --- | --- | --- |
| Android emülatörü | `EXPO_PUBLIC_API_URL=http://10.0.2.2:8000 npm run android` | Android SDK, JDK, çalışan emülatör |
| iOS simülatörü | `EXPO_PUBLIC_API_URL=http://127.0.0.1:8000 npm run ios` | macOS, tam Xcode, CocoaPods |

Oluşturulan `ios/` ve `android/` klasörleri Git dışında kalır. Expo bunları
`app.json` üzerinden üretir. Android debug APK'sı Metro geliştirme sunucusuna
bağlanır. APK önceden kuruluysa emülatör için
`EXPO_PUBLIC_API_URL=http://10.0.2.2:8000 npx expo start --localhost` kullanın.

Fiziksel telefon için yerel derleme gerekiyorsa `mobile/` içinde
`npm run android -- --device` veya `npm run ios -- --device` kullanın.
iPhone için imza gerekir. Expo Go ile test yaparken bu adımları atlayın.

## Neon ve veri yenileme

Sunucu proje kökündeki Git dışı `.env` dosyasından `DATABASE_URL` değerini okur.
Neon bağlantı dizesini mobil uygulamaya veya `EXPO_PUBLIC_*` değişkenlerine eklemeyin.
Aynı Neon veritabanında `public.listings` ve `public.price_snapshots` bulunuyorsa
`DATABASE_ISOLATED_SCHEMA=true` ve `PIPELINE_USE_APPLICATION_DATABASE=true` kullanın.
Uygulama sorguları bu ayarla yalnızca `kazikmi_app` şemasına gider. İlan aktarımı
`public` şemasına salt okunur erişir. Neon dışındaki eski fiyat dosyaları kullanılmaz. `NEON_DATABASE_URL` tanımlanırsa
`DATABASE_URL` değerine göre önceliklidir.

İlk kurulumda `.venv/bin/python -m alembic upgrade head` ile uygulama şemasını hazırlayın.
`.venv/bin/python -m scripts.check_database` bağlantı ve tablo kontrolü yapar.
`npm run phone --prefix mobile` başlatıldığında ilanları yeniler ve kaynak değişimini
`PIPELINE_SYNC_INTERVAL_MINUTES` aralığında kontrol eder. Varsayılan 5 dakikadır.
`PIPELINE_SYNC_ENABLED=false` ile kapatılabilir. Sürekli kontrol etkin olduğu sürece
Neon kullanımına yansıyabilir. Boş veya başarısız aktarım son geçerli dosyayı korur.

## Kapsam ve dağıtım

- Ana sayfa yalnızca Neon ilanlarını sayar. Seri bilgisi eksik ilanlar sadece marka özetine katılır.
- Analiz sonucunda pazarlık aralığı ve emsal dağılımı yer alır. Kazık skoru adil değerin üstündeki her yüzde puanına 4 puan verir ve 100 ile sınırlıdır. Kilometre ve ağır hasar senaryosu yeni bir değerleme yapar.
- Garaj, alış tutarı ve tarihini cihazda saklar. Değeri yenilemek için kilometreyi güncelleyin. Takip alarmları uygulama açıldığında ve açıkken beş dakikada bir kontrol edilir. Uygulama kapalıyken bildirim gönderilmez.
- Radar profilleri Neon’daki model yılı, kilometre, yakıt, vites, paket adı ve bütçeye göre önerileri süzer. Ek bütçe seçimi yeni bir sorgu çalıştırır. Wikimedia Commons model fotoğrafları temsilidir. Fotoğraf sahiplerini, kaynak ve lisans bağlantılarını [kaynak listesinde](assets/models/credits.json) ve araç detayında bulabilirsiniz.



- Analiz üç adımda katalog, ilan ve kondisyon bilgilerini alır. Kaporta şeması web sitesindeki 13 parçayı kullanır. Sonuçlarda emsaller, alternatifler ve risk uyarıları gösterilir.
- Piyasa grafiği marka medyanlarını ve son iki gözlem ayının ilan medyanları arasındaki farkı gösterir. Sütuna dokunarak markayı seçin. Marka ya da model detayında **Bu bütçeyle araç bul** ile medyan fiyatı Radar’a taşıyın.
- Radar ilk açılışta 1.500.000 TL örnek bütçeyle gelir. Tutara dokunarak düzenleyin veya hazır tutarlardan birini seçin. Bütçe ve filtreler sekme değiştirince korunur. Karşılaştırma, seçili gruptaki araçları en düşük fiyata göre sıralar. Kasa çizimleri temsilidir.
- Takip listesi fiyatı yenilerken modelin genel referansını kullanır. Radar’da seçili filtreler nedeniyle fiyat farklı olabilir.
- En fazla 30 rapor ve 30 takip kaydı saklanır. İki veya üç kayıtlı analiz karşılaştırılabilir. Manuel emsal ve CSV içe aktarma web sürümünde kalır.
- Dağıtım derlemesinde `EXPO_PUBLIC_API_URL` değerini çalışan HTTPS sunucusunun kök adresine ayarlayın. Sonuna `/api/v1` eklemeyin. Değer uygulamaya gömülür. Gizli bilgi koymayın. Sunucu tarafında `API_COMING_SOON=false` ve referans verisi gerekir.
- İlk sürüm için seçilen `com.kazikmi.mobile` kimliğini mağaza hesaplarında doğrulayın. TestFlight veya mağaza yayını için ayrı dağıtım imzaları gerekir.

## Kontroller

Proje kökünde çalıştırın. Son komut Playwright Chromium ve referans verisini kullanır.
Veritabanına analiz olayı yazılmasını önlemek için test bağlantısı kapalıdır.
Bu nedenle testte `analysis.persistence_skipped` uyarısı normaldir.

```bash
npm run typecheck --prefix mobile
npm test --prefix mobile
npm run build:preview --prefix mobile
PYTHONPATH=. .venv/bin/python mobile/tests/smoke.py
```

## Kayıtlı aramalar ve uyarılar

- Radar → Masraf hesabı ekranı toplam bütçe ve elle girilen giderlerle çalışır. Kalan tutarı aktarmak ek bütçeyi sıfırlar. Masraf kalemleri saklanmaz. Önerilerde bütçeyi aşan araçlar da yer alabilir.
- Radar → Aramalarım altında aramayı adlandırın. Kayda dokununca kriterler geri yüklenir ve güncel sonuçlar istenir. Kayıtlar yalnızca bu cihazdadır.
- Garaj → Takip listesi bir kayıt için güncel fiyatı bulamazsa ilk fiyatı gösterir. Yeni Radar kayıtlarının filtreli fiyatıyla genel medyan arasındaki fark fiyat hareketi olarak gösterilmez.
- Sağ üstteki zil, cihazda tutulan son 50 fiyat uyarısını gösterir. Kontrol zamanı yeni ilan tarihi anlamına gelmez. Geçmişi temizlemek alarm kurallarını kaldırmaz.
- Analiz fişinde **Kopyasını düzenle** seçeneği kayıtlı girdileri yeni bir analize taşır. **Özeti paylaş** metin önizlemesi sunar. Tarayıcıda metin seçilebilir. Telefonda ikinci bir dokunuş sistem paylaşım menüsünü açar.

[Geliştirme planı](../docs/mobil-gelistirme-plani.md) · [Ürün ve satış raporu](../docs/kazikmi-mobil-raporu.html)
