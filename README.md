# KentNabız

**Canlı uygulama:** https://kentnabiz.streamlit.app (demo girişi: `admin` / `kentnabiz2026`)

Belediye şikayetlerini analiz eden ve **kapatılan bir sorunun gerçekten çözülüp çözülmediğini** ölçen web uygulaması.

Belediyeler başarıyı kapatılan şikayet oranıyla ölçer. KentNabız, kapatılan bir şikayetten sonraki 30 gün içinde aynı
yerde benzer bir şikayet açılıp açılmadığına bakar ve her kategori için iyileşme oranı hesaplar.

![Genel Bakış ekranı](gorseller/genel-bakis.png)

![Eşleşme inceleme kartları](gorseller/eslesme-inceleme.png)

![Akıllı Yönlendirme ekranı](gorseller/akilli-yonlendirme.png)

## Özellikler
- **Genel bakış:** kapatılan şikayetlerin ne kadarının geri geldiği, öncelikli mahalle ve kategoriler
- **Zaman ve trend:** çözüm oranı, çözüm süresi, gün ve saat yoğunluğu, aylık trend
- **Tekrar ve iyileşme:** geri gelen sorunlar, bölge ve kategori bazında iyileşme oranı, tekrar haritası (konum varsa), indirilebilir rapor
- **Eşleşme inceleme:** seçilen tekrar, önceki şikayetle yan yana açılır; aradaki gün, uzaklık ve metin benzerliği görünür
- **Etki hesabı:** geri dönüşler azalırsa yılda kaç müdahale ve kişi-saat kazanılacağını, kullanıcının varsayımıyla hesaplar
- **Mevsimsellik ve hazırlık:** yoğun aylar, hazırlık ayı ve geçmiş aylarda sınanmış gelecek ay göstergesi
- **Akıllı yönlendirme:** yazılan şikayetin kategorisini ve ilgili birimini önerir, daha önce kapatılmış benzer kayıtları gösterir; tek tıkla denenen örnek şikayetler vardır
- **Veri yükleme:** CSV veya Excel, otomatik sütun eşleme, kişisel veri maskeleme

