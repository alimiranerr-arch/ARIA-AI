# ARIA Web — ilk arayüz temeli

Bu klasör, ARIA için ChatGPT benzeri bir sohbet kopyası olmayan, özgün görsel kimlikli ilk web yüzünü içerir.

## Yerelde görüntüleme

`web/index.html` dosyasını tarayıcıda açabilir veya depo kökünden basit bir statik sunucu çalıştırabilirsin:

```bash
python -m http.server 8000
```

Ardından `http://localhost:8000/web/` adresini aç.

## Mevcut durum

- Duyarlı tanıtım/karşılama arayüzü.
- Hareket azaltma tercihini dikkate alan CSS animasyonu.
- Başlat düğmesinde açık geliştirme-durumu bildirimi.
- Henüz sohbet modeli, kullanıcı hesabı, API, dosya yükleme veya kalıcı veri bağlantısı yoktur.
- Google Fonts bağlantısı çevrimdışı ortamda yerel yedek fontlara düşer.

Bu bir ilk UI temelidir; üretim sürümü veya çalışan AI servisi değildir.