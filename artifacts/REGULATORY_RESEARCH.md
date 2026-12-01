# Regulatory research

Retrieved 22 October 2026 from the pages named below. This is an engineering reading, not legal advice. Secondary news articles were not used as the source of a rule.

## SEBI retail algo framework

Circular SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/0000013, 4 February 2025, “Safer participation of retail investors in Algorithmic trading.”

https://www.sebi.gov.in/sebi_data/attachdocs/feb-2025/1738665456458.pdf

What the circular text requires, as retrieved:

- Brokers are the principal. An algo provider using the broker’s API is the broker’s agent.
- Orders that flow through a broker API are tagged with a unique identifier issued by the stock exchange.
- A retail investor’s own algo is registered with the exchange through the broker when it crosses the order-per-second threshold. The threshold is set by the exchanges’ industry forum in consultation with SEBI. The same registered algo may be used for family (self, spouse, dependent children, dependent parents), not for other investors.
- Brokers must not offer open APIs. Access is a unique client-specific API key and a static IP the broker has whitelisted.
- Authentication is OAuth, plus two-factor authentication where the framework requires it.
- The broker detects orders above the threshold and treats them as algo orders.

Timeline extension, SEBI PDF dated in the September 2025 archive:

https://www.sebi.gov.in/sebi_data/attachdocs/sep-2025/1759232056254.pdf

The extracted text says the February circular was due on 1 August 2025, was extended to 1 October 2025 by a circular dated 29 July 2025, and then given this glide path:

- Brokers who are ready may go live from 1 October 2025.
- By 31 October 2025: apply to register the retail API algo product and at least one strategy.
- By 30 November 2025: complete registration of the API products and some strategies.
- By 3 January 2026: at least one mock session with the finished functionality, with evidence to the exchange.
- From 5 January 2026: a broker who missed the milestones is barred from onboarding new retail API-algo clients.
- From 1 April 2026: the February framework and the exchange implementation standards apply to all stock brokers.

The September PDF’s own circular number was not in the text extracted here. The 29 July 2025 extension is named inside that SEBI PDF. A BSE notice number was seen only on a third-party host and is not treated as confirmed primary text.

## NSE

Implementation standards, circular NSE/INVG/67858, 5 May 2025:

https://nsearchives.nseindia.com/content/circulars/INVG67858.pdf

NSE’s page also points at that circular:

https://www.nseindia.com/static/trade/platform-services-non-neat-decision-support-tools-algorithm-trading

Retrieved points:

- Threshold order per second starts at 10 orders per second per exchange or segment, measured on the broker server’s clock second. A broker may set a lower client limit. Orders above the limit are rejected.
- Below 10 OPS the client does not register a specific algorithm, but those API orders still need an exchange-issued generic algo id. At or above 10 OPS the algorithm is registered and tagged with its own id.
- Static IP is mandatory for client-generated API algos (the client’s IP) and for vendor algos (vendor or client IP). A static IP maps to one client at a time, with a family-sharing exception. Changes are limited to once a calendar week.
- API sessions are logged out before the next trading day.
- Audit trail of the actual user is kept at least five years.
- OAuth, or a later method SEBI or the exchange allows.
- Exchanges may ban specific order types or securities for client algos.

Operational modalities circular NSE/INVG/69255, 22 July 2025, is cited by later NSE documents. Its full PDF was not downloaded from `nsearchives` in this session. The NSE FAQ of 3 November 2025 was:

https://nsearchives.nseindia.com/web/sites/default/files/inline-files/FAQ_Retail%20Algo_03112025_NSE.pdf

That FAQ says a client static IP is required for a tech-savvy investor using an API. It also says black-box algos require the provider to be a research analyst and to keep a research report, and that provider algos are hosted on the broker’s server.

## BSE

No BSE circular PDF was retrieved from `bseindia.com` in this session. BSE announcement and bulk-deal APIs returned HTTP 403 to this machine (see the environment audit). The SEBI circulars above are addressed to all recognised stock exchanges, so the same retail-algo duties apply on BSE once the exchange’s own notice is in force. This desk does not guess BSE’s notice text.

## Brokers

None of these APIs are connected. Tariffs below are the equity-delivery lines on the pages retrieved on 22 October 2026. Statutory rates can change. Confirm them on the day of any live use.

### Zerodha

Charges: https://zerodha.com/charges/

