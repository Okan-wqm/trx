"""Find Borsa Istanbul companies whose price has fallen while the business is healthy.

Two things make Turkish numbers misleading, and both are handled here:
- Prices rise with inflation, so the fall is measured in US dollars.
- Since 2023 statements are restated for inflation (IAS 29). Yahoo stores the comparative
  column of the NEXT report, so last year (and last year's quarter) is already in this
  year's lira, and the year before is one year of inflation behind. Checked against BIM:
  reported 2024 profit 18.587bn x 1.3089 = 24.33bn, the figure Yahoo shows.

Banks, insurers and some holdings report no operating income and are left out.
This is a research list, not buy signals.
"""
from __future__ import annotations

import json
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from . import data

# Liquid non-exhaustive list, October 2026. Companies that failed or left are missing.
TICKERS = """
AEFES AGHOL AGROT AHGAZ AKBNK AKCNS AKFGY AKFYE AKSA AKSEN ALARK ALBRK ALFAS ALTNY ANHYT ANSGR ARCLK
ARDYZ ASELS ASTOR ASUZU AVPGY AYDEM AYGAZ BALSU BANVT BASGZ BERA BFREN BIENY BIMAS BINHO BIOEN BIZIM
BOBET BRISA BRKVY BRSAN BRYAT BSOKE BTCIM BUCIM CANTE CCOLA CEMTS CIMSA CLEBI CVKMD CWENE DAPGM DEVA
DOAS DOHOL DSTKF ECILC ECZYT EFOR EGEEN EGGUB EGPRO EKGYO ENERY ENJSA ENKAI ENTRA EREGL ERCB EUPWR
EUREN FENER FROTO GARAN GENIL GENTS GESAN GLYHO GOKNR GOLTS GOZDE GRSEL GRTHO GSRAY GUBRF GWIND
HALKB HEKTS HTTBT INDES INVES ISCTR ISDMR ISMEN IZENR JANTS KAREL KARSN KATMR KAYSE KCAER KCHOL
KLKIM KLSER KMPUR KONKA KONTR KONYA KORDS KOTON KRDMD KTLEV KUTPO KUYAS KZBGY LIDER LILAK LMKDC LOGO
MAGEN MAVI MGROS MIATK MPARK NETAS NTHOL NUHCM OBAMS ODAS ORGE OTKAR OYAKC OZKGY PAGYO PAPIL PARSN
PASEU PATEK PETKM PETUN PGSUS PNSUT POLHO PRKAB PSGYO QUAGR RALYH REEDR RGYAS RYGYO RYSAS SAHOL
SARKY SASA SAYAS SDTTR SELEC SISE SKBNK SMRTG SNGYO SOKM SUWEN TABGD TARKM TATEN TAVHL TCELL THYAO
TKFEN TKNSA TMSN TOASO TRALT TRENJ TRGYO TRMET TSKB TSPOR TTKOM TTRAK TUKAS TUPRS TURSG ULKER ULUUN
VAKBN VAKKO VERUS VESBE VESTL VERTU YATAS YEOTK YKBNK YYLGD ZOREN ZRGYO
""".split()

# TUIK consumer inflation, December to December. Add a line each January.
INFLATION = {2024: 0.4438, 2025: 0.3089}

# Report in lira but keep books in dollars or euros, so past years are NOT restated.
# Their growth is measured in dollars. Confirmed by comparing old and new reports;
# others may exist, so check any company that reaches the final list.
FOREIGN_BOOKS = {"BRSAN", "CLEBI"}

MIN_CAP_USD, MIN_DROP, MIN_GROWTH, MIN_MARGIN = 500e6, 0.30, 0.05, 0.05
MAX_DEBT, MIN_YIELD = 3.0, 0.06

ITEMS = ["OperatingRevenue", "OperatingIncome", "FreeCashFlow", "TotalDebt",
         "CashCashEquivalentsAndShortTermInvestments", "CashAndCashEquivalents", "OrdinarySharesNumber"]


