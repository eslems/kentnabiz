"""OCR/RegEx çıktısını (Excel/CSV) KentNabız şemasına dönüştürür ve anonimleştirir.

Kullanım:  python adapt_real_data.py sikayetler.xlsx -o data/gercek_veri.csv
"""
import argparse
import re

import numpy as np
import pandas as pd

from src.analytics import SOKAK_AYRAC, SUTUNLAR, VeriHatasi, dosya_oku, kucult

ESLESME = {  # hedef sütun -> kaynak dosyada olabilecek adlar (gerekirse ekleyin)
    "Gorev_No": ["gorev no", "görev no", "kayıt no", "sıra no", "talep no", "service request id", "id"],
    "Acilis_Tarihi": ["acilis tarihi", "açılış tarihi", "tarih", "başvuru tarihi", "kayıt tarihi", "createdate", "create date"],
    "Kapanis_Tarihi": ["kapanis tarihi", "kapanış tarihi", "çözüm tarihi", "sonuç tarihi", "closeddate", "close date"],
    "Mahalle": ["mahalle"],
    "Kategori": ["kategori", "konu", "typename", "type"],
    "Sikayet_Metni": ["sikayet metni", "şikayet metni", "açıklama", "aciklama", "şikayet", "talep", "comments"],
    "Durum": ["durum", "statusdesc", "status"],
    "Enlem": ["latitude", "lat"],
    "Boylam": ["longitude", "lon", "lng"],
    "Kaynak": ["kaynak"],
}
# Baton Rouge 311 açık verisi (İngilizce) -> uygulamadaki karşılıkları
KATEGORI_CEVIRI = {
    "POTHOLE": "Yol Çukuru",
    "STREET LIGHT OUTAGE OR DAMAGE": "Sokak Aydınlatması",
    "CAVE-IN/SINK HOLE (SEWER OR DRAINAGE RELATED)": "Çökme ve Obruk",
    "ROADSIDE DRAINAGE ISSUE": "Yol Kenarı Drenajı",
    "REQUEST REMOVAL/TRIMMING OF TREE": "Ağaç Budama",
    "REQUEST FOR MOWING": "Ot Biçme",
    "MISSED GARBAGE SERVICE DAY (GENERAL PICK-UP)": "Alınmayan Çöp",
}
DURUM_CEVIRI = {"CLOSED": "Çözüldü", "OPEN": "Açık", "IN PROGRESS": "İşlemde"}
BOLGE_ADIM = 0.02  # derece; yaklaşık 2 km'lik kareler
AD_SUTUNLARI = ["isim", "ad", "ad soyad", "adı soyadı", "talep eden", "vatandaş"]
ANAHTAR = {
    "Yol ve Kaldırım": ["çukur", "asfalt", "kaldırım", "parke", "yol çök"],
    "Temizlik ve Çöp": ["çöp", "atık", "konteyner", "moloz", "temizli"],
    "Su ve Kanalizasyon": ["su kaç", "boru", "rögar", "mazgal", "kanalizasyon", "su bas"],
    "Aydınlatma": ["lamba", "aydınlat", "karanlık"],
    "Park ve Bahçe": ["park", "ağaç", "buda", "salıncak"],
    "Başıboş Hayvan": ["köpek", "hayvan"],
}


def _sade(ad):
    return re.sub(r"[_\s]+", " ", kucult(ad)).replace("ı", "i").strip()


def maskele(metin, adlar=()):
    """Telefon, e-posta, TC kimlik ve bilinen adları gizler."""
    if pd.isna(metin):
        return metin
    t = str(metin)
    t = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[E-POSTA]", t)
    t = re.sub(r"(?<!\d)(?:\+?90|0)?[\s.-]*\(?5\d{2}\)?[\s.-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2}(?!\d)", " [TELEFON]", t)
    t = re.sub(r"(?<!\d)\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)", "[TELEFON]", t)  # 10 hane, ABD yazımı
    t = re.sub(r"(?<!\d)\d{11}(?!\d)", "[KIMLIK]", t)
    for ad in adlar:
        for parca in [ad, *str(ad).split()]:
            if len(parca.strip()) >= 3:
                t = re.sub(rf"(?i)(?<!\w){re.escape(parca.strip())}(?!\w)(?!\s+(?:mah|sok|sk\b|cad|cd\b))", "[AD]", t)
    t = re.sub(r"(?i)(what is your name\?\s*user:).*?(?=citibot:|$)", r"\1 [AD] ", t)  # sohbet botu kayıtları
    t = re.sub(r"(?i)\b(ben|adım|ismim)\s+(?-i:[A-ZÇĞİÖŞÜ]\w+(\s+[A-ZÇĞİÖŞÜ]\w+)?)", r"\1 [AD]", t)
    return re.sub(r"\s{2,}", " ", t).strip()


