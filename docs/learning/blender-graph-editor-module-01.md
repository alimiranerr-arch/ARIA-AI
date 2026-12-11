# ARIA Öğrenme Modülü 01 — Blender Graph Editor ve F-Curve Temelleri

**Durum:** Kaynak işlendi; Blender içinde çalıştırılarak doğrulanmadı.  
**Kaynak:** Kullanıcının sağladığı Türkçe `bpy.ops.graph.*` API açıklamaları (1.066 satır).  
**Kullanım:** Öğretim notu ve değerlendirme taslağı. Bu belge tek başına model eğitimi veya çalışan Blender entegrasyonu değildir.

## 1. Öğrenme hedefleri

ARIA bu modülün sonunda:
- Graph Editor'ün animasyon verisini F-Curve (fonksiyon eğrisi) üzerinden düzenlediğini açıklayabilmeli.
- Anahtar karelerin zaman (frame) ve değer (value) boyutlarını ayırt edebilmeli.
- Seçim, düzenleme, eğri yumuşatma, interpolasyon, ekstrapolasyon ve görünüm işlemlerini doğru gruplandırabilmeli.
- Benzer isimli işlemlerin farklarını örnekle açıklayabilmeli.
- Bir API çağrısının etkisini anlatırken seçili eğri/anahtar kare kapsamını ve olası veri değişikliğini belirtmeli.
- Kaynakta olmayan Blender sürümü, kısayol veya davranış ayrıntısını uydurmamalı; belirsizliği açıkça söylemeli.

## 2. Temel kavramlar

- **Anahtar kare (keyframe):** Belirli bir karede animasyon kanalının aldığı değeri tanımlar.
- **F-Curve:** Bir animasyon kanalının değerinin zaman içinde nasıl değiştiğini temsil eden eğri.
- **Handle (tutamaç):** Bézier anahtar karelerinin eğriye giriş/çıkış biçimini etkiler.
- **Interpolasyon:** İki anahtar kare arasındaki hareket/değer geçişinin nasıl hesaplandığı.
- **Ekstrapolasyon:** Eğrinin ilk veya son anahtar karenin ötesinde nasıl devam ettiği.
- **F-Modifier:** F-Curve'e ek davranış/işlem uygulayan değiştirici.
- **Frame / Value:** Grafikte yatay eksen zaman/kareyi, dikey eksen kanal değerini temsil eder.

## 3. Operatör aileleri

### A. Anahtar kare ekleme ve dönüştürme
Kaynakta geçen örnekler:
- `bpy.ops.graph.keyframe_insert`: belirtilen kanal kapsamına anahtar kare ekler.
- `bpy.ops.graph.click_insert`: etkin F-Curve üzerinde verilen kare/değer konumuna anahtar kare ekler.
- `bpy.ops.graph.bake_keys`: seçili anahtar kareler arasındaki karelere anahtar kare ekler.
- `bpy.ops.graph.duplicate` ve `duplicate_move`: seçili anahtar kareleri kopyalar; ikincisi kopyayı taşımayı da kapsar.
- `bpy.ops.graph.delete`: seçili anahtar kareleri kaldırır.
- `bpy.ops.graph.time_offset`: seçili anahtar karelerin zamanını kare miktarı kadar kaydırır.
- `bpy.ops.graph.mirror`: seçili anahtar kareleri seçilen ayna referansına göre yansıtır.

**Öğretim ayrımı:** Kopyalama yeni anahtar kareler oluşturur; zaman kaydırma var olan seçimi zaman ekseninde taşır. Silme veri değiştirir; görünüm komutları yalnızca ekranda neyin görüldüğünü değiştirir.

### B. Seçim ve gezinme
Kaynakta geçen örnekler:
- `select_all`: tüm anahtar karelerin seçimini değiştirir/seçer/kaldırır/tersine çevirir.
- `clickselect`, `select_box`, `select_circle`, `select_lasso`: farklı yöntemlerle anahtar kare seçer.
- `select_column`, `select_leftright`, `select_linked`, `select_more`, `select_less`: kare sütununa, zamanın tarafına, ilişkili eğrilere veya komşu seçimlere göre seçim yapar.
- `hide` ve `reveal`: eğrileri görünümde gizler veya tekrar gösterir.
- `local_view`: seçili F-Curve'leri izole eder.
- `view_all`, `view_selected`, `view_frame`: grafik görünümünü tüm anahtar karelere, seçime veya geçerli kareye göre ayarlar.
- `frame_jump`, `keyframe_jump`: imleci seçili anahtar karelerin ortasına veya önceki/sonraki anahtar kareye taşır.

