"""Veri doğrulama, KPI, trend ve tekrarlayan şikayet tespiti."""
import io
import re

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

SUTUNLAR = ["Gorev_No", "Acilis_Tarihi", "Kapanis_Tarihi", "Mahalle", "Kategori",
            "Sikayet_Metni", "Durum", "Kaynak", "Enlem", "Boylam"]  # son ikisi isteğe bağlı
SOKAK_AYRAC = " | "  # açık veride sokak ayrı sütundaysa metnin başına "SOKAK | metin" diye yazılır
ZORUNLU = ["Acilis_Tarihi", "Sikayet_Metni"]


class VeriHatasi(ValueError):
    """Kullanıcıya gösterilebilecek, anlaşılır veri hatası."""


# ---------- Okuma ve temizleme ----------
def dosya_oku(dosya, ad=None):
    """CSV veya Excel okur. `dosya` bir yol ya da yüklenen dosya nesnesi olabilir."""
    ad = str(ad or getattr(dosya, "name", dosya)).lower()
    try:
        ham = dosya.getvalue() if hasattr(dosya, "getvalue") else open(dosya, "rb").read()
    except OSError as e:
        raise VeriHatasi(f"Dosya açılamadı: {e}") from e
    if not ham.strip():
        raise VeriHatasi("Dosya boş.")
    try:
        if ad.endswith((".xlsx", ".xls")):
            df = pd.read_excel(io.BytesIO(ham), dtype=str)
        else:
            try:
                metin = ham.decode("utf-8-sig")
            except UnicodeDecodeError:
                metin = ham.decode("cp1254")  # Türkçe Excel CSV'leri
            ilk = metin.splitlines()[0]
            ayrac = max([",", ";", "\t"], key=ilk.count)
            df = pd.read_csv(io.StringIO(metin), sep=ayrac, dtype=str)
    except Exception as e:
        raise VeriHatasi("Dosya okunamadı. Geçerli bir CSV ya da .xlsx dosyası yükleyin.") from e
    if df.empty:
        raise VeriHatasi("Dosyada veri satırı yok.")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def tarih_cevir(seri):
    """2026-03-05 14:00 ve 05.03.2026 14:00 biçimlerini kabul eder; okunamayan -> boş."""
    metin = seri.astype("string").str.strip()
    iso = metin.str.match(r"^\d{4}-\d{2}-\d{2}", na=False)
    abd = metin.str.contains(r"\s[AP]M$", case=False, na=False)  # 12/16/2023 03:48:00 AM -> ay önce
    sonuc = pd.Series(pd.NaT, index=seri.index, dtype="datetime64[ns]")
    for maske, gun_once in ((iso | abd, False), (~iso & ~abd & metin.notna(), True)):
        if maske.any():
            sonuc.loc[maske] = pd.to_datetime(metin[maske], errors="coerce", format="mixed", dayfirst=gun_once)
    return sonuc


