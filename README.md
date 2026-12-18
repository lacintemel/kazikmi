# KazikMi

KazikMi, Neon PostgreSQL ilanları veya kullanıcının elle girdiği
emsallerle yerel fiyat değerlendirmesi yapan bir MVP'dir. Herhangi bir ilan
sitesine otomatik istek göndermez ve hesap bilgisi istemez.

**iOS ve Android** için [mobil uygulama ve çalıştırma kılavuzu](mobile/README.md)
`mobile/` dizinindedir. Kurulumdan sonra `npm run preview --prefix mobile`
komutuyla mobil ekranları yerel API ile tarayıcıda deneyebilirsiniz.

## MVP nasıl çalışır?

1. Marka, seri, motor/model, paket, yıl, yakıt ve vites Neon kataloğundan seçilir veya
   yazılabilir seçim kutularında aranır; katalogda bulunmayan değerle analiz
   başlatılmaz. Kilometre, fiyat, şehir ve hasar bilgileri ayrıca girilir.
2. “Hazır Veriden Analiz Et” Neon ilanları içinde benzer marka/seri/motor/paket, yıl,
   kilometre, yakıt ve vites kayıtlarını seçer. Alternatif olarak emsaller elle
   veya CSV ile eklenebilir.
3. Belirgin fiyat aykırıları Tukey IQR yöntemiyle hesaplamadan çıkarılır.
4. Kalan emsallerin medyanı tahmini referans değer olarak kullanılır.
5. Q1–Q3 dağılımı ve en az %5 bantla adil fiyat aralığı oluşturulur.
6. Emsal sayısı, fiyat tutarlılığı ve araç benzerliği güven skorunu belirler.
7. Neon ilanlarındaki segment eşleşmeleri üç grupta sunulur: aynı bütçede daha
   iyi yıl/km/hasar göstergeleri, daha ucuz aynı segment ve yaklaşık `%30` ek
   bütçeye kadar üst segment seçenekleri. Bunlar bakım veya arıza garantisi
   değildir; ekspertiz ve bakım geçmişi ayrıca doğrulanmalıdır.
8. İlan fiyatı hasara göre düzeltilmiş adil değerin `%70`inden düşükse sonuç
   “iyi fiyat” yerine “şüpheli fiyat” olur ve ilan ayrıntısı, EİDS/satıcı,
   ruhsat, hasar kaydı, ekspertiz ve güvenli ödeme kontrol listesi gösterilir.

Hasar düzeltmesi ve şüpheli fiyat eşiğinin kaynakları ile sınırları
[değerleme güvenliği notunda](docs/valuation_safety.md) açıklanır.

Hazır analiz yalnızca Neon’daki ilan fiyatlarını, manuel analiz kullanıcının
seçtiği emsalleri kullanır. Tahminler kesin satış değeri veya ekspertiz yerine geçmez.

Fiyat analizi kaporta parçaları ve ağır hasarın yanında isteğe bağlı Tramer
kaydı/tutarını da değerlendirir. Tramer tutarı ilan fiyatına değil, emsal
medyanından çıkan hasarsız değere oranlanır; kaporta ve ağır hasarla örtüşen
etkiler ikinci kez düşülmez. Katsayılar resmi ekspertiz tarifesi değildir;
ayrıntıları [değerleme güvenliği notunda](docs/valuation_safety.md) yer alır.

## Araç Piyasası

`/piyasa` ekranındaki arama ve Radar aynı Neon ilanlarını kullanır. İlk on marka
ve her birinin ilk üç modeli ilan sayısına göre belirlenir. Model fiyatı için
yeterli örneği olan en yeni model yılı seçilir. İlanların son fiyatları kullanılır.
Serisi bilinmeyen ilanlar marka toplamına girer, model önerilerine katılmaz.

Aylık fark, en son iki gözlem ayında en az üçer ilan varsa hesaplanır.
İlanlar farklı olabildiğinden bu oran tek bir aracın değer değişimini göstermez.
Son ayın verileri eksik olabilir. Geçmiş ekranı yalnızca gerçek gözlemleri içerir.

## Güvenli çalışma sınırı

- `POST /api/v1/analyze` otomatik URL analizini `410 Gone` ile reddeder.
- `SCRAPE_AUTOMATED_ACCESS_ENABLED=false` varsayılandır.
- Scraper ve zamanlanmış crawler görevleri bu ayarda ağ erişimi yapmadan durur.
- İlan sitesi kullanıcı adı, parola veya oturum çerezi kullanılmaz.
- Referans linkleri yalnızca tarayıcıda saklanan analiz verisinin parçasıdır;
  sunucu bu adresleri açmaz.
- Fiyat alarmı manuel MVP'de kapalıdır.

## Neon ilanlarını yenileme

Proje kökündeki Git dışı `.env` içinde `DATABASE_URL` kullanılır.
`DATABASE_ISOLATED_SCHEMA=true` seçildiğinde uygulama tabloları
`kazikmi_app` şemasında tutulur. `PIPELINE_USE_APPLICATION_DATABASE=true`
ile ilanlar aynı veritabanındaki `public.listings` ve `public.price_snapshots`
tablolarından salt okunur olarak alınır.

```bash
.venv/bin/python -m scripts.check_database
.venv/bin/python -m scripts.import_pipeline_database
```

