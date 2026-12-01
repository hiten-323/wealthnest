# Setu daily report

Data label: **FIXTURE_NOT_REAL**.
Execution label: **SIMULATED**. Broker-confirmed fills in this report: 0.

A fixture label means the prices and filings were constructed for the software path. They are not market facts.

## Market

- As of: 2025-12-09T18:05:00+05:30
- Last complete session: 2025-12-09
- Next session: 2025-12-10
- Benchmark regime: weak_up
- Benchmark close: 22448.042310372937

## Provenance

- Prices, filings, and company identifiers in this run are synthetic. They are not NSE or BSE facts.

## Verified events

- 2025-12-09T18:05:00+05:30 FIX_ORDER order_win (primary, exchange_filing) fixture://nse/FIX_ORDER/order
- 2025-12-09T18:05:00+05:30 FIX_QUIET general_update (primary, social) fixture://social/rumor
- 2025-12-09T18:05:00+05:30 FIX_STRESS insolvency (primary, exchange_filing) fixture://nse/FIX_STRESS/cirp
- 2025-12-09T18:25:00+05:30 FIX_ORDER order_win (duplicate, exchange_filing) fixture://bse/FIX_ORDER/order

## Candidates

- FIX_ORDER baseline-event-v1 BUY_CANDIDATE score 83.3: materiality_ratio_unavailable, financials_not_point_in_time
- FIX_ORDER ai-assisted-v1 NO_TRADE score 83.3: ai_unavailable
- FIX_QUIET baseline-event-v1 NO_TRADE score 49.0: materiality_ratio_unavailable, source_not_sufficient, financials_not_point_in_time, mandatory_source_failure
- FIX_QUIET ai-assisted-v1 NO_TRADE score 49.0: ai_unavailable
- FIX_STRESS baseline-event-v1 AVOID score 39.8: materiality_ratio_unavailable, financials_not_point_in_time, mandatory_avoid_event
- FIX_STRESS ai-assisted-v1 NO_TRADE score 39.8: ai_unavailable

## Orders and fills

- setu-1-1 BUY FIX_ORDER qty 1085 status FILLED simulated=True broker_confirmed=False

## Book

- Equity: 999821.82
- Cash: 849766.32
- Realised PnL (ledger): 0
- Costs (ledger): 178.1768
- Open positions: [{'symbol': 'FIX_ORDER', 'quantity': 1085, 'avg_price': 138.3, 'stop': 136.52233336028775, 'simulated': True}]

## Risk

- Config digest: a70b3b817c64a944
- Kill switch: False
- Rejections: [{'symbol': 'FIX_QUIET', 'state': 'NO_TRADE', 'score': 49.0, 'reasons': ['materiality_ratio_unavailable', 'source_not_sufficient', 'financials_not_point_in_time', 'mandatory_source_failure']}, {'symbol': 'FIX_STRESS', 'state': 'AVOID', 'score': 39.8, 'reasons': ['materiality_ratio_unavailable', 'financials_not_point_in_time', 'mandatory_avoid_event']}, {'symbol': 'FIX_ORDER', 'reason': 'duplicate_event', 'fingerprint': 'b427bc6f6c98e0857492c594'}]

## AI

- Provider: disabled
- Calls: 3
- Accepted: 0
- Cost USD this run: 0.0
- Month-to-date cost USD: 0.0
- AI versus baseline: Baseline quant-and-event orders are independent of the model. AI-assisted entries stay blocked while the provider is disabled, stubbed, or over budget. A live model may veto a baseline candidate. It cannot create one or set quantity.

## Failures

None recorded.