## Sonuçlar (Baton Rouge açık verisi, 22.767 şikayet)
| Ölçüt | Sonuç |
| --- | --- |
| İyileşme oranı | %91,7 (20.920 kapatmanın 1.744'ünde sorun geri geldi) |
| Tekrar şikayet | 2.049 (bir kapatmaya birden fazla tekrar bağlanabilir) |
| Tekrar tespitinde kesinlik / duyarlılık | yaklaşık %88 / %84 |
| Kategori tahmininde doğruluk (görülmemiş 4.554 kayıt) | %96,1 (hep en sık kategori: %22,7) |
| Gelecek ay göstergesinin ortalama sapması | %31,7 (basit yöntem: %34,7) |

Ölçümün nasıl yapıldığı ve sınırları aşağıda.

## Klasör yapısı
| Dosya | Görevi |
| --- | --- |
| `app.py` | Streamlit arayüzü |
| `src/analytics.py` | Tekrar tespiti, iyileşme oranı, mevsimsellik ve hazırlık hesapları |
| `src/siniflandirma.py` | Metinden kategori tahmini, birim önerisi, benzer şikayetler |
| `adapt_real_data.py` | Belediye dosyasını uygulama biçimine çevirir, kişisel veriyi maskeler |
| `generate_data.py` | Sentetik Türkçe veri üretir |
| `indir_baton_rouge.py` | Açık test verisini indirir |
| `tests/` | Otomatik testler |

## Çalıştırma
Windows'ta `baslat.bat` dosyasına çift tıklayın; Python 3.11 veya üstü gerekir. Diğer sistemlerde:

    pip install -r requirements.txt
    python generate_data.py
    streamlit run app.py

Demo girişi: `admin` / `kentnabiz2026`. Yayında `KENTNABIZ_KULLANICI` ve `KENTNABIZ_SIFRE`
ortam değişkenlerini (Streamlit Cloud'da "Secrets", kök düzey anahtarlar) kendiniz belirleyin.

## Yayınlama (Streamlit Community Cloud)
1. Depoyu GitHub'a yükleyin ve share.streamlit.io adresinde GitHub hesabınızla oturum açın.
2. Yeni uygulama oluşturun: depoyu seçin, ana dosya olarak `app.py` yazın.
3. Gelişmiş ayarlarda Python 3.13 seçin. Herkesin demo hesabıyla girmesini istemiyorsanız "Secrets" alanına
   `KENTNABIZ_KULLANICI` ile `KENTNABIZ_SIFRE` ekleyin.

Yayındayken yüklenen veri diske yazılmaz, yalnızca yükleyen ziyaretçinin oturumunda kalır. Başka bir sunucuda
aynı davranış için `KENTNABIZ_YAYIN=1` ortam değişkenini tanımlayın. Yayına yalnızca sentetik veya açık veri yükleyin.

## Gerçek veriyle test
    python adapt_real_data.py sikayetler.xlsx -o data/gercek_veri.csv
Çıkan dosyayı uygulamadaki "Veri Yükleme" sekmesinden yükleyin (ham Excel de doğrudan yüklenebilir).

- Açılış tarihi olmayan veride trend ve tekrar analizi yapılamaz. İyileşme için kapanış tarihi de gerekir.
- İsim/telefon sütunları atılır, metindeki telefon/e-posta/kimlik maskelenir. Metinde geçen her ismi ve açık adresi
  otomatik yakalamak mümkün değildir; paylaşmadan önce gözle kontrol edin.
- Gerçek veriyi GitHub'a göndermeyin (`.gitignore` `data/` altını korur).

Açık veri örneği: `python indir_baton_rouge.py` (Windows'ta `gercek_veri_indir.bat`), Baton Rouge 311 verisinden
(Public Domain) 5 yıllık bir örnek indirir. Çıkan `data/baton_rouge_ham.csv` doğrudan uygulamaya yüklenebilir.

## Yöntem
- Metinden adres çıkarılır, küçük bir eş anlamlı sözlüğü uygulanır.
- Kelime (1-2) ve harf (3-5) n-gram TF-IDF kosinüs benzerliklerinin ortalaması alınır.
- Tekrar: aynı kategori, aynı yer, kapanıştan sonraki N gün içinde, benzerlik >= eşik. "Aynı yer": koordinat varsa
  aynı sokakta en fazla 100 m (farklı sokakta en fazla 30 m, köşe başı); koordinat yoksa aynı mahalle ve (varsa) aynı sokak.
- İyileşme oranı = 1 - tekrarlayan / izleme penceresi dolmuş çözüm.
- Etki hesabı: yıllık geri gelen çözüm x azalma yüzdesi x müdahale başına kişi-saat (varsayılan 2). Tahmin değil, varsayıma
  dayalı hesaptır.

- Mevsimsellik: her ay, o yılın ortalama ayına oranlanır. Bir ay ancak ortalama oranı >= 1,25 ise ve yılların en az
  %75'inde artış tekrarlanıyorsa "mevsimsel" sayılır; en az 3 tam yıl gerekir.
- Hazırlık planı: son ay ile mevsim ayarlı göstergenin (son 3 ayın düzeyi x hedef ayın mevsim oranı) ortalaması.
  Geçmiş aylarda sınanan sapması ekranda gösterilir.

- Kategori önerisi: TF-IDF ve lojistik regresyon. Eski %80 kayıtla öğrenir, en yeni %20 kayıtla sınanır. Güven %60'ın
  altındaysa kullanıcı uyarılır. Birimler `src/siniflandirma.py` içindeki `BIRIMLER` tablosundan değiştirilebilir.

## Kullanım
1. Giriş yapın; uygulama sentetik Türkçe veriyle açılır.
2. **Akıllı Yönlendirme** sekmesinde bir şikayet yazın, öneriyi onaylayıp kaydı açın.
3. **Veri Yükleme** sekmesinden belediyenin CSV veya Excel dosyasını yükleyin.
4. **Genel Bakış** ve **Tekrarlayan Sorunlar** sekmelerinde geri gelen sorunları inceleyin.
5. **Mevsim ve Hazırlık** sekmesinde yoğun ayları ve gelecek ay göstergesini görün.

## Yol haritası
- Gerçek Türkçe belediye şikayetleriyle modeli eğitmek ve başarıyı yeniden ölçmek
- Veritabanı, kullanıcı rolleri ve mevcut belediye sistemleriyle bağlantı
- Hava durumu ve bayram gibi etkenleri analize eklemek

## Sınırlar
- Kategori modeli yalnızca yüklü veride bulunan kategorileri ve dili tanır. Sentetik Türkçe veride %100 çıkan doğruluk,
  cümleler şablonla üretildiği için başarı kanıtı değildir.
- TF-IDF anlamı bilmez; sözlükte olmayan eş anlamlıları kaçırabilir.
- Sentetik veride ölçülen kesinlik yaklaşık %81-84, duyarlılık %96-98. Varsayılan eşik aynı tür veride seçildiği
  ve ifadeler elle yazıldığı için bu değerler iyimserdir. Gerçek veride eşiği yeniden ayarlayın.
- Baton Rouge verisinde 310 aday çift okunarak (150 bulunan, 160 bulunmayan) varsayılan ayarda kesinlik yaklaşık %88
  (%95 aralık %83-92), duyarlılık yaklaşık %84 (%81-87) tahmin edildi. Duyarlılık yalnızca aynı kategoride, aynı sokakta
  300 m içinde ve 30 gün içinde açılan kayıtlar arasındadır. Etiketleri yapay zekâ asistanı verdi ve metin eşiği bu örneğe
  bakılarak seçildi; değerler bir miktar iyimser olabilir. Metinler İngilizcedir, Türkçe başarısını göstermez.
- Veri tek bir CSV dosyasında tutulur; aynı anda çok kullanıcılı kayıt için veritabanı gerekir.

## Test
    pip install pytest
    python -m pytest -q
