# KazikMi

KazikMi, içe aktarılmış çevrimdışı referans verisi veya kullanıcının elle girdiği
emsallerle yerel fiyat değerlendirmesi yapan bir MVP'dir. Herhangi bir ilan
sitesine otomatik istek göndermez ve hesap bilgisi istemez.

## MVP nasıl çalışır?

1. Marka, seri, motor/model, paket, yıl, yakıt ve vites yerel katalogdan seçilir veya
   yazılabilir seçim kutularında aranır; katalogda bulunmayan değerle analiz
   başlatılmaz. Kilometre, fiyat, şehir ve hasar bilgileri ayrıca girilir.
2. “Hazır Veriden Analiz Et” yerel veri içinde benzer marka/seri/motor/paket, yıl,
   kilometre, yakıt ve vites kayıtlarını seçer. Alternatif olarak emsaller elle
   veya CSV ile eklenebilir.
3. Belirgin fiyat aykırıları Tukey IQR yöntemiyle hesaplamadan çıkarılır.
4. Kalan emsallerin medyanı tahmini referans değer olarak kullanılır.
5. Q1–Q3 dağılımı ve en az %5 bantla adil fiyat aralığı oluşturulur.
6. Emsal sayısı, fiyat tutarlılığı ve araç benzerliği güven skorunu belirler.
7. Yerel veri içindeki segment eşleşmeleri üç grupta sunulur: aynı bütçede daha
   iyi yıl/km/hasar göstergeleri, daha ucuz aynı segment ve yaklaşık `%30` ek
   bütçeye kadar üst segment seçenekleri. Bunlar bakım veya arıza garantisi
   değildir; ekspertiz ve bakım geçmişi ayrıca doğrulanmalıdır.
8. İlan fiyatı hasara göre düzeltilmiş adil değerin `%70`inden düşükse sonuç
   “iyi fiyat” yerine “şüpheli fiyat” olur ve ilan ayrıntısı, EİDS/satıcı,
   ruhsat, hasar kaydı, ekspertiz ve güvenli ödeme kontrol listesi gösterilir.

Hasar düzeltmesi ve şüpheli fiyat eşiğinin kaynakları ile sınırları
[değerleme güvenliği notunda](docs/valuation_safety.md) açıklanır.

Sonuç bir ekspertiz veya kesin satış değeri değildir. Hazır veri yolu 2026-06
referans dönemine endekslenmiş tahminlerle pipeline'da gözlenmiş güncel ilan
fiyatlarını, manuel yol ise kullanıcının seçtiği emsalleri şeffaf biçimde
özetler. İlan fiyatları gerçekleşmiş satış fiyatı değildir.

Fiyat analizi kaporta parçaları ve ağır hasarın yanında isteğe bağlı Tramer
kaydı/tutarını da değerlendirir. Tramer tutarı ilan fiyatına değil, emsal
medyanından çıkan hasarsız değere oranlanır; kaporta ve ağır hasarla örtüşen
etkiler ikinci kez düşülmez. Katsayılar resmi ekspertiz tarifesi değildir;
ayrıntıları [değerleme güvenliği notunda](docs/valuation_safety.md) yer alır.

## Araç Piyasası

`/piyasa` sayfası araç fiyatlarını borsa tahtasına benzeyen tek bir ekranda
özetler. Üst arama alanı yerel katalogdaki 74 marka ve 536 modelin tamamına
ulaşır. Başlangıç listesinde 2025 Türkiye ikinci el ilan yoğunluğunda öne çıkan
10 marka yer alır; marka satırı açıldığında referans veride en yoğun üç modeli
gösterilir.

Aynı sayfadaki Bütçe Radarı; bütçe, yıl, kilometre, yakıt, vites ve kasa
filtreleriyle daha ucuz, bütçeye yakın ve en fazla `%30` ek bütçeli model
grupları üretir. En fazla üç araç tarayıcıda kafa kafaya karşılaştırılabilir.
Takip listesi de tarayıcıda kalır ve yeni veri içe aktarıldığında kaydedilen
fiyatla yeni referans fiyat arasındaki farkı gösterir.

Model grafiği yalnızca gerçekten mevcut dönemleri çizer; mevcut veri için iki
nokta vardır. İçe aktarıcı, sonraki dönemleri `market_history.csv.gz` içinde
eskileri silmeden biriktirir. Popülerlik yeterli kullanım oluşana kadar referans
sırayı gösterir; en az 10 seçim ve 3 marka sonrasında son 30 günlük gerçek
arama seçimi, görüntüleme, karşılaştırma ve takip olaylarına geçer. PostgreSQL
yokken yerel MVP bu anonim sayaçları SQLite'ta saklar.

Her fiyat aynı modelin yeterli veriye sahip en güncel model yılı kohortunun
medyanıdır. “Fark”, aynı araç kayıtlarındaki 2025 fiyatıyla 2026-06 tahmini
fiyat arasındaki medyan değişimi ifade eder. Bu değer canlı fiyat, gerçekleşmiş
satış veya kısa dönem yatırım getirisi değildir.

## Güvenli çalışma sınırı

