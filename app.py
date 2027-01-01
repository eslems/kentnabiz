"""KentNabız - Belediye Şikayet Analizi ve İyileşme Takip Sistemi"""
import datetime as dt
import hashlib
import hmac
import html
import logging
import os
import time
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

import generate_data
from adapt_real_data import donustur, maskele
from src import analytics as an
from src import siniflandirma as sf

if hasattr(time, "tzset"):  # bulut sunucuları UTC çalışır
    os.environ["TZ"] = "Europe/Istanbul"
    time.tzset()

KOK = Path(__file__).parent
SENTETIK = KOK / "data" / "belediye_sentetik_veri.csv"
KULLANICI = KOK / "data" / "kullanici_verisi.csv"
# İnternette yayındayken yüklenen veri diske yazılmaz, yalnızca yükleyen ziyaretçinin oturumunda kalır
YAYIN = os.getenv("KENTNABIZ_YAYIN") == "1" or Path("/mount/src").exists()  # ikincisi: Streamlit Cloud

st.set_page_config(page_title="KentNabız", page_icon="💓", layout="wide")

YAZI = "Sora, 'Segoe UI', 'Source Sans Pro', Arial, sans-serif"
KOYU, YESIL, MERCAN, SOLUK = "#0B2F3A", "#0F766E", "#C8432A", "#B9C8C6"
PANEL_YUKSEKLIK = 520  # Genel Bakış'ta grafik ve öncelik listesi aynı boyda
NABIZ = "0,22 70,22 85,8 100,36 118,2 134,30 146,22 300,22"

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@400;600;800&display=swap');
html, body, .stApp, input, textarea, button {font-family:Sora,'Segoe UI','Source Sans Pro',Arial,sans-serif}
header[data-testid="stHeader"] {background:transparent}
.block-container {padding-top:2.2rem; max-width:1250px}
.stApp h2, .stApp h3 {color:#0B2F3A; letter-spacing:-.01em}
.hero {display:grid; grid-template-columns:minmax(230px,1fr) 1.6fr; gap:28px; align-items:center; background:#0B2F3A;
  color:#fff; border-radius:22px; padding:22px 30px; margin-bottom:18px; overflow:hidden}
.hero h1 {color:#fff; font-weight:800; font-size:2rem; margin:0; padding:0}
.hero p {color:#CDE9E4; margin:4px 0 0}
.hero svg {width:100%; height:72px; display:block}
.hero small {color:#9CC4BE; font-size:.75rem}
.hero.giris {grid-template-columns:1fr; padding:30px}
.nabiz {fill:none; stroke:#FF8A70; stroke-width:2.5; stroke-linejoin:round; vector-effect:non-scaling-stroke;
  animation:ciz 1.8s ease-out}
@keyframes ciz {from {clip-path:inset(-10% 100% -10% 0)} to {clip-path:inset(-10% 0 -10% 0)}}
.kartlar {display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:14px; margin:8px 0 16px}
.kart {background:#fff; border-radius:12px; padding:16px 18px; box-shadow:0 2px 10px rgba(11,47,58,.06)}
.kart span {font-size:.8rem; color:#4A6070}
.kart b {display:block; font-size:1.7rem; color:#0B2F3A; font-variant-numeric:tabular-nums}
.kart.vurgu {background:#0F766E} .kart.vurgu span {color:#DDF1EE} .kart.vurgu b {color:#fff}
.kart.uyari b {color:#C8432A}
.oncelik {background:#fff; border-radius:12px; padding:14px 20px 6px; box-shadow:0 2px 10px rgba(11,47,58,.06);
  min-height:520px; box-sizing:border-box; display:flex; flex-direction:column; justify-content:space-between}
.stApp .oncelik h3 {font-size:1rem; margin:0; padding:0 0 4px}
.satir {display:grid; grid-template-columns:1fr auto; gap:4px 16px; padding:14px 0; border-bottom:1px solid #E3ECEA}
.satir:last-child {border:0}
.satir b {color:#0B2F3A} .satir span {color:#4A6070; font-size:.85rem}
.satir .sayi {color:#C8432A; font-weight:800; font-size:1.05rem; text-align:right}
.cubuk {grid-column:1/-1; height:6px; border-radius:6px; background:#E3ECEA}
.cubuk i {display:block; height:6px; border-radius:6px; background:#C8432A}
.cift {display:grid; grid-template-columns:1fr auto 1fr; gap:14px; align-items:stretch; margin:10px 0 18px}
.kayit {background:#fff; border-radius:12px; padding:16px 20px; border-top:4px solid #0F766E;
  box-shadow:0 2px 10px rgba(11,47,58,.06); overflow-wrap:anywhere}
.kayit.geri {border-color:#C8432A}
.kayit b {color:#0F766E; font-size:1rem} .kayit.geri b {color:#C8432A}
.kayit span {display:block; color:#4A6070; font-size:.82rem; margin-top:2px}
.stApp .kayit p {color:#0B2F3A; font-size:1rem; line-height:1.55; margin:12px 0 0}
.ara {align-self:center; text-align:center; color:#4A6070; font-size:.82rem; min-width:120px}
.ara b {display:block; color:#0B2F3A; font-size:1.25rem; font-variant-numeric:tabular-nums}
.ara div + div {margin-top:10px}
.stApp p.cumle {font-size:1.35rem; line-height:1.5; color:#0B2F3A; font-weight:600; margin:14px 0 6px; max-width:none}
.cumle em {font-style:normal; color:#C8432A}
.stTabs [role="tablist"] {gap:8px; border:0}
.stTabs [role="tab"] {background:#fff; border:1px solid #C5D3D0; border-radius:8px; padding:6px 18px}
.stTabs [role="tab"][aria-selected="true"] {background:#0B2F3A; border-color:#0B2F3A}
.stTabs [role="tab"][aria-selected="true"] p {color:#fff}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"], .stTabs .react-aria-SelectionIndicator {display:none}
[data-testid="stForm"] {background:#fff; border:0; border-radius:18px; box-shadow:0 2px 10px rgba(11,47,58,.07)}
[data-testid="stPlotlyChart"] {border-radius:12px; overflow:hidden}
.stButton button, .stFormSubmitButton button, .stDownloadButton button {border-radius:999px; font-weight:600}
button:focus-visible, [role="tab"]:focus-visible, input:focus-visible {outline:3px solid #E3A008; outline-offset:2px}
@media (max-width:640px) {
  .block-container {padding-left:1rem; padding-right:1rem}
  .hero {grid-template-columns:1fr; gap:12px; padding:20px}
  .hero svg {height:48px}
  .kartlar {grid-template-columns:1fr 1fr; gap:10px}
  .kart {padding:12px 14px} .kart b {font-size:1.3rem}
  .oncelik {min-height:0}
  .cift {grid-template-columns:1fr}
  .ara {display:flex; justify-content:space-around; gap:8px} .ara div + div {margin-top:0} .ara b {font-size:1.05rem}
  .stApp p.cumle {font-size:1.1rem}
  .kart.vurgu {grid-column:1/-1}
}
@media (prefers-reduced-motion:reduce) {.nabiz {animation:none}}
</style>""", unsafe_allow_html=True)


HARITA_ZEMINI = "https://basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png"
AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
AYLAR_TAM = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
# (düğme, cümle): son örnek bilerek belirsizdir, modelin "emin değilim" dediğini gösterir
ORNEKLER = {
    "tr": [("Yol çukuru", "Yolun ortasında büyük bir çukur var, araçlar zarar görüyor."),
           ("Aydınlatma", "Sokağımızdaki lamba üç gecedir yanmıyor."),
           ("Belirsiz anlatım", "Evimizin önü çok kötü durumda, ilgilenin.")],
    "en": [("Yol çukuru", "There is a big pothole in the road in front of my house."),
           ("Aydınlatma", "The street light has been out for three nights."),
           ("Belirsiz anlatım", "It has been like this for weeks, nobody came.")]}
TABLO_ADLARI = {"Gorev_No": "Kayıt", "Kapanis_Tarihi": "Kapanış", "Sikayet_Metni": "Şikayet",
                "Son_3_Ay_Ort": "Son 3 ay ortalaması", "Oneri": "Öneri", "Yogun_Aylar": "Yoğun aylar", "Zirve_Ayi": "Zirve ayı",
                "Zirve_Kati": "Zirve (ortalamanın katı)", "Onceki_Gorev_No": "Önceki kayıt",
                "Tekrar_Gorev_No": "Tekrar kaydı", "Uzaklik_m": "Uzaklık (m)", "Gecen_Gun": "Geçen gün",
                "Onceki_Metin": "Önceki metin", "Tekrar_Metin": "Tekrar metni"}


def tr_sayi(deger):
    """1234.5 -> 1.234,5"""
    return f"{deger:,}".translate(str.maketrans(",.", ".,"))


def tablo_goster(df):
    adlar = {s: TABLO_ADLARI.get(s, s.replace("_", " ")) for s in df.columns}
    st.dataframe(df.rename(columns=adlar), hide_index=True, width="stretch")


def baslik(alt, noktalar=NABIZ, aciklama="", sinif=""):
    st.markdown(f'<div class="hero {sinif}"><div><h1>KentNabız</h1><p>{alt}</p></div><div>'
                f'<svg viewBox="0 0 300 40" preserveAspectRatio="none" aria-hidden="true"><polyline class="nabiz" '
                f'points="{noktalar}"/></svg><small>{aciklama}</small></div></div>', unsafe_allow_html=True)


def nabiz_cizgisi(df):
    """Haftalık şikayet sayısını başlıktaki nabız çizgisine çevirir."""
    t = df["Acilis_Tarihi"].dropna()
    hafta = t.dt.to_period("W").value_counts().sort_index()[1:-1]  # ilk ve son hafta yarım kalabilir
    if len(hafta) < 4:
        return NABIZ, ""
    hafta = hafta.reindex(pd.period_range(hafta.index[0], hafta.index[-1], freq="W"), fill_value=0)[-104:]
    taban, tepe = hafta.min(), max(hafta.max(), hafta.min() + 1)
    adim = 300 / (len(hafta) - 1)
    noktalar = " ".join(f"{i * adim:.1f},{37 - 34 * (v - taban) / (tepe - taban):.1f}" for i, v in enumerate(hafta))
    return noktalar, f"Şehrin nabzı: son {len(hafta)} haftada gelen şikayetler"


def kartlar(liste):
    """(ad, değer) veya (ad, değer, "vurgu" / "uyari")"""
    st.markdown('<div class="kartlar">' + "".join(
        f'<div class="kart {stil[0] if stil else ""}"><span>{ad}</span><b>{deger}</b></div>'
        for ad, deger, *stil in liste) + "</div>", unsafe_allow_html=True)


# ---------- Giriş ----------
def ozet(parola):
    return hashlib.pbkdf2_hmac("sha256", parola.encode(), b"kentnabiz", 100_000)


def giris_ekrani():
    _, orta, _ = st.columns([1, 1.4, 1])
    with orta:
        baslik("Kapatılan şikayet gerçekten çözüldü mü?", sinif="giris")
        with st.form("giris"):
            ad = st.text_input("Kullanıcı adı")
            parola = st.text_input("Parola", type="password")
            tamam = st.form_submit_button("Giriş yap", type="primary", width="stretch")
        dogru_ad = os.getenv("KENTNABIZ_KULLANICI", "admin")
        dogru_parola = os.getenv("KENTNABIZ_SIFRE", "kentnabiz2026")
        if tamam:
            if hmac.compare_digest(ad.strip().encode(), dogru_ad.encode()) and \
                    hmac.compare_digest(ozet(parola), ozet(dogru_parola)):
                st.session_state.oturum_acik = True
                st.rerun()
            st.error("Kullanıcı adı veya parola hatalı.")
        if "KENTNABIZ_SIFRE" not in os.environ:
            st.caption("Demo hesabı: admin / kentnabiz2026")


# ---------- Veri ----------
@st.cache_data(show_spinner=False)
def veri_yukle(yol, degisim_zamani):
    return an.hazirla(an.dosya_oku(yol))


@st.cache_data(show_spinner="Benzer şikayetler taranıyor...")
def tekrar_hesapla(df, esik, gun, mesafe):
    return an.tekrar_bul(df, esik, gun, mesafe)


@st.cache_resource(show_spinner="Model şikayetlerden öğreniyor...", max_entries=2)
def model_hazirla(df):
    return sf.egit(df)


@st.cache_data(show_spinner="Model sınanıyor...", max_entries=2)
def model_basarisi(df):
    return sf.basari(df)


@st.cache_data(show_spinner=False, max_entries=4)
def oturum_verisi(df):
    return an.hazirla(df)


def aktif_veri():
    if YAYIN and "veri" in st.session_state:
        return *oturum_verisi(st.session_state.veri), True
    yol = KULLANICI if not YAYIN and KULLANICI.exists() else SENTETIK
    if not yol.exists():
        generate_data.kaydet()
    df, uyarilar = veri_yukle(str(yol), yol.stat().st_mtime_ns)
    return df, uyarilar, yol == KULLANICI


def veriyi_kaydet(df):
    if YAYIN:
        st.session_state.veri = df[an.SUTUNLAR].copy()
        return
    KULLANICI.parent.mkdir(exist_ok=True)
    gecici = KULLANICI.with_suffix(".tmp")
    df[an.SUTUNLAR].to_csv(gecici, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d %H:%M")
    gecici.replace(KULLANICI)


def veriyi_sil():
    st.session_state.pop("veri", None)
    if not YAYIN:
        KULLANICI.unlink(missing_ok=True)


def tekrar_aciklamasi(t):
    return (f"{tr_sayi(len(t))} tekrar şikayet, kapatılmış {tr_sayi(t['Onceki_Gorev_No'].nunique())} kayda bağlı. "
            "Bir kapatmanın ardından birden fazla şikayet gelebilir; iyileşme oranında her kapatma bir kez sayılır.")


def yeni_no(adet=1):
    damga = dt.datetime.now().strftime("%y%m%d%H%M%S%f")
    return [f"KN-{damga}-{i + 1}" for i in range(adet)]


def grafik(fig, yukseklik=360):
    fig.update_layout(height=yukseklik, margin=dict(l=20, r=20, t=56, b=52), paper_bgcolor="#FFFFFF",
                      plot_bgcolor="#FFFFFF", font=dict(family=YAZI, color="#3F5660", size=13), legend_title_text="",
                      title=dict(x=0.02, xanchor="left", font=dict(size=16, color=KOYU)),
                      legend=dict(orientation="h", y=1.0, yanchor="bottom", x=1, xanchor="right"),
                      hoverlabel=dict(font_family=YAZI))
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False})


def ay_ekseni(fig, aylar):
    """Ay adlarını Türkçe yazar. Üç yıldan uzun veride yalnızca ocakları, kısa veride en fazla 6 etiket gösterir."""
    aylar = [pd.Timestamp(a) for a in sorted(pd.to_datetime(aylar).unique())]
    ocaklar = [a for a in aylar if a.month == 1]
    aylar = ocaklar if len(ocaklar) >= 3 else aylar[::max(1, -(-len(aylar) // 6))]
    fig.update_xaxes(tickvals=aylar, ticktext=[f"{AYLAR[a.month - 1]} {a.year}" for a in aylar])


# ---------- Sekmeler ----------
def sekme_trend(df):
    if df.empty:
        st.info("Seçilen filtrelere uyan kayıt yok.")
        return
    k = an.kpi(df)
    kartlar([("Toplam şikayet", tr_sayi(k["toplam"])), ("Açık kayıt", tr_sayi(k["acik"])),
             ("Çözüm oranı", f"%{tr_sayi(k['cozum_orani'])}"),
             ("Medyan çözüm süresi", "-" if k["medyan_saat"] is None else f"{tr_sayi(k['medyan_saat'])} saat")])
    if df["Acilis_Tarihi"].isna().all():
        st.warning("Kayıtlarda açılış tarihi olmadığı için zaman analizi yapılamıyor.")
    else:
        trend = an.aylik_trend(df)
        toplam = trend.groupby("Kategori")["Sikayet"].sum().sort_values(ascending=False)
        secili = st.selectbox("Öne çıkarılacak kategori", list(toplam.index))
        cizgi = px.line(trend, x="Ay", y="Sikayet", color="Kategori", labels={"Sikayet": "Şikayet", "Ay": ""},
                        title=f"Aylık şikayet: {secili}")
        cizgi.for_each_trace(lambda z: z.update(line=dict(color=YESIL, width=3.5) if z.name == secili
                                                else dict(color=SOLUK, width=1.3)))
        cizgi.data = sorted(cizgi.data, key=lambda z: z.name == secili)
        cizgi.update_layout(showlegend=False)
        ay_ekseni(cizgi, trend["Ay"])
        grafik(cizgi)
        st.caption("Son ay henüz tamamlanmamışsa grafikteki düşüş yanıltıcı olabilir.")
        isi = px.imshow(an.gun_saat(df), aspect="auto", color_continuous_scale="Teal", title="Hangi gün, hangi saatte?",
                        labels=dict(x="Saat", y="", color="Şikayet"))
        isi.update_layout(coloraxis_showscale=False)
        grafik(isi)
        t = an.gun_saat(df)
        gun, saat = t.stack().idxmax()
        st.caption(f"En yoğun zaman dilimi: {gun} {saat:02d}:00-{saat:02d}:59.")
    sol, sag = st.columns(2)
    with sol:
        m = df.groupby("Mahalle", as_index=False).size().sort_values("size").tail(12)
        grafik(px.bar(m, x="size", y="Mahalle", orientation="h", title="En çok şikayet gelen mahalleler",
                      color_discrete_sequence=[YESIL], labels={"size": "Şikayet", "Mahalle": ""}), 420)
    with sag:
        s = df.dropna(subset=["Cozum_Suresi_Saat"])
        if s.empty:
            st.info("Çözüm süresi için kapatılmış kayıt gerekiyor.")
        else:
            s = s.groupby("Kategori", as_index=False)["Cozum_Suresi_Saat"].median().sort_values("Cozum_Suresi_Saat")
            grafik(px.bar(s, x="Cozum_Suresi_Saat", y="Kategori", orientation="h", title="Medyan çözüm süresi",
                          color_discrete_sequence=[YESIL], labels={"Cozum_Suresi_Saat": "Saat", "Kategori": ""}), 420)


def sekme_mevsim(tum):
    st.caption("Bu sekme filtrelerden etkilenmez; tüm veriyi kullanır.")
    if tum["Acilis_Tarihi"].isna().all():
        st.warning("Kayıtlarda açılış tarihi olmadığı için mevsim analizi yapılamıyor.")
        return
    yil, isi, ozet = an.mevsimsellik(tum)
    st.subheader("Hangi şikayet hangi ayda artıyor?")
    if not yil:
        st.info("Ayları karşılaştırmak için en az 12 tamamlanmış ay gerekiyor.")
    else:
        if yil < an.MIN_YIL:
            st.info(f"Veride {yil} tam yıl var. Harita yalnızca fikir verir; bir artışa mevsimsel demek için en az "
                    f"{an.MIN_YIL} yıl gerekir.")
        sinir = max(1.0, float((isi - 1).abs().max().max()))
        fig = px.imshow(isi, aspect="auto", color_continuous_scale="RdBu_r", zmin=1 - sinir, zmax=1 + sinir,
                        text_auto=".1f", title="Ay yoğunluğu (1 = ortalama ay)",
                        labels=dict(x="", y="", color="Kat"))
        fig.update_layout(coloraxis_showscale=False)
        grafik(fig, 130 + 42 * len(isi))
        tablo_goster(ozet)
        st.caption(f"Mevsimsel: ay, ortalamanın en az %{an.YOGUN_ESIK * 100 - 100:.0f} üstünde ve bu artış yılların en az "
                   f"%{an.YIL_PAYI * 100:.0f}'inde tekrarlanıyor. Kararsız: artış yıldan yıla değişiyor. "
                   f"Kullanılan tam yıl: {yil}.")

    st.subheader("Gelecek ay hazırlık planı")
    hedef, plan = an.hazirlik_plani(tum)
    if plan.empty:
        st.info("Tahmin için en az 3 tamamlanmış ay veri gerekiyor.")
    else:
        st.caption(f"Hedef ay: {hedef.strftime('%m.%Y')}. Son ay ile, geçmiş yıllarda aynı ayın yoğunluğuna "
                   "göre ayarlanmış son 3 ayın ortalamasıdır. Kesin tahmin değil, planlama göstergesidir.")
        tablo_goster(plan)
        basari = an.plan_basarisi(tum)
        if basari:
            ay, sapma, kiyas = basari
            st.caption(f"Geçmişte sınama: son {ay} ay, yalnızca kendinden önceki aylarla tahmin edildi. Ortalama sapma "
                       f"%{tr_sayi(sapma)}; 'gelecek ay bu ayla aynı olur' demenin sapması %{tr_sayi(kiyas)}.")


def tekrar_haritasi(t, tum):
    yer = tum.set_index("Gorev_No")[["Enlem", "Boylam"]]
    n = t.join(yer, on="Tekrar_Gorev_No").dropna(subset=["Enlem", "Boylam"])
    if n.empty:
        return
    n = n.assign(e=n["Enlem"].round(3), b=n["Boylam"].round(3)).groupby(["e", "b"], as_index=False).agg(
        Tekrar=("Kategori", "size"), Kategori=("Kategori", lambda k: k.mode()[0]))
    fig = px.scatter_map(n, lat="e", lon="b", size="Tekrar", size_max=26, hover_name="Kategori", zoom=10.6, opacity=0.65,
                         hover_data={"e": False, "b": False}, color_discrete_sequence=[MERCAN],
                         map_style="white-bg", center={"lat": n["e"].median(), "lon": n["b"].median()},
                         title="Sorunlar nerede geri geliyor?")
    # Zemin ayrı katman: internet yoksa daireler yine görünür
    fig.update_layout(map_layers=[dict(below="traces", sourcetype="raster", source=[HARITA_ZEMINI],
                                       sourceattribution="© OpenStreetMap, © CARTO")])
    grafik(fig, 520)
    st.caption("Her daire yaklaşık 100 metrelik bir noktadaki tekrar sayısını gösterir. Harita zemini internetten yüklenir.")


def sekme_genel(df, tum):
    if df.empty:
        st.info("Seçilen filtrelere uyan kayıt yok.")
        return
    gun, k = 30, an.kpi(df)
    hepsi = tekrar_hesapla(tum, an.varsayilan_esik(tum), gun, 100)
    t = hepsi[hepsi["Onceki_Gorev_No"].isin(set(df["Gorev_No"]))]
    referans = tum[["Acilis_Tarihi", "Kapanis_Tarihi"]].max().max()
    tablo = an.iyilesme_tablosu(df, hepsi, gun, "Kategori", referans)
    oran = an.genel_iyilesme(tablo)
    if oran is not None:
        st.markdown(f'<p class="cumle">Kapatılan şikayetlerin <em>%{tr_sayi(round(100 - oran, 1))} kadarı</em> '
                    f'{gun} gün içinde geri geldi.</p>', unsafe_allow_html=True)
    kartlar([("İyileşme oranı", "-" if oran is None else f"%{tr_sayi(oran)}", "vurgu"),
             ("Tekrar şikayet", tr_sayi(len(t)), "uyari"), ("Toplam şikayet", tr_sayi(k["toplam"])),
             ("Açık kayıt", tr_sayi(k["acik"])), ("Çözüm oranı", f"%{tr_sayi(k['cozum_orani'])}")])
    if t.empty:
        st.info("Kapatıldıktan sonra geri gelen şikayet bulunamadı.")
        return
    st.caption(tekrar_aciklamasi(t))
    sol, sag = st.columns([1.35, 1])
    with sol:
        kapanis = df.set_index("Gorev_No")["Kapanis_Tarihi"].dropna()
        kapanis = kapanis[kapanis <= referans - pd.Timedelta(days=gun)]
        ay = kapanis.dt.to_period("M").dt.to_timestamp()
        geri = pd.Series(ay.index.isin(t["Onceki_Gorev_No"])).map({True: "Geri geldi", False: "Geri gelmedi"})
        d = pd.DataFrame({"Ay": ay.values, "Durum": geri.values})
        d = d.groupby(["Ay", "Durum"], as_index=False).size()
        fig = px.bar(d, x="Ay", y="size", color="Durum", title="Kapatılan şikayetler, aylık",
                     color_discrete_map={"Geri geldi": MERCAN, "Geri gelmedi": "#A9CFCA"},
                     category_orders={"Durum": ["Geri geldi", "Geri gelmedi"]}, labels={"size": "Şikayet", "Ay": ""})
        ay_ekseni(fig, d["Ay"])
        grafik(fig, PANEL_YUKSEKLIK)
    with sag:
        ilk = t.groupby(["Mahalle", "Kategori"]).size().sort_values(ascending=False).head(5)
        st.markdown('<div class="oncelik"><h3>Önce buraya bakın</h3>' + "".join(
            f'<div class="satir"><div><b>{html.escape(str(kat))}</b><br><span>{html.escape(str(mah))}</span></div>'
            f'<div class="sayi">{adet} tekrar</div><div class="cubuk"><i style="width:{100 * adet / ilk.iloc[0]:.0f}%"></i></div></div>'
            for (mah, kat), adet in ilk.items()) + "</div>", unsafe_allow_html=True)
    st.caption("Öncelik listesi: kapatıldıktan sonra en çok geri gelen mahalle ve kategori ikilileri. "
               "Ayrıntılar Tekrarlayan Sorunlar sekmesinde.")
    hedef, plan = an.hazirlik_plani(tum)
    artan = plan[plan["Tahmin"] > plan["Son_3_Ay_Ort"] * 1.1] if len(plan) else plan
    if len(artan):
        st.info(f"{AYLAR_TAM[hedef.month - 1]} {hedef.year} için artış beklenen kategoriler: "
                + ", ".join(artan["Kategori"].astype(str)) + ". Planlama göstergesidir, kesin tahmin değildir.")


def kayit_karti(baslik_, kayit, sinif=""):
    tarih = lambda z: "-" if pd.isna(z) else f"{z.day} {AYLAR_TAM[z.month - 1]} {z.year}"
    metin = " ".join(str(kayit["Sikayet_Metni"]).split())
    return (f'<div class="kayit {sinif}"><b>{baslik_}</b><span>Kayıt {html.escape(str(kayit["Gorev_No"]))}</span>'
            f'<span>Açılış: {tarih(kayit["Acilis_Tarihi"])} · Kapanış: {tarih(kayit["Kapanis_Tarihi"])}</span>'
            f'<p>{html.escape(metin)}</p></div>')


@st.fragment
def esleme_inceleme(t, tum):
    """Tabloda seçilen eşleşmeyi yan yana iki kartta gösterir. Fragment: seçim yalnızca bu bölümü yeniler."""
    st.subheader("Eşleşmeyi kendiniz görün")
    st.caption("Tablodan bir satır seçin; iki şikayet yan yana açılır. Benzerlik, adres ve kalıp sözler "
               "çıkarıldıktan sonra hesaplanır.")
    # Eşit benzerlikte ayrıntılı ama tek bakışta okunan anlatımlar önce gelir
    boy = t["Onceki_Metin"].str.len() + t["Tekrar_Metin"].str.len()
    t = (t.assign(_boy=boy.where(boy <= 300, 0))
         .sort_values(["Benzerlik", "_boy"], ascending=False).drop(columns="_boy").reset_index(drop=True))
    kartlar_yeri = st.container()
    adlar = {s: TABLO_ADLARI.get(s, s.replace("_", " ")) for s in t.columns}
    # Anahtar listeye bağlı: ayar değişince eski seçim başka bir satırı göstermesin
    anahtar = hashlib.md5("|".join(t["Onceki_Gorev_No"] + t["Tekrar_Gorev_No"]).encode()).hexdigest()
    secim = st.dataframe(t.dropna(axis=1, how="all").rename(columns=adlar), hide_index=True, width="stretch",
                         on_select="rerun", selection_mode="single-row", key=f"esleme_{anahtar}")
    satir = t.iloc[secim.selection.rows[0] if secim.selection.rows else 0]
    kayitlar = tum.drop_duplicates("Gorev_No").set_index("Gorev_No", drop=False)
    bilgi = [(tr_sayi(satir["Gecen_Gun"]), "gün sonra"), (tr_sayi(satir["Benzerlik"]), "metin benzerliği (en çok 1)")]
    if pd.notna(satir["Uzaklik_m"]):
        bilgi.insert(1, (f"{satir['Uzaklik_m']:.0f} m", "uzakta"))
    with kartlar_yeri:
        st.markdown(f"**{html.escape(satir['Kategori'])}**, {html.escape(satir['Mahalle'])}")
        st.markdown('<div class="cift">' + kayit_karti("Önceki şikayet (kapatıldı)", kayitlar.loc[satir["Onceki_Gorev_No"]])
                    + '<div class="ara">' + "".join(f"<div><b>{d}</b>{ad}</div>" for d, ad in bilgi) + "</div>"
                    + kayit_karti("Tekrar şikayeti", kayitlar.loc[satir["Tekrar_Gorev_No"]], "geri") + "</div>",
                    unsafe_allow_html=True)


@st.fragment
def etki_simulatoru(kat, yil):
    st.subheader("Geri dönüşler azalırsa ne kazanılır?")
    if yil < 0.5:
        st.info("Yıllık hesap için en az 6 aylık kapatılmış kayıt gerekir.")
        return
    kat = kat[kat["Tekrarlayan"] > 0].sort_values("Tekrarlayan", ascending=False)
    a, b, c = st.columns(3)
    secili = a.selectbox("Kategori", [*kat["Kategori"], "Tüm kategoriler"], help="En çok geri gelen kategori ilk sırada.")
    azalma = b.slider("Geri dönüşteki azalma (%)", 0, 100, 25, 5)
    kisi_saat = c.number_input("Bir müdahale kaç kişi-saat?", 0.5, 40.0, 2.0, 0.5,
                               help="Varsayım: iki kişilik ekip, bir saat. Kendi değerinizi yazın.")
    s = kat if secili == "Tüm kategoriler" else kat[kat["Kategori"] == secili]
    e = an.etki_hesabi(s["Cozulen"].sum(), s["Tekrarlayan"].sum(), yil, azalma, kisi_saat)
    kartlar([("Kazanılan süre, yılda", f"{tr_sayi(round(e['saat']))} kişi-saat", "vurgu"),
             ("Önlenen ek müdahale, yılda", tr_sayi(round(e["onlenen"]))),
             ("Bugün geri gelen çözüm, yılda", tr_sayi(round(e["yillik"])), "uyari"),
             ("İyileşme oranı", f"%{tr_sayi(e['oran'])} → %{tr_sayi(e['yeni_oran'])}")])
    st.caption("Bu bir tahmin değil, varsayıma dayalı hesaptır: geri gelen her çözüm bir ek müdahale sayılır. "
               f"Yıllık değerler {tr_sayi(round(yil, 1))} yıllık kapanış kaydının ortalamasıdır.")


def sekme_tekrar(df, tum):
    konumlu = an.koordinatli(tum)
    a, b, *c = st.columns(3 if konumlu else 2)
    esik = a.slider("Benzerlik eşiği", 0.0, 0.80, an.varsayilan_esik(tum), 0.05, key=f"esik_{konumlu}",
                    help="Yükseldikçe yalnızca çok benzer metinler eşleşir.")
    gun = b.slider("Kapanıştan sonra izleme penceresi (gün)", 7, 90, 30, 1)
    mesafe = c[0].slider("Aynı sokakta en fazla uzaklık (metre)", 25, 500, 100, 25) if konumlu else 100
    hepsi = tekrar_hesapla(tum, esik, gun, mesafe)
    ids = set(df["Gorev_No"])
    t = hepsi[hepsi["Onceki_Gorev_No"].isin(ids)]
    referans = tum[["Acilis_Tarihi", "Kapanis_Tarihi"]].max().max()
    kat = an.iyilesme_tablosu(df, hepsi, gun, "Kategori", referans)
    oran = an.genel_iyilesme(kat)
    kartlar([("İyileşme oranı", "-" if oran is None else f"%{tr_sayi(oran)}"), ("Tespit edilen tekrar", tr_sayi(len(t))),
             ("İzlenen çözüm", tr_sayi(int(kat["Cozulen"].sum())) if len(kat) else 0)])
    st.caption("İyileşme oranı: izleme penceresi tamamen dolmuş çözümlerden, benzer şikayeti tekrar gelmeyenlerin "
               "yüzdesi. Penceresi dolmayan kayıtlar hesaba katılmaz. " + tekrar_aciklamasi(t))
    if oran is None:
        st.info("Bu pencere için yeterince eski, kapatılmış kayıt yok.")
    else:
        sol, sag = st.columns(2)
        for kolon, grup in ((sol, "Kategori"), (sag, "Mahalle")):
            with kolon:
                tablo = an.iyilesme_tablosu(df, hepsi, gun, grup, referans)
                tablo = tablo[tablo["Cozulen"] >= min(20, tablo["Cozulen"].max())].head(12)
                fig = px.bar(tablo, x="Iyilesme_Orani", y=grup, orientation="h", range_x=[0, 100],
                             hover_data=["Cozulen", "Tekrarlayan"], color_discrete_sequence=[YESIL],
                             title=f"{grup} bazında iyileşme (%)", labels={"Iyilesme_Orani": "%", grup: ""})
                fig.update_traces(marker_color=[MERCAN if i == 0 else YESIL for i in range(len(tablo))])
                grafik(fig, max(320, 90 + 28 * min(len(tablo), 12)))
    if t.empty:
        st.info("Bu ayarlarla tekrar eden şikayet bulunamadı.")
        return
    if konumlu:
        tekrar_haritasi(t, tum)
    esleme_inceleme(t, tum)
    st.download_button("Raporu indir (CSV)", an.guvenli_csv(t), "tekrar_raporu.csv", "text/csv", type="primary")
    if kat["Tekrarlayan"].sum() > 0:
        etki_simulatoru(kat, an.izlenen_yil(df, gun, referans))


def turkce_mi(df):
    """Örnek şikayetler yüklü verinin dilinde gösterilir."""
    return df["Sikayet_Metni"].head(500).str.contains("[çğıöşüÇĞİÖŞÜ]").mean() > 0.3


def ornek_sec(cumle):
    st.session_state.anlatim = st.session_state.oneri_metni = cumle


def sekme_yonlendirme(tum, kullanici_verisi):
    if "yonlendirme_mesaji" in st.session_state:
        st.success(st.session_state.pop("yonlendirme_mesaji"))
    st.subheader("Şikayeti yazın, yapay zekâ kategorisini ve birimini önersin")
    st.caption("Model, yüklü verideki geçmiş şikayetlerden öğrenir. Şikayeti, yüklü verinin dilinde yazın.")
    with st.container(horizontal=True, vertical_alignment="center"):
        st.markdown("Örnek deneyin:", width="content")
        for ad, cumle in ORNEKLER["tr" if turkce_mi(tum) else "en"]:
            st.button(ad, key=f"ornek_{ad}", on_click=ornek_sec, args=(cumle,))
    with st.form("oneri"):
        metin = st.text_area("Vatandaşın anlatımı", key="anlatim", placeholder="Örn. Sokağımızdaki lamba üç gecedir yanmıyor.")
        sor = st.form_submit_button("Öneri al", type="primary")
    if sor:
        st.session_state.pop("oneri_metni", None)
        if len(metin.strip()) < 10:
            st.warning("Şikayet metni en az 10 karakter olmalı.")
        else:
            st.session_state.oneri_metni = maskele(metin)
    metin = st.session_state.get("oneri_metni")
    if metin:
        model = model_hazirla(tum[["Sikayet_Metni", "Kategori"]])
        liste = sf.oner(model, metin) if model is not None else []
        if model is None:
            st.info("Öğrenmek için en az iki kategoride 30'ar kayıt gerekir.")
        elif not liste:
            st.info("Metinde modelin tanıdığı bir ifade yok. Kategoriyi elle seçin.")
        if liste:
            oneri_goster(tum, metin, liste)
    if st.toggle("Modelin başarısını göster"):
        b = model_basarisi(tum[["Sikayet_Metni", "Kategori", "Acilis_Tarihi"]])
        if b is None:
            st.info("Sınama için yeterli kayıt yok.")
            return
        kartlar([("Doğruluk", f"%{tr_sayi(round(100 * b['dogruluk'], 1))}", "vurgu"),
                 ("Dengeli başarı (makro F1)", f"%{tr_sayi(round(100 * b['f1'], 1))}"),
                 ("Hep en sık kategoriyi seçseydi", f"%{tr_sayi(round(100 * b['en_sik'], 1))}"),
                 ("Sınanan yeni kayıt", tr_sayi(b["sinama"]))])
        t = b["kategoriler"].assign(Oran=lambda x: 100 * x["Dogru_Bulunan"]).sort_values("Oran")
        grafik(px.bar(t, x="Oran", y="Kategori", orientation="h", title="Doğru bulunan şikayetler (%)",
                      color_discrete_sequence=[YESIL], labels={"Oran": "%", "Kategori": ""}), 340)
        st.caption(f"Model eski {tr_sayi(b['egitim'])} kayıtla öğrendi, hiç görmediği en yeni {tr_sayi(b['sinama'])} kaydı "
                   "tahmin etti." + ("" if kullanici_verisi else " Bu sonuç sentetik cümlelerle alındı; gerçek veride "
                                     "başarı daha düşük olur."))


def oneri_goster(tum, metin, liste):
    ilk, olasilik, birim = liste[0]
    emin = olasilik >= sf.GUVEN_ESIGI
    kartlar([("Önerilen kategori", html.escape(ilk), "vurgu" if emin else "uyari"), ("İlgili birim", html.escape(birim)),
             ("Modelin güveni", f"%{100 * olasilik:.0f}")])
    if not emin:
        st.warning("Model emin değil. Kaydetmeden önce kategoriyi kontrol edin.")
    benzer = sf.benzer_kapananlar(tum, metin, ilk)
    if len(benzer):
        st.markdown("**Daha önce kapatılmış benzer şikayetler**")
        tablo_goster(benzer[["Gorev_No", "Mahalle", "Kapanis_Tarihi", "Sikayet_Metni"]])
    with st.form("oneri_kaydet"):
        sol, sag = st.columns(2)
        kategoriler = [k for k, _, _ in liste] + sorted(set(tum["Kategori"]) - {k for k, _, _ in liste})
        kategori = sol.selectbox("Kategori (değiştirebilirsiniz)", kategoriler)
        mahalle = sag.selectbox("Mahalle", sorted(tum["Mahalle"].unique()))
        if st.form_submit_button("Kaydı aç"):
            no = yeni_no()[0]
            satir = {"Gorev_No": no, "Acilis_Tarihi": pd.Timestamp.now().floor("min"), "Kapanis_Tarihi": pd.NaT,
                     "Mahalle": mahalle, "Kategori": kategori, "Sikayet_Metni": metin, "Durum": "Açık",
                     "Kaynak": "Manuel"}
            veriyi_kaydet(pd.concat([tum[an.SUTUNLAR], pd.DataFrame([satir])], ignore_index=True))
            st.session_state.pop("oneri_metni")
            st.session_state.yonlendirme_mesaji = f"{no} açıldı: {kategori}, {sf.BIRIMLER.get(kategori, 'birim tanımlı değil')}."
            st.rerun()


def sekme_veri(tum, kullanici_verisi):
    if "mesaj" in st.session_state:
        st.success(st.session_state.pop("mesaj"))
    st.subheader("Toplu yükleme")
    st.caption("CSV veya Excel. Zorunlu: şikayet metni. Zaman analizi için açılış tarihi de gerekir. "
               "İsim ve telefon sütunları kaydedilmez."
               + (" Bu yayında dosyanız yalnızca sizin oturumunuzda tutulur; yine de kişisel veri yüklemeyin." if YAYIN else ""))
    dosya = st.file_uploader("Dosya seç", type=["csv", "xlsx"])
    mod = st.radio("Yükleme biçimi", ["Yalnızca bu dosyayı kullan", "Mevcut veriye ekle"], horizontal=True)
    if dosya and st.button("Yükle", type="primary"):
        try:
            yeni = donustur(an.dosya_oku(dosya))
            bos = yeni["Gorev_No"].isna()
            yeni.loc[bos, "Gorev_No"] = yeni_no(int(bos.sum()))
            yeni, uyarilar = an.hazirla(yeni)
            if yeni.empty:
                raise an.VeriHatasi("Dosyada kullanılabilir satır kalmadı.")
            if mod == "Mevcut veriye ekle":
                guncellenen = int(yeni["Gorev_No"].isin(tum["Gorev_No"]).sum())
                if guncellenen:
                    uyarilar.append(f"{guncellenen} mevcut kayıt aynı Gorev_No ile güncellendi.")
                yeni = an.hazirla(pd.concat([tum[an.SUTUNLAR], yeni[an.SUTUNLAR]], ignore_index=True))[0]
            veriyi_kaydet(yeni)
            st.session_state.mesaj = " ".join([f"Yüklendi. Toplam {len(yeni)} kayıt.", *uyarilar])
            st.rerun()
        except an.VeriHatasi as e:
            st.warning(str(e))

    sol, sag = st.columns(2)
    with sol:
        st.subheader("Yeni şikayet")
        with st.form("yeni", clear_on_submit=False):
            mahalle = st.selectbox("Mahalle", sorted(set(generate_data.MAHALLELER) | set(tum["Mahalle"])))
            kategori = st.selectbox("Kategori", sorted(set(generate_data.KATALOG) | set(tum["Kategori"])))
            metin = st.text_area("Şikayet metni", placeholder="Örn. Gül Sokak'ta yolda büyük bir çukur var.")
            tarih = st.date_input("Açılış tarihi", dt.date.today(), max_value=dt.date.today())
            saat = st.time_input("Saat", "now")
            ekle = st.form_submit_button("Kaydet", type="primary")
        if ekle:
            if len(metin.strip()) < 10:
                st.warning("Şikayet metni en az 10 karakter olmalı.")
            else:
                no = yeni_no()[0]
                satir = {"Gorev_No": no, "Acilis_Tarihi": dt.datetime.combine(tarih, saat), "Kapanis_Tarihi": pd.NaT,
                         "Mahalle": mahalle, "Kategori": kategori, "Sikayet_Metni": maskele(metin),
                         "Durum": "Açık", "Kaynak": "Manuel"}
                veriyi_kaydet(pd.concat([tum[an.SUTUNLAR], pd.DataFrame([satir])], ignore_index=True))
                st.session_state.mesaj = f"{no} kaydedildi."
                st.rerun()
    with sag:
        st.subheader("Şikayet kapat")
        acik = tum[tum["Kapanis_Tarihi"].isna()]
        if acik.empty:
            st.info("Açık kayıt yok.")
        else:
            etiket = {r.Gorev_No: f"{r.Gorev_No} | {r.Mahalle} | {str(r.Sikayet_Metni)[:60]}" for r in acik.itertuples()}
            with st.form("kapat"):
                no = st.selectbox("Açık kayıt", list(etiket)[::-1], format_func=etiket.get)
                ktarih = st.date_input("Kapanış tarihi", dt.date.today(), max_value=dt.date.today())
                ksaat = st.time_input("Kapanış saati", "now")
                kapat = st.form_submit_button("Çözüldü olarak işaretle")
            if kapat:
                zaman = pd.Timestamp(dt.datetime.combine(ktarih, ksaat))
                satir = tum["Gorev_No"] == no
                if zaman < tum.loc[satir, "Acilis_Tarihi"].iloc[0]:
                    st.warning("Kapanış, açılıştan önce olamaz.")
                else:
                    d = tum.copy()
                    d.loc[satir, ["Kapanis_Tarihi", "Durum"]] = [zaman, "Çözüldü"]
                    veriyi_kaydet(d)
                    st.session_state.mesaj = f"{no} kapatıldı."
                    st.rerun()

    st.divider()
    st.download_button("Tüm veriyi indir", an.guvenli_csv(tum), "kentnabiz_veri.csv", "text/csv")
    if kullanici_verisi:
        onay = st.checkbox("Yüklenen ve eklenen kayıtların silineceğini onaylıyorum")
        if st.button("Örnek (sentetik) veriye dön", disabled=not onay):
            veriyi_sil()
            st.rerun()


def uygulama():
    tum, uyarilar, kullanici_verisi = aktif_veri()
    baslik("Belediye şikayet analizi ve iyileşme takibi", *nabiz_cizgisi(tum))
    with st.sidebar:
        st.markdown("### Filtreler")
        mahalle = st.multiselect("Mahalle", sorted(tum["Mahalle"].unique()), placeholder="Tümü")
        kategori = st.multiselect("Kategori", sorted(tum["Kategori"].unique()), placeholder="Tümü")
        df = tum
        tarihler = tum["Acilis_Tarihi"].dropna()
        if len(tarihler):
            ilk, son = tarihler.min().date(), tarihler.max().date()
            aralik = st.date_input("Açılış tarihi aralığı", (ilk, son), min_value=ilk, max_value=son,
                                   key=f"aralik_{ilk}_{son}")
            if len(aralik) == 2 and aralik != (ilk, son):
                df = df[df["Acilis_Tarihi"].dt.date.between(*aralik)]
        if mahalle:
            df = df[df["Mahalle"].isin(mahalle)]
        if kategori:
            df = df[df["Kategori"].isin(kategori)]
        st.caption("Veri: " + ("yüklenen / güncellenen kayıtlar" if kullanici_verisi else "sentetik örnek veri"))
        if st.button("Çıkış yap"):
            st.session_state.clear()
            st.rerun()
    for u in uyarilar:
        st.warning(u)
    t0, t1, t2, t3, t5, t4 = st.tabs(["Genel Bakış", "Zaman ve Trend", "Tekrarlayan Sorunlar", "Mevsim ve Hazırlık",
                                      "Akıllı Yönlendirme", "Veri Yükleme"])
    with t0:
        sekme_genel(df, tum)
    with t1:
        sekme_trend(df)
    with t2:
        sekme_tekrar(df, tum)
    with t3:
        sekme_mevsim(tum)
    with t5:
        sekme_yonlendirme(tum, kullanici_verisi)
    with t4:
        sekme_veri(tum, kullanici_verisi)


if st.session_state.get("oturum_acik"):
    try:
        uygulama()
    except an.VeriHatasi as e:
        st.warning(str(e))
        if (KULLANICI.exists() or "veri" in st.session_state) and st.button("Örnek veriye dön"):
            veriyi_sil()
            st.rerun()
    except Exception:
        logging.exception("Beklenmeyen hata")
        st.warning("Beklenmeyen bir sorun oluştu. Sayfayı yenileyin; sürerse yüklediğiniz dosyayı kontrol edin.")
else:
    giris_ekrani()
