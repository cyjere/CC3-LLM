"""INSEE (France) + Eurostat + ECB -> stats/macro.csv. For France the INSEE values are kept.

    python database/build_stats.py
"""
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
SRC = HERE / "sources"

ISO3 = {"AT": "AUT", "BE": "BEL", "BG": "BGR", "CY": "CYP", "CZ": "CZE", "DE": "DEU", "DK": "DNK",
        "EE": "EST", "EL": "GRC", "ES": "ESP", "FI": "FIN", "FR": "FRA", "HR": "HRV", "HU": "HUN",
        "IE": "IRL", "IT": "ITA", "LT": "LTU", "LU": "LUX", "LV": "LVA", "MT": "MLT", "NL": "NLD",
        "PL": "POL", "PT": "PRT", "RO": "ROU", "SE": "SWE", "SI": "SVN", "SK": "SVK",
        "NO": "NOR", "CH": "CHE", "IS": "ISL", "EU27_2020": "EU27", "EA20": "EA20"}
NAMES = {"Austria": "AT", "Belgium": "BE", "Bulgaria": "BG", "Cyprus": "CY", "Czechia": "CZ",
         "Germany": "DE", "Denmark": "DK", "Estonia": "EE", "Greece": "EL", "Spain": "ES",
         "Finland": "FI", "France": "FR", "Croatia": "HR", "Hungary": "HU", "Ireland": "IE",
         "Italy": "IT", "Lithuania": "LT", "Luxembourg": "LU", "Latvia": "LV", "Malta": "MT",
         "Netherlands": "NL", "Poland": "PL", "Portugal": "PT", "Romania": "RO", "Sweden": "SE",
         "Slovenia": "SI", "Slovakia": "SK", "Norway": "NO", "Switzerland": "CH", "Iceland": "IS"}
rows = []


def add(indicator, code, year, value, unit, source):
    if code in ISO3 and pd.notna(value):
        rows.append((indicator, ISO3[code], int(year), round(float(value), 3), unit, source))


# HICP inflation (annual average rate of change, all items)
d = pd.read_csv(next(SRC.glob("prc_hicp_aind*.csv")))
d = d[(d.unit == "RCH_A_AVG") & (d.coicop == "CP00")]
for r in d.itertuples():
    add("inflation_hicp", r.geo, r.TIME_PERIOD, r.OBS_VALUE, "% (annual avg HICP change)", "Eurostat prc_hicp_aind")

# Unemployment rate, 15-74, % of labour force
d = pd.read_csv(next(SRC.glob("une_rt_a*.csv")))
d = d[(d.unit == "PC_ACT") & (d.age == "Y15-74") & (d.sex == "T")]
for r in d.itertuples():
    add("unemployment", r.geo, r.TIME_PERIOD, r.OBS_VALUE, "% of labour force (15-74)", "Eurostat une_rt_a")


def eurostat_sheet(pattern):
    raw = pd.read_excel(next(SRC.glob(pattern)), sheet_name="Data", header=None)
    head = raw.index[raw[0] == "TIME"][0]
    years = [int(float(y)) for y in raw.iloc[head, 1:].dropna()]
    out = {}
    for i in range(head + 2, len(raw)):
        name = str(raw.iloc[i, 0]).strip()
        if name.startswith("European Union - 27"):
            code = "EU27_2020"
        elif name.startswith("Euro area – 20") or name.startswith("Euro area - 20"):
            code = "EA20"
        else:
            code = NAMES.get(name.split(" (")[0])
        if code:
            vals = pd.to_numeric(raw.iloc[i, 1:1 + len(years)], errors="coerce").tolist()
            out[code] = dict(zip(years, vals))
    return out


# Real GDP growth, computed from the chain-linked volume index
for code, s in eurostat_sheet("nama_10_gdp*.xlsx").items():
    ys = sorted(s)
    for a, b in zip(ys, ys[1:]):
        if pd.notna(s[a]) and pd.notna(s[b]) and s[a]:
            add("gdp_growth", code, b, (s[b] / s[a] - 1) * 100, "% (real GDP growth)", "Eurostat nama_10_gdp (chain-linked volumes)")

# Government deficit (-) / surplus (+)
for code, s in eurostat_sheet("gov_10dd_edpt1*.xlsx").items():
    for y, v in s.items():
        add("public_balance", code, y, v, "% of GDP (net lending/borrowing, general government)", "Eurostat gov_10dd_edpt1")

# ECB key rates: level at the end of each year and yearly average (daily series)
ecb_file = max(SRC.glob("ECB Data Portal*.csv"), key=lambda p: len(pd.read_csv(p, nrows=0).columns))
e = pd.read_csv(ecb_file, parse_dates=["DATE"])
cols = {"ecb_deposit_rate": "FM.D.U2.EUR.4F.KR.DFR.LEV", "ecb_mro_rate": "FM.D.U2.EUR.4F.KR.MRR_RT.LEV"}
for ind, key in cols.items():
    col = next(c for c in e.columns if key in c)
    s = pd.to_numeric(e[col], errors="coerce")
    s.index = e.DATE
    s = s.ffill()
    for y, g in s.groupby(s.index.year):
        if g.notna().any():
            add(ind, "EA20", y, g.dropna().iloc[-1], "% per annum (end of year)", "ECB Data Portal " + key)
            add(ind + "_avg", "EA20", y, g.mean(), "% per annum (yearly average)", "ECB Data Portal " + key)

out = pd.DataFrame(rows, columns=["indicator", "country", "year", "value", "unit", "source"])
insee = pd.read_csv(HERE / "stats" / "france_macro_insee.csv")
fra = set(zip(insee.indicator, insee.country))
out = out[[(i, c) not in fra for i, c in zip(out.indicator, out.country)]]
out = pd.concat([insee, out]).drop_duplicates(["indicator", "country", "year"])
out = out.sort_values(["indicator", "country", "year"])
(HERE / "stats").mkdir(exist_ok=True)
out.to_csv(HERE / "stats" / "macro.csv", index=False)
print(out.groupby("indicator").agg(countries=("country", "nunique"), first=("year", "min"),
                                  last=("year", "max"), rows=("value", "size")).to_string())
