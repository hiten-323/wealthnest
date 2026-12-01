# Setu

Paper-only research and execution desk for NSE and BSE cash equities.

The model may read a filing and write a thesis. A deterministic scorer turns that, plus price features, into a number. A deterministic risk engine is the only thing that can authorise a quantity. The paper broker is the only thing that can record an order. Nothing in this repository sends a live broker order.

```mermaid
flowchart LR
  subgraph sources [Sources]
    NSE[NSE announcements]
    BSE[BSE announcements]
    YF[Yahoo daily bars]
  end
  subgraph research [Research]
    Events[Classify and dedupe]
    Verify[Source check]
    Quant[Indicators and regime]
    AI[AI adapter]
  end
  Score[Strategy score]
  Risk[Risk engine]
  Paper[Paper broker]
  Book[(SQLite or Postgres)]
  Desk[FastAPI desk]

  NSE --> Events
  BSE --> Events
  YF --> Quant
  Events --> Verify --> Score
  Quant --> Score
  Verify --> AI
  AI --> Score
  Score --> Risk --> Paper --> Book
  Book --> Desk
```

AI output has no quantity and no order. A disabled or stub model blocks the AI-assisted path and leaves the baseline path running. A real model may veto a baseline candidate. It cannot create one.

## What is real, and what is not

- Nifty 50 names, symbols, and ISINs in `data/universe/ind_nifty50list.csv` were retrieved on 19 October 2026 from the NSE index archive. That file is current membership, so a backtest on it has survivorship bias.
- NSE announcement requests in this environment returned JSON from `www.nseindia.com/api/corporate-announcements`. The text stored is the exchange description and attachment blurb, not a parsed PDF.
- `api.bseindia.com` returned HTTP 403 from this environment. The BSE parser is implemented and covered with a fixture. It does not invent filings when the site refuses the request.
- Yahoo Finance daily bars are a vendor feed, not an exchange settlement file. Same-day bars before 16:00 IST are dropped.
- `setu paper --fixture` writes `artifacts/fixture_paper_report.md` with the label `FIXTURE_NOT_REAL`. Those prices and companies are synthetic.
- Every paper fill is simulated. `broker_confirmed` stays false.

## Setup

Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

SQLite is the default (`sqlite:///./data/setu.db`). Postgres is what `docker-compose.yml` points at. No API key is required. Leave `XAI_API_KEY` empty and `SETU_AI_PROVIDER=disabled`.

The paper book starts at ₹500 (`SETU_STARTING_EQUITY`). Each session's deployable capital is the previous close, after realised profit and costs. A ledger opened at another capital is a different book: point `SETU_DATABASE_URL` at a new file rather than mixing the two. Quantity is a whole number of shares. A name that costs more than the cash, or whose one-share risk exceeds the budget, is skipped.

```bash
setu init-db
pytest
```

## Run

Scanner and paper session against NSE announcements and Yahoo prices:

```bash
setu scan
setu paper
```

Both write `artifacts/daily_report.md`. Orders that need the next session stay pending when that bar does not exist yet. They are not marked filled.

Synthetic end-to-end path, labelled as such:

```bash
SETU_DATABASE_URL=sqlite:///./data/fixture.db setu paper --fixture
```

Backtest on the Nifty 50 file, with NSE filings from 2025 and bars warmed up from mid-2024:

```bash
setu backtest
```

The report is `artifacts/backtest_report.md` plus a JSON twin. The same preservation rules are also run at ₹500, ₹1,000, ₹10,000, ₹1,00,000 and ₹10,00,000, with extra grid points between them, and written to `artifacts/capital_comparison.md`. Parameters are not searched. The dev, validation, and unseen slices, and the 42-session walk-forward windows, all use the same limits.

Strategy gate, on the current Nifty 200 list and Yahoo bars from 2006 where the vendor has them:

```bash
setu edge
```

