import json
import re
import calendar
import unicodedata

from decimal import Decimal
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from openpyxl import load_workbook


KALEMLER = {
    "toplam_plasman":
        "Bilanço - Krediler",

    "toplam_takip":
        "Bilanço - Takipteki Alacaklar",

    "tuketici_plasman":
        "Tüketici Kredileri - Tüketici Kredileri",

    "konut_plasman":
        "Tüketici Kredileri - Tüketici Kredileri - Konut",

    "tasit_plasman":
        "Tüketici Kredileri - Tüketici Kredileri - Taşıt",

    "ihtiyac_plasman":
        "Tüketici Kredileri - Tüketici Kredileri - İhtiyaç",

    "bireysel_kk_plasman":
        "Tüketici Kredileri - Bireysel Kredi Kartları",

    "bireysel_plasman":
        "Tüketici Kredileri - Toplam - Tük. Krd. "
        "(Dövize End. Dahil) ve Bireysel Kredi Kartları",

    "tuketici_takip":
        "Tüketici Kredileri - Takipteki Tüketici Krd.",

    "konut_takip":
        "Tüketici Kredileri - Takipteki Konut Kredileri",

    "tasit_takip":
        "Tüketici Kredileri - Takipteki Taşıt Kredileri",

    "ihtiyac_takip":
        "Tüketici Kredileri - Takipteki İhtiyaç Kredileri",

    "bireysel_kk_takip":
        "Tüketici Kredileri - Takipteki Bireysel Kredi Kartları",

    "bireysel_takip":
        "Tüketici Kredileri - Toplam - Takipteki Tük. Krd. "
        "ve Takipteki Bireysel Kredi Kartları"
}

PARA_BIRIMLERI = ["TP", "YP", "Toplam"]
TOLERANS = Decimal("0.01")


def normalize(metin):
    metin = unicodedata.normalize(
        "NFKC", str(metin or "")
    )

    metin = metin.replace("İ", "i")
    metin = metin.replace("ı", "i")

    metin = metin.casefold()

    return re.sub(r"\s+", "", metin)


def sayiya_cevir(deger):
    if deger is None or deger == "":
        raise ValueError("Bos finansal veri")

    if isinstance(deger, bool):
        raise ValueError("Gecersiz finansal veri")

    if isinstance(deger, (int, float, Decimal)):
        sonuc = Decimal(str(deger))
    else:
        metin = str(deger).strip()

        if "," in metin:
            metin = metin.replace(".", "")
            metin = metin.replace(",", ".")

        sonuc = Decimal(metin)

    if not sonuc.is_finite() or sonuc < 0:
        raise ValueError("Gecersiz finansal veri")

    return sonuc


