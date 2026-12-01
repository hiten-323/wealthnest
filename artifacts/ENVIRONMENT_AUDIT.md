# Environment audit

Audited 22 October 2026 on this machine. No secret values are printed. `XAI_API_KEY` is unset. `SETU_XAI_API_KEY` is unset.

## Compute

| Item | Observed |
|---|---|
| CPU | 4 logical processors, x86_64 |
| Memory | 15 GiB total, about 8.8 GiB available at audit time |
| Disk | 254 GB volume, 9.7 GB used |
| OS | Linux 6.12.94+ |
| Python | 3.12.3 |
| GPU | `nvidia-smi` is not installed |

This is a development VM. It is not a broker-whitelisted static IP.

## Code inventory

Package `setu` 0.1.0, owner-facing paper book name WealthNest. Entry point `setu`. Layout:

- `src/setu/data/` — exchange and vendor readers (bhavcopy, delivery, announcements, PIT/SAST, bulk and block, AMFI, AMC workbooks)
- `src/setu/strategy/` — frozen candidates, costs, preservation limits, direct-plan rule, institutional rules, spec registry A–G
- `src/setu/research/` — enablement gate, projection scenarios, ₹500 tariff comparison
- `src/setu/risk/` — sizer and operational kill checks
- `src/setu/execution/` — paper broker and unwired broker stubs
- `src/setu/jobs/` — research runs, WealthNest session, weekday scheduler, daily cycle
- `src/setu/monitoring/` — FastAPI desk
- `src/setu/records/` and `src/setu/events/questionnaire.py` — decision and event records
- `tests/` — unit tests, no broker sandbox
- `artifacts/` — measured gate reports

Installed for this run: FastAPI 0.159.1, uvicorn 0.54.0, SQLAlchemy 2.1.6, pandas 3.0.6, numpy 1.26.4, httpx 0.28.1, yfinance 1.7.0, openpyxl 3.1.5, xlrd 2.0.2, pyxlsb 1.0.10, pypdf 6.21.2, APScheduler 3.11.3, psycopg 3.3.6, pydantic 2.14.1. CI installs the same package from `pyproject.toml` on Python 3.12.

## Data feeds

Timestamps below are the coverage this repo actually holds, not a claim that the vendor’s full history was licensed.

| Feed | Source | Timestamp / coverage | Frequency | Delay | Licence / limits | Gaps |
|---|---|---|---|---|---|---|
| NSE cash bhavcopy | `nsearchives.nseindia.com` historical EQUITIES zip | 2015-01-01 to 2021-12-31 in the gate tape: 1,729 files, 98 weekday misses, 2,830,640 rows, 2,495 symbols | Daily, end of day | Delayed | Public archive. No key. Polite fetch. | 2022+ not loaded into any gate. Holiday 404s are not a holiday calendar. |
| NSE delivery (MTO) | NSE archives | Prior confluence run: 1,523 files, 87 missing | Daily | Delayed | Public archive | Not a real-time delivery tape |
| NSE announcements | `www.nseindia.com/api/corporate-announcements` | Historical JSON used by the event backtest | Daily dump | Delayed in research; the endpoint is current when called | Public, browser User-Agent. Blocks are returned as errors, not filings. | Not a full-text newswire |
| PIT / SAST | NSE insider and SAST year JSON, XBRL, SAST PDF | Years 2015–2021. PIT rows by year match the prior cache. XBRL: 11,497 unique screened files, 11,337 downloaded, 160 failed, 257 screened rows omitted | Event | Delayed | Public filings | 2014 requests previously returned 0 rows. Fail closed when XBRL is linked but unreadable. |
| NSE bulk and block | Report-detail CSV API | Jan 2010–Dec 2021, 144/144 months each. Bulk 96,829 rows (2010-01-04 to 2021-12-31). Block 3,504 rows (2010-01-06 to 2021-12-28) | Monthly chunks | Delayed | Public. Homepage warm returned HTTP 403 and set no cookies. Cookies came from the report page. | 2022+ not downloaded |
| BSE announcements | `api.bseindia.com` AnnSubCategoryGetData | HTTP 403 | — | — | No rows stored | Entire feed missing |
| BSE bulk | `api.bseindia.com` BulkDeal | HTTP 403, 0 rows | — | — | Homepage HTTP 200 only | Entire feed missing |
| Yahoo daily bars | yfinance | Validation crops end 2021-12-31. Nifty 1,960 rows from 2014-01-02. LIQUIDBEES 1,971 rows. | Daily | Vendor delay | Yahoo terms. Not an exchange licence. | Not official OHLC. No intraday. |
| AMFI NAV | AMFI NAVAll / historical | Direct plans 119063 and 103734 | Daily NAV | Published after the session | Public NAV | Signal uses the next published NAV, not the same-day print |
| Index total return | niftyindices.com, prior round 3 | Nifty 50 TRI from 1999-06-30 in that run | Daily | Delayed | Public page | Membership files before 2017-11-13 were not retrieved |
| AMC portfolios | AMC sites | SBI Nov 2013–Dec 2021 except Apr 2016 (297,896 equity-ISIN rows). PPFAS Jun 2013–Dec 2021 except Feb 2015 (3,108). DSP Nov 2020–Dec 2021 debt and liquid sheets (13,863). | Monthly | Disclosure modelled as the 10th of the next month | Public workbooks. No separate clock was in the files. | ICICI Pru, HDFC, Nippon, Kotak, Axis, Aditya Birla, UTI, Mirae, Franklin, Motilal, Tata, Edelweiss: 0 parsed equity rows |
| Intraday, spreads, circuit master | — | Not held | — | — | No licence purchased | Blocked |
| Fundamentals vendor, pledges, ratings, news, analyst estimates, cash FII/DII | — | Not held | — | — | Not subscribed | Blocked. F&O FII stats were not used as cash flow. |

