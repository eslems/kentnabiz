"""Sentetik belediye şikayet verisi üretir.

Kullanım:  python generate_data.py
Çıktılar:  data/belediye_sentetik_veri.csv   (uygulamanın okuduğu veri)
           data/tekrar_etiketleri.csv        (hangi kayıt hangisinin tekrarı: doğruluk ölçümü için)
"""
from pathlib import Path

import numpy as np
import pandas as pd

KLASOR = Path(__file__).parent / "data"
BASLANGIC = pd.Timestamp("2025-01-01")
BITIS = pd.Timestamp("2026-12-20 18:00")

MAHALLELER = ["Cumhuriyet", "Atatürk", "Yenimahalle", "Fatih", "Bahçelievler", "İstasyon", "Zafer", "Kurtuluş"]
SOKAKLAR = ["Gül", "Lale", "Papatya", "Menekşe", "Çınar", "Defne", "Zeytin", "Kardeşler", "Barış",
            "Huzur", "Okul", "Pazar", "Değirmen", "Çeşme", "Yıldız", "Güneş", "Akasya", "Mimar Sinan"]

# kategori: (ortalama çözüm saati, tekrar olasılığı, mevsim ayları, sorunlar -> ifadeler)
KATALOG = {
    "Yol ve Kaldırım": (120, 0.28, [2, 3, 4], [
        ["yolda büyük bir çukur oluştu, araçlar zarar görüyor", "asfaltta derin delik var, lastiğim patladı",
         "yol çöktü, çukur yüzünden araba geçemiyor"],
        ["kaldırım taşları kırılmış, yürümek çok zor", "kaldırımdaki parkeler sökülmüş, yaşlılar takılıp düşüyor",
         "bozuk kaldırım yüzünden bebek arabası geçmiyor"],
    ]),
    "Temizlik ve Çöp": (30, 0.32, [6, 7, 8], [
        ["çöpler günlerdir toplanmıyor, koku yapıyor", "atık konteyneri taştı, kimse almıyor",
         "çöp kamyonu gelmedi, etraf çok pis kokuyor"],
        ["kaldırıma moloz dökülmüş, kaldırılmasını istiyoruz", "inşaat artığı yığılmış duruyor",
         "boş arsaya hafriyat ve moloz atılmış"],
    ]),
    "Su ve Kanalizasyon": (20, 0.22, [1, 11, 12], [
        ["ana borudan su kaçağı var, sular boşa akıyor", "şebeke borusu patlamış, yola su fışkırıyor",
         "boru sızdırıyor, sürekli su akıyor"],
        ["rögar tıkandı, yağmurda sokağı su basıyor", "mazgal dolu olduğu için su birikiyor",
         "kanalizasyon taştı, kötü koku ve pis su var"],
    ]),
    "Aydınlatma": (48, 0.18, [10, 11, 12, 1], [
        ["sokak lambası yanmıyor, gece zifiri karanlık", "aydınlatma direği bozuk, akşamları hiç ışık yok",
         "sokak lambaları sönük, karanlıkta yürümeye korkuyoruz"],
    ]),
    "Park ve Bahçe": (96, 0.15, [4, 5, 6], [
        ["parktaki salıncak kırık, çocuklar için tehlikeli", "çocuk parkında oyun aletleri bozulmuş",
         "parkta kaydırak çatlamış, çocuklar yaralanabilir"],
        ["ağaç dalları elektrik tellerine değiyor, budanmalı", "uzayan dallar pencereye giriyor, budama istiyoruz",
         "ağaç budanmadığı için dallar yola sarkıyor"],
    ]),
    "Başıboş Hayvan": (36, 0.24, [3, 4, 9], [
        ["başıboş köpekler sürü halinde dolaşıyor, korkuyoruz", "sahipsiz köpek sürüsü çocukları kovalıyor",
         "sokakta saldırgan köpekler var, geçemiyoruz"],
    ]),
}
GIRIS = ["", "", "Merhaba, ", "Günlerdir ", "Yetkililerin dikkatine: ", "Lütfen ilgilenin, "]
SON = ["", "", " Acil çözüm bekliyoruz.", " Gereğini arz ederim.", " Teşekkürler."]


def metin_yaz(rng, mahalle, sokak, ifade):
    adres = rng.choice([f"{mahalle} Mahallesi {sokak} Sokak'ta ", f"{sokak} Sokak üzerinde "])
    return f"{rng.choice(GIRIS)}{adres}{ifade}.{rng.choice(SON)}"