`setu edge --prepare` downloads the validation-window NSE announcements and result XBRL first. The gate is judged only on 2016-01-01 through 2021-12-31, at ₹10,00,000, after costs and after a liquid-fund yield on idle cash. A candidate is enabled only when that window is net-positive, expectancy is positive, profit factor is above 1.3, drawdown is no worse than −25%, at least four walk-forward windows are at least 60% positive with a stitched gain, and the deflated Sharpe probability over the seven candidates is at least 0.95. The untouched test from 2022-01-01 is written only for a candidate that already passed. The measured result is `artifacts/strategy_gate.md`. On the run dated 2026-10-19, no candidate passed. The paper desk therefore stays in cash. The validation choice between parking cash in the measured LIQUIDBEES dividend yield and holding the Nifty price index was the liquid-fund yield, because that yield was positive and its drawdown was milder. That is a historical measurement, not a promise of profit.

Round 2 (`setu edge-round2`, written to `artifacts/strategy_gate_round2.md`) kept those hurdles and that trial count of 7. Yahoo closes were left in place after an NSE bhavcopy check: the median absolute gap versus the official close divided by later NSE split and bonus factors was about 0, so the factors were not applied a second time. Ten ETF sessions whose Yahoo OHLC sat far off the surrounding bars were replaced with that day's bhavcopy OHLC. Legacy result HTML extended the statement history to 7,848 rows back to a filing published 2007-02-05. Nifty 50 total-return index history was read from niftyindices.com. The earliest archived Nifty 200 constituent file in this run is 2017-11-13, so the rerun still uses the current list. None of the original seven passed. A separate budget of nine pre-registered ideas also produced no pass, so no untouched test number was written for them. The default allocator, used because the stock gate enables nothing, holds NIFTYBEES when the previous Nifty close is above its 200-day average and LIQUIDBEES otherwise. On the validation window at ₹10,00,000 that rule returned 0.608260 with max drawdown −0.218970 and did not clear the same hurdles counted as one pre-registered rule. A new ₹500 or ₹1,000 account on 2026-10-19 would buy nothing: the rule points at LIQUIDBEES, whose last close was 999.989990. The residual stays cash.

Round 3 (`setu edge-round3`, written to `artifacts/strategy_gate_round3.md`, generated 2026-10-20T09:49:02+05:30) declared three new trials and did not change the hurdles or the earlier budgets. None passed, so the test window from 2022-01-01 was not reported. The NSE PIT feed used here starts with a broadcast on 2015-11-19; a 2014 PIT request and a 2014 SAST Reg 29 request each returned HTTP 200 and 0 rows. Inside the current Nifty 200, 1,504 XBRL files were read and 7 failed, 1,069 rows had no XBRL link, and 1,369 market-buy rows had no usable holding percent. SAST PDFs confirmed 11 open-market buys; 37 were rejected, 33 of those because the PDF had no extractable text. Promoter open-market at ₹10,00,000: net 0.194449, 38 trades, profit factor 1.700129, expectancy 496.328398, max drawdown −0.005577, ending 1194449.426850, deflated Sharpe probability 0.665313. It failed only that Sharpe hurdle. At ₹500 and ₹1,000 it placed 0 trades; the endings 587.599720 and 1175.199439 are the liquid-fund yield. Dual momentum on Nifty 50 TRI and GOLDBEES, monthly, validation only: net 1.041389, 8 trades, max drawdown −0.202410, ending 2041388.699419, deflated Sharpe probability 0.834635. It failed the 30-trade hurdle and the Sharpe hurdle. The same rule from 2007-01-01 through 2021-12-31, not used to enable, returned 3.143992 with 22 trades and max drawdown −0.423310. The wider menu added Nifty Next 50 TRI, Nifty Midcap 150 TRI, and MON100.NS (its first bar, 2011-03-29, is earlier than MASPTOP50.NS on 2021-09-24). That trial returned 0.874123 with 22 trades and max drawdown −0.398651. GOLDBEES is a price series; the dividend cache has 0 gold rows. The sleeve book charges equity-delivery costs, including the ₹15.93 DP assumption, on the notional. It is not a whole-share ETF account.

