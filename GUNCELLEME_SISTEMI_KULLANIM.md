# Sizouse otomatik güncelleme sistemi

- Uygulama açıldıktan yaklaşık 5 saniye sonra GitHub'daki son kararlı Release kontrol edilir; açık kaldığı sürece 6 saatte bir yenilenir.
- Yeni sürüm bulunduğunda üst çubuktaki güncelleme simgesiyle kullanıcıya bildirilir.
- İndirme penceresinde animasyonlu neon halka ve ilerleme çubuğu gösterilir.
- İlerleme yüzdesi, indirilen/toplam MB, indirme hızı ve tahmini kalan süre canlı hesaplanır.
- Kalan süre, ölçülen indirme hızına göre saniye/dakika/saat olarak güncellenir.
- İndirilen dosya, GitHub Release SHA-256 özeti sağlıyorsa doğrulanır.
- Kurulum yalnızca PyInstaller ile oluşturulmuş Windows EXE sürümünde otomatik yapılır.

## Yeni sürüm yayınlama
1. `Derle.bat` çalıştır.
2. `dist\\Sizouse.exe` dosyasını GitHub deposunun Releases bölümünde yeni Release'e ekle.
3. Dosya adını tam olarak `Sizouse.exe` bırak.
4. Etiketi `sizouse/core.py` içindeki `APP_VERSION` değerinden büyük yap.
5. Release'i yayınla. Taslak ve ön sürüm Release'leri algılanmaz.

Bu kaynak paketi tek başına GitHub'a yayınlamaz ve Windows EXE'si üretmez. Yayınlama için kurucunun GitHub yetkisi ve Windows derleme ortamı gerekir.