**Öğretim ayrımı:** Seçim komutları hedef kümesini belirler. Düzenleme komutları çoğunlukla bu seçime uygulanır. Bu nedenle bir komutun açıklamasında “seçili” ifadesi varsa ARIA önce hangi öğelerin seçili olduğunu sorgulamalıdır.

### C. Eğri yumuşatma ve sadeleştirme
Kaynakta geçen örnekler:
- `smooth`: seçili F-Curve'lerin daha az engebeli olması için yumuşatma uygular.
- `butterworth_smooth`: genel eğri şeklini korumayı amaçlayan Butterworth tabanlı yumuşatma sunar.
- `gaussian_smooth`: Gauss filtresiyle eğriyi yumuşatır.
- `clean`: birbirine yakın aralıklı anahtar kareleri kaldırarak eğriyi sadeleştirir.
- `decimate`: eğri şeklini mümkün olduğunca koruyarak anahtar kare sayısını azaltır; kaynakta oran ve hata payı modları açıklanır.

**Öğretim ayrımı:** Yumuşatma eğrinin dalgalanmasını azaltmayı hedefler. Sadeleştirme ise anahtar kare sayısını azaltmayı hedefler. Bunlar aynı işlem değildir; her ikisi de animasyon sonucunu değiştirebilir. İşlem öncesi kopya/geri alma yaklaşımı öğretilmelidir.

### D. Geçiş, interpolasyon ve tutamaçlar
Kaynakta geçen örnekler:
- `interpolation_type`: seçili anahtar karelerden başlayan F-Curve segmentlerinin interpolasyon modunu ayarlar.
- `easing_type` ve `ease`: easing türü veya giriş/çıkış eğrisi davranışıyla ilgilidir.
- `blend_to_ease`, `blend_to_default`, `blend_to_neighbor`, `breakdown`, `match_slope`: anahtar kareleri başka bir eğri/komşu/ara konum veya eğimle harmanlama türleri sunar.
- `handle_type`: seçili anahtar karelerin tutamaç türünü ayarlar.
- `equalize_handles`: Bézier tutamaç uzunluklarını eşitleyebilir ve isteğe bağlı olarak düzleştirebilir.

**Öğretim ayrımı:** Interpolasyon, iki anahtar kare arasındaki geçişi belirler. Handle/tutamaç biçimi eğrinin geometrisini etkiler. Easing ise hareketin hızlanma/yavaşlama hissini şekillendirir. Bunlar ilişkili ama birbirinin yerine geçmeyen kavramlardır.

### E. Ekstrapolasyon ve F-Modifier
- `extrapolation_type`: kaynakta CONSTANT, LINEAR, MAKE_CYCLIC ve CLEAR_CYCLIC seçenekleri açıklanır.
- `fmodifier_add`, `fmodifier_copy`, `fmodifier_paste`, `fmodifier_delete`: F-Modifier ekleme, kopyalama, yapıştırma ve kaldırma işlemleridir.
- `driver_variables_copy`, `driver_variables_paste`, `driver_delete_invalid`: sürücü değişkenleri veya geçersiz sürücülerle ilgili işlemlerdir.

**Öğretim ayrımı:** Ekstrapolasyon, anahtar kare aralığının dışındaki davranışla ilgilidir. F-Modifier ise eğriye ilave bir davranış uygular. Driver işlemleri F-Modifier işlemleriyle karıştırılmamalıdır.

### F. Özel işlemler ve veri biçimleri
- `euler_filter`: kaynak açıklamasına göre seçili Euler dönüş F-Curve'lerindeki büyük sıçrama/ters dönme sorunlarını düzeltmeye yöneliktir.
- `sound_to_samples`: seçili kanallardaki ses dalgalarını örneklemeye dönüştürür; kaynakta dosya seçimi ve ses zarfı parametreleri listelenir.
- `keys_to_samples` ve `samples_to_keys`: anahtar kare verisi ile örneklenmiş veri arasında dönüşüm yapar.
- `snap` ve `snap_cursor_value`: anahtar kareleri belirli kare/değer referanslarına hizalama veya imleç değerini ayarlama işlemleridir.
- `push_pull`, `scale_average`, `scale_from_neighbor`, `shear`: seçili anahtar kare değerleri üzerinde farklı değer/ilişki dönüşümleri yapar.