`data/neon_market.csv.gz` sadece Neon’dan üretilen yerel bir önbellektir.
Başarılı aktarım önceki kopyayı tek işlemde değiştirir. Silinen ilanlar bir
sonraki yenilemede kaybolur. Boş veya başarısız aktarım önceki geçerli Neon
kopyasını korur. Kopya yoksa eski CSV dosyalarıyla analiz yapılmaz.
`reference_market.csv.gz`, `pipeline_reference.csv.gz` ve
`market_history.csv.gz` uygulamanın Neon kataloğuna dahil edilmez.

Expo Go için `npm run phone --prefix mobile` aktarımı başlatır. Değişiklikler
varsayılan olarak beş dakikada bir kontrol edilir. Ayrı web kurulumunda
`.venv/bin/python -m scripts.import_pipeline_database --watch` veya Celery
zamanlayıcısı kullanılabilir.

## Yerel kurulum

```bash
touch .env
docker compose up -d postgres redis
docker compose run --rm api alembic upgrade head
docker compose up -d api
```

Varsayılan olarak yalnızca “Çok Yakında” sayfası yayınlanır. Yerel geliştirmede tam uygulamayı açmak için sistemi yalnızca yerelden erişilebilen bir ortamda çalıştırın, `.env` içinde `API_COMING_SOON=false` ayarlayın ve `docker compose up -d api` komutunu yeniden çalıştırın.

Fiyat analizi: `http://localhost:8000`

Araç Piyasası: `http://localhost:8000/piyasa`

API dokümanı: `http://localhost:8000/docs`

Yerel MVP için Celery worker ve Beat başlatılmaz.

## Tanıtım videosunu dışa aktarma

Sunucu açmadan 45 saniyelik temiz tanıtımı 1920×1080, 30 FPS ve sessiz olarak
dışa aktarmak için:

```bash
./scripts/export_promo.command
```

Araç fotoğrafları yükleneceği için işlem sırasında internet bağlantısı gerekir.
Deterministik kare render'ı tamamlandığında
`exports/kazikmi-mvp-tanitim-1080p.webm` oluşturulur ve Finder'da gösterilir.
WebM dosyası CapCut Desktop'a doğrudan eklenebilir; seslendirme ve müzikten sonra
CapCut üzerinden MP4 olarak dışa aktarılabilir.

## Kullanım

1. Uygulamayı açın.
2. “Analiz Edilecek Araç” bölümünde katalog değerlerini listeden seçin veya
   yazarak bulun. Büyük/küçük harf farkları düzeltilir; yazım hatalarında yakın
   geçerli seçenekler gösterilir.
3. Hızlı başlangıç için “Hazır Veriden Analiz Et” düğmesine basın.
4. Alt bölümdeki düğme emsal satırları boşken yerel veriyi kullanır. Kendi güncel
   emsallerinizi kullanmak isterseniz en az üç satıra fiyat ve yıl girin.
5. Sonucu tarayıcıya kaydedebilir ve iki/üç analizi karşılaştırabilirsiniz.

“Örnek Doldur” düğmesi formu deneme verileriyle doldurur.

## CSV ile emsal ekleme

Arayüzden indirilebilen şablon şu sütunları kullanır:

```csv
title,price,year,km,city,damage_level,reference_url
BMW 320i Emsal,2819000,2021,76500,İstanbul,0,
```

`price` ve `year` zorunludur. En fazla 50 emsal kabul edilir. Virgül veya noktalı
virgül ayırıcı kullanılabilir.

## Manuel analiz API örneği

```bash
curl -X POST http://localhost:8000/api/v1/manual-analysis \
  -H "Content-Type: application/json" \
  -d '{
    "target": {
      "brand": "BMW",
      "model": "3 Serisi",
      "year": 2021,
      "km": 45000,
      "price": 3200000
    },
    "comparables": [
      {"price": 2819000, "year": 2021, "km": 76500},
      {"price": 3058000, "year": 2022, "km": 88000},
      {"price": 3249000, "year": 2023, "km": 50000}
    ]
  }'
```

## Çevrimdışı referans API örneği

```bash
curl -X POST http://localhost:8000/api/v1/reference-analysis \
  -H "Content-Type: application/json" \
  -d '{
    "target": {
      "brand": "BMW",
      "model": "3 Serisi",
      "package": "320i Sport Line",
      "year": 2021,
      "km": 45000,
      "price": 2900000,
      "fuel_type": "Benzin",
      "transmission": "Otomatik"
    }
  }'
```

## Veri saklama

- Kayıtlı analizler tarayıcının `localStorage` alanında tutulur.
- PostgreSQL'de fiyat, sonuç, güven ve emsal sayısını içeren hafif bir analiz
  olayı saklanır.
- İlan sitesi hesap bilgisi veya otomatik alınmış ilan içeriği saklanmaz.

## Kalite kontrolleri

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check src tests scripts
.venv/bin/mypy src
node --check src/kazikmi/frontend/js/app.js
.venv/bin/alembic upgrade head --sql
```

Mimari ayrıntılar için [docs/architecture.md](docs/architecture.md) dosyasına bakın.

### İsteğe bağlı STIX aktarımı

`ingest_stix.py`, araç değerleme servisinden bağımsız bir Neo4j geliştirme aracıdır. Çalıştırmadan önce yerel Neo4j hesabının parolasını `NEO4J_PASSWORD` ortam değişkenine verin.

## Aylık fiyat endeksi

[İçe aktarma, geçmiş hata kontrolü ve yayın adımları](docs/piyasa-endeksi.md)
Neon ilan medyanlarından ayrı tutulan aylık segment tahminlerini açıklar.
