# Deney 2: Birkaç enstrüman seçmek işe yarar mı?

Bu dosya sonuç görülmeden **önce** commit edildi (ön kayıt).

**Hipotez.** Sistemin geçmişte iyi çalıştığı birkaç hisse veya para birimi, sonraki yıllarda da iyi çalışır.

**Adaylar (32).**
- 20 ABD hissesi: AAPL, MSFT, AMZN, INTC, IBM, JPM, C, GE, F, BA, CAT, XOM, JNJ, PFE, PG, KO, WMT, DIS, T, NKE
- 12 parite: EUR/USD, USD/JPY, GBP/USD, USD/CHF, AUD/USD, USD/CAD, NZD/USD, EUR/GBP, EUR/JPY, EUR/CHF, EUR/SEK, EUR/NOK

**Sistem.** Mevcut walk-forward, değiştirilmeden: 1000 bar eğitim, 250 bar test, 10 strateji adayı. Hisseler sadece long, 5 bps. Pariteler long/short, 1 bps ve yılda %1 taşıma.

**1. aşama, seçim (2018-12-31'e kadar).** Sharpe ≥ 0,5 ve al-tut'a göre alfası pozitif olanlardan Sharpe'ı en yüksek en çok 5 enstrüman.

**2. aşama, sınama (2019-01-01'den bugüne).** Seçilenlerin eşit ağırlıklı sepeti **tek** hipotez olarak test edilir. Karşılaştırma: aynı enstrümanları al-tut. Ölçüt `WalkForward.verdict`. Tek tek enstrümanların sonuçları yalnızca bilgi içindir.

**Ek bilgi.** 32 enstrümanda iki dönemin Sharpe'ları arasındaki sıra korelasyonu: sıfıra yakınsa geçmişte çalışanı seçmek işe yaramıyor demektir.

**Bilinen yanlılık.** Hisseler bugün hâlâ var olan şirketlerdir; bu, al-tut ve sistem sonuçlarını birlikte yukarı çeker. ECB kurları faiz farkını içermez. Türk hisseleri ve TRY pariteleri, TL faizi hesaba katılmadan yanıltıcı olacağı için dışarıda.