def aylik_oku(dosya, yil, ay):
    wb = load_workbook(
        dosya,
        data_only=True,
        read_only=True
    )

    ws = wb["Rapor"]
    satirlar = list(ws.values)
    wb.close()

    beklenen = {}

    for anahtar, baslik in KALEMLER.items():
        for para in PARA_BIRIMLERI:
            tam_baslik = (
                f"{baslik} (milyon TL)-{para}"
            )

            beklenen[(anahtar, para)] = normalize(
                tam_baslik
            )

    baslik_adaylari = []

    for i, satir in enumerate(satirlar):
        hucreler = [normalize(h) for h in satir]

        if all(
            b in hucreler
            for b in beklenen.values()
        ):
            baslik_adaylari.append(i)

    if len(baslik_adaylari) != 1:
        raise ValueError(
            "Baslik satiri bulunamadi veya mukerrer"
        )

    baslik_no = baslik_adaylari[0]

    basliklar = [
        normalize(h)
        for h in satirlar[baslik_no]
    ]

    adresler = {}

    for anahtar, baslik in beklenen.items():
        eslesenler = [
            i for i, h in enumerate(basliklar)
            if h == baslik
        ]

        if len(eslesenler) != 1:
            raise ValueError(
                f"Baslik eslesme hatasi: {anahtar}"
            )

        adresler[anahtar] = eslesenler[0]

    # Finansal basliklari bos olan metadata alanlari
    metadata = [
        i for i, h in enumerate(basliklar)
        if not h
    ]

    if len(metadata) != 3:
        raise ValueError(
            "Donem metadata yapisi degismis"
        )

    adaylar = []

    for satir in satirlar[baslik_no + 1:]:
        bilgiler = [
            normalize(satir[i])
            for i in metadata
        ]

        if sorted(bilgiler) == sorted([
            normalize("Sektör"),
            str(yil),
            str(ay)
        ]):
            adaylar.append(satir)

    if len(adaylar) != 1:
        raise ValueError(
            "Sektor veya donem eslesme hatasi"
        )

    satir = adaylar[0]

    veriler = {}

    for anahtar in KALEMLER:
        veriler[anahtar] = {}

        for para in PARA_BIRIMLERI:
            indeks = adresler[(anahtar, para)]

            veriler[anahtar][para] = sayiya_cevir(
                satir[indeks]
            )

    # 14 adet TP + YP = Toplam kontrolu
    for anahtar, deger in veriler.items():
        fark = abs(
            deger["Toplam"]
            - deger["TP"]
            - deger["YP"]
        )

        if fark > TOLERANS:
            raise ValueError(
                f"Para birimi mutabakat hatasi: "
                f"{anahtar}, fark={fark}"
            )

        print("PARA BIRIMI MUTABAKAT OK:", anahtar)

    # Aylik bultende ticari krediler turetilir
    for tur in ["plasman", "takip"]:
        anahtar = f"ticari_{tur}"
        veriler[anahtar] = {}

        for para in PARA_BIRIMLERI:
            deger = (
                veriler[f"toplam_{tur}"][para]
                - veriler[f"bireysel_{tur}"][para]
            )

            if deger < 0:
                raise ValueError(
                    f"Negatif ticari veri: {anahtar}"
                )

            veriler[anahtar][para] = deger

    # Urun toplamlarinin mutabakati
    uyarilar = []

    for tur in ["plasman", "takip"]:
        for para in PARA_BIRIMLERI:
            fark = (
                veriler[f"tuketici_{tur}"][para]
                - veriler[f"konut_{tur}"][para]
                - veriler[f"tasit_{tur}"][para]
                - veriler[f"ihtiyac_{tur}"][para]
            )

            if abs(fark) > TOLERANS:
                raise ValueError(
                    f"Tuketici mutabakat hatasi: "
                    f"{tur} {para} {fark}"
                )

            fark = (
                veriler[f"bireysel_{tur}"][para]
                - veriler[f"tuketici_{tur}"][para]
                - veriler[f"bireysel_kk_{tur}"][para]
            )

            if abs(fark) > TOLERANS:
                mesaj = (
                    f"Bireysel toplam farki: "
                    f"{tur} {para} {fark} milyon TL"
                )

                if tur == "takip":
                    raise ValueError(mesaj)

                uyarilar.append(mesaj)
                print("UYARI:", mesaj)

    son_gun = calendar.monthrange(yil, ay)[1]

    sonuc = {
        "kaynak": "BDDK",
        "bulten": "aylik",
        "tarih": f"{yil}-{ay:02d}-{son_gun:02d}",
        "birim": "Milyon TL",
        "taraf": "Sektor",
        "kaynak_kalem_sayisi": 14,
        "kalem_sayisi": 16,
        "turetilen_kalemler": [
            "ticari_plasman",
            "ticari_takip"
        ],
        "uyarilar": uyarilar,
        "islenme_zamani": datetime.now(
            ZoneInfo("Europe/Istanbul")
        ).isoformat(),

        "veriler": {
            k: str(v["Toplam"])
            for k, v in veriler.items()
        },

        "para_birimi_detay": {
            k: {
                p: str(d)
                for p, d in v.items()
            }
            for k, v in veriler.items()
        }
    }

    return sonuc


if __name__ == "__main__":
    sonuc = aylik_oku(
        "aylik-test-2026-10.xlsx",
        2026,
        10
    )

    hedef = Path("aylik-test.json")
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

    print(json.dumps(
        sonuc,
        ensure_ascii=False,
        indent=2
    ))

    print("14 KAYNAK KALEM DOGRULANDI")
    print("2 TICARI KALEM HESAPLANDI")
    print("AYLIK JSON BASARIYLA KAYDEDILDI")

