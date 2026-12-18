# Aylık fiyat endeksi

Bu ilk sürümde web ve mobil araç detaylarında ilan medyanına ek olarak yayımlanmış bir segment tahmini gösterilebilir. Emsal analizleri, fiyat geçmişi, Garaj, Radar sıralaması ve alarmlar gözlemlenen fiyatlarla çalışmaya devam eder. Tahminler yeni ilan veya gerçekleşmiş satış sayılmaz.

## Kaynak ve dönem

[BETAM otomobil raporlarında](https://betam.bahcesehir.edu.tr/kategori/ekonomik-arastirmalar/yayinlar/otomotiv-piyasasi-gorunumu/) geçen B, C, D ve E sınıflarının **aylık nominal TL** değişimleri kullanılır. İlan karması değişebildiğinden bu bir segment yaklaşımıdır. Modelin kendi fiyat değişimi farklı olabilir.

Otomatik site erişimi yoktur. Kullanım hakkı ve değerleri kontrol edilmiş oranları özel bir CSV dosyasından içe aktarın. Kaynak bağlantısı için BETAM sitesindeki rapor sayfasını kullanın. URL alanı kaynağın izlenebilmesi içindir. Program belgeyi indirmez veya oranın doğruluğunu teyit etmez. [Pilot segment listesi](../data/index_segments.csv) uygulama için yapılan başlangıç eşleştirmesidir. Kaynak raporun resmi model listesi olarak kullanılmamalıdır.

## Çalıştırma

Proje kökündeki mevcut Neon ayarlarıyla çalışır. Alembic sürümü en az `90b517b1f5da` olmalı. İlan önbelleğini güncel tutun. Yalnızca başlangıç segmentlerini kaydetmek için oran dosyası vermeden `.venv/bin/python -m scripts.market_indices --apply` kullanılabilir.

UTF-8, virgülle ayrılmış dosyanın başlığı aşağıdaki sırayı izler.

```csv
segment,period,monthly_pct,source_url,published_on
```

- `segment` alanında tek bir B, C, D veya E harfi kullanılır.
- `period` fiyatların ait olduğu ayı YYYY-MM biçiminde belirtir. Kasımda yayımlanmış ekim verisi için ekim girilir.
- `monthly_pct` yüzde puanı biçiminde yazılır. Yüzde 1,2 artış için 1.2, yüzde 0,5 düşüş için -0.5 yazılır. Aynı tanımdaki iki ardışık aylık TL seviyesi varsa oranı 100 × (yeni / önceki − 1) ile hesaplayın. En fazla altı ondalık kullanın. Yıllık, reel ve talep değişimini buraya girmeyin.
- `source_url` yayımlanan raporun HTTPS bağlantısıdır. `published_on` yayın tarihini YYYY-MM-DD biçiminde taşır. Veri ayından sonra ve bugünden ileri olmamalıdır.
- Bir segmentin aynı ayına iki satır girilemez. Kaydedilmiş bir ayla çelişen aktarım reddedilir. Kaynak düzeltmelerini ayrıca inceleyin.

```bash
.venv/bin/python -m scripts.market_indices --rates exports/oranlar.csv
.venv/bin/python -m scripts.market_indices --rates exports/oranlar.csv --apply
.venv/bin/python -m scripts.market_indices --apply --publish
```

İlk komut salt okunur önizleme yapar. İkincisi oranları ve sonuç geçmişini saklar. Üçüncüsü saklanmış tüm girdilerle yeniden hesaplayıp yayımlanan tahminlerin tamamını tek işlemde yeniler. Önce ilgili ayın tüm segmentlerini tamamlayın. Eksik bir segmentin önceki tahmini yeni yayın grubuna taşınmaz. Yeni bir ilan aktarımı yapıldığında hesabı tekrar çalıştırın. Zamanlayıcı kendiliğinden tahmin yayımlamaz.

## Hesaplama ve kontrol

1. Neon ilanları marka, seri, model yılı ve gözlem ayına göre gruplanır. En son aydaki medyan, en az üç ilan varsa başlangıç fiyatıdır. Daha yeni ama yetersiz bir ay varsa daha eski aya dönülmez.
2. Kayıtlı en yeni endeks ayı hedeflenir. Başlangıcı izleyen aydan hedefe kadar aynı segmentin aylık çarpanları bir kez uygulanır. Eksik ay, bilinmeyen segment veya daha yeni gerçek gözlem varsa tahmin üretilmez. Son tutar tam TL’ye yuvarlanır.
3. `comparison.pairs` iki ayrı gözlem ayını karşılaştırabilen grup çiftlerini sayar. `unchanged_mape_pct` ve `indexed_mape_pct` aynı örneklemde fiyatı sabit tutma ve endeksle taşımanın ortalama mutlak yüzde hatalarıdır. Sıfır çiftte hata ölçülemez. Bu geriye dönük kontrol gelecekteki doğruluğu garanti etmez. Yeni rapor döneminin oranını kullandığı için bir ileri ay tahmin testi sayılmaz.
4. `market_indices` ve `vehicle_segments` girdileri tutar. `price_adjustment_history` işlem adımlarını ve kaynakları korur. `adjusted_prices` yayımlanan sonuçlara işaret eder. İlan kaynak tablolarına yazılmaz. Gözlem ayı, medyan veya örneklem sayısı değişince eski tahmin detaydan düşer.
5. `GET /api/v1/market/insights` yanıtındaki `index_estimate` uygun sonuç yoksa veya endeks veritabanına erişilemiyorsa null olur. Kartlarda görünen son gözlem, fiyata giren gruptaki en yeni tarihtir. Tüm örneklemin aynı gün toplandığı anlamına gelmez. Mobil fiyat alarmı tarihsiz, 60 günden eski veya üçten az ilanlı fiyatları atlar.