def hazirla(ham):
    """Şemayı doğrular ve temizler. (temiz_df, uyarılar) döndürür."""
    eksik = [s for s in ZORUNLU if s not in ham.columns]
    if eksik:
        raise VeriHatasi(f"Zorunlu sütun eksik: {', '.join(eksik)}. Beklenen sütunlar: {', '.join(SUTUNLAR)}")
    df = ham.copy()
    uyarilar = []
    for s in SUTUNLAR:
        if s not in df.columns:
            df[s] = pd.NA
    df = df[SUTUNLAR].reset_index(drop=True)
    for s in ["Gorev_No", "Mahalle", "Kategori", "Sikayet_Metni", "Durum", "Kaynak"]:
        df[s] = df[s].astype("string").str.strip().replace("", pd.NA)

    bos_metin = df["Sikayet_Metni"].isna()
    if bos_metin.any():
        uyarilar.append(f"{bos_metin.sum()} satırda şikayet metni boş; bu satırlar atlandı.")
        df = df[~bos_metin].reset_index(drop=True)

    for s in ["Acilis_Tarihi", "Kapanis_Tarihi"]:
        dolu = df[s].notna() & (df[s].astype("string").str.strip() != "")
        df[s] = tarih_cevir(df[s])
        bozuk = (dolu & df[s].isna()).sum()
        if bozuk:
            uyarilar.append(f"{bozuk} satırda {s} okunamadı; boş kabul edildi.")
    tarihsiz = df["Acilis_Tarihi"].isna().sum()
    if tarihsiz:
        uyarilar.append(f"{tarihsiz} satırda açılış tarihi yok; zaman ve tekrar analizine girmez.")
    ters = df["Kapanis_Tarihi"] < df["Acilis_Tarihi"]
    if ters.any():
        uyarilar.append(f"{ters.sum()} satırda kapanış, açılıştan önce; kapanış yok sayıldı.")
        df.loc[ters, "Kapanis_Tarihi"] = pd.NaT

    for s in ["Enlem", "Boylam"]:
        df[s] = pd.to_numeric(df[s].astype("string").str.replace(",", "."), errors="coerce").astype(float)
    gecersiz = ~(df["Enlem"].between(-90, 90) & df["Boylam"].between(-180, 180)) | \
        ((df["Enlem"] == 0) & (df["Boylam"] == 0))
    df.loc[gecersiz, ["Enlem", "Boylam"]] = np.nan

    df["Mahalle"] = df["Mahalle"].fillna("Belirtilmemiş")
    df["Kategori"] = df["Kategori"].fillna("Diğer")
    df["Kaynak"] = df["Kaynak"].fillna("Belirtilmemiş")
    kapali = df["Kapanis_Tarihi"].notna()
    df.loc[df["Durum"].isna() & kapali, "Durum"] = "Çözüldü"
    df["Durum"] = df["Durum"].fillna("Açık")

    bos_no = df["Gorev_No"].isna()
    df.loc[bos_no, "Gorev_No"] = [f"OTO-{i + 1:05d}" for i in df.index[bos_no]]
    tekrar_no = df["Gorev_No"].duplicated(keep="last")
    if tekrar_no.any():
        uyarilar.append(f"{tekrar_no.sum()} yinelenen Gorev_No bulundu; son kayıt tutuldu.")
        df = df[~tekrar_no]

    df["Cozum_Suresi_Saat"] = (df["Kapanis_Tarihi"] - df["Acilis_Tarihi"]).dt.total_seconds() / 3600
    return df.sort_values("Acilis_Tarihi").reset_index(drop=True), uyarilar


# ---------- Metin işleme ----------
ESANLAM = {  # kök -> ortak kavram (TF-IDF eş anlamlıları kendiliğinden bilmez)
    "delik": "cukur", "çukur": "cukur", "çök": "cukur", "asfalt": "yol",
    "atık": "cop", "çöp": "cop", "konteyner": "cop",
    "hafriyat": "moloz", "moloz": "moloz", "inşaat": "moloz",
    "boru": "boru", "sızdır": "kacak", "kaçağ": "kacak", "fışkır": "kacak", "patla": "kacak",
    "rögar": "tikanik", "mazgal": "tikanik", "kanalizasyon": "tikanik",
    "lamba": "aydinlatma", "aydınlat": "aydinlatma", "ışık": "aydinlatma", "karanlık": "aydinlatma",
    "salıncak": "oyunaleti", "kaydırak": "oyunaleti", "oyun": "oyunaleti",
    "dal": "agacbudama", "buda": "agacbudama", "ağaç": "agacbudama",
    "köpek": "kopek", "kaldırım": "kaldirim", "parke": "kaldirim",
    # İngilizce açık veri (Baton Rouge 311)
    "pothole": "cukur", "hole": "cukur", "cave": "cokme", "sink": "cokme",
    "light": "aydinlatma", "streetlight": "aydinlatma", "lamp": "aydinlatma", "dark": "aydinlatma",
    "tree": "agacbudama", "limb": "agacbudama", "branch": "agacbudama", "trim": "agacbudama",
    "mow": "otbicme", "grass": "otbicme", "weed": "otbicme",
    "drain": "drenaj", "ditch": "drenaj", "flood": "drenaj", "culvert": "drenaj",
    "garbage": "cop", "trash": "cop",
}
ETKISIZ = {"ve", "bir", "çok", "için", "var", "yok", "bu", "da", "de", "lütfen", "acil", "merhaba", "çözüm",
           "bekliyoruz", "istiyoruz", "teşekkürler", "gereğini", "arz", "ederim", "yetkililerin", "dikkatine",
           "ilgilenin", "günlerdir", "sürekli", "mahallesi", "mahalle", "sokak", "sokakta", "üzerinde"} | set(
    "the a an is are was were be been to of in on at and or that this it for from with near by has have not there "
    "caller called states stated stating state reported reporting requesting requests request requested needs need "
    "please asap gave id location address above street st dr ave rd blvd ln hwy front same also would like".split())
