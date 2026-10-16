# KazikMi Yerel MVP Mimarisi

KazikMi'nin aktif ürün akışı içe aktarılmış çevrimdışı referans verisi veya
kullanıcının elle sağladığı emsallerle çalışır. Uygulama harici ilan sitelerine
erişmez.

## Aktif veri akışı

```text
Kaynak 50K CSV ─> güvenli importer ─> reference_market.csv.gz
                       │              └> market_history.csv.gz (dönem ekler)
                       │
Pipeline listings ─> kalite filtresi ─> pipeline_reference.csv.gz ─┐
                                                                 ├─> ortak yerel katalog
reference_market.csv.gz ─────────────────────────────────────────┘

Hedef araç formu ─> POST /reference-analysis ─> en yakın yerel emsaller
Emsal satırları ──> POST /manual-analysis ─────> medyan + Q1/Q3 + güven
Piyasa ekranı ────> GET /market/discover ──────> bütçe alternatifleri
                ├─> GET /market/history ───────> gerçek dönem grafiği
                ├─> GET /market/quotes ────────> takip listesi yenileme
                └─> POST /market/events ───────> gerçek popülerlik sayaçları
```

## Güvenlik sınırı

- Eski `POST /api/v1/analyze` yolu `410 Gone` döndürür ve ağ isteği yapmaz.
- `ScrapeSettings.automated_access_enabled` varsayılan olarak `False` değerindedir.
- `Scraper.fetch()` kapalı ayarda URL'yi açmadan hata verir.
- Crawl, tek ilan scrape ve fiyat alarmı Celery görevleri kapalı ayarda `disabled`
  sonucu döndürür.
- Ürün yetenekleri endpoint'i `automated_marketplace_access=false` ve
  `price_alerts=false` bildirir; yerel artefakt hazırsa `market_watch=true`
  döndürür.
- `reference-analysis` yalnızca yerel sıkıştırılmış CSV'yi okur ve hiçbir URL'yi
  çağırmaz.
- Referans URL'leri yalnızca `http/https` biçiminde doğrulanır; hiçbir backend
  bileşeni tarafından alınmaz.

Eski ingestion ve model eğitim bileşenleri ileride yalnızca yazılı izinli veya
lisanslı bir veri kaynağı bulunursa yeniden değerlendirilebilmesi için kod
tabanında pasif olarak durur.

## Manuel değerleme

`ml/reference_market.py` önce marka/seri ve mümkünse paket, yakıt ve vites
grubunu daraltır; yıl, kilometre, hasar ve kaynak güveniyle en yakın kayıtları
sıralar. `ml/manual_valuation.py` ardından saf ve ağsız hesaplamayı yapar:

1. En az üç emsal kabul eder.
2. Dört veya daha fazla emsal varsa 1.5 × IQR dışındaki fiyatları aykırı sayar.
3. Filtreleme üçten az emsal bırakacaksa orijinal seti korur.
4. Tahmini değeri emsal medyanından üretir.
5. Adil aralığı Q1–Q3 ve medyanın en az ±%5 bandıyla oluşturur.
6. Güven skorunu emsal sayısı, fiyat dağılımı, yıl, kilometre ve hasar
   benzerliğinden hesaplar; manuel yolda en fazla `%95`, türetilmiş çevrimdışı
   veri yolunda en fazla `%82` olabilir.
7. Emsal fiyatlarını hedef hasar seviyesine normalize eder ve seçilen hasar
   düzeyine göre yaklaşık `%0–10` değer düzeltmesi uygular.
8. Tramer tutarını hasarsız emsal medyanına oranlar, ek etkiyi `%5` ile sınırlar
   ve ağır hasar/kaporta ile örtüşen bölümü ikinci kez düşmez.
9. İstenen fiyat hasara göre adil medyanın `%70`inden düşükse sonucu
   `suspicious_low` yapar ve işlem öncesi doğrulama uyarıları üretir.

Bu yöntem gizli katsayı veya eğitilmiş model kullanmaz. Sonucun hangi emsallerden
üretildiği API yanıtında görülebilir.

`recommendation/offline_market.py` hedef aracın segmentini yerel katalogda
eşleştirir. Kaynak güveni yüksek/orta ve en az üç kaydı olan araç gruplarından
aynı bütçede daha iyi yıl/km/hasar göstergeleri, daha ucuz aynı segment ve en
fazla yaklaşık `%30` ek bütçeyle üst segment adayları seçer. Arıza ve bakım
geçmişi veride bulunmadığından öneriler kesin güvenilirlik iddiası taşımaz.

## Temel bileşenler

```text
src/kazikmi/
├── api/
│   ├── routes/analyze.py       # Kapalı otomatik + çevrimdışı + manuel analiz
│   ├── routes/market.py        # Arama, keşif, geçmiş, takip ve popülerlik
│   ├── routes/product.py       # Geri bildirim ve yetenekler
│   └── schemas.py              # Hedef araç ve emsal sözleşmeleri
├── frontend/
│   ├── index.html              # Hazır veri, manuel giriş ve CSV arayüzü
│   ├── market.html             # Araç Piyasası takip ekranı
│   ├── js/app.js               # Form, CSV, sonuç ve karşılaştırma
│   ├── js/market.js            # Keşif, kıyas, takip, grafik ve piyasa tahtası
│   ├── css/style.css
│   └── css/market.css           # Piyasa ekranına özel responsive katman
├── ml/manual_valuation.py      # Robust, ağsız değerleme
├── ml/market_watch.py          # Fiyat endeksi, keşif, geçmiş ve sıralama
├── ml/reference_market.py      # Yerel emsal seçimi
├── recommendation/offline_market.py # Bütçe ve segment önerileri
├── models/operations.py        # Analiz ve piyasa etkileşim olayları
├── db/local_market.py          # PostgreSQL yokken yerel olay sayacı
├── ingestion/                  # Varsayılan olarak devre dışı eski bileşenler
└── queue/                      # Yerel MVP'de başlatılmayan görevler

scripts/
├── import_reference_dataset.py # Sızıntısız ve tekrarlanabilir içe aktarma
└── benchmark_reference_model.py# Grup holdout model karşılaştırması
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
node --check src/kazikmi/frontend/js/market.js
.venv/bin/alembic upgrade head --sql
```
