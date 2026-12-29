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

trx fetch SPY                       # günlük veri; THYAO.IS, EURUSD=X, USDTRY=X de olur
trx test data/SPY.csv --long-only
trx test data/EURUSD_X.csv --cost-bps 1 --long-carry 0.01

trx paper-start data/SPY.csv --state state/spy.json --long-only
trx fetch SPY && trx paper data/SPY.csv --state state/spy.json    # her gün
```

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

## Bilinen sınırlar

- Endeks verisi temettüsüzdür ve endeksler doğrudan alınamaz; al-tut sonucu gerçekte daha yüksektir.
- Sharpe hesabında risksiz faiz sıfır alınır, boştaki nakde faiz işletilmez.
- Kayma sabittir; haber anında veya az işlem gören hisselerde gerçek maliyet daha yüksek olur.
- Vergi hesaba katılmaz.
- `trx fetch` Yahoo'nun resmi olmayan arayüzünü kullanır; haber verilmeden değişebilir.

## Kaynaklar

- Moskowitz, Ooi, Pedersen (2012), *Time Series Momentum*, Journal of Financial Economics
- Brock, Lakonishok, LeBaron (1992), *Simple Technical Trading Rules and the Stochastic Properties of Stock Returns*, Journal of Finance
- Moreira, Muir (2017), *Volatility-Managed Portfolios*, Journal of Finance
- Harvey, Liu, Zhu (2016), *… and the Cross-Section of Expected Returns*, Review of Financial Studies
- Newey, West (1987), *A Simple, Positive Semi-definite, Heteroskedasticity and Autocorrelation Consistent Covariance Matrix*, Econometrica