The direct-plan account is the same Nifty rule, not a fourth trial. HDFC Nifty 50 Index Fund Direct Plan Growth (119063) and Quantum Liquid Fund Direct Plan Growth (103734) were the schemes whose AMFI NAVs started earliest. HDFC Liquid Fund Direct (119091) was dropped because its NAV grew 183.075572 times from 22.6564 to 4147.8334 by 2021-12-31. No exit load was charged. Stamp duty of 0.005% applies to purchases on or after 2020-07-01. The path stops 2021-12-31. A ₹500 lump ended at 1037.472710 (time-weighted return 1.074945, wealth drawdown −0.224429). A ₹1,000 lump ended at 2074.945421. A monthly ₹500 SIP contributed 54000 and ended at 87380.847492. A monthly ₹1,000 SIP contributed 108000 and ended at 174761.694984. A daily ₹500 SIP contributed 1107500 and ended at 1941397.143766. A daily ₹1,000 SIP contributed 2215000 and ended at 3882794.287532. On 2026-10-19 the rule points at the liquid fund: NAV 37.935100, so ₹500 buys 13.179746 units and ₹1,000 buys 26.359493 units. That snapshot is a holding, not a test-window return, and it is not the paper ledger. The snapshot buys at the NAV on the signal day. The paper book waits for the next published NAV.

The evidence search (`setu edge-confluence`, written to `artifacts/strategy_gate_confluence.md`, generated 2026-10-20T13:55:12+05:30) declared 18 trials and did not change the hurdles. Deflated Sharpe uses 18, this search only. None passed, so 2022 was not loaded. The paper book is still the direct-plan rule. At ₹500 and ₹1,000 every rule placed 0 trades. The closest enableable rule on the NSE bhavcopy tape was promoter open-market buying: validation net 0.256165, 580 trades, profit factor 1.205626, max drawdown −0.019368, deflated Sharpe probability 0.281950. It failed the profit-factor hurdle and the Sharpe hurdle. Delivery spikes were the other rule with a profit factor above 1 (1.055014, 1520 trades, net 0.213345, deflated Sharpe probability 0.077614). Requiring four agreeing flags lost money (net −0.069119, 403 trades). Five flags produced 5 trades. Six flags produced no stock trade. Bulk deals, AMC portfolios, shareholding changes, analyst estimates, pledge reductions, cash FII/DII flows, and news sentiment were not tested in that search: the historical files were not retrieved then.

The institutional search (`setu edge-institutional`, written to `artifacts/strategy_gate_institutional.md`, generated 2026-10-22T15:01:55+05:30) scored four new variants and did not change the hurdles. Deflated Sharpe uses 22: the 18 evidence trials plus these four. The cumulative search 7 + 9 + 3 + 18 + 4 was not pooled into that probability. None passed, so 2022 was not loaded and paper stock trading stayed off. NSE bulk and block CSVs cover every month from January 2010 through December 2021 (bulk 96,829 rows, 2010-01-04 to 2021-12-31; block 3,504 rows, 2010-01-06 to 2021-12-28). A warm request to the NSE homepage returned HTTP 403 and set no cookies; the report-detail page did. BSE bulk archives returned HTTP 403 and contributed 0 rows. Screened market-purchase XBRL: 16,317 row URLs, 11,497 unique files, 11,337 downloaded, 160 failed. The promoter refill read 14,904 cached XBRL files and omitted 257 screened rows whose file was missing. SAST PDFs accepted 557 and rejected 1,324. Equity holdings that parsed: SBI (297,896 rows, November 2013–December 2021 except April 2016; 2010–2012 were empty at the source), PPFAS (3,108 rows, June 2013–December 2021 except February 2015), and DSP debt and liquid ISIN sheets (13,863 rows, November 2020–December 2021). No workbook stated a disclosure clock, so the signal date is the 10th of the following month. ICICI Pru, HDFC, Nippon, Kotak, Axis, Aditya Birla SL, UTI, Mirae, Franklin, Motilal, Tata, and Edelweiss contributed 0 parsed equity rows. Institution bulk buys: 209 signals, 146 trades, hit rate 0.520548, average win 2201.818575, average loss −1429.235727, net 0.242546, profit factor 1.672604, max drawdown −0.007385, deflated Sharpe probability 0.584872, walk-forward 17 windows all positive. It failed only that Sharpe hurdle. At ₹10,00,000 it ended 1242545.516124. At ₹1,000 it placed 0 trades and ended 1175.199439. The same next open never overlapped a promoter buy. Scheme-count rises of at least one versus the previous calendar month: 3,602 signals, 85 trades, hit rate 0.423529, average win 1259.758716, average loss −1923.236480, net 0.108087, profit factor 0.481239, max drawdown −0.033355, deflated Sharpe probability 0.000001. That intersection with promoter buying was also empty. Shareholding changes, analyst estimates, pledge reductions, cash FII/DII flows, and news sentiment remain untested.

