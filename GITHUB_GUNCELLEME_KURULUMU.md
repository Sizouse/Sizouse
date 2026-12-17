# Sizouse GitHub otomatik güncelleme

Bu proje güncellemeleri `https://github.com/sizouse/Sizouse` adresindeki **GitHub Releases** bölümünden kontrol eder.

## GitHub tarafında bir defa yapılacaklar
1. `sizouse` GitHub hesabında `Sizouse` adında **Public** bir repository oluştur.
2. Bu proje kaynaklarını repository'ye yükle.
3. Windows üzerinde `Derle.bat` dosyasını çalıştır.
4. Derleme tamamlanınca `dist/Sizouse.exe` dosyasını GitHub > Releases > Draft a new release bölümüne yükle.
5. İlk sürüm etiketi `v1.20.4` olsun. Release'i yayınla (Publish release).

## Sonraki sürümler
1. `sizouse/core.py` içindeki `APP_VERSION` değerini artır (ör. `1.20.5`).
2. `Derle.bat` çalıştır.
3. `dist/Sizouse.exe` dosyasını yeni GitHub Release'e yükle. Tag ile sürüm aynı olmalı (ör. `v1.20.5`).
4. Release notlarına yenilikleri yaz.

Program açıldığında GitHub'daki en son kararlı sürümü kontrol eder. Yeni sürüm varsa kullanıcıya bildirim gösterir. Kullanıcı onaylarsa EXE indirilir; GitHub'ın SHA-256 özeti mevcutsa kontrol edilir. Ardından Windows UAC izni istenir, program kapatılır, yeni EXE yerleştirilir ve tekrar başlatılır.

**Önemli:** Otomatik güncelleme için Release varlığı tam olarak `Sizouse.exe` adını taşımalıdır. `SizouseKurulum.exe` kurulum dosyasıdır; uygulama güncelleme dosyası değildir. Repository Public olmalıdır; bu sürümde özel repository kimlik doğrulaması yoktur.
