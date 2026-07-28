# KazikMi

KazikMi, ikinci el araç ilanlarını temizlenmiş piyasa emsalleri ve isteğe bağlı
CatBoost modeliyle değerlendiren bir FastAPI/Celery uygulamasıdır.

## Çalışma biçimi

- Canlı analiz yalnızca yapılandırılmış HTTPS pazar yeri adreslerini kabul eder.
- Model artifact'i varsa leakage-safe özelliklerle model tahmini kullanılır.
- Model yoksa gerçek aktif emsallerin robust medyanı ve Q1–Q3 aralığı kullanılır.
- Arka plan crawler sonuçları önce `raw_listings` staging tablosuna girer.
- Saatlik temizleme işi doğrulama, normalizasyon, deduplication ve grup bazlı piyasa
  filtresinden geçen kayıtları `listings` tablosuna yükseltir.
- Eğitim adayı temporal model-medyan baseline'ını geçemezse aktif edilmez.

## İlk kurulum

```bash
cp .env.example .env
docker compose up -d postgres redis
docker compose run --rm api alembic upgrade head
docker compose up --build
```

Uygulama `http://localhost:8000`, OpenAPI dokümanı `/docs` adresindedir.

## İlk veriyi toplama ve modeli eğitme

```bash
docker compose exec api celery -A kazikmi.queue.broker call \
  kazikmi.queue.tasks.crawl_segment --kwargs='{"max_pages": 10}'

docker compose exec api celery -A kazikmi.queue.broker call \
  kazikmi.queue.tasks.clean_staged_listings

docker compose exec api celery -A kazikmi.queue.broker call \
  kazikmi.queue.tasks.train_valuation_model \
  --kwargs='{"version": "v1", "minimum_rows": 100}'
```

Model için yeterli kayıt oluşana kadar canlı analiz emsal medyanını kullanır. Emsal de
yoksa `confidence=0` ile veri yetersizliğini açıkça bildirir.

## Ürün özellikleri

- Analizi tarayıcıya kaydetme ve iki/üç ilanı yan yana karşılaştırma
- Anonim faydalı/faydasız geri bildirimi
- E-posta fiyat alarmı ve alarm iptali
- API anahtarı korumalı `/api/v1/admin/overview` operasyon görünümü

Kayıtlı analizler sunucuya gönderilmez; tarayıcının `localStorage` alanında tutulur.
Fiyat alarmı e-postası için `.env` içindeki `SMTP_*` alanları doldurulmalıdır.

## Kalite kontrolleri

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check src tests
node --check src/kazikmi/frontend/js/app.js
.venv/bin/alembic upgrade head --sql
```

Mimari ayrıntılar ve veri akışı için [docs/architecture.md](docs/architecture.md) dosyasına bakın.