Spec v2, reviewed 22 October 2026, is summarised in `PRODUCTION_READINESS.md`. A same-day re-check left no FAIL row: the executable paper deposit is capped at ₹500, and incomplete feeds, unpassed stock rules, and the live ₹500 equity book stay blocked. The audit is `artifacts/ENVIRONMENT_AUDIT.md`. The regulatory reading, with the URLs that were retrieved, is `artifacts/REGULATORY_RESEARCH.md`. The ₹500 tariff comparison is `artifacts/CAPITAL_ECONOMICS.md`. Live equity trading is not economically justified at ₹500: continue paper trading or accumulate additional capital. `setu cycle` records the session phase and sends no order. `setu project` writes labelled scenarios, not a forecast. Rollback steps are `artifacts/ROLLBACK.md`.

## WealthNest

The active paper book screens NSE and BSE cash equities each session. The direct-plan rule, under the name WealthNest, is dormant: `setu mf-paper` does not place a fund order. After the close, an overnight sweep keeps a trading buffer equal to the funded cash. Surplus above that buffer is the only amount that could be parked, and on this book the surplus is ₹0 at ₹500 and at the ₹25,000 illustration. The package is still `setu`. Stock strategies stay off until one passes the gate. A name that fails the cost, confirmation, size, or gate filter is NO TRADE. The desk does not promise a profit.

The sweep does not make cash available at the next 09:15 open. A purchase after 15:30 is past SEBI's 13:30 cut-off for liquid and overnight funds, and a normal redemption is credited on T+1 to the bank. HDFC Overnight Fund Direct Growth (AMFI 119110, exit load NIL) is the cleaner scheme. Quantum Liquid Direct (103734) carries the graded exit load, 0.0070% on a one-calendar-day hold from 20 October 2019. Instant redemption is not used: 119110's scheme summary does not offer it, the cap is the lower of ₹50,000 and 90% of the folio, and SBI's facility has a ₹1,000 minimum and pays the bank. The booked gain is ₹0.00 per day at both notionals. The published NAV accrual, labelled NOT_APPLIED, is in `artifacts/cash_sweep.md`. Over 2016-01-01 to 2021-12-31 that accrual is ₹0.063212 per calendar day at ₹500 and ₹3.160587 at ₹25,000. The 26 October 2026 paper session's latest published gap, 25 October NAV 4109.697 to 26 October NAV 4110.3371, is ₹0.052873 per day at ₹500 and ₹2.643645 at ₹25,000. Those rupees are not the paper result.

Four market-independent setups were scored on 2016–2021 with the same gate, walk-forward, and equity-delivery costs. The signal is the close already printed. The fill is the next open. Relative strength on Nifty-down days failed (405 trades, profit factor 0.570, average trade about −₹541). Low or zero beta plus a bulk or block buy failed (445 trades, profit factor 0.435, average trade about −₹505). A 52-week high while the Nifty was under its 200-day average failed (160 trades, profit factor 0.818, average trade about −₹144). None cleared a profit factor of 1.3 or the deflated Sharpe hurdle. Sector rotation was not scored: there is no point-in-time FMCG, pharma, or IT membership file, and today's constituent list was not used. At ₹500 every one of those rules placed no stock trade. The best liquid name on each down day, known only after the close, is in `artifacts/strategy_gate_downside.md` and is labelled unachievable. Nothing was enabled.

