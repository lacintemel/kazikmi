# KazikMi Yerel MVP Mimarisi

KazikMi'nin aktif ürün akışı yalnızca kullanıcının elle sağladığı hedef araç ve
emsal verileriyle çalışır. Uygulama harici ilan sitelerine erişmez.

## Aktif veri akışı

```text
Hedef araç formu ─┐
                  ├─> POST /api/v1/manual-analysis
Emsal satırları ──┤          │
veya CSV ─────────┘          ├─> fiyat aykırılarını filtrele
                             ├─> medyan + Q1/Q3 hesapla
                             ├─> güven ve fiyat sonucu üret
                             └─> hafif analiz olayını PostgreSQL'e yaz
                                          │
                                          └─> sonuç / kaydet / karşılaştır
```

## Güvenlik sınırı

- Eski `POST /api/v1/analyze` yolu `410 Gone` döndürür ve ağ isteği yapmaz.
- `ScrapeSettings.automated_access_enabled` varsayılan olarak `False` değerindedir.
- `Scraper.fetch()` kapalı ayarda URL'yi açmadan hata verir.
- Crawl, tek ilan scrape ve fiyat alarmı Celery görevleri kapalı ayarda `disabled`
  sonucu döndürür.
- Ürün yetenekleri endpoint'i `automated_marketplace_access=false` ve
  `price_alerts=false` bildirir.
- Referans URL'leri yalnızca `http/https` biçiminde doğrulanır; hiçbir backend
  bileşeni tarafından alınmaz.

Eski ingestion ve model eğitim bileşenleri ileride yalnızca yazılı izinli veya
lisanslı bir veri kaynağı bulunursa yeniden değerlendirilebilmesi için kod
tabanında pasif olarak durur.

## Manuel değerleme

`ml/manual_valuation.py` saf ve ağsız hesaplama katmanıdır:

1. En az üç emsal kabul eder.
2. Dört veya daha fazla emsal varsa 1.5 × IQR dışındaki fiyatları aykırı sayar.
3. Filtreleme üçten az emsal bırakacaksa orijinal seti korur.
4. Tahmini değeri emsal medyanından üretir.
5. Adil aralığı Q1–Q3 ve medyanın en az ±%5 bandıyla oluşturur.
6. Güven skorunu emsal sayısı, fiyat dağılımı, yıl, kilometre ve hasar
   benzerliğinden hesaplar; skor en fazla `%95` olabilir.

Bu yöntem gizli katsayı veya eğitilmiş model kullanmaz. Sonucun hangi emsallerden
üretildiği API yanıtında görülebilir.

## Temel bileşenler

```text
src/kazikmi/
├── api/
│   ├── routes/analyze.py       # Kapalı otomatik yol + manuel analiz
│   ├── routes/product.py       # Geri bildirim ve yetenekler
│   └── schemas.py              # Hedef araç ve emsal sözleşmeleri
├── frontend/
│   ├── index.html              # Manuel giriş ve CSV arayüzü
│   ├── js/app.js               # Form, CSV, sonuç ve karşılaştırma
│   └── css/style.css
├── ml/manual_valuation.py      # Robust, ağsız değerleme
├── models/operations.py        # Analiz olayı ve geri bildirim
├── ingestion/                  # Varsayılan olarak devre dışı eski bileşenler
└── queue/                      # Yerel MVP'de başlatılmayan görevler
```

## Çalışan yerel servisler

```bash
docker compose up -d postgres redis api
```

Yerel MVP'de `celery-worker` ve `celery-beat` gerekli değildir.

## Doğrulama

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check src tests
.venv/bin/mypy src
node --check src/kazikmi/frontend/js/app.js
.venv/bin/alembic upgrade head --sql
```
