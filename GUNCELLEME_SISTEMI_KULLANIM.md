# Sizouse otomatik güncelleme sistemi

Bu kaynak pakette GitHub Releases tabanlı güncelleme kontrolü zaten uygulamaya entegredir.

## Kullanıcı tarafı
- Uygulama açıldıktan yaklaşık 5 saniye sonra GitHub'daki en son kararlı Release kontrol edilir.
- Uygulama açık kaldığı sürece 6 saatte bir tekrar kontrol edilir.
- Kurulu sürümden yeni ve `Sizouse.exe` adlı dosyası bulunan bir Release algılanırsa ekranda güncelleme penceresi açılır.
- Kullanıcı **Şimdi güncelle** derse dosya indirilir; GitHub API digest alanı `sha256:` içeriyorsa SHA-256 doğrulanır.
- İndirme tamamlanınca Windows yardımcı PowerShell işlemi dosyayı değiştirmeyi ve programı yeniden başlatmayı dener.
- Kullanıcı **Daha sonra** diyerek kurulumu erteleyebilir.

## Yeni sürüm yayınlama
1. `Derle.bat` çalıştır.
2. `dist\Sizouse.exe` dosyasını GitHub deposunun Releases bölümünde yeni bir Release'e ekle.
3. Dosya adını tam olarak `Sizouse.exe` bırak.
4. Etiketi mevcut `APP_VERSION` değerinden büyük yap. Sürüm şu an `sizouse/core.py` içinde tanımlı.
5. Release'i yayınla. Taslak (draft) veya ön sürüm (prerelease) algılanmaz.

Örnek: Uygulama `1.20.5` ise yeni Release etiketi `v1.20.6` olabilir.

## Önemli
- Bu ZIP kaynak projedir; Windows EXE'si bu ortamda derlenip gerçek Windows'ta test edilmedi.
- Geliştirme ortamında Python ile çalıştırırken otomatik EXE güncellemesi başlamaz; otomatik kurulum yalnızca PyInstaller ile oluşturulmuş EXE'de çalışır.
- Yönetim panelinde ayrı bir "Güncelleme Merkezi" yayınlama arayüzü bu kaynakta henüz yoktur. `publish_release_with_gh` fonksiyonu kurucunun Windows makinesindeki GitHub CLI oturumunu doğrulayan yardımcıdır; arayüze bağlanması ayrıca gerekir.


## Uygulama içi güncelleme göstergesi
- Yeni kararlı GitHub Release bulunduğunda üst çubukta megafonun solunda yeşil indirme simgesi görünür.
- Güncel sürüm varsa simge gizli kalır; simgeye tıklanınca sürüm notları ve güncelleme seçeneği açılır.
- İndirme sırasında yüzde ve indirilen MB miktarı gösterilir.
- İndirme tamamlandığında kurulum için kullanıcıdan ayrıca onay istenir.
- Kurucu hesabında (yerel `admin` hesabı / sizouse kurucu oturumu) Yönetim > Güncelleme Merkezi sekmesiyle Release kontrolü ve yayınlama yapılır.
