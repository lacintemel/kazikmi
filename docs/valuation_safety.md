# Şüpheli Fiyat ve Hasar Düzeltmesi

Bu not 30 Temmuz 2026 tarihinde doğrulanan resmî kaynakları ve ürün eşiklerinin
nasıl türetildiğini açıklar.

## Resmî dayanak

- [SEDDK 2026/11 Genelgesi](https://seddk.gov.tr/UploadContent/Documents/2026-11_Say%C4%B1l%C4%B1_Genelge.pdf),
  değer kaybı piyasa analizinde marka/özellik/model yılı, kilometre ve yıpranma,
  geçmiş hasarlar, hasarın ağırlığı ve bölgesi ile kullanılan parçaların
  niteliğinin değerlendirilmesini; onarım öncesi ve sonrası ikinci el satış
  değeri farkının esas alınmasını ister.
- [SEDDK tam/ağır hasar duyurusu](https://seddk.gov.tr/upload/Ana%20Sayfa%20g%C3%BCncel/Bas%C4%B1n%20Duyurusu%201.pdf),
  hasar tutarı rayiç değerin `%60`ını aştığında veya kritik parçalar hasar
  gördüğünde aracın ağır hasar statüsünde değerlendirilebileceğini ve tespitin
  ruhsatlı eksperce yapılması gerektiğini belirtir.
- [Ticaret Bakanlığı EİDS açıklaması](https://ticaret.gov.tr/haberler/yetkisiz-isletme-ihbar-modulu-ve-eids-yetki-dogrulamasina-iliskin-basin-aciklamasi),
  sahte/aldatıcı taşıt ilanlarını azaltmak için ilan sahibi ve yetki doğrulaması
  uygulandığını açıklar.
- [Ticaret Bakanlığı dijital dolandırıcılık uyarısı](https://ticaret.gov.tr/haberler/ticaret-bakanligi-sosyal-medya-ve-dijital-mecralardaki-dolandiricilik-girisimlerine-karsi-vatandaslari-uyariyor),
  piyasanın çok altındaki fiyatlarda temkin, güvenli ödeme ve satıcı iletişim/
  kayıt bilgilerinin doğrulanmasını önerir.

## Ürün eşikleri

Resmî kaynaklar taşıt ilanları için “piyasanın yüzde X altı şüphelidir” şeklinde
tek bir oran vermiyor. KazikMi bu nedenle aşağıdaki ürün güvenliği sezgisini
kullanır:

- Hasara göre düzeltilmiş adil değerin `%70`inden düşük ilan fiyatı
  `suspicious_low` olarak işaretlenir.
- `%70` ile adil fiyat alt sınırı arasındaki fiyat `underpriced` olarak kalır,
  ancak ilan/hasar/satıcı doğrulama uyarısı gösterilir.
- `%70` eşiği yasal bir sınır değildir. Yerel veri benchmark'ındaki `%10,3`
  medyan mutlak yüzde hata ve `%16,0` MAPE'nin yaklaşık iki katı olan `%30`
  sapmayı güvenlik tamponu olarak kullanır.

## Yerel hasar çarpanları

47.279 satırlık referans veride yalnızca hasarı bilinen ve kaynak güveni
yüksek/orta kayıtlar kullanıldı. Aynı marka, seri, paket, model yılı ve 25.000 km
dilimindeki hasarlı/hasarsız medyan fiyat oranları karşılaştırıldı.

| Seviye | Fiyat çarpanı | Yaklaşık indirim |
|---|---:|---:|
| Hasarsız | `1,000` | `%0` |
| Çok hafif | `0,980` | `%2` |
| Hafif | `0,965` | `%3,5` |
| Orta | `0,940` | `%6` |
| Ağır | `0,900` | `%10` |

Bu çarpanlar ekspertiz veya sigorta tazminatı hesabı değildir. Uygulamada hasarlı
parça, şasi, önceki hasar, orijinal/eşdeğer parça ve onarım kalitesi bulunmadığı
için sonuç yaklaşık değer olarak gösterilir. Orta/ağır hasarda kullanıcı ayrıca
bağımsız ekspertize yönlendirilir.
