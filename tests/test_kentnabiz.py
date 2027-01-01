import io
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import generate_data
from adapt_real_data import donustur, maskele
from src import analytics as an

APP = str(Path(__file__).parents[1] / "app.py")


def test_tekrar_dogrulugu_farkli_tohumlar():
    for tohum in (1, 7, 123):
        ham, etiket = generate_data.uret(tohum=tohum)
        df, _ = an.hazirla(ham.astype(str).replace({"NaT": None}))
        bulunan = set(an.tekrar_bul(df)["Tekrar_Gorev_No"])
        dogru = set(etiket["Gorev_No"])
        p, r = len(bulunan & dogru) / len(bulunan), len(bulunan & dogru) / len(dogru)
        print(f"tohum={tohum} kesinlik={p:.2f} duyarlilik={r:.2f}")
        assert p > 0.70 and r > 0.90


def test_bozuk_veri():
    for ham in (b"", b"a,b\n1,2\n"):
        d = io.BytesIO(ham)
        try:
            an.hazirla(an.dosya_oku(d, "x.csv"))
            raise AssertionError("hata bekleniyordu")
        except an.VeriHatasi:
            pass
    df, uyari = an.hazirla(pd.DataFrame({"Acilis_Tarihi": ["05.03.2026 10:00", "abc"],
                                         "Kapanis_Tarihi": ["2026-03-01", None],
                                         "Sikayet_Metni": ["çukur var yolda", "lamba yanmıyor"]}))
    assert len(df) == 2 and uyari and df["Kapanis_Tarihi"].isna().all()
    assert df["Acilis_Tarihi"].max() == pd.Timestamp("2026-03-05 10:00")
    assert an.tekrar_bul(df).empty


def test_anonimlestirme():
    ham = pd.DataFrame({"İsim": ["Ayşe Yılmaz"], "Telefon": ["0532 123 45 67"],
                        "Açıklama": ["Ben Ayşe Yılmaz, 0532 123 45 67. Zafer Mahallesi'nde çöp toplanmıyor."]})
    s = donustur(ham)
    assert list(s.columns) == an.SUTUNLAR
    metin = s.at[0, "Sikayet_Metni"]
    assert "Ayşe" not in metin and "Yılmaz" not in metin and "532" not in metin
    assert s.at[0, "Mahalle"] == "Zafer" and s.at[0, "Kategori"] == "Temizlik ve Çöp"
    assert "[TELEFON]" in maskele("tel +90 (532) 123-45-67")
    for no in ("2255550123", "225 555 0123", "(225) 555-0123"):
        assert maskele(f"call {no} please") == "call [TELEFON] please"
    assert maskele("1146 and 1200 block, 70806, 12345678901") == "1146 and 1200 block, 70806, [KIMLIK]"


def test_acik_veri_ingilizce():
    """Baton Rouge 311 sütunları: portal dışa aktarımı (büyük harf, ABD tarihi) ve API biçimi."""
    satirlar = [
        ["1", "CLOSED", "10/01/2026 01:36:00 PM", "10/02/2026 07:24:00 AM", "POTHOLE",
         "LARGE POTHOLE IN THE ROAD NEEDS TO BE FILLED", "ASTER ST", "30.4301", "-91.1702"],
        ["2", "OPEN", "10/12/2026 09:00:00 AM", None, "POTHOLE",
         "CALLER STATED THE POTHOLE IN THE ROAD IS BACK", "ASTER ST", "30.4302", "-91.1701"],
        ["3", "OPEN", "10/12/2026 09:00:00 AM", None, "POTHOLE",
         "LARGE POTHOLE IN THE ROAD NEEDS TO BE FILLED", "ASTER ST", "30.4390", "-91.1703"],
        ["4", "OPEN", "10/13/2026 09:00:00 AM", None, "REQUEST FOR MOWING", "GRASS IS TOO HIGH", None, "0", "0"],
    ]
    portal = ["SERVICE REQUEST ID", "STATUS", "CREATE DATE", "CLOSE DATE", "TYPE", "COMMENTS", "STREET NAME",
              "LATITUDE", "LONGITUDE"]
    api = ["id", "statusdesc", "createdate", "closeddate", "typename", "comments", "streetname", "latitude", "longitude"]
    for kolonlar in (portal, api):
        df, _ = an.hazirla(donustur(pd.DataFrame(satirlar, columns=kolonlar)))
        assert df["Acilis_Tarihi"].min() == pd.Timestamp("2026-10-01 13:36")
        assert set(df["Kategori"]) == {"Yol Çukuru", "Ot Biçme"}
        assert set(df["Mahalle"]) == {"Bölge 30.42, -91.18", "Belirtilmemiş"}
        t = an.tekrar_bul(df)
        assert list(zip(t["Onceki_Gorev_No"], t["Tekrar_Gorev_No"])) == [("1", "2")]


