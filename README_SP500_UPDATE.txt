S&P 500 P/E dashboard update

Copy these files into your existing repository, preserving the folder paths:

  app.py                                      REPLACE
  config/metrics.yml                          REPLACE
  requirements.txt                            REPLACE
  connectors/sp500_valuation.py               NEW
  data/sp500_pe_history.csv                   NEW (empty header; no invented history)
  .github/workflows/sp500-pe-refresh.yml      NEW

Do not replace connectors/bts.py, connectors/rca.py, or connectors/public_data.py.

1. Commit and push all six files in GitHub Desktop.
2. Open GitHub.com > your repository > Actions > Update official S&P 500 P/E history > Run workflow.
3. Check the workflow result. A successful run commits dated P/E observations to data/sp500_pe_history.csv.
4. Refresh your Streamlit dashboard. The two new bubbles are on CRE Macro Signal Board.

The S&P 500 factsheet is public, but its PDF URL and layout are not guaranteed
stable or unrestricted for automated requests. The source download could not
be tested live from this environment. The connector was tested against a
representative PDF with the documented fundamentals table layout. If the
live PDF fails, the app displays a warning and uses previously archived data.
No observations are fabricated. Until the first successful download, the new
bubbles will show Waiting for data. Historical trends populate over time as
new observations are archived by GitHub Actions.

The trailing and projected P/E readings may carry DIFFERENT observation dates.
Both metrics are Neutral by default and excluded from the composite until
explicit valuation thresholds are chosen.

The S&P DJI factsheet may carry usage restrictions. Confirm that your public
redistribution of the extracted data is permitted before publishing it widely.