ADRES = re.compile(r"\b([a-zçğıöşü0-9]+)\s+(?:sokak|sokağı|sok|sk|cadde|caddesi|cad|cd)\b\.?(?:'\w+)?")
MAHALLE = re.compile(r"\b[a-zçğıöşü]+\s+(?:mahallesi|mahalle|mah)\b\.?(?:'\w+)?")


def kucult(metin):
    return str(metin).replace("İ", "i").replace("I", "ı").lower()


def _ayir(metin):
    """'SOKAK | metin' biçimindeki açık veri kaydını (sokak, metin) olarak ayırır."""
    sokak, ayrac, govde = str(metin).partition(SOKAK_AYRAC)
    return (sokak.lower().strip(), govde) if ayrac else ("", str(metin))


def sokak_bul(metin):
    sokak, metin = _ayir(metin)
    if sokak:
        return sokak
    m = ADRES.search(MAHALLE.sub(" ", kucult(metin)))
    return m.group(1) if m else ""


def temizle(metin):
    """Adresi çıkarır (benzerlik sorunun kendisini ölçsün), eş anlamlıları birleştirir."""
    sokak, metin = _ayir(metin)
    sokak_kelimeleri = set(re.findall(r"[a-z]+", sokak))
    t = ADRES.sub(" ", MAHALLE.sub(" ", kucult(metin)))
    sonuc = []
    for k in re.findall(r"[a-zçğıöşü]+", t):
        if k in ETKISIZ or k in sokak_kelimeleri:
            continue
        kavram = next((v for kok, v in ESANLAM.items() if k.startswith(kok)), None)
        sonuc.append(f"{k} {kavram} {kavram}" if kavram else k)
    return " ".join(sonuc)


# ---------- Tekrar tespiti ----------
def _mesafe_m(e, b, j):
    """j. kaydın diğer kayıtlara metre cinsinden uzaklığı (koordinat yoksa NaN)."""
    return np.hypot((e - e[j]) * 111_320, (b - b[j]) * 111_320 * np.cos(np.radians(e[j])))


KAVSAK_M = 30  # bu kadar yakın iki kayıt, sokak adları farklı olsa da (köşe başı) aynı yer sayılır


def koordinatli(df):
    """Kayıtların çoğunda koordinat var mı?"""
    return {"Enlem", "Boylam"} <= set(df.columns) and len(df) > 0 and float(df["Enlem"].notna().mean()) >= 0.5


def varsayilan_esik(df):
    """Koordinat aynı yeri zaten kanıtladığı için metin eşiği daha düşük tutulabilir."""
    return 0.05 if koordinatli(df) else 0.20


