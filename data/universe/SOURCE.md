# Nifty 50 constituent file

`ind_nifty50list.csv` is the file retrieved on 19 October 2026 from:

https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv

It is the current index membership on that date, not a point-in-time history.
Backtests that use it have survivorship bias. ISINs and symbols are those in the
file; this repository does not invent tokens, tick sizes, or BSE scrip codes.
Tick size and broker instrument tokens stay empty until a broker master is supplied.
