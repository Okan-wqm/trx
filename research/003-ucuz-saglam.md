# Deney 3: Düşük kalmış ama sağlam şirketler

Bu dosya sonuç görülmeden **önce** commit edildi (ön kayıt).

**Hipotez.** Defter değerine göre ucuz **ve** yüksek kârlı şirketler piyasayı geçer (Piotroski 2000; Novy-Marx 2013; Fama, French 2015).

**Veri.** Kenneth French veri kütüphanesi, 25 portföy (defter/piyasa değeri x faaliyet kârlılığı), aylık, değer ağırlıklı. Borsadan silinen ve batan ABD şirketlerini de içerir. Bu şart: bugünkü hisse listesiyle test edilseydi batanlar görünmez, "düşeni al" stratejisi olduğundan iyi çıkardı.

**Dönem.** 2014-01'den verinin sonuna. Kârlılık etkisi 2013'te yayımlandığı için bu dönem keşif verisinin dışındadır.

**Portföy (tek deneme).** Ucuzlukta en üst iki beşte birlik ile kârlılıkta en üst iki beşte birliğin kesişimi: 4 portföyün eşit ortalaması. Boş portföy atlanır. Masraf yılda %0,3.

**Karşılaştırma.** Aynı veri setinin tüm ABD piyasası, masrafsız. Getiriler hazine bonosu faizinin üzerindedir.

**Geçme ölçütü.** Sharpe ≥ 0,5; kazanç ve alfa p-değeri 0,05 / deneme sayısı altında; Sharpe piyasadan yüksek. Sürekli hissede kalan bir portföy %20 sınırını her büyük krizde aşar; bu yüzden burada ölçüt, azami kaybın piyasanınkinden derin olmamasıdır.

**Yalnızca bilgi için.**
- Aynı portföyün 1963-2013 sonucu.
- Ucuz ama kârsız şirketler (ucuzlukta üst iki, kârlılıkta alt iki beşte birlik).
- Yalnızca düşmüş hisseler: son 5 yılın (son yıl hariç) en çok kaybeden %10'u.

---

## Sonuç (2026-12-29): KALDI

Hazine bonosu faizinin üzerindeki yıllık getiri. Alfa piyasaya göredir.

| | 2014-Ekim 2026 | Sharpe | Azami düşüş | Alfa | 1963-2013 | Sharpe | Alfa |
|---|---|---|---|---|---|---|---|
| Ucuz + sağlam | %5,5 | 0,34 | -%52 | -%4,8 (p=0,85) | %10,7 | 0,61 | +%5,8 (p=0,001) |
| Ucuz + kârsız | %9,1 | 0,54 | -%39 | -%2,2 (p=0,70) | %6,4 | 0,45 | +%1,7 (p=0,10) |
| Sadece çok düşmüş | %4,8 | 0,31 | -%59 | -%7,7 (p=0,91) | %8,5 | 0,47 | +%3,6 (p=0,04) |
| Piyasa | %11,2 | 0,78 | -%25 | | %4,9 | 0,39 | |

- Etki 2013'e kadar güçlüydü, yayımlandıktan sonra görülmedi.
- "Çok düştü" tek başına alım nedeni değildir: 2014'ten beri tablodaki en kötü sonuç.
- Düzeltme: ilk çalıştırmada "Sadece çok düşmüş" satırı yanlışlıkla 4. onda birliği okuyordu. Yalnızca bilgi satırıydı; asıl test ve kararı değişmedi.

## İleriye dönük izleme

`trx screen` geçmişe dönük test edilemez, çünkü SEC verisi ve Yahoo fiyatlarıyla batan şirketler eksik kalır. Tek dürüst sınav gelecektir. 2026-12-28 kapanışındaki listeler `watch/` altında donduruldu:
- `tum.csv`: kuralların bulduğu 29 şirket.
- `secilen.csv`: bunlardan elle ayıklanan 5'i (ADBE, CRM, INTU, DECK, LRN). Ölçüt: faaliyet marjı yaklaşık %15 ve üzeri, 2025 ciro büyümesi yaklaşık %10 ve üzeri, son çeyrekte faaliyet kârı artmış, hisse sayısı artmamış, kredi veya emtia işi değil. Bu ölçütler liste görüldükten sonra konuldu.
