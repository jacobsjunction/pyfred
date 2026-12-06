Saved from fred.stlouisfed.org on 2026-12-06.

- `GDP.csv`, `DCOILWTICO.csv`: fredgraph.csv downloads, as served.
- `GDP.html`, `DCOILWTICO.html`: the data pages (`/data/<ID>`), cut down to
  the first three rows of the observations table, with the extra-rows block
  emptied. pyfred reads only the metadata table from these pages, and that is
  left as served.
- `not_found.html`: the page FRED serves, with a 404 status, for an unknown
  series ID.