def tekrar_bul(df, esik=0.20, gun=30, mesafe=100):
    """Kapatılan şikayetten sonraki `gun` gün içinde açılan benzer şikayetleri eşleştirir.

    Aynı kategori ve metin benzerliği gerekir. Yer koşulu:
    - iki kaydın da koordinatı varsa: aynı sokakta en fazla `mesafe` metre, farklı sokakta en fazla KAVSAK_M metre,
    - yoksa aynı mahalle ve (iki metinde de sokak adı varsa) aynı sokak.
    Her yeni şikayet en fazla bir (en benzer) eski şikayete bağlanır.
    """
    kolonlar = ["Onceki_Gorev_No", "Tekrar_Gorev_No", "Mahalle", "Kategori", "Gecen_Gun", "Uzaklik_m", "Benzerlik",
                "Onceki_Metin", "Tekrar_Metin"]
    d = df.dropna(subset=["Acilis_Tarihi"]).reset_index(drop=True)
    if len(d) < 2:
        return pd.DataFrame(columns=kolonlar)
    metin = d["Sikayet_Metni"].map(temizle)
    try:  # harf n-gramları Türkçe ekleri tolere eder, kelimeler anlamı taşır
        X_k = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True).fit_transform(metin)
        X_h = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True).fit_transform(metin)
    except ValueError:  # anlamlı kelime yok
        return pd.DataFrame(columns=kolonlar)
    sokak = d["Sikayet_Metni"].map(sokak_bul).to_numpy()
    mahalle = d["Mahalle"].to_numpy(dtype=object)
    enlem, boylam = (pd.to_numeric(d[s], errors="coerce").to_numpy(dtype=float) if s in d.columns
                     else np.full(len(d), np.nan) for s in ("Enlem", "Boylam"))
    acilis, kapanis = d["Acilis_Tarihi"].to_numpy(), d["Kapanis_Tarihi"].to_numpy()
    pencere = np.timedelta64(int(gun), "D")

    eski, yeni, uzaklik = [], [], []  # önce zaman ve yer koşulunu sağlayan adaylar
    for idx in d.groupby("Kategori").indices.values():
        a, k, s, m, e, b = (x[idx] for x in (acilis, kapanis, sokak, mahalle, enlem, boylam))
        for j in range(len(idx)):
            fark = a[j] - k  # NaT karşılaştırmaları False döner
            aday = np.flatnonzero((fark > np.timedelta64(0, "ns")) & (fark <= pencere))
            if not aday.size:
                continue
            u = _mesafe_m(e, b, j)[aday]
            ayni_sokak = (s[aday] == "") | (s[j] == "") | (s[aday] == s[j])
            ayni_mahalle = (m[aday] == m[j]) & (m[j] != "Belirtilmemiş")
            uygun = np.where(np.isnan(u), ayni_mahalle & ayni_sokak,
                             (u <= mesafe) & (ayni_sokak | (u <= KAVSAK_M)))
            eski.append(idx[aday[uygun]])
            yeni.append(np.full(int(uygun.sum()), idx[j]))
            uzaklik.append(u[uygun])
    if not eski or not sum(map(len, eski)):
        return pd.DataFrame(columns=kolonlar)
    c = pd.DataFrame({"i": np.concatenate(eski), "j": np.concatenate(yeni), "u": np.concatenate(uzaklik)})
    benzerlik = 0.0
    for X in (X_k, X_h):  # satır satır kosinüs; tüm matrisi belleğe açmaz
        benzerlik = benzerlik + 0.5 * np.asarray(X[c["i"]].multiply(X[c["j"]]).sum(axis=1)).ravel()
    c["b"] = benzerlik
    c = c[c["b"] >= esik].sort_values(["j", "b"], ascending=[True, False], kind="stable").drop_duplicates("j")
    i, j = c["i"].to_numpy(), c["j"].to_numpy()
    return pd.DataFrame({
        "Onceki_Gorev_No": d["Gorev_No"].to_numpy()[i], "Tekrar_Gorev_No": d["Gorev_No"].to_numpy()[j],
        "Mahalle": mahalle[j], "Kategori": d["Kategori"].to_numpy()[j],
        "Gecen_Gun": ((acilis[j] - kapanis[i]) / np.timedelta64(1, "D")).round(1),
        "Uzaklik_m": c["u"].round().to_numpy(), "Benzerlik": c["b"].round(2).to_numpy(),
        "Onceki_Metin": d["Sikayet_Metni"].to_numpy()[i], "Tekrar_Metin": d["Sikayet_Metni"].to_numpy()[j],
    }, columns=kolonlar)


