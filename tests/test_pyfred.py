from pathlib import Path

import pandas as pd
import pytest

from pyfred import METADATA_FIELDS, fetch_fred_data, parse_metadata

FIXTURES = Path(__file__).parent / 'fixtures'


def test_quarterly_series_values_and_metadata(session):
    df, metadata = fetch_fred_data('gdp', session=session)

    assert list(df.columns) == ['GDP']
    assert isinstance(df.index, pd.DatetimeIndex)
    assert df.index.name == 'date'
    assert df['GDP'].dtype == 'float64'
    assert df.loc['1947-01-01', 'GDP'] == 243.164
    assert df.index[-1] == pd.Timestamp('2026-07-01')

    gdp = metadata['GDP']
    assert tuple(gdp) == METADATA_FIELDS
    assert gdp['title'] == 'Gross Domestic Product'
    assert gdp['units'] == 'Billions of Dollars'
    assert gdp['date_range'] == '1947-01-01 to 2026-07-01'
    # Notes are plain text, with the page's <br><br> kept as a blank line.
    assert gdp['notes'].startswith('BEA Account Code: A191RC\n\nGross domestic product (GDP)')
    assert '<' not in gdp['notes']
    # A link keeps its address after its text.
    assert gdp['notes'].endswith('the Bureau of Economic Analysis (http://www.bea.gov/national/pdf/nipaguid.pdf).')

    # Every request sets a timeout and says who is asking.
    assert len(session.calls) == 2
    assert all(c['timeout'] and c['headers']['User-Agent'].startswith('pyfred/') for c in session.calls)

    # The metadata table is found by what it holds, not by being first.
    html = (FIXTURES / 'GDP.html').read_text()
    decoy = '<table><tr><th>Title</th><td>Not this one</td></tr></table>\n'
    html = html.replace('<table', decoy + '<table', 1)
    assert parse_metadata(html)['title'] == 'Gross Domestic Product'


def test_long_daily_series_keeps_every_observation(session):
    df, metadata = fetch_fred_data('DCOILWTICO', session=session)
    oil = df['DCOILWTICO']

    # Every row of the CSV comes through, blanks as NaN, from the first date
    # in the series' date range to the last.
    rows = (FIXTURES / 'DCOILWTICO.csv').read_text().splitlines()[1:]
    assert len(oil) == len(rows) > 10_000
    assert oil.isna().sum() == sum(row.endswith(',') for row in rows) > 0
    first, last = metadata['DCOILWTICO']['date_range'].split(' to ')
    assert (oil.index[0], oil.index[-1]) == (pd.Timestamp(first), pd.Timestamp(last))
    assert metadata['DCOILWTICO']['frequency'] == 'Daily'
    assert metadata['DCOILWTICO']['notes'] == (
        'Definitions, Sources and Explanatory Notes'
        ' (http://www.eia.doe.gov/dnav/pet/TblDefs/pet_pri_spt_tbldef2.asp)'
    )

    # Joined with a quarterly series and cut to a date range, both ends kept.
    df, _ = fetch_fred_data(['DCOILWTICO', 'GDP'], start='2020-01-01', end='2020-12-31', session=session)
    assert list(df.columns) == ['DCOILWTICO', 'GDP']
    assert df.index.is_monotonic_increasing
    assert (df.index[0], df.index[-1]) == (pd.Timestamp('2020-01-01'), pd.Timestamp('2020-12-31'))
    assert df['GDP'].notna().sum() == 4
    assert (df.dtypes == 'float64').all()


def test_unknown_series_raises_value_error(session):
    with pytest.raises(ValueError, match="no series with the ID 'NOTASERIES'"):
        fetch_fred_data(['GDP', 'NOTASERIES'], session=session)

    # A page without the metadata table says so instead of failing somewhere else.
    with pytest.raises(ValueError, match='No metadata table'):
        parse_metadata((FIXTURES / 'not_found.html').read_text())
