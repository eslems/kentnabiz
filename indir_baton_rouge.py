"""Baton Rouge 311 açık verisinden (Public Domain) KentNabız testi için örnek indirir.

Kullanım:  python indir_baton_rouge.py
Çıktı:     data/baton_rouge_ham.csv
Kaynak:    https://data.brla.gov/Government/311-Citizen-Requests-for-Service/7ixm-mnvx

Rastgele örnek alınmaz: tekrar eden şikayetler kopmasın diye seçilen bölge, dönem ve türlerdeki
BÜTÜN kayıtlar alınır. Mevsimsellik için 5 tam yıl (Aralık 2021 - Kasım 2026) seçilmiştir.
"""
import csv
import io
import ssl
import urllib.parse
import urllib.request
from pathlib import Path

import certifi

ADRES = "https://data.brla.gov/resource/7ixm-mnvx.csv"
CIKTI = Path(__file__).parent / "data" / "baton_rouge_ham.csv"
TURLER = ["POTHOLE", "STREET LIGHT OUTAGE OR DAMAGE", "CAVE-IN/SINK HOLE (SEWER OR DRAINAGE RELATED)",
          "ROADSIDE DRAINAGE ISSUE", "REQUEST REMOVAL/TRIMMING OF TREE", "REQUEST FOR MOWING",
          "MISSED GARBAGE SERVICE DAY (GENERAL PICK-UP)"]
KOSUL = ("createdate between '2021-12-01T00:00:00' and '2026-11-30T23:59:59'"
         " and latitude between 30.42 and 30.50 and longitude between -91.19 and -91.08"
         " and typename in (" + ",".join(f"'{t}'" for t in TURLER) + ")")
KOLONLAR = "id,statusdesc,createdate,closeddate,parenttype,typename,comments,streetname,latitude,longitude"


def indir():
    sorgu = urllib.parse.urlencode({"$select": KOLONLAR, "$where": KOSUL, "$order": "createdate,id", "$limit": 50000})
    with urllib.request.urlopen(f"{ADRES}?{sorgu}", timeout=300,
                                context=ssl.create_default_context(cafile=certifi.where())) as yanit:
        ham = yanit.read()
    satir = sum(1 for _ in csv.reader(io.StringIO(ham.decode("utf-8")))) - 1
    if satir < 1:
        raise SystemExit("HATA: Sunucu boş yanıt verdi.")
    CIKTI.parent.mkdir(exist_ok=True)
    CIKTI.write_bytes(ham)
    return satir


if __name__ == "__main__":
    try:
        print(f"{indir()} kayıt indirildi -> {CIKTI}")
    except OSError as e:
        raise SystemExit(f"HATA: Veri indirilemedi. Ayrıntı: {e}")
