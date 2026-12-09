# WinFlux — Gelişmiş Windows 11/10 Pencere Yönetim Aracı

**WinFlux**, Windows 10 ve Windows 11 için **WindowTop Pro** ve **DeskPins** özelliklerini tek bir ultra hafif, donanım hızlandırmalı ve açık kaynaklı araçta birleştiren gelişmiş pencere yöneticisidir.


<img width="860" height="500" alt="winflux" src="https://github.com/user-attachments/assets/0076dcc3-ed4c-41d0-a2c2-8e8a859cd3be" />

Doğrudan yerel Win32 API çağrıları (`user32.dll`, `dwmapi.dll`, `magnification.dll`, `kernel32.dll`) ve hafif `PySide6` arayüz katmanı ile çalışır.

---

## Özellikler

1. **Pencere Üstü Yüzen Kontrol Çubuğu (Floating Toolbar)**
   - Fare imleci aktif pencerenin üst orta kenarına yaklaştığında (veya `Ctrl + Alt + Space` kısayoluyla) yarı şeffaf modern kontrol kapsülü yumuşakça belirir, uzaklaşınca gizlenir.
2. **Her Zaman Üstte (Always on Top) & DeskPins İğne Modu**
   - `Ctrl + Alt + T` veya araç çubuğu ile aktif pencereyi en üste sabitler (`HWND_TOPMOST`).
   - Tepsi menüsünden **İğne Modu** seçildiğinde imleç kırmızı raptiyeye dönüşür; tıklanan ilk pencereyi sabitler ve sağ üst köşesinde tıklanabilir kırmızı pin rozeti gösterir.
3. **Pencere Şeffaflığı (Opacity Control)**
   - `Ctrl + Alt + Yukarı / Aşağı Ok` veya kontrol çubuğundaki kaydırıcı ile opaklığı **%15 – %100** arasında anlık ayarlar (`SetLayeredWindowAttributes`).
4. **Tıklama Geçirgenliği (Click-Through / Ghost Mode)**
   - `Ctrl + Alt + G` aktif pencereyi yarı şeffaf yapıp tüm fare tıklamalarını altındaki pencereye geçirir (`WS_EX_TRANSPARENT`).
   - Pencerenin üst kenarında tıklanabilir **"Hayalet Moddan Çık"** rozeti görünür.
5. **Canlı Pencere Küçültme (Shrink / Picture-in-Picture)**
   - `Ctrl + Alt + P` ile herhangi bir pencereyi Windows **DWM Thumbnail API** (`DwmRegisterThumbnail`) kullanarak canlı akan, sürüklenebilir ve boyutlandırılabilir minik bir PiP penceresine dönüştürür; üzerine tıklandığında orijinal pencereyi geri getirir.
6. **Karanlık Mod Zorlama (Force Dark Mode / Smart Color Invert)**
   - `Ctrl + Alt + D` ile karanlık tema desteği olmayan beyaz pencerelere Windows **Magnification API** (`MagSetColorEffect`) üzerinden renk tonlarını koruyan akıllı karanlık mod filtresi uygular.
7. **Pencere Yerleşim Izgarası (Snap / Grid) & Otomatik Uygulama Kuralları**
   - Kısayollarla veya araç çubuğu menüsünden sol/sağ yarı, 4 köşe, 3'lü dikey sütun veya ekran ortası yerleşimi (`SetWindowPos`).
   - `config.json` / Ayarlar penceresi üzerinden `.exe` bazlı otomatik kurallar (örn. `vlc.exe` açıldığında otomatik Always on Top + %90 opaklık).
8. **Odak Çerçevesi (Active Window Border Highlight)**
   - İsteğe bağlı olarak aktif pencerenin etrafında özelleştirilebilir renk ve kalınlıkta kenarlık vurgusu.
9. **Güvenli Sistem Tepsisi & Tek Tıkla Reset**
   - UAC / yönetici izni gerektiren sistem pencerelerinde çökme yaşanmaması için tüm Win32 çağrıları güvenli hata yakalama ile korunmuştur.
   - Sistem tepsisinde sabitlenmiş, hayalet moddaki, PiP ve karanlık mod pencerelerinin canlı listesi ile **Tümünü Sıfırla (Reset All)** butonu yer alır.

---

## Kısayollar

| Kısayol | İşlev |
| --- | --- |
| `Ctrl + Alt + T` | Her Zaman Üstte (Always on Top) aç/kapat |
| `Ctrl + Alt + ↑ / ↓` | Opaklık artır / azalt (%15 – %100) |
| `Ctrl + Alt + G` | Hayalet Mod (Click-Through) aç/kapat |
| `Ctrl + Alt + P` | Canlı PiP Küçültme (DWM Thumbnail) |
| `Ctrl + Alt + D` | Karanlık Mod Zorla (Smart Dark Mode) |
| `Ctrl + Alt + Space` | Yüzen kontrol çubuğunu göster/gizle |
| `Ctrl + Alt + ← / →` | Sol / Sağ yarıya yasla |
| `Ctrl + Alt + Numpad 7/9/1/3` | 4 köşeye yerleştir |
| `Ctrl + Alt + Numpad 4/5/6` | 3'lü dikey sütunlara yerleştir |
| `Ctrl + Alt + C` | Ekranın tam ortasına yerleştir |

---

## Proje Mimarisi

```text
├── assets/
│   ├── generate_icons.py       # Çok çözünürlüklü app.ico üreticisi
│   └── app.ico                 # Uygulama ikonu
├── src/
│   ├── core/                   # config.json, pencere durum takibi, global hotkey, kural motoru
│   ├── win32_api/              # Güvenli user32, dwmapi (DWM Thumbnail) ve magnification API sarmalayıcıları
│   ├── features/               # AlwaysOnTop, Opacity, ClickThrough, PiP, DarkMode, SnapGrid, FocusBorder
│   └── ui/                     # Yüzen kontrol çubuğu, pin/hayalet rozetleri, sistem tepsisi, ayarlar penceresi
├── main.py                     # Uygulama giriş noktası
├── build.py                    # Tek dosya .exe üreten PyInstaller betiği
└── requirements.txt
```

---

## Kurulum ve Çalıştırma

```powershell
pip install -r requirements.txt
python main.py
```

## Tek Dosya `.EXE` Derleme

```powershell
python build.py
```

Derleme tamamlandığında konsolsuz, tek dosya halinde çalışan çalıştırılabilir dosya `dist/WinFlux.exe` konumunda oluşturulur.
