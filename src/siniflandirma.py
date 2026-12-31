"""Şikayet metninden kategori tahmini ve ilgili birim önerisi."""
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import SGDClassifier
from sklearn.metrics import accuracy_score, f1_score, recall_score
from sklearn.pipeline import make_pipeline, make_union

from src.analytics import temizle

EN_AZ = 30          # bir kategorinin öğrenilebilmesi için gereken kayıt
GUVEN_ESIGI = 0.60  # altında kalan öneride son karar kullanıcıya bırakılır
BIRIMLER = {  # örnek görev dağılımı; her belediye kendi birimleriyle değiştirebilir
    "Temizlik ve Çöp": "Temizlik İşleri", "Alınmayan Çöp": "Temizlik İşleri",
    "Park ve Bahçe": "Park ve Bahçeler", "Ağaç Budama": "Park ve Bahçeler", "Ot Biçme": "Park ve Bahçeler",
    "Yol ve Kaldırım": "Fen İşleri", "Yol Çukuru": "Fen İşleri", "Yol Kenarı Drenajı": "Fen İşleri",
    "Çökme ve Obruk": "Fen İşleri", "Aydınlatma": "Fen İşleri", "Sokak Aydınlatması": "Fen İşleri",
    "Su ve Kanalizasyon": "Su ve Kanalizasyon İdaresi", "Başıboş Hayvan": "Veteriner İşleri",
}


def _egitim_verisi(df):
    d = df.dropna(subset=["Kategori", "Sikayet_Metni"])
    sayi = d["Kategori"].value_counts()
    return d[d["Kategori"].isin(sayi[sayi >= EN_AZ].index)]


def _kur():
    return make_pipeline(
        make_union(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2),
                   TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=3,
                                   max_features=60000)),
        SGDClassifier(loss="log_loss", alpha=1e-5, class_weight="balanced", random_state=42))


def egit(df):
    """Kategorisi bilinen kayıtlardan öğrenir. Yeterli veri yoksa None döner."""
    d = _egitim_verisi(df)
    if d["Kategori"].nunique() < 2:
        return None
    return _kur().fit(d["Sikayet_Metni"].map(temizle), d["Kategori"].astype(str))


def oner(model, metin, adet=3):
    """En olası kategoriler: [(kategori, olasılık, birim)]. Tanıdık kelime yoksa boş liste."""
    X = model[0].transform([temizle(metin)])
    if X.nnz == 0:
        return []
    p = model[-1].predict_proba(X)[0]
    sinif = [str(c) for c in model.classes_]
    return [(sinif[i], float(p[i]), BIRIMLER.get(sinif[i], "Birim tanımlı değil")) for i in np.argsort(p)[::-1][:adet]]


def benzer_kapananlar(df, metin, kategori, adet=3, en_az=0.10):
    """Aynı kategoride daha önce kapatılmış en benzer şikayetler."""
    d = df[(df["Kategori"] == kategori) & df["Kapanis_Tarihi"].notna()]
    if d.empty:
        return d.assign(Benzerlik=[])
    v = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
    try:
        X = v.fit_transform(d["Sikayet_Metni"].map(temizle))
    except ValueError:
        return d.head(0).assign(Benzerlik=[])
    b = (X @ v.transform([temizle(metin)]).T).toarray().ravel()
    d = d.assign(Benzerlik=b)
    return d[d["Benzerlik"] >= en_az].sort_values(["Benzerlik", "Kapanis_Tarihi"], ascending=False).head(adet)


def basari(df):
    """Zamana göre bölerek sınar: eski %80 ile öğrenir, en yeni %20'yi tahmin eder."""
    d = _egitim_verisi(df).dropna(subset=["Acilis_Tarihi"]).sort_values("Acilis_Tarihi")
    k = int(len(d) * 0.8)
    if len(d) - k < 50 or d["Kategori"].iloc[:k].nunique() < 2:
        return None
    x, y = d["Sikayet_Metni"].map(temizle), d["Kategori"].astype(str)
    h = _kur().fit(x[:k], y[:k]).predict(x[k:])
    g = y[k:].to_numpy()
    sinif = sorted(set(g))
    return {"egitim": k, "sinama": len(g), "dogruluk": accuracy_score(g, h), "f1": f1_score(g, h, average="macro"),
            "en_sik": float((g == y[:k].mode()[0]).mean()),
            "kategoriler": pd.DataFrame({"Kategori": sinif, "Dogru_Bulunan": recall_score(g, h, labels=sinif, average=None,
                                                                                          zero_division=0)})}
