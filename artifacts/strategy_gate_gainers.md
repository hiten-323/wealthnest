# Gainer forensics

Paper only. Window through 2021-12-31. Nothing from 2022 was loaded.

Rules tried 10. Passed 0. Deflated Sharpe trials 599.

Top 50 by close-to-close and by open-to-close, among names whose prior-close median turnover was at least ₹5,00,000. A move past 20%, or a bar wider than 10% of the previous close, was set aside rather than called a gainer. The baseline is the other liquid names in the same prior-turnover decile that day. A rule buys one name, the highest prior turnover among names where the feature fired, at the next open, and sells that close. The gap is not a rule. Sector, announcements, results, news, market cap, and index membership were not scored.

Blocked for lack of data:

- sector_peer: Not scored. No point-in-time sector or peer membership file is on this machine.
- announcements: Not scored. Corporate announcement files are not on this machine.
- results: Not scored. No results calendar is on this machine.
- news_events: Not scored. No point-in-time news archive is on this machine.
- market_cap: Not scored. No point-in-time market-cap file is on this machine. Price is not treated as market cap.
- index_membership: Not scored. Today's index membership list was not used.
- gap_entry: Described only. The opening gap is part of the move, so it is not a prior-close rule.

Enrichment versus the same-day turnover-matched baseline:

- prior_green: gainer rate 0.503, baseline 0.451, lift 1.115. not stable.
- prior_surge: gainer rate 0.255, baseline 0.144, lift 1.771. stable.
- volume_surge: gainer rate 0.212, baseline 0.165, lift 1.287. not stable.
- delivery_50: gainer rate 0.639, baseline 0.606, lift 1.056. not stable.
- near_52w: gainer rate 0.117, baseline 0.131, lift 0.891. not stable.
- bulk_5d: gainer rate 0.031, baseline 0.018, lift 1.732. not stable.
- nifty_down: gainer rate 0.451, baseline 0.446, lift 1.010. not stable.
- nifty_weak: gainer rate 0.226, baseline 0.192, lift 1.179. not stable.
- price_under_100: gainer rate 0.407, baseline 0.321, lift 1.266. not stable.
- price_100_to_500: gainer rate 0.389, baseline 0.398, lift 0.976. not stable.

Gate:

- prior_green: FAIL. Trades 1008. Profit factor 0.434. Average trade ₹-1032.413. Account net -1.000.
- prior_surge: FAIL. Trades 1043. Profit factor 0.435. Average trade ₹-999.745. Account net -1.000.
- volume_surge: FAIL. Trades 1155. Profit factor 0.461. Average trade ₹-904.586. Account net -1.000.
- delivery_50: FAIL. Trades 1294. Profit factor 0.425. Average trade ₹-812.358. Account net -0.999.
- near_52w: FAIL. Trades 1023. Profit factor 0.434. Average trade ₹-1026.519. Account net -1.000.
- bulk_5d: FAIL. Trades 765. Profit factor 0.313. Average trade ₹-1338.075. Account net -1.000.
- nifty_down: FAIL. Trades 664. Profit factor 0.409. Average trade ₹-1623.452. Account net -0.988.
- nifty_weak: FAIL. Trades 325. Profit factor 0.494. Average trade ₹-3176.635. Account net -0.892.
- price_under_100: FAIL. Trades 873. Profit factor 0.498. Average trade ₹-1187.355. Account net -1.000.
- price_100_to_500: FAIL. Trades 1073. Profit factor 0.482. Average trade ₹-978.770. Account net -1.000.

Stable features: prior_surge.
Conjunction: none.

Enabled: none.
