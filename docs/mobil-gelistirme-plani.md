# Kazık mı? mobil geliştirme planı

18 Aralık 2026 · iOS ve Android · Expo Go

Bu inceleme katalog kalitesinden bağımsız olarak alıcının aramaya geri dönebilmesini, hedef takibini ve karar anını ele alır. Öncelik sırası, yanlış uyarı ve emek kaybı riskine göre belirlendi.

| Sıra | Akışta görülen sorun | Geliştirme | Kabul ölçütü |
| --- | --- | --- | --- |
| P0 | Fiyat hedefine ulaşılınca geçici şerit kayboluyor. Sembol tek başına kontrol ediliyor. | Cihazda bildirim kutusu, okunmamış sayısı, marka ve seri kontrolü | Fiyat aynı tarafta kaldıkça uyarı tekrarlanmaz. Eşikten geri dönüp tekrar geçtiğinde yeni kayıt oluşur. Bağlantı hatası kuralı sıfırlamaz. |
| P0 | Radar kriterleri kapanışta kayboluyor. Sonuçsuz profilden çıkış belirsiz. | Adlandırılmış aramalar ve tüm kriterleri sıfırlama | Aramayı yeniden açınca bütçe, ek tutar, profil, kategori ve filtreler geri gelir. Sonuçlar API'den yeniden istenir. |
| P1 | Alıcının ayırdığı toplam tutar ile ilan için kullanabileceği tutar karışıyor. | Masraf hesaplayıcı | Kullanıcı kendi tutarlarını girer. Geçersiz tutar Radar'a aktarılamaz. Ek bütçe iki kere eklenmez. |
| P1 | Son analize dokununca Garaj açılıyor. Kayıtlı bir analizi düzenlemek için form baştan dolduruluyor. | Doğrudan açma, kopya üzerinden düzenleme ve paylaşım önizlemesi | İlk kayıt değişmeden kalır. Paylaşım yalnızca kullanıcı eylemiyle açılır. Risk ve tahmin uyarıları özette kalır. |
| P1 | Güncel fiyat gelmeyince kayıt fiyatı da görünmüyor. Takip fiyatı açık ekranda eski kalabiliyor. | İlk kayıt tutarı, yenileme ve fiyat detayı | Bağlantı hatasında ilk kayıt açıkça etiketlenir. Güncel fiyat varsayılmaz. |
| P2 | Kayıtlar cihazla sınırlı. Geri yükleme ve erişilebilirlik saha testleri eksik. | İsteğe bağlı hesap, şifreli yedekleme ve cihazlar arası uzlaştırma tasarımı. VoiceOver ve TalkBack ile seçim, büyük yazı ve klavye testi | Hesapsız kullanım korunur. Silme ve geri yükleme çakışmaları kayıp yaratmaz. Ekran okuyucu ile ana akış tamamlanır. |

İlk sürüm kapsamı P0 ve P1. Sonraki sürümde arka plan bildirimi, ana ekran widget'ları ve satın alma denemeleri ayrı kabul testleriyle ele alınacak. Veri kaynağı Neon olarak kalacak.