def statements(ticker: str) -> tuple[dict, str]:
    """{"annualFreeCashFlow": {"2025-12": 1.0e9, ...}, ...} and the reporting currency."""
    types = ",".join(p + i for i in ITEMS for p in ("annual", "quarterly", "trailing"))
    raw = json.loads(data._download(
        "https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/"
        f"{ticker}?type={types}&period1=1500000000&period2={int(time.time())}"))
    out, currency = {}, "TRY"
    for block in raw["timeseries"]["result"]:
        name = block["meta"]["type"][0]
        points = [p for p in block.get(name, []) if p]
        if points:
            out[name] = {p["asOfDate"][:7]: float(p["reportedValue"]["raw"]) for p in points}
            currency = points[-1].get("currencyCode", currency)
    return out, currency


def measure(s: dict, currency: str, year: int, quarter: str, usd: pd.Series | None = None) -> dict:
    """Health and real growth from one company's statements. Missing items become NaN.

    Uses the newest quarter up to `quarter`, at most one quarter old. Pass `usd`
    (lira per dollar, by day) for companies whose past figures are not restated.
    """
    def get(name, period):
        # A reported zero is unusable as a base for growth or margin.
        return s.get(name, {}).get(period) or np.nan

    previous = str(pd.Period(quarter, freq="M") - 3)
    if quarter not in s.get("trailingOperatingIncome", {}):
        quarter = previous
    now, before = f"{year}-12", f"{year - 2}-12"
    last_quarter = f"{int(quarter[:4]) - 1}{quarter[4:]}"
    prices, quarter_prices = (1 + INFLATION[year] if currency == "TRY" else 1.0), 1.0
    if usd is not None:
        def average(period, months):
            end = pd.Period(period, freq="M")
            return usd[(end - months + 1).start_time:end.end_time].mean()
        prices = average(now, 12) / average(before, 12)
        quarter_prices = average(quarter, 3) / average(last_quarter, 3)
    debt = s.get("quarterlyTotalDebt", {}).get(quarter, np.nan)  # zero debt is real
    cash = get("quarterlyCashCashEquivalentsAndShortTermInvestments", quarter)
    if np.isnan(cash):
        cash = get("quarterlyCashAndCashEquivalents", quarter)
    shares, yearly = get("quarterlyOrdinarySharesNumber", quarter), get("annualOrdinarySharesNumber", now)
    if not 0.05 < shares / yearly < 20:  # Yahoo sometimes misplaces the decimal point
        shares = yearly
    revenue, operating = get("trailingOperatingRevenue", quarter), get("trailingOperatingIncome", quarter)
    return {
        "growth_2y": (max(get("annualOperatingRevenue", now) / get("annualOperatingRevenue", before) / prices, 0)) ** 0.5 - 1,
        "growth_q": (get("quarterlyOperatingRevenue", quarter) / get("quarterlyOperatingRevenue", last_quarter)
                     / quarter_prices - 1),
        "operating": operating,
        "operating_q": get("quarterlyOperatingIncome", quarter),
        "margin": operating / revenue,
        "free_cash": get("trailingFreeCashFlow", quarter),
        "free_cash_year": get("annualFreeCashFlow", now),
        "net_debt": debt - cash,
        "shares": shares,
        "quarter": quarter,
    }


