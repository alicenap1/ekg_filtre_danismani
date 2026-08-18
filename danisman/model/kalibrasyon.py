"""Yaprak kalibrasyonu: karar agacinin yapraklarini oy yerine beklenen kaliteye baglar.

Agac, gini olcutuyle "hangi yontem en sik kazaniyor" sorusuna gore bolunur.
Ancak nihai karar oy cokluguyla verilirse, birbirine cok yakin iki yontem
arasindaki kucuk oy farki gereksiz yere belirleyici olur. Egitimden sonra her
yaprakta her yontemin ortalama kalite skoru (dB) hesaplanir ve tahmin bu
tablodan yapilir: secim artik dogrudan beklenen kaliteyi enbuyukler, cihazda
uygulanabilir olmayan yontemler kolayca elenir.

Karsilastirilabilirlik: bir yapraktaki ortalamalar ancak ayni kayit kumesi
uzerinden hesaplandiklarinda karsilastirilabilir. Adaptif yontemler (referans
kanal gerektirenler) referanssiz kayitlarda tanimsizdir; hepsi tek bir havuzda
ortalanirsa adaptif yontemler yalnizca referansli alt kume uzerinden, evrensel
yontemler ise tum kayitlar uzerinden ortalanir ve iki sayi kiyaslanamaz hale
gelir. Referansli kayitlar daha zor bir populasyonsa adaptif yontemler
sistematik olarak dusuk skorlanir (ya da alt kume kolaysa tersi olur). Bu
yuzden tablo referans varligina gore ayri gruplara boluniyor ve her grupta
yalnizca o grubun *tum* kayitlarinda tanimli olan yontemler tutuluyor.

Ince yaprak sorunu: bu bolme, bir yapragin bir grubunda cok az kayit
birakabilir (ornegin referansli kayitlarin cogu baska yapraklara dustuyse
yaprakta tek bir referansli kayit kalir). Tek kayittan hesaplanan bir ortalama
beklenen kalite degil gurultudur. Bu yuzden grubu MIN_GRUP_ORNEGI'nin altinda
kalan yapraklar, kendi yaprak ortalamalari yerine o grubun tum egitim kayitlari
uzerinden hesaplanan genel tablosunu (grup onselini) kullanir; genel tablo da
tanim geregi kendi icinde karsilastirilabilirdir.
"""

import numpy as np

from ..filtreler import YONTEM_SOZLUGU
from ..metrikler import en_iyi_yontemi_sec
from ..ozellikler import OZELLIK_ADLARI
from ..veri_seti import KALITE_SUTUN_ONEKI

YEDEK_YONTEM = "bant_gecirgen"

REFERANSLI_GRUP = "ref1"
REFERANSSIZ_GRUP = "ref0"

# Bu sayinin altindaki yaprak-grup ortalamalari gurultu kabul edilir ve yerine
# grup geneli kullanilir. Agacin yaprak alt siniriyla ayni mertebede tutulur.
MIN_GRUP_ORNEGI = 5

# Grup genelini (tum egitim kayitlari) temsil eden sozde yaprak kimligi. Gercek
# yaprak kimlikleri yalnizca "S"/"G" harflerinden olustugu icin cakisamaz.
GENEL_YAPRAK = "*"


def _grup_etiketi(referans_var):
    return REFERANSLI_GRUP if referans_var else REFERANSSIZ_GRUP


def _grup_anahtari(yaprak_kimligi, grup):
    return f"{yaprak_kimligi}#{grup}"


def _uygun_adlarin_grubu(uygun_adlar):
    """Aday listesi referans gerektiren bir yontem iceriyorsa referansli gruptur."""
    return _grup_etiketi(any(
        ad in YONTEM_SOZLUGU and YONTEM_SOZLUGU[ad].referans_gerekir for ad in uygun_adlar
    ))


def _tabloyu_getir(kalibrasyon, yaprak_kimligi, uygun_adlar):
    """Kaydin grubunu yapraktan, yoksa grup genelinden, o da yoksa referanssiz gruptan alir.

    Referanssiz grup her zaman guvenli bir geri cekilmedir: yalnizca evrensel
    yontemleri icerir, dolayisiyla kendi icinde karsilastirilabilirdir.
    """
    grup = _uygun_adlarin_grubu(uygun_adlar)
    for anahtar in (
        _grup_anahtari(yaprak_kimligi, grup),
        _grup_anahtari(GENEL_YAPRAK, grup),
        _grup_anahtari(yaprak_kimligi, REFERANSSIZ_GRUP),
        _grup_anahtari(GENEL_YAPRAK, REFERANSSIZ_GRUP),
    ):
        tablo = kalibrasyon.get(anahtar)
        if tablo:
            return tablo
    return {}