def iyilesme_tablosu(df, tekrarlar, gun=30, grup="Kategori", referans=None):
    """Yalnızca izleme penceresi tamamen dolmuş çözümleri sayar (erken 'iyileşti' demez)."""
    referans = referans or df[["Acilis_Tarihi", "Kapanis_Tarihi"]].max().max()
    k = df[df["Kapanis_Tarihi"].notna() & df["Acilis_Tarihi"].notna()]
    k = k[k["Kapanis_Tarihi"] + pd.Timedelta(days=gun) <= referans]
    if k.empty:
        return pd.DataFrame(columns=[grup, "Cozulen", "Tekrarlayan", "Iyilesme_Orani"])
    k = k.assign(T=k["Gorev_No"].isin(set(tekrarlar["Onceki_Gorev_No"])))
    t = k.groupby(grup, as_index=False).agg(Cozulen=("T", "size"), Tekrarlayan=("T", "sum"))
    t["Iyilesme_Orani"] = (100 * (1 - t["Tekrarlayan"] / t["Cozulen"])).round(1)
    return t.sort_values("Iyilesme_Orani")


def genel_iyilesme(tablo):
    toplam = tablo["Cozulen"].sum()
    return None if not toplam else round(100 * (1 - tablo["Tekrarlayan"].sum() / toplam), 1)


def izlenen_yil(df, gun=30, referans=None):
    """İzleme penceresi dolmuş kapanışların kapladığı süre (yıl). Yıllık hesap için kullanılır."""
    referans = referans or df[["Acilis_Tarihi", "Kapanis_Tarihi"]].max().max()
    k = df.loc[df["Acilis_Tarihi"].notna(), "Kapanis_Tarihi"].dropna()
    k = k[k + pd.Timedelta(days=gun) <= referans]
    return 0.0 if k.empty else (k.max() - k.min()).days / 365.25


def etki_hesabi(cozulen, tekrarlayan, yil, azalma, kisi_saat):
    """Geri gelen çözümler %azalma kadar azalsa yılda ne kazanılır? Her geri gelişi bir ek müdahale sayar."""
    onlenen = tekrarlayan * azalma / 100
    yilda = round(onlenen / yil)  # ekrandaki çarpım tutsun diye önce yuvarlanır
    return {"yillik": round(tekrarlayan / yil), "onlenen": yilda, "saat": yilda * kisi_saat,
            "oran": round(100 * (1 - tekrarlayan / cozulen), 1),
            "yeni_oran": round(100 * (1 - (tekrarlayan - onlenen) / cozulen), 1)}


# ---------- KPI, trend, hazırlık ----------
def kpi(df):
    sure = df["Cozum_Suresi_Saat"].dropna()
    return {"toplam": len(df), "acik": int(df["Kapanis_Tarihi"].isna().sum()),
            "cozum_orani": round(float(100 * df["Kapanis_Tarihi"].notna().mean()), 1) if len(df) else 0.0,
            "medyan_saat": round(float(sure.median()), 1) if len(sure) else None}


def aylik_trend(df):
    d = df.dropna(subset=["Acilis_Tarihi"])
    return (d.assign(Ay=d["Acilis_Tarihi"].dt.to_period("M").dt.to_timestamp())
            .groupby(["Ay", "Kategori"], as_index=False).size().rename(columns={"size": "Sikayet"}))


GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]


def gun_saat(df):
    d = df.dropna(subset=["Acilis_Tarihi"])
    t = pd.crosstab(d["Acilis_Tarihi"].dt.day_of_week, d["Acilis_Tarihi"].dt.hour)
    t = t.reindex(index=range(7), columns=range(24), fill_value=0)
    t.index = GUNLER
    return t


AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
MIN_YIL = 3        # bir artışa "mevsimsel" demek için gereken en az tam yıl
YOGUN_ESIK = 1.25  # ayın, o yılın ortalama ayına oranı (ortalama)
YIL_ESIK = 1.10    # tek bir yılda "o ay normalin üstünde" sayılma sınırı
YIL_PAYI = 0.75    # yılların en az bu kadarında tekrarlamalı


def _yil_oranlari(t):
    """Sondan geriye 12 aylık tam yıllar: [(yıl içi ay oranları tablosu: ay x kategori), ...]"""
    yillar = []
    for bitis in range(len(t), 11, -12):
        y = t.iloc[bitis - 12:bitis]
        oran = y / y.mean().replace(0, np.nan)
        oran.index = y.index.month
        yillar.append(oran.sort_index())
    return yillar


def mevsimsellik(df):
    """Hangi kategori hangi ayda, yıllar boyunca tutarlı biçimde artıyor?

    Döner: (tam yıl sayısı, ısı tablosu: kategori x ay oranı, özet tablo).
    Bir ay ancak ortalama oranı >= YOGUN_ESIK ise ve yılların en az YIL_PAYI'nda YIL_ESIK'i aşıyorsa yoğundur.
    """
    t = _tam_aylar(df)
    yillar = _yil_oranlari(t) if t is not None else []
    if not yillar:
        return 0, pd.DataFrame(), pd.DataFrame()
    ort = sum(y.fillna(1) for y in yillar) / len(yillar)
    pay = sum((y > YIL_ESIK).astype(float) for y in yillar) / len(yillar)
    satirlar = []
    for kat in ort.columns:
        yogun = [ay for ay in range(1, 13) if ort.at[ay, kat] >= YOGUN_ESIK and pay.at[ay, kat] >= YIL_PAYI]
        zirve = int(ort[kat].idxmax())
        if len(yillar) < MIN_YIL:
            durum, aylar, oneri = "Veri yetersiz", "-", f"En az {MIN_YIL} tam yıl veri gerekir"
        elif not yogun:
            durum, aylar, oneri = "Kararsız", "-", "Yıllar arasında tutarlı bir artış yok"
        else:
            # ardışık yoğun ay gruplarının başlangıçları (Aralık-Ocak bitişik sayılır)
            bas = [ay for ay in yogun if (ay - 2) % 12 + 1 not in yogun] or yogun[:1]
            araliklar = []
            for ay in bas:
                son = ay
                while son % 12 + 1 in yogun and son % 12 + 1 != ay:
                    son = son % 12 + 1
                araliklar.append(AYLAR[ay - 1] if son == ay else f"{AYLAR[ay - 1]}-{AYLAR[son - 1]}")
            durum, aylar = "Mevsimsel", ", ".join(araliklar)
            oneri = "Hazırlık ayı: " + ", ".join(AYLAR[(a - 2) % 12] for a in bas)
        satirlar.append([kat, durum, aylar, AYLAR[zirve - 1], round(float(ort.at[zirve, kat]), 1), oneri])
    ozet = pd.DataFrame(satirlar, columns=["Kategori", "Durum", "Yogun_Aylar", "Zirve_Ayi", "Zirve_Kati", "Oneri"])
    sira = {"Mevsimsel": 0, "Kararsız": 1, "Veri yetersiz": 2}
    ozet = ozet.sort_values(["Durum", "Zirve_Kati"], key=lambda s: s.map(sira) if s.name == "Durum" else -s)
    isi = ort.T.round(2)
    isi.columns = AYLAR
    return len(yillar), isi, ozet.reset_index(drop=True)


def _aylik_tahmin(t, hedef):
    """Mevsim ayarlı gösterge ile son ayın ortalaması (gerçek veride ikisinden de az saptı)."""
    return (_mevsim_ayarli(t, hedef) + t.iloc[-1]) / 2


