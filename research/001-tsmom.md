# Deney 1: Çok varlıklı 12 aylık trend takibi

Bu dosya sonuç görülmeden **önce** commit edildi (ön kayıt). Kurallar sonradan değiştirilmez.

**Hipotez.** Son 12 ayda nakdi geçen varlıklar geçmeye, geçemeyenler geçememeye devam eder (Moskowitz, Ooi, Pedersen 2012).

**Dönem.** 2013-01-01'den bugüne. Makale 2012'de yayımlandığı için bu dönemin tamamı, kuralın bulunduğu verinin dışındadır.

**Varlıklar.** 18 likit ABD ETF'i: hisse (SPY, QQQ, IWM, EFA, EEM), tahvil (TLT, IEF, LQD), emtia (GLD, SLV, USO, DBC), döviz (FXE, FXY, FXB, FXA, FXC, FXF). Döviz ETF'leri faiz farkını da içerir, spot kur içermez.

**Kurallar.** Hiçbir parametre veriden seçilmez.
- Sinyal: 252 günlük getiri nakitten yüksekse long, değilse short (veya nakit).
- Büyüklük: varlık başına %40 / 60 günlük oynaklık / 18.
- Ay sonu kapanışta karar, ertesi açılışta işlem.
- İşlem masrafı tek yön 5 bps; short ve borç için faizin üstüne yılda %1.

**İki deneme.** Long/short (en çok 2x brüt) ve sadece long (en çok 1x, kaldıraçsız).

**Karşılaştırma.** Aynı varlıklar, aynı büyüklük kuralı, hep long. Böylece ölçülen şey yalnızca zamanlama becerisidir.

**Geçme ölçütü.** `WalkForward.verdict`: Sharpe ≥ 0,5; kazanç ve alfa p-değeri 0,05 / deneme sayısı altında; karşılaştırmadan yüksek Sharpe; %20 kayıp sınırı dolmamış.

**Güç.** 14 yıllık veriyle ve 8-9. deneme eşiğinde ancak gerçek Sharpe yaklaşık 0,9 ise %80 olasılıkla yakalanır. Bu yüzden KALDI sonucu "etki yok" değil, "kanıt yetersiz" demektir.

**Bilinen yanlılık.** Bugün hâlâ var olan ETF'ler seçildi (hafif hayatta kalma yanlılığı).

---

## Sonuç (2026-12-29): KALDI

Rakamlar nakit faizinin üzerindeki getiridir.

| | Yıllık | Sharpe | Azami kayıp | Alfa (yıllık) | p |
|---|---|---|---|---|---|
| Long/short | %2,3 | 0,29 | -%25,9 | +%2,6 | 0,13 |
| Sadece long | %1,4 | 0,22 | -%17,3 | +%1,6 | 0,11 |

Yön beklenen gibi (alfa pozitif) ama kanıt yetersiz. Long/short'ta %20 kayıp sınırı Ocak 2023'te dolardı.
