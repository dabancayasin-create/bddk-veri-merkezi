import ssl
import json
import urllib.request
import urllib.parse
from decimal import Decimal
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

URL = (
    "https://www.bddk.org.tr/BultenHaftalik"
    "/tr/Gelismis/KiyaslamaJsonGetir"
)

KALEMLER = {
    "toplam_plasman": "1.0.1",
    "bireysel_plasman": "1.0.2",
    "tuketici_plasman": "1.0.3",
    "konut_plasman": "1.0.4",
    "tasit_plasman": "1.0.5",
    "ihtiyac_plasman": "1.0.6",
    "bireysel_kk_plasman": "1.0.8",
    "ticari_plasman": "1.0.12",
    "toplam_takip": "2.0.1",
    "bireysel_takip": "2.0.9",
    "tuketici_takip": "2.0.2",
    "konut_takip": "2.0.10",
    "tasit_takip": "2.0.11",
    "ihtiyac_takip": "2.0.12",
    "bireysel_kk_takip": "2.0.3",
    "ticari_takip": "2.0.5"
}

CTX = ssl.create_default_context(
    cafile="bddk-ca.pem"
)
CTX.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN


def tarih_normalize(tarih):
    return datetime.strptime(
        tarih.strip(), "%d.%m.%Y"
    ).strftime("%Y-%m-%d")


def veri_cek(kalem_id, tarih):
    params = {
        "dil": "tr",
        "baslangicTarihi": tarih + " 00:00:00",
        "bitisTarihi": tarih + " 00:00:00",
        "id": kalem_id,
        "parabirimi": "TRY",
        "sutun": "3",
        "tarafKodu": "10001"
    }

    req = urllib.request.Request(
        URL,
        data=urllib.parse.urlencode(params).encode(),
        method="POST"
    )

    with urllib.request.urlopen(
        req, context=CTX, timeout=30
    ) as response:
        data = json.loads(
            response.read(),
            parse_float=Decimal
        )

    tarihler = data["XEkseni"]
    degerler = data["YEkseni"]

    if len(tarihler) != 1 or len(degerler) != 1:
        raise ValueError("Beklenmeyen veri sayisi")

    if tarih_normalize(tarihler[0]) != tarih_normalize(tarih):
        raise ValueError("Veri tarihi hatali")

    deger = Decimal(str(degerler[0]))

    if not deger.is_finite() or deger < 0:
        raise ValueError("Gecersiz finansal veri")

    return deger


def mutabakat(veriler):
    tolerans = Decimal("0.01")

    for tur in ["plasman", "takip"]:
        kontroller = [
            (
                f"toplam_{tur}",
                [f"bireysel_{tur}", f"ticari_{tur}"]
            ),
            (
                f"bireysel_{tur}",
                [f"tuketici_{tur}", f"bireysel_kk_{tur}"]
            ),
            (
                f"tuketici_{tur}",
                [
                    f"konut_{tur}",
                    f"tasit_{tur}",
                    f"ihtiyac_{tur}"
                ]
            )
        ]

        for ana, altlar in kontroller:
            fark = abs(
                veriler[ana] -
                sum(veriler[k] for k in altlar)
            )

            if fark > tolerans:
                raise ValueError(
                    f"Mutabakat hatasi: {ana}, fark={fark}"
                )

            print(f"MUTABAKAT OK: {ana}")


def haftalik_cek(tarih):
    veriler = {}

    for ad, kimlik in KALEMLER.items():
        veriler[ad] = veri_cek(kimlik, tarih)
        print(ad, ":", veriler[ad])

    mutabakat(veriler)

    return {
        "kaynak": "BDDK",
        "bulten": "haftalik",
        "tarih": tarih_normalize(tarih),
        "birim": "Milyon TL",
        "taraf": "Sektor",
        "kalem_sayisi": len(veriler),
        "cekilme_zamani": datetime.now(
            ZoneInfo("Europe/Istanbul")
        ).isoformat(),
        "veriler": {
            k: str(v) for k, v in veriler.items()
        }
    }


if __name__ == "__main__":
    sonuc = haftalik_cek("4.12.2026")

    hedef = Path("haftalik-test.json")
    gecici = hedef.with_suffix(".tmp")

    gecici.write_text(
        json.dumps(
            sonuc,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    gecici.replace(hedef)

    print("\n16 KALEM BASARIYLA KAYDEDILDI")
    print("DOSYA:", hedef)

