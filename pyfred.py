import io
import re
from datetime import datetime
from urllib.parse import quote

import pandas as pd
import requests
from bs4 import BeautifulSoup, SoupStrainer

CSV_URL = 'https://fred.stlouisfed.org/graph/fredgraph.csv'
DATA_PAGE_URL = 'https://fred.stlouisfed.org/data/{}'
USER_AGENT = 'pyfred (+https://github.com/jacobsjunction/pyfred)'
TIMEOUT = 30  # seconds


def fetch_fred_data(series_ids, start=None, end=None, session=None):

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
    df = pd.concat(columns, axis=1).sort_index()

    if start is not None:
        df = df[df.index >= pd.Timestamp(start)]
    if end is not None:
        df = df[df.index <= pd.Timestamp(end)]

    return df, metadata_dict


def parse_observations(csv_text, series_id):

    if csv_text.lstrip().startswith('<'):
        raise ValueError(f'FRED sent a web page instead of CSV data for {series_id!r}')

    # Missing values are blank in the CSV; older files used '.'.
    df = pd.read_csv(io.StringIO(csv_text), index_col=0, na_values='.')
    if df.shape[1] != 1:
        raise ValueError(f'Expected one column of values for {series_id!r}, got {df.shape[1]}')

    values = df.iloc[:, 0].astype(float).rename(series_id)
    values.index = pd.to_datetime(values.index, format='%Y-%m-%d').rename('date')
    return values


def parse_metadata(html):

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


def _get(session, url, series_id, params=None):
    response = session.get(url, params=params, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
    if response.status_code == 404:
        raise ValueError(f'FRED has no series with the ID {series_id!r}')
    response.raise_for_status()
    return response.text


def _is_series_id_label(tag):
    return tag.name == 'th' and tag.get_text(strip=True) == 'Series ID'


def _field_name(label):
    # 'Seasonal Adjustment' -> 'seasonal_adjustment'
    return re.sub(r'[^a-z0-9]+', '_', label.strip().lower()).strip('_')


def _plain_text(cell):
    # Drop the tags but keep line breaks and paragraph breaks as newlines.
    for br in cell.find_all('br'):
        br.replace_with('\n')
    for block in cell.find_all(['p', 'div', 'li']):
        block.append('\n')

    lines = (' '.join(line.split()) for line in cell.get_text().split('\n'))
    text = '\n'.join(lines).strip()
    return re.sub(r'\n{3,}', '\n\n', text)


if __name__ == '__main__':
    series_ids = ['GDP', 'DEXUSEU', 'CBBTCUSD']

    start_date = '2000-01-01'
    end_date = datetime.now().strftime('%Y-%m-%d')

    df, metadata_dict = fetch_fred_data(series_ids, start=start_date, end=end_date)
    print(df.tail())