A registered grid of 69 further variants was scored with one deflated-Sharpe count of 113: the 44 setups already scored (7 + 9 + 3 + 18 + 4 + 3) plus these 69. None passed. The closest was relative strength plus beta at or below zero, a bulk or block buy, and rising delivery: 41 trades, win rate 54%, profit factor 1.78, average trade about ₹1,322, drawdown −4.5%, walk-forward 94% positive. It failed only the deflated Sharpe hurdle (probability 0.025 against a 0.95 line). At ₹500 that rule placed 10 trades and the account net was 0.036, which is below the idle liquid-fund credit. Three variants were near misses and stay in the shadow. Tick intraday, sector filters, news, results drift, mutual-fund portfolio additions, a quality screen, and index-inclusion candidates were not scored: those files are not on this machine. Details: `artifacts/strategy_gate_variants.md`.

A defence event book is in `artifacts/strategy_gate_defence.md`. Seven cited escalations (Uri, the 2016 surgical-strike announcement, two Doklam statements, Pulwama, Balakot, and the Galwan statement) and seven Union Budget dates were pooled with the names already listed on each date. Holds of 1 to 20 sessions are 60 trials. Deflated Sharpe uses 173. Two escalation holds passed the unchanged gate: 4 sessions (39 trades, profit factor 11.07, average trade about ₹8,136) and 8 sessions (38 trades, profit factor 28.33, average trade about ₹11,460). A 5-session hold was close and failed the deflated Sharpe line at 0.936. Each event is only 4 to 9 names. The walk-forward path includes idle liquid-fund credit on days with no defence trade. At ₹500 the escalation book placed one trade. Budget holds and a constructed defence basket on falling Nifty days failed. Order-win announcements were not scored. The Nifty India Defence index, launched 19 January 2022, was not used. A headline match is a review flag and does not send an order.

The event engine generalises that book. Fifteen mappings, benefit and hurt, times holds of 1 to 20, plus a pool for each category, are 400 trials. Deflated Sharpe uses 573. None passed. The defence 4-session and 8-session holds, which had passed at 173 trials, fail at this count (probabilities 0.927 and 0.927). Oil shocks, the OPEC collapse, COVID, GST, demonetisation, the 2019 counting day, the Fed's March 2020 cuts, and the 2018 US steel proclamation are in the catalogue with sources. Rupee breaks, a China-slowdown date, monsoon forecasts, auto sales, strikes, heatwaves, PLI schemes, and export bans were not scored. Samples under 30 trades are marked too small. A headline is tagged to a category. Only a category that passed can arm a paper order. None did. Details: `artifacts/strategy_gate_events.md`.

The uplift library scores stock-level catalysts on the same window. Five signals can be built from the bhavcopy, delivery, and bulk or block buys: a close above the prior 252-session high, volume at least twice the prior 20-session median with delivery at least 50 and a green close, a top-decile 20-session return versus the Nifty, a reclaim of the 50-session average, and a bulk or block buy. The ten pairs and the five together make 16 trials. Deflated Sharpe uses 589. The hold is five sessions, fixed before the run. One liquid name is bought at the next open. None passed, so each weight is zero and the daily score is not an order. The closest was the moving-average reclaim: 31 trades, win rate 45%, profit factor 6.76, average trade about ₹35,509, account net 1.579, drawdown −7.1%, walk-forward 94% positive. It failed only the deflated Sharpe hurdle (probability 0.622 against a 0.95 line). Relative-strength rank had 29 trades, one short of the 30-trade line, profit factor 1.82, average trade about ₹15,452, and a deflated Sharpe probability of 0.028. A book with no stock trade shows account net 0.371, which is the idle Quantum Liquid credit. Earnings, guidance, analyst revisions, corporate actions, order wins, plant and USFDA dates, promoter and fund holdings, pledge releases, index and F&O inclusion, ratings, debt, profit turnarounds, PLI, anti-dumping, input costs, and news were not scored: those files are not on this machine. A price jump was not treated as a bonus or a split. Details: `artifacts/strategy_gate_uplift.md`.