- `POST /api/v1/analyze` otomatik URL analizini `410 Gone` ile reddeder.
- `SCRAPE_AUTOMATED_ACCESS_ENABLED=false` varsayılandır.
- Scraper ve zamanlanmış crawler görevleri bu ayarda ağ erişimi yapmadan durur.
- İlan sitesi kullanıcı adı, parola veya oturum çerezi kullanılmaz.
- Referans linkleri yalnızca tarayıcıda saklanan analiz verisinin parçasıdır;
  sunucu bu adresleri açmaz.
- Fiyat alarmı manuel MVP'de kapalıdır.
- Çevrimdışı veri yolu yalnızca `data/reference_market.csv.gz` dosyasını okur.
- Türetilmiş fiyatı ele veren sütunlar modele veya emsal eşleştirmesine alınmaz.
  `previous_price` yalnızca `/piyasa` ekranındaki dönem farkı için saklanır;
  kaynakta sentetik ağır hasarlı sayılan 3.311 satır içe aktarılmaz.

## Sağlanan 50 bin satırlık veriyi hazırlama

Kaynak CSV değişmeden kalır. Güvenli uygulama kopyasını oluşturmak için:

```bash
.venv/bin/python scripts/import_reference_dataset.py \
  /path/to/car_price_prediction_2026_guncel_temizlenmis.csv
```

Bu işlem `data/reference_market.csv.gz`, dönemleri koruyan
`data/market_history.csv.gz` ve ayrıntılı denetim raporu olan
`data/reference_market_audit.json` dosyalarını üretir. Üçü de kaynak veriden
yeniden oluşturulabildiği için Git'e eklenmez.

## Pipeline verisini sisteme bağlama

Pipeline'ın temizleyip PostgreSQL `listings` tablosuna yükselttiği kayıtları
aktif analiz ve öneri kataloğuna eklemek için:

```bash
.venv/bin/python scripts/sync_pipeline_reference.py
```

Ayrı `kazikmi-data-pipeline` veritabanındaki `listings` ve
`price_snapshots` tablolarını almak için bağlantı bilgilerini ortam değişkeni
olarak verin (parolayı komut satırına yazmayın):

```bash
PIPELINE_DB_HOST=localhost \
PIPELINE_DB_PORT=5433 \
PIPELINE_DB_NAME=... \
PIPELINE_DB_USER=... \
PIPELINE_DB_PASSWORD=... \
.venv/bin/python scripts/import_pipeline_database.py
```

Bu içe aktarıcı salt-okunur transaction kullanır. Aynı ilan için birden fazla
`price_snapshots` kaydı varsa önceki gerçek gözlemi de taşır; tek gözlemi olan
ilanlar için geçmiş fiyat üretmez. Yalnızca aktif, marka/model/kilometre ve
geçerli güncel fiyat alanları bulunan onaylanmış ilanlar alınır; `UNKNOWN`
markalar dışarıda bırakılır.

Celery worker ve Beat çalışıyorsa aynı aktarım varsayılan olarak her 5 dakikada
bir otomatik tekrarlanır. `PIPELINE_DB_*` bağlantı değişkenleri `.env` içinde
tanımlanmalıdır; Docker içindeki worker için veritabanı host'u genellikle
`host.docker.internal`, host üzerinde çalışan worker için `localhost` olur.
Aralık `PIPELINE_SYNC_INTERVAL_MINUTES` ile değiştirilebilir. Senkron salt-okunur
çalışır ve yerel `reference_market.csv.gz` dosyasına yazmaz.

Araç seçimi `Marka → Seri → Motor/model → Paket` sırasındadır. Örneğin
`BMW → 5 Serisi → 520i → M Sport` ve
`Fiat → Egea → 1.4 Fire → Easy Plus` ayrı seviyelerde gösterilir. Pipeline
kaynağında motor/model bilgisi bulunmayan ilanlar uydurma bir sınıfa atanmaz;
`Motor seçeneği belirtilmemiş` altında tutulur.

Repo içindeki pipeline için senkron komutu ayrıca kalite skoru en az `0.65`
olan kayıtları seçer. Her iki yol da `data/pipeline_reference.csv.gz` yan
artefaktını kaynak bazında günceller. Referans okuyucu bu dosyayı ana veriyle
otomatik birleştirir ve dosya yenilendiğinde çalışan API önbelleğini kendisi
tazeler. Temizleme görevi de başarılı veritabanı commit'inden sonra iç pipeline
eşitlemesini otomatik çalıştırır. Ham ve reddedilmiş satırlar, ilan URL'si ve
açıklama bu artefakta aktarılmaz.

Tek fiyat gözlemi bulunan pipeline satırları değerleme ve araç önerilerinde
kullanılır, fakat dönemsel fiyat değişimi grafiğine uydurma bir başlangıç
fiyatıyla eklenmez.

Sızıntısız model karşılaştırmasını yeniden çalıştırmak için:

```bash
.venv/bin/python scripts/benchmark_reference_model.py
```

Sağlanan dosyada bütün satırlar aynı `2026-06` döneminde olduğundan gerçek bir
zamansal test yapılamaz. Benchmark bunun yerine marka/seri/paket/yıl gruplarını
tamamen ayrı tutan sabit bir grup holdout kullanır. Ayrıntılı veri notları ve
ölçümler için [referans veri raporuna](docs/reference_dataset.md) bakın.

## Yerel kurulum

```bash
cp .env.example .env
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