def _ortalamalar(toplamlar, sayimlar, grup_boyutu):
    """Grubun *her* kaydinda tanimli olan yontemlerin ortalamasi.

    Grubun bir kisminda tanimsiz olan yontem karsilastirilabilir degildir:
    ortalamasi farkli bir kayit kumesine aittir.
    """
    return {
        yontem: toplam / sayimlar[yontem]
        for yontem, toplam in toplamlar.items()
        if sayimlar[yontem] == grup_boyutu
    }


def kalibrasyon_olustur(agac, veri_cercevesi):
    """(Yaprak, referans grubu) -> {yontem: ortalama kalite (dB)} tablosu."""
    kalite_sutunlari = [s for s in veri_cercevesi.columns if s.startswith(KALITE_SUTUN_ONEKI)]
    toplamlar, sayimlar, boyutlar = {}, {}, {}

    for _, satir in veri_cercevesi.iterrows():
        x = np.array([float(satir[ad]) for ad in OZELLIK_ADLARI])
        grup = _grup_etiketi(float(satir["referans_var"]) >= 1.0)
        yaprak = agac.yaprak_kimligi(x)
        # Her kayit hem kendi yapragina hem de grup geneline yazilir; genel
        # tablo ince yapraklar icin geri cekilme noktasidir.
        for anahtar in (_grup_anahtari(yaprak, grup), _grup_anahtari(GENEL_YAPRAK, grup)):
            boyutlar[anahtar] = boyutlar.get(anahtar, 0) + 1
            kova_toplam = toplamlar.setdefault(anahtar, {})
            kova_sayim = sayimlar.setdefault(anahtar, {})
            for sutun in kalite_sutunlari:
                deger = satir[sutun]
                if not np.isfinite(deger):
                    continue
                yontem = sutun[len(KALITE_SUTUN_ONEKI):]
                kova_toplam[yontem] = kova_toplam.get(yontem, 0.0) + float(deger)
                kova_sayim[yontem] = kova_sayim.get(yontem, 0) + 1

    tablolar = {
        anahtar: _ortalamalar(toplamlar[anahtar], sayimlar[anahtar], boyutlar[anahtar])
        for anahtar in toplamlar
    }
    # Ornegi yetersiz yapraklar grup onseline devredilir.
    for anahtar, boyut in boyutlar.items():
        yaprak, _, grup = anahtar.partition("#")
        if yaprak == GENEL_YAPRAK or boyut >= MIN_GRUP_ORNEGI:
            continue
        genel = tablolar.get(_grup_anahtari(GENEL_YAPRAK, grup))
        if genel:
            tablolar[anahtar] = dict(genel)
    return tablolar


def kalibrasyonlu_tahmin(agac, kalibrasyon, x, uygun_adlar):
    """Yapragin beklenen kalite tablosundan, uygulanabilir en iyi yontemi secer."""
    tablo = _tabloyu_getir(kalibrasyon, agac.yaprak_kimligi(x), uygun_adlar)
    skorlar = {ad: skor for ad, skor in tablo.items() if ad in uygun_adlar}
    if not skorlar:
        return YEDEK_YONTEM if YEDEK_YONTEM in uygun_adlar else next(iter(uygun_adlar))
    maliyetler = {ad: YONTEM_SOZLUGU[ad].maliyet for ad in skorlar}
    return en_iyi_yontemi_sec(skorlar, maliyetler)


def yaprak_siralamasi(agac, kalibrasyon, x, uygun_adlar, ilk_n=3):
    """Aciklama icin: yapraktaki yontemlerin beklenen kaliteye gore siralamasi."""
    tablo = _tabloyu_getir(kalibrasyon, agac.yaprak_kimligi(x), uygun_adlar)
    siralama = sorted(
        ((ad, skor) for ad, skor in tablo.items() if ad in uygun_adlar),
        key=lambda ikili: -ikili[1],
    )
    return siralama[:ilk_n]