Gainer forensics asks what was already printed before a name landed in the day's top 50. The label is the next session's close-to-close or open-to-close move, after the ₹5,00,000 turnover floor, and a move past 20% is set aside. Ten prior-close rules were scored. Deflated Sharpe uses 599. None passed. The only stable enrichment was a prior-day rise of at least 2%: gainers showed it 25.5% of the time, matched liquid names 14.4%, lift 1.77, and the lift was above 1.5 in every year from 2016 through 2021. Buying the highest-turnover name with that feature, at the next open and out at the close, lost about ₹1,000 a trade (1,043 trades, profit factor 0.43) and wiped the ₹10,00,000 gate account. A bulk or block buy in the prior five sessions was also more common among gainers (lift 1.73) but on only 3.1% of them, under the 5% rate line, and that rule lost money too. Being near a 52-week high was less common among gainers than among the baseline. Sector, announcements, results, news, market cap, and index membership were not scored. The opening gap is described and is not a rule. The 28 October pilot lists the clean gainers and records that no passed rule flagged any of them. Details: `artifacts/strategy_gate_gainers.md`.

The paper pilot and this rescore use a same-day square-off. The cost schedule is `india_equity_intraday_2026_04`: STT 0.025% on the sell, stamp 0.003% on the buy, exchange transaction charge, SEBI fee, GST, brokerage ₹0, and no DP charge. Size is limited to cash. There is no margin multiplier and no F&O. One hundred and eighteen rules were rerun. Deflated Sharpe uses 717, which keeps the earlier delivery trials. None passed. The nearest rule with enough trades was the defence-event same-day book: 44 trades, profit factor 1.13, average trade about ₹199. It missed the 1.3 profit-factor line and the deflated Sharpe line. Details: `artifacts/strategy_gate_intraday.md`.

Open-time signals were not scored. The free tape has the 09:15 print and the close, and no print between them, so a gap or an opening-range rule has no price at which to enter after the window. Five-minute and fifteen-minute bars, pre-open indicative prices, same-morning announcements, results, and bulk deals with a clock are not on this machine. NSE does not publish a free historical minute file. The price already on file for that history is Kite Connect at ₹500 a month, and it was not subscribed. On 29 October the opening print showed BSOFT up 2.35% from the previous close. MONEYVIEW was up 0.16% and POONAWALLA was down 0.81%. A 1% gap flag would have marked only BSOFT, and only as an illustration. Nothing was filled. Details: `artifacts/strategy_gate_open.md`.

The daily EMA 7/21 cross was scored on NSE cash names from 2016 through 2021. The cross is known at the close and the fill is the next open. The exit is the next open after EMA 7 crosses back below EMA 21. At most two positions are open. Two cost variants, delivery and the intraday schedule, are 2 trials. Deflated Sharpe uses 719. Neither passed. Delivery: 137 trades, profit factor 0.71, average trade about −₹3,954, drawdown −87%. The intraday-cost variant on the same daily hold: profit factor 0.75, average trade about −₹3,473. BSE-only history is not on this machine. The 5-minute cross was not scored. Details: `artifacts/strategy_gate_ema.md`.