def _aylardan(tablo):
    """{kategori: [(yıl, ay, adet), ...]} -> kayıtlar"""
    return pd.DataFrame([(pd.Timestamp(y, a, 1 + i % 28), k) for k, l in tablo.items() for y, a, n in l for i in range(n)]
                        + [(pd.Timestamp(max(y for l in tablo.values() for y, _, _ in l), 12, 31), next(iter(tablo)))],
                        columns=["Acilis_Tarihi", "Kategori"])


def test_mevsimsellik():
    yaz = [(y, a, 60 if a in (7, 8) else 20) for y in range(2022, 2026) for a in range(1, 13)]
    gezgin = [(y, a, 60 if a == y - 2020 else 20) for y in range(2022, 2026) for a in range(1, 13)]  # zirve her yıl kayar
    yil, isi, ozet = an.mevsimsellik(_aylardan({"Ot": yaz, "Yol": gezgin}))
    o = ozet.set_index("Kategori")
    assert yil == 4 and isi.shape == (2, 12)
    assert (o.at["Ot", "Durum"], o.at["Ot", "Yogun_Aylar"], o.at["Ot", "Oneri"]) == \
        ("Mevsimsel", "Temmuz-Ağustos", "Hazırlık ayı: Haziran")
    assert o.at["Yol", "Durum"] == "Kararsız"
    kisa = an.mevsimsellik(_aylardan({"Ot": yaz[-12:]}))
    assert kisa[0] == 1 and set(kisa[2]["Durum"]) == {"Veri yetersiz"}


def test_plan_basarisi():
    """Her ay aynı sayıda şikayet varsa sapma 0; 4 aydan az veride sonuç yok."""
    gun = pd.date_range("2026-01-01", "2026-06-30", freq="D")
    gun = gun[gun.day <= 28].append(pd.DatetimeIndex(["2026-06-30"]))
    df = pd.DataFrame({"Acilis_Tarihi": gun[:-1], "Kategori": "Yol"})
    df.loc[len(df) - 1, "Acilis_Tarihi"] = pd.Timestamp("2026-06-30")
    assert an.plan_basarisi(df) == (3, 0.0, 0.0)
    assert an.plan_basarisi(df[df["Acilis_Tarihi"] < "2026-03-25"]) is None


def test_etki_hesabi():
    """Baton Rouge: 5 yılda 1.744 geri gelen çözüm, %100 azalma ve 2 kişi-saat ile yılda yaklaşık 700 kişi-saat."""
    e = an.etki_hesabi(20920, 1744, 4.977, 100, 2)
    assert (e["yillik"], e["saat"], e["oran"], e["yeni_oran"]) == (350, 700, 91.7, 100.0)
    assert an.etki_hesabi(100, 20, 2, 25, 2) == {"yillik": 10, "onlenen": 2, "saat": 4, "oran": 80.0, "yeni_oran": 85.0}
    df = pd.DataFrame({"Acilis_Tarihi": pd.to_datetime(["2024-01-01", "2026-01-01", "2026-03-01"]),
                       "Kapanis_Tarihi": pd.to_datetime(["2024-01-02", "2026-01-02", "2026-03-02"])})
    assert round(an.izlenen_yil(df), 1) == 2.0  # son kapanışın penceresi dolmadı, sayılmaz


