# pyfred

Fetch series from FRED, the St. Louis Fed's economic database, into a pandas
DataFrame, along with each series' metadata. No API key needed.

## Example

```python
from pyfred import fetch_fred_data

df, metadata = fetch_fred_data(['GDP', 'UNRATE'], start='2025-01-01')
print(df.tail(6))
print(metadata['UNRATE']['title'], '|', metadata['UNRATE']['units'])
```

Output on December 6, 2026:

```
                  GDP  UNRATE
date                         
2026-06-01        NaN     4.2
2026-07-01  33056.203     4.1
2026-08-01        NaN     4.1
2026-09-01        NaN     4.2
2026-10-01        NaN     4.1
2026-11-01        NaN     4.0
Unemployment Rate | Percent
```

From the command line, `python -m pyfred GDP UNRATE` prints the last rows and
a line of metadata for each series. It works from an install or from a clone.

## What it returns

`fetch_fred_data(series_ids, start=None, end=None)` takes one series ID or a
list of them and returns a tuple `(df, metadata)`.

`df` is a DataFrame of floats indexed by date (the index is named `date`), one
column per series. The index is the union of all the series' dates, so a
quarterly series is NaN in the months between its quarters, and a missing
observation is NaN. `start` and `end` are inclusive.

`metadata` is a dict keyed by series ID. Each value is a dict of ten
plain-text fields, as the series' data page shows them:

| Field                 | Example (GDP)                                   |
|-----------------------|-------------------------------------------------|
| `title`               | Gross Domestic Product                          |
| `series_id`           | GDP                                             |
| `source`              | U.S. Bureau of Economic Analysis                |
| `release`             | Gross Domestic Product                          |
| `seasonal_adjustment` | Seasonally Adjusted Annual Rate                 |
| `frequency`           | Quarterly                                       |
| `units`               | Billions of Dollars                             |
| `date_range`          | 1947-01-01 to 2026-07-01                        |
| `last_updated`        | 2026-11-25 7:57 AM CST                          |
| `notes`               | BEA Account Code: A191RC ... (see below)        |

The fields are plain text. Line breaks in the notes are kept as newlines, and
a link keeps its address in parentheses after its text, for example
`... and the Bureau of Economic Analysis (http://www.bea.gov/national/pdf/nipaguid.pdf).`

Series IDs are not case sensitive. The results use the upper-case form. An
unknown ID raises `ValueError`.

## Install

The name `pyfred` on PyPI belongs to an unrelated project, so
`pip install pyfred` gets something else. Install this one from GitHub:

```
pip install git+https://github.com/jacobsjunction/pyfred
```

It needs Python 3.10 or later, pandas, requests and Beautiful Soup. It is one
file, `pyfred.py`, so copying that into a project works too.

## Why not the API or fredgraph.csv?

FRED's official API is the better choice if you have a key or need more than
values and metadata: vintages, search, release calendars. The key is free, but
it takes an account, and it is one more secret to keep out of scripts.

The CSV download, `https://fred.stlouisfed.org/graph/fredgraph.csv?id=GDP`,
needs no key, and pyfred uses it for the values. But it has only dates and
numbers: no title, units, frequency, seasonal adjustment or notes. pyfred
reads those from the table at the top of the series' data page,
`https://fred.stlouisfed.org/data/GDP`. Getting that metadata without a key is
the point of this package.

## Limitations

- The metadata comes from FRED's HTML, not a documented interface, so it can
  break if FRED changes the data page. If the table is missing or has no
  Series ID row, pyfred raises `ValueError` rather than guessing.
- Each series takes two requests, the CSV and the data page. The data page
  also lists every observation, so for a long daily series it is a few hundred
  KB. There is no caching or rate limiting.
- Values are the latest vintage only, with no revision history.
- `date_range` and `last_updated` are strings, as FRED shows them.

## Tests

```
pip install ".[test]"
pytest
```

The tests run offline against saved copies of FRED's responses in
`tests/fixtures`.

## License

MIT
