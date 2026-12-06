from pathlib import Path

import pytest
import requests

import pyfred

FIXTURES = Path(__file__).parent / 'fixtures'


class FakeResponse:
    def __init__(self, status_code, text):
        self.status_code = status_code
        self.text = text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f'{self.status_code} error')


class FakeSession:
    """Stands in for requests.Session and serves the saved FRED responses."""

    def __init__(self):
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append({'url': url, 'params': params, 'headers': headers, 'timeout': timeout})
        if url == pyfred.CSV_URL:
            path = FIXTURES / f"{params['id']}.csv"
        else:
            path = FIXTURES / f"{url.rsplit('/', 1)[1]}.html"
        if not path.exists():
            return FakeResponse(404, (FIXTURES / 'not_found.html').read_text())
        return FakeResponse(200, path.read_text())


@pytest.fixture
def session():
    return FakeSession()