The pre-move study asks what was already knowable before a liquid NSE name rose 5% to 20% from the previous close. The fixed features are a delivery spike, a volume build, a bulk or block buy in the prior five sessions, an announcement (any subject, a results subject, or a board or investor subject), a prior-day or 20-session return ahead of the Nifty, and a prior-session gap of at least 1%. The fill is the next open. Selling that session's close uses the intraday schedule. Selling the next open uses delivery costs, including DP. One name per day, the highest signal-session turnover, sized to cash. Eighteen rules. Deflated Sharpe uses 737. None passed. A results subject line was the strongest enrichment: 3.2% of gainer rows against 1.5% of other liquid names, ratio 2.17, and the ratio stayed above 1.7 in every year from 2016 through 2021. Buying the highest-turnover name with that filing and selling the close lost about ₹1,000 a trade (1,038 trades, hit rate 36%, profit factor 0.41). The least-bad profit factor was the delivery-spike same-day exit: 1,477 trades, hit rate 42%, profit factor 0.85, average trade about −₹789 at ₹10,00,000, about −₹0.43 at ₹500, and about −₹20 at ₹25,000. Of 42,222 liquid gainer rows, 51% had already opened at least 1% higher. That opening print is described and is not an entry. Sector membership, a corporate-action calendar, BSE history for this window, and index additions are absent on this machine. Dated public events already in the catalogue overlapped 27 gainer sessions and 5 gainer rows, and those entries were not scored again. No order was sent. Details: `artifacts/strategy_gate_premove.md`.

The dip study buys ICICIBANK, BHARTIARTL, and BAJFINANCE after a pre-declared dip, at the next open, and holds for 5, 10, or 20 sessions, or until a +6% target or a −4% stop with a 20-session time stop. The close has to be 3%, 5%, or 8% under the 20-session high and above the 200-day average, or RSI(14) has to be below 35 while above that average, or the bar has to tag the 50-day average in that uptrend. Forty trials, the twenty rules at ₹500 and at ₹25,000. Deflated Sharpe uses 777. None passed. Delivery costs include DP of ₹15.93 on the sell. Brokerage in this schedule is ₹0. Short-term capital gains tax is taken out of a winning trade. At ₹500 every rule lost money. The least-bad ₹25,000 result was a 3% dip held 20 sessions: 145 trades, hit rate 60%, profit factor 1.64, average trade about ₹574, drawdown −22%, walk-forward 65% positive. It failed only the deflated Sharpe line (0.032 against 0.95). A 5% dip held 20 sessions was similar and also failed that line. The same 3% rule on 2022 through 13 November 2026 averaged about ₹61 a trade. Buying and holding the three names over 2016–2021 made more at ₹25,000 than any dip rule. Nothing was enabled. Details: `artifacts/strategy_gate_dips.md`.

TradingAgents (Apache-2.0) was not run and was not added to the event engine. A cloud run needs a paid model key or a ChatGPT plan. No local model server is running, and no key was added. India is a Yahoo ticker such as RELIANCE.NS, not an NSE filing tape. Its news and social reads reflect the time of the run, so they are not a point-in-time input. Details: `artifacts/strategy_gate_tradingagents.md`.

```bash
setu paper-pilot
```

That is the daily paper pilot. Before 15:30 it decides from the previous session's official tape. After 15:30 it settles the same session from that day's official open and close. Session 1 starts at ₹500. The next session starts from the previous ending balance. A holiday is skipped. `setu serve --schedule` also runs it at 09:16 and 16:12 Asia/Kolkata on weekdays. The report is `artifacts/paper_pilot_latest.md`.

```bash
setu equity-paper
```

That screens the last closed session. Starting capital stays ₹500. `setu serve --schedule` runs this job at 16:10 Asia/Kolkata on weekdays. The report is `artifacts/daily_equity_latest.md`.

The run on 20 October 2026, which is Dussehra, decided the 19 October session. Nifty close 22888.94921875 was below the 200-day average 24174.482998046875, so the book bought Quantum Liquid Direct (103734) at the 20 October NAV 37.9412. From ₹500, stamp duty was 0.025 and the fill was 13.177627486742644 units. Equity 499.975. The order is simulated.

Desk:

```bash
setu serve --host 127.0.0.1 --port 43123
```

Add `--schedule` to run the WealthNest paper book at 16:10 Asia/Kolkata on weekdays. The scheduler still cannot place a live order.

## Docker

```bash
docker compose up --build
```

