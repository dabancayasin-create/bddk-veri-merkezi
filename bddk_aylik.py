import ssl
import urllib.request
import urllib.parse
from pathlib import Path

URL = (
    "https://www.bddk.gov.tr/BultenAylik"
    "/tr/Home/GelismisExceleAktar"
)

KALEMLER = [
    "1160,10",
    "1676,1162,12",
    "1533,287,218,237",
    "1534,288,219,238",
    "1535,289,220,239",
    "1536,290,221",
    "1539,297,232,245",
    "1543,300,235,246",
    "1544,301,236,247",
    "1545,302,255,248",
    "1546,303,256,249",
    "1547,304,257",
    "1548,306,259,251",
    "1549,307,260,252"
]

CTX = ssl.create_default_context(
    cafile="bddk-ca.pem"
)
CTX.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN


def aylik_indir(yil, ay):
    params = [
        ("baslangicYil", str(yil)),
        ("baslangicAy", str(ay)),
        ("bitisYil", str(yil)),
        ("bitisAy", str(ay)),
        ("periyot", "1"),
        ("paraBirimi", "TL"),
        ("taraf", "10001")
    ]

    params.extend(
        ("kalemSutun", k) for k in KALEMLER
    )

    adres = URL + "?" + urllib.parse.urlencode(params)

    req = urllib.request.Request(
        adres,
        method="GET"
    )

    with urllib.request.urlopen(
        req, context=CTX, timeout=60
    ) as response:
        print("HTTP:", response.status)
        print("CONTENT TYPE:", response.headers.get(
            "Content-Type"
        ))
        print("CONTENT DISPOSITION:", response.headers.get(
            "Content-Disposition"
        ))

        icerik = response.read(10_000_001)

    if not icerik or len(icerik) > 10_000_000:
        raise ValueError("Gecersiz dosya boyutu")

    if icerik.startswith(b"\xd0\xcf\x11\xe0"):
        uzanti = "xls"
        dosya_turu = "Excel XLS"

    elif icerik.startswith(b"PK\x03\x04"):
        uzanti = "xlsx"
        dosya_turu = "ZIP / Olasi Excel XLSX"

    elif (
        b"<table" in icerik.lower()
        or b"<html" in icerik.lower()
    ):
        uzanti = "html"
        dosya_turu = "HTML tabanli Excel"

    else:
        uzanti = "bin"
        dosya_turu = "Diger format"

    hedef = Path(
        f"aylik-test-{yil}-{ay:02d}.{uzanti}"
    )

    hedef.write_bytes(icerik)

    print("DONEM:", f"{yil}-{ay:02d}")
    print("SECILEN KALEM:", len(KALEMLER))
    print("DOSYA TURU:", dosya_turu)
    print("DOSYA BOYUTU:", len(icerik))
    print("DOSYA:", hedef)
    print("SSL DOGRULAMASI BASARILI")
    print("AYLIK YANIT KAYDEDILDI")

    return hedef


if __name__ == "__main__":
    aylik_indir(2026, 10)