- Equity delivery brokerage: ₹0.
- STT: 0.1% on buy and on sell.
- NSE transaction charge on that page: 0.00307%. BSE: 0.00375%.
- SEBI: ₹10 per crore.
- Stamp: 0.015% on the buy side.
- GST: 18% on brokerage + SEBI + transaction charges.
- DP: ₹15.34 per scrip (₹3.5 CDSL + ₹9.5 Zerodha + ₹2.34 GST), once per sell, any quantity.
- Kite Connect, https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/what-are-the-charges-for-kite-apis : Personal plan is free and excludes historical and real-time data. Connect is ₹500 per app per month and includes WebSocket and historical candles.
- API shape: https://kite.trade/docs/connect/v3/ describes a REST API for orders, portfolios, and live execution. Not called.

Tariff PDF: https://zerodha-common.s3.ap-south-1.amazonaws.com/Docs/Tariff-sheet.pdf (equity delivery “Zero Brokerage”).

### Upstox

https://upstox.com/brokerage-charges/

- Equity delivery brokerage: ₹20 per executed order.
- STT from 1 April 2026 on that page: 0.1% on buy and sell for delivery.
- NSE transaction charge from 1 March 2026: 0.00307%.
- SEBI: ₹10 per crore. Stamp: 0.015% on the buy side.
- DP line items: CDSL ₹3.5 + Upstox ₹16.5 = ₹20, plus GST. The summary table also prints ₹20 per scrip per day on the sell. The economics file uses ₹20 plus 18% GST = ₹23.60 so the GST is not applied twice.
- Developer docs index: https://upstox.com/developer/api-documentation/llms.txt . That index includes static-IP read and update endpoints for algo compliance, OAuth, and a sandbox. Not called.

### Angel One

Brokerage: https://www.angelone.in/support/charges-and-cashbacks/brokerage-charges

- From 1 November 2024: equity delivery brokerage is ₹20 or 0.1% per executed order, whichever is lower, with a minimum of ₹5.

DP: https://www.angelone.in/support/charges-and-cashbacks/dp-charges

- ₹20 + 18% GST per ISIN per sell transaction (₹3.5 CDSL + ₹16.5 Angel One on the male schedule quoted). A second sell of the same ISIN the same day is charged again.

API: https://smartapi.angelone.in/docs describes REST orders and WebSocket market data. Not called. The page did not state a monthly API fee in the portion retrieved.

### Dhan

https://dhan.co/pricing/

- Equity delivery brokerage: ₹0.
- NSE transaction charge on that page: 0.0030699%. BSE: 0.00375%, with higher rates for some groups.
- STT: 0.1% on buy and sell. SEBI: 0.0001% of turnover. Stamp: 0.015% on buys. IPFT: 0.0000001% of turnover.
- GST: 18% on brokerage + transaction charges + SEBI + IPFT.
- DP: ₹12.50 per instruction per ISIN, plus GST. Confirmed on https://dhan.co/support/general/pricing/dp-charges-will-be-levied-for-every-delivery-sell-order-per-scrip-per-day-for-any-given-quantity/

API: https://dhanhq.co/docs/v2/ and https://docs.dhanhq.co/ describe a REST trading API. The docs home page retrieved in search says the trading API is free of cost. Not called. No static IP was registered.

## Tax rates used by the scenario engine

Income-tax Act section 111A, as published for transfers on or after 23 July 2024: short-term STT-paid equity gains at 20%.

https://www.incometaxindia.gov.in/w/section-111a-22

Section 112A: long-term rate 12.5% on gains above ₹1,25,000 for those transfers.

https://www.incometaxindia.gov.in/w/section-112a-60

PIB note on the Finance (No. 2) Bill 2024, including the ₹1.25 lakh exemption:

https://pib.gov.in/PressReleseDetailm.aspx?PRID=2036604

The projection engine applies these rates as a simplified model. It does not compute slab relief, surcharge, or cess.

## What blocks this desk

Live use is blocked until all of the following exist, and still only after the owner approves the first live order:

- A broker account whose API is actually wired, with OAuth and a static IP that broker has whitelisted.
- The exchange algo id (generic if under 10 OPS, registered if at or above it). This process caps itself at 2 orders per second and still has no id to tag.
- Broker confirmation that the 1 April 2026 framework is the rule they will apply to this client.
- A written tariff match to the owner’s contract note. The pages above are not a contract note.