The app is published on the host at `127.0.0.1:43123` only. Postgres stays on the Compose network and is not published on the host. The weekday 16:10 paper job still starts. `SETU_LIVE_TRADING_ENABLED` is forced off in the compose file. Copy `.env.example` to `.env` and fill `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB` before `docker compose up`. Dashboard credentials are the same kind of blank placeholder. That file is not committed. Run `docker compose run --rm app setu backtest` for a backtest inside the image. Yahoo, AMFI, and NSE have to be reachable from that host.

## Layout

| Path | Role |
| --- | --- |
| `src/setu/data` | Instrument file, Yahoo provider, NSE and BSE connectors, holiday calendar |
| `src/setu/events` | Filing classification and cross-source dedupe |
| `src/setu/verification` | Source rank and the order-value / revenue ratio |
| `src/setu/quant` | Split and bonus adjustment, moving averages, regime |
| `src/setu/ai` | JSON schema, Grok adapter, deterministic stub |
| `src/setu/strategy` | Score out of 100 and Indian delivery costs |
| `src/setu/risk` | Position size and hard rejects |
| `src/setu/execution` | Paper broker, live-broker stubs that refuse to send |
| `src/setu/backtest` | Point-in-time daily backtest and metrics |
| `src/setu/monitoring` | Report writer and the desk |
| `src/setu/jobs` | Acquisition, paper session, scheduler |

Tables: `companies`, `instruments`, `market_bars`, `corporate_events`, `news_items`, `ai_analyses`, `strategy_signals`, `trade_proposals`, `orders`, `positions`, `trade_ledger`, `risk_events`, `system_health`, `audit_log`, `mf_decisions`. `companies` is there so an NSE listing and a BSE listing can share one exposure key. Tokens and tick sizes stay empty until a broker master is supplied.

## Rules that do not bend

- The desk uses the preservation profile: 0.25% of that session's equity per trade, 1% daily loss, 2% weekly loss, 3% monthly loss, 3 open positions, 50% of capital deployed, no leverage, no derivatives. `RiskLimits()` still carries the 0.5% spec default for tests that ask for it.
- Quantity is `floor(equity * risk% / max(entry - stop, prior down gap))`, then cut by cash, deployment, sector, company, notional, turnover, and 2% of average daily traded value. Zero means reject. A share priced above the cash balance is unaffordable.
- A filing after the 15:30 close, or during the session, is not filled in that session. The daily book trades the next open. A filing at or before 09:15 can trade that open.
- After-close information on 19 October 2026 is not tradable on 20 October 2026, because that day is Dussehra (NSE/CMTR/71775).
- The kill switch cancels pending entries, blocks new entries, keeps positions, and writes the audit row. Desk routes require `SETU_DASHBOARD_USERNAME` and `SETU_DASHBOARD_PASSWORD`, or `SETU_DASHBOARD_TOKEN`. Releasing the switch needs `SETU_OPERATOR_AUTHORISATION`.
- A submit that times out leaves the order `UNKNOWN`. A replacement is refused until lookup shows the first order is finished or rejected.
- Live mode needs `SETU_TRADING_MODE=live`, `SETU_LIVE_TRADING_ENABLED=true`, a completed compliance checklist, and an operator token. Even then the Kite, Upstox, and Angel stubs raise and send nothing.

## Costs

Delivery costs use the published cash-market components in force from 1 April 2026: STT 0.1% each side, NSE transaction charge ₹306.99 per crore, IPFT ₹0.01 per crore, SEBI ₹10 per crore, stamp duty 0.015% on the buy, GST 18% on brokerage, exchange transaction charges, SEBI fee, and IPFT. Brokerage defaults to zero. The ₹15.93 DP debit on a sell is a depository-tariff assumption, not a statute. Spread (2 bps half-spread) and slippage (5 bps) are model assumptions. Replace the broker and DP lines with the owner's tariff before any live use. See `PRODUCTION_READINESS.md`.

## Tests

`pytest` covers sizing, the cost components, dedupe, split adjustment, duplicate orders, timeout recovery, the kill switch, restart reconciliation, schema rejection, look-ahead on the backtest, the AI veto harness, and the desk. Network calls are not part of that run. CI is `.github/workflows/ci.yml`.