def mahalle_bul(metin):
    m = re.search(r"([A-ZÇĞİÖŞÜ][\wçğıöşü]+)\s+(?:[Mm]ahallesi|[Mm]ahalle|[Mm]ah\b\.?)", str(metin))
    return m.group(1) if m else pd.NA


def kategori_bul(metin):
    t = kucult(metin)
    puan = {k: sum(bool(re.search(rf"\b{re.escape(a)}", t)) for a in liste) for k, liste in ANAHTAR.items()}
    en_iyi = max(puan, key=puan.get)
    return en_iyi if puan[en_iyi] else "Diğer"


def bolge_bul(enlem, boylam):
    """Mahalle adı olmayan veride koordinattan sabit kare bölge adı üretir."""
    e, b = pd.to_numeric(enlem, errors="coerce"), pd.to_numeric(boylam, errors="coerce")
    gecerli = e.notna() & b.notna() & (e != 0) & (b != 0)
    kare = [f"Bölge {np.floor(x / BOLGE_ADIM) * BOLGE_ADIM:.2f}, {np.floor(y / BOLGE_ADIM) * BOLGE_ADIM:.2f}"
            if g else pd.NA for x, y, g in zip(e, b, gecerli)]
    return pd.Series(kare, index=enlem.index, dtype="object")


def acik_veri_uyarla(cikti, ham, kolon):
    """İngilizce 311 verisi: koordinat -> bölge, sokak -> metin başı, kategori/durum -> Türkçe."""
    cikti["Mahalle"] = cikti["Mahalle"].fillna(bolge_bul(ham[kolon["latitude"]], ham[kolon["longitude"]]))
    cikti["Kategori"] = cikti["Kategori"].replace(KATEGORI_CEVIRI)
    cikti["Durum"] = cikti["Durum"].replace(DURUM_CEVIRI)
    metin = cikti["Sikayet_Metni"].astype("string").str.replace("\ufffd", "'").str.lower()  # İngilizce: I -> i
    sokak = next((ham[kolon[s]] for s in ("streetname", "street name") if s in kolon), None)
    if sokak is not None:
        sokak = sokak.astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
        var = sokak.notna() & (sokak != "") & metin.notna()
        metin = metin.mask(var, sokak + SOKAK_AYRAC + metin)
    cikti["Sikayet_Metni"] = metin
    return cikti


def donustur(ham):
    adlar_kolon = {_sade(c): c for c in ham.columns}
    cikti = pd.DataFrame(index=ham.index)
    for hedef, secenekler in ESLESME.items():
        kaynak = next((adlar_kolon[_sade(s)] for s in [hedef, *secenekler] if _sade(s) in adlar_kolon), None)
        cikti[hedef] = ham[kaynak] if kaynak is not None else pd.NA
    if cikti["Sikayet_Metni"].isna().all():
        raise VeriHatasi(f"Şikayet metni sütunu bulunamadı. Dosyadaki sütunlar: {', '.join(map(str, ham.columns))}")

    ad_kolonlari = [c for s, c in adlar_kolon.items() if s in {_sade(a) for a in AD_SUTUNLARI}]
    for i in cikti.index:
        adlar = [str(ham.at[i, c]) for c in ad_kolonlari if pd.notna(ham.at[i, c])]
        cikti.at[i, "Sikayet_Metni"] = maskele(cikti.at[i, "Sikayet_Metni"], adlar)
    acik_veri = {"latitude", "longitude"} <= set(adlar_kolon)
    if acik_veri:
        cikti = acik_veri_uyarla(cikti, ham, adlar_kolon)
    cikti["Mahalle"] = cikti["Mahalle"].fillna(cikti["Sikayet_Metni"].map(mahalle_bul))
    cikti["Kategori"] = cikti["Kategori"].fillna(cikti["Sikayet_Metni"].map(kategori_bul))
    cikti["Kaynak"] = cikti["Kaynak"].fillna("Açık veri" if acik_veri else "OCR/RegEx")
    return cikti[SUTUNLAR]  # isim/telefon sütunları çıktıya hiç alınmaz


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("girdi")
    p.add_argument("-o", "--cikti", default="data/gercek_veri.csv")
    a = p.parse_args()
    try:
        sonuc = donustur(dosya_oku(a.girdi))
        sonuc.to_csv(a.cikti, index=False, encoding="utf-8-sig")
    except (VeriHatasi, OSError) as e:
        raise SystemExit(f"HATA: {e}")
    print(f"{len(sonuc)} satır yazıldı -> {a.cikti}")
    print(f"Tarihi boş satır: {sonuc['Acilis_Tarihi'].isna().sum()} | Mahallesi boş: {sonuc['Mahalle'].isna().sum()}")
    print("Uyarı: paylaşmadan önce metinleri gözle kontrol edin; otomatik maskeleme her ismi yakalayamaz.")