Caches under `data/cache/` and SQLite ledgers are gitignored. Nothing in this audit fabricates a missing file.

## Broker adapters

All four are stubs. `place_order` raises before any network call.

| Adapter | Class | State |
|---|---|---|
| Zerodha Kite | `KiteConnectStub` | Unwired |
| Upstox | `UpstoxStub` | Unwired |
| Angel One SmartAPI | `AngelSmartApiStub` | Unwired |
| Dhan | `DhanStub` | Unwired |

There is no client id, access token, static IP, or algo id in the environment. Live trading defaults off. Opening every config gate still raises `LiveBrokerNotWired`.

## Database, logging, monitoring, alerting

- Default database: SQLite `data/setu.db`. Compose file can point at Postgres 16. The database user, password, and database name come from the environment. The compose file does not contain them, and Postgres is not published on the host.
- Tables include instruments, bars, filings, signals, proposals, orders, positions, ledger, risk events, health, audit log, mutual-fund decisions, and decision records.
- Logs: JSON lines on stdout (`setu.logging`). No external log vendor.
- Monitoring: FastAPI pages `/`, `/scanner`, `/portfolio`, `/operations`, `/cycle`, and `/health`. Those routes require dashboard credentials from the environment and fail closed when the credentials are unset. State-changing posts also require a CSRF token. Operator audit rows do not store raw tokens.
- Alerts: log only. Email and Telegram stay placeholders when credentials are empty, and they send nothing.
- Scheduler: weekdays 08:45, 12:00, and 16:20 IST for the cycle status jobs, and 16:10 IST for the WealthNest paper book. Jobs coalesce. They do not send orders.

## AI

Provider default `disabled`. Model name configured as `grok-4`. Monthly budget field default USD 25, unused. `XAI_API_KEY` unset. No AI call was made for this audit. AI output cannot authorise size, cost, or an order.

## Security and missing dependencies

- Live path is closed in code, not only in config.
- Kill-switch release needs an operator token. The placeholder `replace-me` is rejected.
- Secrets are read from the environment. `.env` is not committed. `.env.example` has empty values. Dashboard passwords and tokens have no built-in default.
- This VM has no broker static IP, no OAuth app, no algo registration, and no exchange algo id.
- No intrusion detection, uptime monitor, or paging service is wired.
- Postgres in compose is optional and was not required for the paper tests.
- Paid gaps that block a production book: broker API, static IP, algo id, intraday data, point-in-time index membership before 2017-11-13, BSE filings, full AMC equity histories, and a fundamentals vendor.
