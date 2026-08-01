# Şüpheli Fiyat ve Hasar Düzeltmesi

Bu not 1 Ağustos 2026 tarihinde doğrulanan resmî kaynakları ve ürün eşiklerinin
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
- [SBM Sigortam360 web sorgulama açıklaması](https://mkt.sbm.org.tr/tr/web-sorgulama),
  hasar sorgusunda kaza tarihi, kaza nedeni, ağır hasar durumu, hasar tutarı ve
  varsa eksper raporu bilgilerinin ayrı alanlar olduğunu belirtir.
- [e-Devlet SBM Trafik Poliçe ve Hasar Bilgileri Sorgulama](https://www.turkiye.gov.tr/sbm-trafik-police-sorgulama),
  kullanıcının resmi hasar kaydını doğrulayabileceği hizmettir.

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

## Tramer tutarı etkisi

Tramer/hasar tutarı onarım veya sigorta kaydıdır; doğrudan ikinci el değer kaybı
değildir. Kaza tarihi, onarım kapsamı ve enflasyon bilinmeden tutarın tamamını
araç fiyatından düşmek yanlış olur. KazikMi bu nedenle ilan fiyatını değil,
emsallerden çıkan hasarsız referans değerini kullanır:

- Kayıt yoksa ek etki uygulanmaz.
- Kayıt var, tutar bilinmiyorsa `%1` sınırlı belirsizlik etkisi uygulanır.
- Tutar biliniyorsa ham etki `0,5% + 0,20 × (tutar / hasarsız emsal değeri)`
  olarak hesaplanır ve en fazla `%5` olabilir.
- Ağır hasar seçiliyse Tramer ayrıca düşülmez; `%12` ağır hasar etkisinin içinde
  değerlendirilir.
- Seçilmiş kaporta parçaları varsa Tramer ile örtüşebilecek bölüm için kredi
  uygulanır; aynı hasar iki kez fiyat düşürmez.
- Kaporta, ağır hasar ve Tramer dahil toplam kondisyon etkisi en fazla `%30`
  olacak şekilde sınırlandırılır.

Tramer kaydı güven skorunu tutar biliniyorsa 2, bilinmiyorsa 5 puan azaltır ve
sonuçta SBM/eksper doğrulama uyarısı üretir. Bunlar resmi değer kaybı tarifesi
değil, belirsizliği görünür kılan konservatif MVP katsayılarıdır.
