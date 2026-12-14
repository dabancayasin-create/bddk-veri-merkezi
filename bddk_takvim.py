import ssl
import json
import re
import calendar
import urllib.request

from pathlib import Path
from html.parser import HTMLParser
from datetime import datetime, date
from zoneinfo import ZoneInfo


URL = "https://www.bddk.org.tr/Veri/Detay/71"
TZ = ZoneInfo("Europe/Istanbul")

AYLAR = {
    "Ocak": 1,
    "Şubat": 2,
    "Mart": 3,
    "Nisan": 4,
    "Mayıs": 5,
    "Haziran": 6,
    "Temmuz": 7,
    "Ağustos": 8,
    "Eylül": 9,
    "Ekim": 10,
    "Kasım": 11,
    "Aralık": 12
}


class TakvimParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.satirlar = []
        self.satir = None
        self.hucre = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.satir = []

        elif tag in ("td", "th"):
            self.hucre = []

    def handle_data(self, data):
        if self.hucre is not None:
            self.hucre.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            if self.hucre is not None:
                metin = " ".join(self.hucre)
                metin = " ".join(metin.split())

                if self.satir is not None:
                    self.satir.append(metin)

                self.hucre = None

        elif tag == "tr":
            if self.satir:
                self.satirlar.append(self.satir)

            self.satir = None


def takvim_getir():
    ctx = ssl.create_default_context(
        cafile="bddk-ca.pem"
    )

    ctx.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN

    req = urllib.request.Request(URL)

    with urllib.request.urlopen(
        req, context=ctx, timeout=60
    ) as r:
        html = r.read().decode("utf-8")

    parser = TakvimParser()
    parser.feed(html)

    haftalik = {}
    aylik = {}

        for satir in parser.satirlar:

        if len(satir) != 4:
            continue

        yayin, donem, yayim, veri_baslangic = satir


        if yayin not in (
            "Haftalık Bankacılık Sektörü Verileri",
            "Aylık Bankacılık Sektörü Verileri"
        ):
            continue

        eslesme = re.search(
            r"(\d{2}\.\d{2}\.\d{4})\s+(\d{2}:\d{2})",
            yayim
        )

        if not eslesme:
            continue

        yayin_zamani = datetime.strptime(
            eslesme.group(0),
            "%d.%m.%Y %H:%M"
        ).replace(tzinfo=TZ)

        if yayin.startswith("Haftalık"):
            m = re.fullmatch(
                r"(\d{1,2})\.\s*Hafta\s+(\d{4})",
                donem
            )

            if not m:
                continue

            hafta = int(m.group(1))
            yil = int(m.group(2))

            veri_tarihi = date.fromisocalendar(
                yil, hafta, 5
            )

            kayit = {
                "donem": donem,
                "veri_tarihi": veri_tarihi.isoformat(),
                "yayin_zamani": yayin_zamani.isoformat()
            }

            eski = haftalik.get(kayit["veri_tarihi"])
            if eski and eski != kayit:
                raise ValueError("Cakisan haftalik takvim")

            haftalik[kayit["veri_tarihi"]] = kayit

        else:
            m = re.fullmatch(
                r"(\S+)\s+(\d{4})", donem
            )

            if not m:
                continue

            ay_adi = m.group(1)
            yil = int(m.group(2))

            if ay_adi not in AYLAR:
                continue

            ay = AYLAR[ay_adi]
            son_gun = calendar.monthrange(
                yil, ay
            )[1]

            veri_tarihi = date(
                yil, ay, son_gun
            )

            kayit = {
                "donem": donem,
                "veri_tarihi": veri_tarihi.isoformat(),
                "yayin_zamani": yayin_zamani.isoformat()
            }

            eski = aylik.get(kayit["veri_tarihi"])
            if eski and eski != kayit:
                raise ValueError("Cakisan aylik takvim")

            aylik[kayit["veri_tarihi"]] = kayit

    if len(haftalik) < 2 or not aylik:
        raise ValueError(
            "BDDK takvimi eksik veya okunamadi"
        )

    return {
        "kaynak": URL,
        "haftalik": sorted(
            haftalik.values(),
            key=lambda x: x["veri_tarihi"]
        ),
        "aylik": sorted(
            aylik.values(),
            key=lambda x: x["veri_tarihi"]
        )
    }


def gerekli_donemler(takvim, simdi=None):
    simdi = simdi or datetime.now(TZ)

    sonuc = {}

    for tur, adet in [
        ("haftalik", 2),
        ("aylik", 1)
    ]:
        uygun = [
            k for k in takvim[tur]
            if datetime.fromisoformat(
                k["yayin_zamani"]
            ) <= simdi
        ]

        uygun.sort(
            key=lambda x: x["veri_tarihi"],
            reverse=True
        )

        if len(uygun) < adet:
            raise ValueError(
                f"Yetersiz takvim verisi: {tur}"
            )

        sonuc[tur] = uygun[:adet]

    return sonuc


if __name__ == "__main__":

    takvim = takvim_getir()
    gerekli = gerekli_donemler(takvim)

    print(
        "HAFTALIK TAKVIM:",
        len(takvim["haftalik"])
    )

    print(
        "AYLIK TAKVIM:",
        len(takvim["aylik"])
    )

    print("GEREKLI DONEMLER:")

    print(json.dumps(
        gerekli,
        ensure_ascii=False,
        indent=2
    ))

    Path("takvim-test.json").write_text(
        json.dumps(
            takvim,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    print("BDDK TAKVIM OKUMA BASARILI")

