# trx

Hisse ve döviz için strateji araştırma sistemi: gerçekçi masraflı test, bilimsel doğrulama ve sanal işlem (paper trading).

**Kâr garantisi yoktur.** Sistemin işi, bir stratejinin gerçekten kazandırıp kazandırmadığını paranı riske atmadan önce ölçmektir. Gerçek para ile emir göndermez.

## Yöntem

Her test bir hipotezdir. Varsayılan kabul "strateji işe yaramıyor"dur; aksini veri kanıtlamalıdır.

| Sorun | Çözüm |
|---|---|
| Geleceği görmek | Sinyal kapanışta hesaplanır, işlem **sonraki** açılışta yapılır |
| Geçmişe uydurma | Walk-forward: strateji geçmişte seçilir, yalnızca görmediği veride puanlanır |
| Şans | Blok bootstrap ile kazancın p-değeri (Politis & Romano) |
| Piyasa yükselişini beceri sanmak | Al-tut'a göre alfa, Newey-West hatalarıyla |
| Çok deneyip şanslıyı seçmek | Her deneme `research/journal.jsonl` dosyasına yazılır, eşik deneme sayısına bölünür (Bonferroni) |
| Yetersiz veri | Raporda, eldeki verinin %80 olasılıkla fark edebileceği en küçük Sharpe yazar |
| Masrafları unutmak | Komisyon, makas, kayma ve taşıma maliyeti hesaba katılır |

Bir strateji ancak hepsini birden sağlarsa **GEÇTİ** olur: Sharpe ≥ 0,5; kazanç ve alfa anlamlı; al-tut'tan yüksek Sharpe; azami kayıp sınırı dolmamış. Bu eşikleri sonuç görüldükten sonra gevşetme, yoksa testin anlamı kalmaz.

Stratejiler: hareketli ortalama trendi, momentum, Donchian kırılımı, ortalamaya dönüş. Pozisyon büyüklüğü oynaklığa göre ayarlanır.

Risk sınırları: toplam %20 kayıpta kalıcı durma. Gün içi veride günlük %3 kayıpta o gün için durma (sınır bar kapanışında ölçülür, bu yüzden günlük veride etkisi yoktur ve kayıp %3'ü aşabilir).

## Kullanım

```bash
pip install -e '.[dev]'
pytest

trx fetch SPY                       # hisse: Yahoo (THYAO.IS de olur)
trx fetch EUR/USD                   # döviz: Avrupa Merkez Bankası kurları
trx test data/SPY.csv --long-only
trx test data/EURUSD.csv --cost-bps 1 --long-carry 0.01

trx paper-start data/SPY.csv --state state/spy.json --long-only
trx fetch SPY && trx paper data/SPY.csv --state state/spy.json    # her gün
```

Düşmüş ama sağlam ve büyüyen şirketleri (ABD ve [Borsa İstanbul](research/004-bist.md)) taramak ve listeyi izlemek:

```bash
trx screen --year 2025 --quarter 2026Q3 --out research/watch/2026-12-28-tum.csv
trx screen-bist --year 2025 --quarter 2026-09 --out research/watch/2026-12-28-bist-tum.csv
trx watch research/watch/2026-12-28-secilen.csv    # listenin endekse karşı durumu
```

Bu bir araştırma listesidir, al sinyali değildir. Borç bilgisi SEC'e farklı etiketle bildirildiyse eksik kalabilir; her şirketin son raporunu oku.

Kendi verin de olur: `date,open,high,low,close` sütunlu CSV (günlük veya gün içi).

## İlk sonuçlar

`python examples/real_data.py` (önce `pip install -e '.[examples]'`). Yalnızca görülmemiş dönem:

| Piyasa | Sistem yıllık | Sharpe | Al-tut yıllık | Sharpe | Karar |
|---|---|---|---|---|---|
| S&P 500, long/short | %2,1 | 0,26 | %5,7 | 0,39 | KALDI |
| S&P 500, sadece long | %3,2 | 0,43 | %5,7 | 0,39 | KALDI |
| NASDAQ, long/short | -%3,5 | -0,30 | %8,4 | 0,50 | KALDI |
| NASDAQ, sadece long | %1,2 | 0,21 | %8,4 | 0,50 | KALDI |
| GOOG, sadece long | -%0,4 | -0,02 | %11,4 | 0,49 | KALDI |
| EUR/USD saatlik | -%4,8 | -0,66 | %12,0 | 1,60 | KALDI |

Hiçbiri geçmedi. EUR/USD testi yalnızca 7 aylıktır; tek başına bir şey kanıtlamaz.

Güncel veriyle (2026 sonuna kadar), kuralları önceden commit edilmiş deneyler:

| Deney | Yıllık | Sharpe | Karar |
|---|---|---|---|
| [1: 18 varlıkta trend takibi, long/short](research/001-tsmom.md) | nakit + %2,3 | 0,29 | KALDI |
| [1: aynısı, sadece long](research/001-tsmom.md) | nakit + %1,4 | 0,22 | KALDI |
| [2: geçmişin en iyi 5 hissesini seçmek](research/002-secim.md) | %1,5 (al-tut %13,9) | 0,38 | KALDI |
| [3: düşük kalmış ama sağlam şirketler](research/003-ucuz-saglam.md) | nakit + %5,5 (piyasa nakit + %11,2) | 0,34 | KALDI |

Yeni bir fikir denerken: önce `research/` altına kuralları yaz ve commit et, sonra çalıştır.

## Bilinen sınırlar

- Endeks verisi temettüsüzdür ve endeksler doğrudan alınamaz; al-tut sonucu gerçekte daha yüksektir.
- Sharpe hesabında risksiz faiz sıfır alınır, boştaki nakde faiz işletilmez.
- Kayma sabittir; haber anında veya az işlem gören hisselerde gerçek maliyet daha yüksek olur.
- Vergi hesaba katılmaz.
- ECB kurları günde tek fiyattır ve faiz farkını içermez. USD/TRY gibi paritelerde taşıma maliyeti çok yüksektir; `--long-carry` ve `--short-carry` ile gerçek swap oranını gir, yoksa sonuç yanıltır.
- Yahoo'nun döviz geçmişinde sahte sıçramalar bulunduğu için `trx fetch EURUSD=X` reddedilir.
- `trx fetch` Yahoo'nun resmi olmayan arayüzünü kullanır; haber verilmeden değişebilir.

## Kaynaklar

- Moskowitz, Ooi, Pedersen (2012), *Time Series Momentum*, Journal of Financial Economics
- Brock, Lakonishok, LeBaron (1992), *Simple Technical Trading Rules and the Stochastic Properties of Stock Returns*, Journal of Finance
- Moreira, Muir (2017), *Volatility-Managed Portfolios*, Journal of Finance
- Harvey, Liu, Zhu (2016), *… and the Cross-Section of Expected Returns*, Review of Financial Studies
- Newey, West (1987), *A Simple, Positive Semi-definite, Heteroskedasticity and Autocorrelation Consistent Covariance Matrix*, Econometrica