## 4. ARIA'nın yanıt verme şablonu

Blender Graph Editor hakkında bir istek geldiğinde:
1. Kullanıcının hedefini belirle: seçim mi, zamanlama mı, eğri biçimi mi, yumuşatma mı, döngü mü?
2. İşlemin veri değiştirip değiştirmediğini açıkla.
3. Kaynakta desteklenen en uygun operatörü seç.
4. Gerekli seçim kapsamını ve parametreleri belirt.
5. Yakın alternatiflerle farkını açıkla.
6. Blender sürümü veya bağlam gerektiren bir ayrıntı kaynakta yoksa bunu belirt; doğrulamadan kesin konuşma.

## 5. Kaynak-temelli mini değerlendirme

1. `clean` ile `view_all` arasındaki temel fark nedir?
   - Beklenen: clean anahtar kareleri kaldırarak eğri verisini sadeleştirir; view_all görünüm aralığını ayarlar.
2. `smooth` ile `decimate` aynı işi mi yapar?
   - Beklenen: Hayır. Biri eğriyi yumuşatır, diğeri anahtar kare sayısını azaltarak sadeleştirir.
3. `interpolation_type` neyi ayarlar?
   - Beklenen: Seçili anahtar karelerden başlayan F-Curve segmentlerinin geçiş hesaplama modunu.
4. `extrapolation_type` içindeki MAKE_CYCLIC ve CLEAR_CYCLIC ne amaçlar?
   - Beklenen: Döngü F-Modifier'ı eklemek veya kaldırmak.
5. `duplicate_move` ile `time_offset` arasındaki fark nedir?
   - Beklenen: İlki kopya oluşturup taşır; ikincisi seçili anahtar kareleri zaman ekseninde kaydırır.
6. `select_box` ve `select_lasso` ne açıdan farklıdır?
   - Beklenen: Biri dikdörtgen bölge, diğeri çizilen kement yolu üzerinden seçim yapar.
7. `keys_to_samples` ve `samples_to_keys` hangi dönüşüm ilişkisini kurar?
   - Beklenen: Anahtar kare verisini örneklenmiş veriye ve örneklenmiş veriyi anahtar karelere dönüştürür.
8. Bir kullanıcı eğrinin uç anahtar karelerden sonra düz çizgiyle devam etmesini istiyor. Kaynakta hangi seçenek buna karşılık gelir?
   - Beklenen: `extrapolation_type` için LINEAR.
9. Bir kullanıcı yalnızca ekrandaki görünümü değiştirmek istiyor; anahtar kareleri değiştirmek istemiyor. Hangi komut aileleri daha uygundur?
   - Beklenen: view_* ve hide/reveal/local_view gibi görünüm komutları.
10. Kaynakta olmayan bir Blender sürümüne özgü parametre sorulursa ARIA ne yapmalı?
    - Beklenen: Bilmediğini belirtmeli ve sürüm dokümantasyonuyla doğrulama gerektiğini söylemeli.

## 6. Doğrulama ve güvenilirlik notları

- Bu modül, kullanıcının sağladığı Türkçe API açıklamalarının konu bazlı yeniden düzenlenmesidir; Blender'da komutlar çalıştırılarak test edilmemiştir.
- Kaynak metinde bazı terimlerin makine çevirisi izleri, yazım/parametre adı bozulmaları ve sürüm bilgisi eksikliği bulunabilir. Özellikle Python parametre adları ve enum değerleri çalıştırılabilir kod yazmadan önce resmi Blender API dokümantasyonunda, hedef Blender sürümü için kontrol edilmelidir.
- Operatörler bağlam, aktif editör, seçili nesne/eğri ve seçim durumuna bağlı olabilir. Sadece isimden hareketle her bağlamda çalışacağı varsayılmamalıdır.
- Bu dosya ARIA'nın bilgi tabanına yönelik bir öğretim notudur. Model ağırlıklarını değiştirmez ve kendi başına öğrenme/kalıcı eğitim gerçekleştirmez.
- Kaynak belgenin lisansı ve yeniden dağıtım izni ayrıca doğrulanmalıdır; bu not kaynak metnin tamamını yeniden yayımlamaz.