def test_arayuz_akisi():
    veri = Path(APP).parent / "data" / "kullanici_verisi.csv"
    if veri.exists():
        pytest.skip("Yüklenmiş gerçek kayıtlar var; silinmesin diye arayüz testi atlandı.")
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.text_input[0].input("admin")
    at.text_input[1].input("yanlis")
    at.button[0].click().run()
    assert at.error and not at.tabs
    at.text_input[1].input("kentnabiz2026")
    at.button[0].click().run()
    assert not at.exception and len(at.tabs) == 6
    assert not [w.value for w in at.warning]
    assert any("Önceki şikayet" in m.value and "Tekrar şikayeti" in m.value for m in at.markdown)
    next(b for b in at.button if b.label == "Belirsiz anlatım").click().run()
    assert not at.exception and any("emin değil" in w.value for w in at.warning)
    next(b for b in at.button if b.label == "Yol çukuru").click().run()
    assert not at.exception and not at.warning and any("Yol ve Kaldırım" in m.value for m in at.markdown)
    next(s for s in at.slider if "azalma" in s.label).set_value(0).run()
    assert not at.exception and any("0 kişi-saat" in m.value for m in at.markdown)
    at.text_area[0].input("Sokağımızdaki lamba üç gecedir yanmıyor")
    next(b for b in at.button if b.label == "Öneri al").click().run()
    assert not at.exception and any("Aydınlatma" in m.value for m in at.markdown)
    next(b for b in at.button if b.label == "Kaydı aç").click().run()
    assert not at.exception and any("Aydınlatma" in m.value for m in at.success)
    at.toggle[0].set_value(True).run()
    assert not at.exception
    at.text_area[1].input("Gül Sokak'ta yolda büyük bir çukur var")
    next(b for b in at.button if b.label == "Kaydet").click().run()
    assert not at.exception and veri.exists() and at.success
    next(b for b in at.button if b.label == "Çözüldü olarak işaretle").click().run()
    assert not at.exception and not [w.value for w in at.warning]
    at.slider[0].set_value(0.8).run()
    at.multiselect[0].set_value(["Zafer"]).run()
    assert not at.exception and not [w.value for w in at.warning]
    veri.unlink()


def test_kategori_onerisi():
    from src import siniflandirma as sf
    df = an.hazirla(pd.read_csv(Path(APP).parent / "data" / "belediye_sentetik_veri.csv"))[0]
    model = sf.egit(df)
    beklenen = {"Sokağımızdaki lamba üç gecedir yanmıyor": "Aydınlatma", "Musluktan sarı su akıyor": "Su ve Kanalizasyon",
                "Mahallede köpek sürüsü dolaşıyor": "Başıboş Hayvan"}
    for metin, kategori in beklenen.items():
        assert sf.oner(model, metin)[0][0] == kategori
    assert sf.oner(model, "???") == []
    benzer = sf.benzer_kapananlar(df, "Sokak lambası yanmıyor", "Aydınlatma")
    assert len(benzer) and benzer["Kapanis_Tarihi"].notna().all()
    b = sf.basari(df)
    assert b["dogruluk"] > b["en_sik"]
    assert sf.egit(df.head(20)) is None


def test_yayinda_veri_oturumda_kalir(monkeypatch):
    monkeypatch.setenv("KENTNABIZ_YAYIN", "1")
    dosya = Path(APP).parent / "data" / "kullanici_verisi.csv"
    once = dosya.stat().st_mtime_ns if dosya.exists() else None

    def giris():
        at = AppTest.from_file(APP, default_timeout=120).run()
        at.text_input[0].input("admin")
        at.text_input[1].input("kentnabiz2026")
        return at.button[0].click().run()

    at = giris()
    at.text_area[1].input("Gül Sokak'ta yolda büyük bir çukur var, araçlar zarar görüyor.")
    next(b for b in at.button if b.label == "Kaydet").click().run()
    assert not at.exception and at.success and any("güncellenen" in c.value for c in at.caption)
    assert (dosya.stat().st_mtime_ns if dosya.exists() else None) == once  # diske yazılmadı
    assert any("sentetik örnek veri" in c.value for c in giris().caption)  # başka ziyaretçi görmez
