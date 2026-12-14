import ssl
import json
import re
import calendar
import urllib.request
from pathlib import Path
from html.parser import HTMLParser
from datetime import datetime, date
from zoneinfo import ZoneInfo

URL = 'https://www.bddk.org.tr/Veri/Detay/71'
TZ = ZoneInfo('Europe/Istanbul')
AYLAR = dict(zip('Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık'.split(), range(1, 13)))

class TakvimParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.aktif = False
        self.satirlar = []
        self.satir = None
        self.hucre = None

    def handle_starttag(self, tag, attrs):
        if tag == 'table' and dict(attrs).get('id') == 'tblVeriYayimlamaTakvimi':
            self.aktif = True
        if not self.aktif:
            return
        if tag == 'tr':
            self.satir = []
        elif tag in ('td', 'th'):
            self.hucre = []

    def handle_data(self, data):
        if self.aktif and self.hucre is not None:
            self.hucre.append(data)

    def handle_endtag(self, tag):
        if not self.aktif:
            return
        if tag in ('td', 'th') and self.hucre is not None:
            if self.satir is not None:
                self.satir.append(' '.join(' '.join(self.hucre).split()))
            self.hucre = None
        elif tag == 'tr':
            if self.satir:
                self.satirlar.append(self.satir)
            self.satir = None
        elif tag == 'table':
            self.aktif = False


def takvim_coz(html):
    parser = TakvimParser()
    parser.feed(html)
    print('TABLO SATIR SAYISI:', len(parser.satirlar))
    basliklar = ['Yayın Adı', 'Dönemi', 'Yayım Tarihi', 'Veri Başlangıç Tarihi']
    adaylar = [s for s in parser.satirlar if all(b in s for b in basliklar)]
    if len(adaylar) != 1:
        raise ValueError('Takvim basliklari bulunamadi veya mukerrer')
    indeksler = [adaylar[0].index(b) for b in basliklar]
    haftalik, aylik = {}, {}
    for satir in parser.satirlar:
        if len(satir) <= max(indeksler):
            continue
        yayin, donem, yayim, veri_baslangic = [satir[i] for i in indeksler]
        if yayin not in ('Haftalık Bankacılık Sektörü Verileri', 'Aylık Bankacılık Sektörü Verileri'):
            continue
        zaman = datetime.strptime(yayim, '%d.%m.%Y %H:%M').replace(tzinfo=TZ)
        if yayin.startswith('Haftalık'):
            m = re.fullmatch(r'(\d{1,2})\.\s*Hafta\s+(\d{4})', donem)
            if not m:
                raise ValueError('Hafta formati: ' + donem)
            hafta, yil = map(int, m.groups())
            tarih = date.fromisocalendar(yil, hafta, 5)
            hedef = haftalik
        else:
            ay_adi, yil_metin = donem.split()
            yil, ay = int(yil_metin), AYLAR[ay_adi]
            tarih = date(yil, ay, calendar.monthrange(yil, ay)[1])
            hedef = aylik
        kayit = {'donem': donem, 'veri_tarihi': tarih.isoformat(), 'yayin_zamani': zaman.isoformat(), 'veri_baslangic': veri_baslangic}
        if kayit['veri_tarihi'] in hedef and hedef[kayit['veri_tarihi']] != kayit:
            raise ValueError('Cakisan takvim: ' + donem)
        hedef[kayit['veri_tarihi']] = kayit
    if len(haftalik) < 2 or not aylik:
        raise ValueError('BDDK takvimi eksik veya okunamadi')
    return {'kaynak': URL, 'haftalik': sorted(haftalik.values(), key=lambda x: x['veri_tarihi']), 'aylik': sorted(aylik.values(), key=lambda x: x['veri_tarihi'])}


def takvim_getir():
    ctx = ssl.create_default_context(cafile='bddk-ca.pem')
    ctx.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN
    with urllib.request.urlopen(URL, context=ctx, timeout=60) as r:
        print('HTTP:', r.status)
        html = r.read().decode('utf-8')
    return takvim_coz(html)


def gerekli_donemler(takvim, simdi=None):
    simdi = simdi or datetime.now(TZ)
    sonuc = {}
    for tur, adet in [('haftalik', 2), ('aylik', 1)]:
        uygun = [k for k in takvim[tur] if datetime.fromisoformat(k['yayin_zamani']) <= simdi]
        uygun.sort(key=lambda x: x['veri_tarihi'], reverse=True)
        if len(uygun) < adet:
            raise ValueError('Yetersiz takvim verisi: ' + tur)
        sonuc[tur] = uygun[:adet]
    return sonuc


if __name__ == '__main__':
    takvim = takvim_getir()
    print('HAFTALIK TAKVIM:', len(takvim['haftalik']))
    print('AYLIK TAKVIM:', len(takvim['aylik']))
    print('GEREKLI DONEMLER:')
    print(json.dumps(gerekli_donemler(takvim), ensure_ascii=False, indent=2))
    Path('takvim-test.json').write_text(json.dumps(takvim, ensure_ascii=False, indent=2), encoding='utf-8')
    print('BDDK TAKVIM OKUMA BASARILI')