def _mevsim_ayarli(t, hedef):
    """t: tamamlanmış ayların kategori sayıları.

    En az 2 tam yıl varsa: son 3 ayın mevsimden arındırılmış düzeyi x hedef ayın mevsim oranı.
    Yoksa: son 3 ay ortalaması + (varsa) geçen yılın aynı ayı.
    """
    son3 = t.tail(3).mean()
    yillar = _yil_oranlari(t)
    if len(yillar) >= 2:
        # az yılda oran gürültülüdür: 1'e (mevsim yok) doğru bir yıllık ağırlıkla çekilir
        oran = (sum(y.fillna(1) for y in yillar) + 1) / (len(yillar) + 1)
        duzey = t.tail(3).sum() / oran.loc[t.index[-3:].month].sum()
        return duzey * oran.loc[hedef.month]
    return (son3 + t.loc[hedef - 12]) / 2 if (hedef - 12) in t.index else son3


def plan_basarisi(df):
    """Planı geçmişte sınar: her tamamlanmış ay, yalnızca ondan önceki aylarla tahmin edilir.

    Döner: (sınanan ay sayısı, plan sapması %, 'geçen ayın aynısı' sapması %) veya None.
    Sapma = toplam mutlak hata / toplam gerçek şikayet.
    """
    t = _tam_aylar(df)
    if t is None or len(t) < 4:
        return None
    hata = kiyas = gercek = 0.0
    for i in range(3, len(t)):
        g = t.iloc[i]
        hata += (_aylik_tahmin(t.iloc[:i], t.index[i]) - g).abs().sum()
        kiyas += (t.iloc[i - 1] - g).abs().sum()
        gercek += g.sum()
    return (len(t) - 3, round(100 * hata / gercek, 1), round(100 * kiyas / gercek, 1)) if gercek else None


def _tam_aylar(df):
    d = df.dropna(subset=["Acilis_Tarihi"])
    if d.empty:
        return None
    son = d["Acilis_Tarihi"].max()
    ay = son.to_period("M")
    son_tam = ay if son.day >= ay.days_in_month - 1 else ay - 1
    ilk = d["Acilis_Tarihi"].min()
    ilk_tam = ilk.to_period("M") + int(ilk.day > 3)  # ayın ortasında başlayan ilk ay eksiktir
    t = pd.crosstab(d["Acilis_Tarihi"].dt.to_period("M"), d["Kategori"])
    return t.reindex(pd.period_range(ilk_tam, son_tam, freq="M") if ilk_tam <= son_tam else [], fill_value=0)


def hazirlik_plani(df):
    """Gelecek ay göstergesi; yöntem için bkz. _aylik_tahmin."""
    t = _tam_aylar(df)
    if t is None:
        return None, pd.DataFrame()
    hedef = df["Acilis_Tarihi"].max().to_period("M") + 1
    if len(t) < 3:
        return hedef, pd.DataFrame()
    son3 = t.tail(3).mean()
    tahmin = _aylik_tahmin(t, hedef)
    p = pd.DataFrame({"Kategori": son3.index, "Son_3_Ay_Ort": son3.round(1).to_numpy(),
                      "Tahmin": tahmin.round().astype(int).to_numpy()})
    oran = p["Tahmin"] / p["Son_3_Ay_Ort"].replace(0, np.nan)
    p["Oneri"] = np.select([oran >= 1.15, oran <= 0.85], ["Ekip/malzeme artır", "Kapasite kaydırılabilir"],
                           "Mevcut planı koru")
    return hedef, p.sort_values("Tahmin", ascending=False)


def guvenli_csv(df):
    """Excel'de formül çalışmasını engelleyerek CSV üretir."""
    d = df.copy()
    for s in d.columns:
        if d[s].dtype == object or pd.api.types.is_string_dtype(d[s]):
            d[s] = d[s].map(lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v)
    return d.to_csv(index=False, date_format="%Y-%m-%d %H:%M").encode("utf-8-sig")
