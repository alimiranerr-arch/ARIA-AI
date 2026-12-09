# ARIA Web — ilk arayüz temeli

Bu klasör, ARIA için ChatGPT benzeri bir sohbet kopyası olmayan, özgün görsel kimlikli ilk web yüzünü içerir.

## Yerelde çalıştırma

Depo kök dizininde Python 3 ile:

```bash
python -m aria.web_server
```

Tarayıcıda `http://127.0.0.1:8000/` adresini aç. Servis kontrolü için `http://127.0.0.1:8000/api/health` adresine git.

Alternatif olarak yalnızca statik tasarımı görmek için `web/index.html` dosyasını doğrudan açabilirsin.

## Mevcut durum

- Duyarlı tanıtım/karşılama arayüzü.
- Hareket azaltma tercihini dikkate alan CSS animasyonu.
- Başlat düğmesinde açık geliştirme-durumu bildirimi.
- Python standart kütüphanesiyle statik dosya sunucusu ve `/api/health` uç noktası.
- Health yanıtı, web katmanının çalıştığını bildirir; AI motorunun hazır olduğunu iddia etmez.
- Henüz sohbet modeli, kullanıcı hesabı, API, dosya yükleme veya kalıcı veri bağlantısı yoktur.
- Google Fonts bağlantısı çevrimdışı ortamda yerel yedek fontlara düşer.

Bu bir ilk UI ve yerel sunucu temelidir; üretim sürümü veya çalışan AI servisi değildir.