def uret(n_temel=1600, tohum=42):
    rng = np.random.default_rng(tohum)
    gunler = pd.date_range(BASLANGIC, BITIS, freq="D")
    kategoriler = list(KATALOG)
    saat_agirlik = np.array([1, 1, 1, 1, 1, 2, 4, 8, 12, 14, 12, 10, 9, 9, 9, 8, 8, 9, 8, 7, 5, 4, 3, 2], float)
    saat_agirlik /= saat_agirlik.sum()
    gun_agirlik = np.where(gunler.day_of_week == 0, 1.5, np.where(gunler.day_of_week >= 5, 0.6, 1.0))

    def kayit(acilis, mahalle, sokak, kategori, sorun, onceki=None):
        ort = KATALOG[kategori][0]
        sure = max(1.0, rng.gamma(2.0, ort / 2.0))
        kapanis = acilis + pd.Timedelta(hours=float(sure))
        if kapanis > BITIS or rng.random() < 0.04:
            kapanis = pd.NaT
        durum = "Çözüldü" if pd.notna(kapanis) else rng.choice(["Açık", "İşlemde"])
        return {"Acilis_Tarihi": acilis, "Kapanis_Tarihi": kapanis, "Mahalle": mahalle, "Kategori": kategori,
                "Sikayet_Metni": metin_yaz(rng, mahalle, sokak, rng.choice(KATALOG[kategori][3][sorun])),
                "Durum": durum, "Kaynak": rng.choice(["Çağrı Merkezi", "Web", "Mobil", "Yüz Yüze"]),
                "_sokak": sokak, "_sorun": sorun, "_onceki": onceki}

    def saat_ekle(gun):
        return gun + pd.Timedelta(hours=int(rng.choice(24, p=saat_agirlik)), minutes=int(rng.integers(60)))

    kayitlar = []
    for _ in range(n_temel):
        gun = gunler[rng.choice(len(gunler), p=gun_agirlik / gun_agirlik.sum())]
        agirlik = np.array([2.2 if gun.month in KATALOG[k][2] else 1.0 for k in kategoriler])
        kategori = str(rng.choice(kategoriler, p=agirlik / agirlik.sum()))
        sorun = int(rng.integers(len(KATALOG[kategori][3])))
        acilis = min(saat_ekle(gun), BITIS)
        kayitlar.append(kayit(acilis, str(rng.choice(MAHALLELER)), str(rng.choice(SOKAKLAR)), kategori, sorun))

    i = 0
    while i < len(kayitlar):  # çözülen kayıtların bir kısmı tekrar eder
        k = kayitlar[i]
        if pd.notna(k["Kapanis_Tarihi"]) and rng.random() < KATALOG[k["Kategori"]][1]:
            gun = (k["Kapanis_Tarihi"] + pd.Timedelta(days=int(rng.integers(2, 29)))).normalize()
            acilis = saat_ekle(gun)
            if acilis <= BITIS:
                kayitlar.append(kayit(acilis, k["Mahalle"], k["_sokak"], k["Kategori"], k["_sorun"], onceki=i))
        i += 1

    sirali = sorted(range(len(kayitlar)), key=lambda j: kayitlar[j]["Acilis_Tarihi"])
    numara = {j: f"GRV-{n + 1:05d}" for n, j in enumerate(sirali)}
    df = pd.DataFrame([{"Gorev_No": numara[j], **kayitlar[j]} for j in sirali])
    etiket = pd.DataFrame([{"Gorev_No": numara[j], "Onceki_Gorev_No": numara[kayitlar[j]["_onceki"]]}
                           for j in sirali if kayitlar[j]["_onceki"] is not None])
    return df.drop(columns=["_sokak", "_sorun", "_onceki"]), etiket


def kaydet():
    KLASOR.mkdir(exist_ok=True)
    df, etiket = uret()
    df.to_csv(KLASOR / "belediye_sentetik_veri.csv", index=False, encoding="utf-8-sig", date_format="%Y-%m-%d %H:%M")
    etiket.to_csv(KLASOR / "tekrar_etiketleri.csv", index=False, encoding="utf-8-sig")
    return len(df), len(etiket)


if __name__ == "__main__":
    n, t = kaydet()
    print(f"{n} kayıt üretildi ({t} tanesi bilinçli tekrar) -> {KLASOR}")
