"""Kenneth French data library: US portfolios that include delisted companies."""
from __future__ import annotations

import io
import re
import zipfile

import pandas as pd

from .data import _download

BASE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"


def parse(text: str, title: str | None = None) -> pd.DataFrame:
    """First monthly table (after `title`, if given) as fractional returns."""
    lines = text.splitlines()
    start = 0
    if title is not None:
        start = next(i for i, line in enumerate(lines) if title in line)
    monthly = re.compile(r"\s*\d{6}\s*,")
    first = next(i for i in range(start, len(lines)) if monthly.match(lines[i]))
    last = first
    while last < len(lines) and monthly.match(lines[last]):
        last += 1
    df = pd.read_csv(io.StringIO("\n".join(lines[first - 1 : last])), index_col=0, skipinitialspace=True)
    df.columns = [str(c).strip() for c in df.columns]
    df.index = pd.PeriodIndex(df.index.astype(str), freq="M").to_timestamp("M").normalize()
    # -99.99 and -999 mark missing values.
    return df.astype(float).where(lambda x: x > -99) / 100


def fetch(name: str, title: str | None = None) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(_download(f"{BASE}{name}_CSV.zip"))) as archive:
        return parse(archive.read(archive.namelist()[0]).decode("latin-1"), title)
