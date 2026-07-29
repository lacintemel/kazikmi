# KazikMi

KazikMi, kullanıcının elle girdiği hedef araç ve benzer ilan bilgileriyle yerel
fiyat değerlendirmesi yapan bir MVP'dir. Herhangi bir ilan sitesine otomatik
istek göndermez ve hesap bilgisi istemez.

## MVP nasıl çalışır?

1. Hedef aracın marka, model, yıl, kilometre, fiyat ve hasar bilgileri girilir.
2. Aynı marka/modelden en az 3, tercihen 5–10 emsal elle veya CSV ile eklenir.
3. Belirgin fiyat aykırıları Tukey IQR yöntemiyle hesaplamadan çıkarılır.
4. Kalan emsallerin medyanı tahmini piyasa değeri olarak kullanılır.
5. Q1–Q3 dağılımı ve en az %5 bantla adil fiyat aralığı oluşturulur.
6. Emsal sayısı, fiyat tutarlılığı ve araç benzerliği güven skorunu belirler.

Sonuç bir ekspertiz veya kesin satış değeri değildir; kullanıcının seçtiği
emsallerin şeffaf bir özetidir.

## Güvenli çalışma sınırı

- `POST /api/v1/analyze` otomatik URL analizini `410 Gone` ile reddeder.
- `SCRAPE_AUTOMATED_ACCESS_ENABLED=false` varsayılandır.
- Scraper ve zamanlanmış crawler görevleri bu ayarda ağ erişimi yapmadan durur.
- İlan sitesi kullanıcı adı, parola veya oturum çerezi kullanılmaz.
- Referans linkleri yalnızca tarayıcıda saklanan analiz verisinin parçasıdır;
  sunucu bu adresleri açmaz.
- Fiyat alarmı manuel MVP'de kapalıdır.

## Yerel kurulum

```bash
cp .env.example .env
docker compose up -d postgres redis
docker compose run --rm api alembic upgrade head
docker compose up -d api
```

Uygulama: `http://localhost:8000`

API dokümanı: `http://localhost:8000/docs`

Yerel MVP için Celery worker ve Beat başlatılmaz.

## Kullanım

1. Uygulamayı açın.
2. “Analiz Edilecek Araç” alanlarını doldurun.
3. En az üç emsal satırına fiyat ve yıl girin; kilometre bilgisi güven skorunu
   iyileştirir.
4. “Emsalleri Analiz Et” düğmesine basın.
5. Sonucu tarayıcıya kaydedebilir ve iki/üç analizi karşılaştırabilirsiniz.

“Örnek Doldur” düğmesi formu deneme verileriyle doldurur.

## CSV ile emsal ekleme

Arayüzden indirilebilen şablon şu sütunları kullanır:

```csv
title,price,year,km,city,damage_level,reference_url
BMW 320i Emsal,1550000,2021,52000,İstanbul,0,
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
      "price": 1500000
    },
    "comparables": [
      {"price": 1550000, "year": 2021, "km": 52000},
      {"price": 1620000, "year": 2022, "km": 38000},
      {"price": 1580000, "year": 2021, "km": 47000}
    ]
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
.venv/bin/ruff check src tests
.venv/bin/mypy src
node --check src/kazikmi/frontend/js/app.js
.venv/bin/alembic upgrade head --sql
```

Mimari ayrıntılar için [docs/architecture.md](docs/architecture.md) dosyasına bakın.
