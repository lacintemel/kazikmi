# 2026 Çevrimdışı Referans Veri Raporu

> Bu belge eski CSV denemesini anlatır. Güncel uygulama Neon ilanlarını
> kullanır. Denemenin sıkıştırılmış veri çıktıları dağıtıma dahil edilmez.

## Sonuç

Sağlanan CSV'deki 50.590 satır denetlendi; sentetik ağır hasar etiketi verilen
3.311 satır çıkarıldı ve 47.279 satırlık çevrimdışı referans pazarı üretildi.
Kaynak dosya değiştirilmedi.

| Ölçüm | Değer |
|---|---:|
| Girdi satırı | 50.590 |
| Güvenli çıktı satırı | 47.279 |
| Marka / seri / paket | 74 / 536 / 3.241 |
| Referans dönemi | 2026-06 |
| Medyan tahmini fiyat | 686.000 TL |
| Yüksek / orta / düşük kaynak güveni | 31.573 / 8.093 / 7.613 |
| İlk fiyat geçmişi | 620 gösterge / 1.240 dönem kaydı |

## Veri sınırı

Bu dosyadaki `fiyat`, doğrudan gözlenmiş Haziran 2026 satış fiyatı değildir.
Sağlanan temizleme raporuna göre Haziran 2025 ilan verisinin 2026 emsalleri ve
BETAM endeksleriyle güncellenmiş tahminidir. Uygulama bu nedenle sonucu “canlı
piyasa” veya “gerçekleşmiş satış” olarak adlandırmaz ve güveni `%82` ile sınırlar.

Aşağıdaki hedef-türevli alanlar değerleme özelliği olarak kullanılmaz:

- 2025 ham/orijinal fiyatı (`fiyat_2025_orijinal`, yalnızca Araç Piyasası
  ekranındaki dönem farkı için `previous_price` adıyla saklanır)
- 2026 ağır hasarsız, alt ve üst tahminleri
- eşleşme seviyesi, emsal sayısı ve fiyat güveni
- ağır hasar oranı ve sentetik ağır hasar etiketi
- kaynak, temizleme notu ve tarih alanları

Paket, motor, boya ve değişen alanlarındaki eksikler korunur; bilinmeyen değerler
sıfır gözlem gibi sunulmaz. Kaynağın bütün satırları aynı döneme ait olduğundan
gerçek zamansal doğrulama mümkün değildir.

Piyasa grafiği bu sınıra uygun olarak yalnızca `2025` ve `2026-06` noktalarını
gösterir; aradaki ayları tahmin ederek doldurmaz. Yeni dönemli kaynak her içe
aktarıldığında `data/market_history.csv.gz` mevcut dönemleri koruyup yeni
marka/model medyanlarını ekler.

## Model deneyi

Araç grupları iki bölüme ayrıldı; aynı marka/seri/paket/yıl grubu eğitim ve
doğrulamada birlikte bulunmadı. Sabit tohumlu doğrulama 9.320 satır içerdi.

| Yöntem | MAPE | Medyan APE | ±%10 içinde | ±%20 içinde |
|---|---:|---:|---:|---:|
| Hiyerarşik medyan | %16,031 | %10,289 | %48,95 | %76,92 |
| Sızıntısız CatBoost | %10,052 | %6,845 | %65,52 | %89,32 |

CatBoost MAPE'de `%37,296` göreli iyileşme sağladı. Buna rağmen hedef fiyatın
türetilmiş olması ve zamansal test bulunmaması nedeniyle bu model ürünün ana
kararı olarak etkinleştirilmedi. Yerel MVP, seçtiği emsalleri kullanıcıya
gösteren robust medyanı kullanır; model deneyi ileride gerçek tarihli/gözlenmiş
fiyat verisi geldiğinde karşılaştırma tabanı olarak saklanır.

## Kilometre normalizasyonu

Çevrimdışı analiz yalnızca yakın kilometreli kayıtları seçmekle kalmaz. Aynı
marka/seri ve yeterli veri varsa paket, yakıt ve vites kapsamındaki log-fiyat ile
kilometre ilişkisini robust Huber regresyonuyla hesaplar; model yılı ayrıca
kontrol değişkenidir. Her emsal fiyatı hedef aracın kilometresine taşındıktan
sonra medyan ve adil fiyat aralığı üretilir. Pozitif veya aşırı eğimler uygulanmaz
ve tek bir emsaldeki düzeltme `%30` ile sınırlıdır. API yanıtı hem kaynak tahmini
fiyatı hem de kilometreye uyarlanmış fiyatı ayrı alanlarda gösterir.

## Kaynak ve kullanım notu

Sağlanan rapor, orijinal veri için Kaggle’daki “Used Car Prices Dataset Turkey” veri setini ([Mehmet Tanrıverdi](https://www.kaggle.com/mehmettanriverdi)),
2026 emsalleri için [car-market-analysis-tubitak](https://github.com/tambiyusuf/car-market-analysis-tubitak)
ve endeks için [BETAM Otomotiv Piyasası Görünümü](https://betam.bahcesehir.edu.tr/kategori/ekonomik-arastirmalar/yayinlar/otomotiv-piyasasi-gorunumu/)
kaynaklarını belirtir. Yerel MVP kullanımı dışında veri yeniden dağıtılacaksa
tüm türetilmiş kaynakların lisans ve atıf koşulları ayrıca doğrulanmalıdır.
