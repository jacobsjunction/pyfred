"""Fetch FRED series values and metadata without an API key.

Values come from FRED's keyless CSV download,
https://fred.stlouisfed.org/graph/fredgraph.csv?id=<ID>. Metadata comes from
the table at the top of each series' data page,
https://fred.stlouisfed.org/data/<ID>.

Example:

    from pyfred import fetch_fred_data

    df, metadata = fetch_fred_data(['GDP', 'UNRATE'], start='2020-01-01')
"""

from __future__ import annotations

import io
import re
import sys
from collections.abc import Iterable
from datetime import date
from urllib.parse import quote, urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup, SoupStrainer
from bs4.element import Tag

__version__ = '0.2.0'
__all__ = ['METADATA_FIELDS', 'fetch_fred_data', 'parse_metadata', 'parse_observations']

SITE_URL = 'https://fred.stlouisfed.org/'
CSV_URL = 'https://fred.stlouisfed.org/graph/fredgraph.csv'
DATA_PAGE_URL = 'https://fred.stlouisfed.org/data/{}'
USER_AGENT = f'pyfred/{__version__} (+https://github.com/jacobsjunction/pyfred)'
TIMEOUT = 30  # seconds

# The fields the data page lists for a series, as keys of its metadata dict.
METADATA_FIELDS = (
    'title',
    'series_id',
    'source',
    'release',
    'seasonal_adjustment',
    'frequency',
    'units',
    'date_range',
    'last_updated',
    'notes',
)


def fetch_fred_data(
    series_ids: str | Iterable[str],
    start: str | date | None = None,
    end: str | date | None = None,
    session: requests.Session | None = None,
) -> tuple[pd.DataFrame, dict[str, dict[str, str]]]:
    """Fetch the values and metadata of one or more FRED series.

    Args:
        series_ids: A series ID such as 'GDP', or a list of them. IDs are not
            case sensitive; the results use the upper-case form.
        start: Keep observations on or after this date.
        end: Keep observations on or before this date.
        session: A requests.Session to reuse. One is made if not given.

    Returns:
        A tuple (df, metadata). df holds floats indexed by date, one column
        per series. Dates are the union of all the series' dates, so a series
        is NaN on dates it has no value for. metadata maps each series ID to
        a dict of plain-text fields (see METADATA_FIELDS).

    Raises:
        ValueError: A series ID is unknown to FRED, or a page no longer has
            the layout this module expects.
        requests.RequestException: Any other network or HTTP error.
    """
    if isinstance(series_ids, str):
        series_ids = [series_ids]

    # FRED IDs are not case sensitive. Use the upper-case form FRED shows.
    series_ids = list(dict.fromkeys(s.strip().upper() for s in series_ids))

    own_session = session is None
    if own_session:
        session = requests.Session()

    columns = []
    metadata_dict = {}

    try:
        for series_id in series_ids:
            # Values come from the keyless CSV download, which has every
            # observation. The data page is used only for its metadata table.
            csv_text = _get(session, CSV_URL, series_id, params={'id': series_id})
            columns.append(parse_observations(csv_text, series_id))

            html = _get(session, DATA_PAGE_URL.format(quote(series_id, safe='')), series_id)
            metadata_dict[series_id] = parse_metadata(html)
    finally:
        if own_session:
            session.close()

    if not columns:
        return pd.DataFrame(index=pd.DatetimeIndex([], name='date'), dtype=float), metadata_dict

    # Outer join on date: each series keeps its own dates, with NaN elsewhere.
    df = pd.concat(columns, axis=1, sort=True).sort_index()

    if start is not None:
        df = df[df.index >= pd.Timestamp(start)]
    if end is not None:
        df = df[df.index <= pd.Timestamp(end)]

    return df, metadata_dict


def parse_observations(csv_text: str, series_id: str) -> pd.Series:
    """Parse the text of fredgraph.csv into a float Series indexed by date.

    Blank values, and the '.' that older files use for a missing value,
    become NaN.
    """
    if csv_text.lstrip().startswith('<'):
        raise ValueError(f'FRED sent a web page instead of CSV data for {series_id!r}')

    df = pd.read_csv(io.StringIO(csv_text), index_col=0, na_values='.')
    if df.shape[1] != 1:
        raise ValueError(f'Expected one column of values for {series_id!r}, got {df.shape[1]}')

    values = df.iloc[:, 0].astype(float).rename(series_id)
    values.index = pd.to_datetime(values.index, format='%Y-%m-%d').rename('date')
    return values


def parse_metadata(html: str) -> dict[str, str]:
    """Read the metadata table from the HTML of a FRED data page.

    Returns a dict keyed by the table's row labels in snake case, for example
    'Seasonal Adjustment' becomes 'seasonal_adjustment'. Values are plain
    text: tags are dropped, line breaks become newlines, and a link keeps its
    address in parentheses after its text.
    """
    soup = BeautifulSoup(html, 'html.parser', parse_only=SoupStrainer('table'))

    # Find the metadata table by what it holds, not by where it sits on the page.
    for table in soup.find_all('table'):
        if table.find(_is_series_id_label) is None:
            continue

        metadata = {}
        for row in table.find_all('tr'):
            label, cell = row.find('th'), row.find('td')
            if label is not None and cell is not None:
                metadata[_field_name(label.get_text())] = _plain_text(cell)
        return metadata

    raise ValueError('No metadata table on the FRED data page; the page layout may have changed')


def _get(session: requests.Session, url: str, series_id: str, params: dict | None = None) -> str:
    response = session.get(url, params=params, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
    if response.status_code == 404:
        raise ValueError(f'FRED has no series with the ID {series_id!r}')
    response.raise_for_status()
    return response.text


def _is_series_id_label(tag: Tag) -> bool:
    return tag.name == 'th' and tag.get_text(strip=True) == 'Series ID'


def _field_name(label: str) -> str:
    # 'Seasonal Adjustment' -> 'seasonal_adjustment'
    return re.sub(r'[^a-z0-9]+', '_', label.strip().lower()).strip('_')


def _plain_text(cell: Tag) -> str:
    # Keep each link's address after its text, as 'text (https://...)', so
    # the notes still say where a source document is.
    for link in cell.find_all('a', href=True):
        url = urljoin(SITE_URL, link['href'].strip())
        if url.startswith(('http://', 'https://')) and url != link.get_text(strip=True):
            link.append(f' ({url})')

    # Drop the tags but keep line breaks and paragraph breaks as newlines.
    for br in cell.find_all('br'):
        br.replace_with('\n')
    for block in cell.find_all(['p', 'div', 'li']):
        block.append('\n')

    lines = (' '.join(line.split()) for line in cell.get_text().split('\n'))
    text = '\n'.join(lines).strip()
    return re.sub(r'\n{3,}', '\n\n', text)


if __name__ == '__main__':
    # python -m pyfred [SERIES_ID ...]
    series_ids = sys.argv[1:] or ['GDP', 'UNRATE', 'CBBTCUSD']

    df, metadata_dict = fetch_fred_data(series_ids, start='2000-01-01')
    print(df.tail(), end='\n\n')
    for series_id, fields in metadata_dict.items():
        print(f"{series_id}: {fields['title']} ({fields['units']}, {fields['frequency']})")