def load(ticker: str, year: int, quarter: str, rates: pd.DataFrame) -> dict | None:
    """`rates`: lira per unit of each currency, by day."""
    symbol = ticker + ".IS"
    try:
        s, currency = statements(symbol)
        payload = data._yahoo(symbol, 4)
        close = data.parse_yahoo(payload)["close"]
    except (urllib.error.HTTPError, ValueError, KeyError, TypeError):
        return None
    dollars = close / rates["USD"].reindex(close.index, method="ffill")
    window = dollars[dollars.index >= dollars.index[-1] - pd.DateOffset(years=3)]
    result = payload["chart"]["result"][0]
    row = measure(s, currency, year, quarter, rates["USD"] if ticker in FOREIGN_BOOKS else None)
    end = pd.Period(row["quarter"], freq="M").end_time.timestamp()
    splits = [e["numerator"] / e["denominator"] for e in result.get("events", {}).get("splits", {}).values()
              if e["date"] > end]
    cap = close.iloc[-1] * row["shares"] * float(np.prod(splits or [1.0]))
    return row | {
        "ticker": symbol, "name": result["meta"].get("longName", ticker), "currency": currency,
        "date": close.index[-1].date().isoformat(), "price": close.iloc[-1],
        "cap_usd": cap / rates["USD"].iloc[-1],
        # Daily moves are capped near 10%, so a bigger fall is an unadjusted rights issue.
        "clean_price": bool(close.pct_change()[window.index].min() > -0.15),
        "drop": 1 - dollars.iloc[-1] / window.max(),
        "cash_yield": row["free_cash"] * rates[currency].iloc[-1] / cap,
        "debt_ratio": row["net_debt"] / row["operating"],
        "above_200d": bool(close.iloc[-1] > close.tail(200).mean()),
    }


def rules(t: pd.DataFrame) -> list[tuple[str, pd.Series]]:
    return [
        ("fiyatı temiz", t["clean_price"]),
        ("büyük", t["cap_usd"] >= MIN_CAP_USD),
        ("kârlı", (t["operating"] > 0) & (t["operating_q"] > 0) & (t["margin"] >= MIN_MARGIN)),
        ("nakit üreten", (t["free_cash"] > 0) & (t["free_cash_year"] > 0)),
        ("az borçlu", t["debt_ratio"] <= MAX_DEBT),
        ("reel büyüyen", (t["growth_2y"] >= MIN_GROWTH) & (t["growth_q"] > 0)),
        ("düşmüş", t["drop"] >= MIN_DROP),
        ("ucuz", t["cash_yield"] >= MIN_YIELD),
    ]


def run(year: int, quarter: str) -> pd.DataFrame:
    """Every company with the number of rules it passes and the ones it fails."""
    usd = data.fetch_ecb("USD/TRY", 5)["close"]
    rates = pd.DataFrame({"USD": usd, "EUR": data.fetch_ecb("EUR/TRY", 5)["close"], "TRY": 1.0})
    with ThreadPoolExecutor(5) as pool:
        rows = [r for r in pool.map(lambda x: load(x, year, quarter, rates), TICKERS) if r]
    table = pd.DataFrame(rows).set_index("ticker")
    checks = pd.DataFrame(dict(rules(table)))
    table["passed"] = checks.sum(axis=1)
    table["failed"] = checks.apply(lambda r: ", ".join(r.index[~r]), axis=1)
    needed = ["cap_usd", "margin", "operating_q", "free_cash", "free_cash_year", "debt_ratio", "growth_2y", "growth_q"]
    table["complete"] = table[needed].notna().all(axis=1)
    return table.sort_values(["passed", "cash_yield"], ascending=False)


def funnel(table: pd.DataFrame) -> str:
    left, steps = pd.Series(True, index=table.index), [f"{len(table)} şirket (verisi tam olan {table['complete'].sum()})"]
    for name, ok in rules(table):
        left &= ok
        steps.append(f"{name} {left.sum()}")
    return " -> ".join(steps)


def show(table: pd.DataFrame) -> str:
    rows = [f"{'':10}{'Şirket':30}{'Mn $':>7}{'Düşüş$':>8}{'NakitGet':>9}{'Reel2y':>8}{'ReelÇey':>8}"
            f"{'Marj':>6}{'Borç/Kâr':>9}  Trend   Geçemediği"]
    for ticker, r in table.iterrows():
        rows.append(f"{ticker:10}{r['name'][:28]:30}{r['cap_usd'] / 1e6:>7.0f}{-r['drop']:>8.0%}{r['cash_yield']:>9.1%}"
                    f"{r['growth_2y']:>8.0%}{r['growth_q']:>8.0%}{r['margin']:>6.0%}{r['debt_ratio']:>9.1f}  "
                    f"{'yukarı' if r['above_200d'] else 'aşağı ':6}  {r['failed']}")
    return "\n".join(rows)
