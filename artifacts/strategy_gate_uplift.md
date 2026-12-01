# Uplift catalysts

Paper only. Window through 2021-12-31. Nothing from 2022 was loaded.

Tried 16. Passed 0. Deflated Sharpe trials 589.
Hold is 5 sessions, fixed before the run. The 30-trade hurdle was not lowered.

One name per session, the strongest score among names where the catalyst fired. The fill is the next open. The exit is the open five sessions later. The standing liquidity floor is a 20-session median turnover of ₹5,00,000, known at the signal close. It was not searched. A single catalyst weighs its own after-cost average trade only when it passed. A fail weighs zero. Combinations are trials, not extra weights. A price jump was not read as a bonus or a split. A name whose entry open, exit open, or a close during the hold is missing is skipped, and the next name on that day's score is used.

Blocked for lack of data:

- earnings_beat: Not scored. No point-in-time results-versus-estimate file is on this machine.
- margin_expansion: Not scored. No quarterly margin history is on this machine.
- guidance_raise: Not scored. No guidance tape is on this machine.
- analyst_upgrade: Not scored. No analyst-estimate feed was purchased.
- buyback: Not scored. No buyback announcement calendar is on this machine.
- bonus: Not scored. Corporate-action purpose files are not loaded. A price jump was not treated as a bonus.
- split: Not scored. Split dates are not loaded. A price drop was not treated as a split.
- special_dividend: Not scored. No special-dividend calendar is on this machine.
- demerger: Not scored. No demerger calendar is on this machine.
- open_offer: Not scored. No open-offer calendar is on this machine.
- delisting_offer: Not scored. No delisting calendar is on this machine.
- rights: Not scored. No rights-issue calendar is on this machine.
- order_win: Not scored. Exchange filings of order wins were not assembled.
- capacity: Not scored. Plant-commissioning dates were not assembled.
- usfda: Not scored. No USFDA approval calendar is on this machine.
- promoter_buying: Not scored. PIT and SAST files for this window are not loaded.
- promoter_stake: Not scored. Shareholding-pattern changes are not loaded.
- pledge_release: Not scored. No pledge file was purchased.
- mf_fii_dii_stake: Not scored. No AMC or FII holding history is on this machine.
- marquee_investor: Not scored. No marquee-investor list with dates was assembled.
- index_inclusion: Not scored. No point-in-time Nifty, Sensex, MSCI, or FTSE reconstitution file is on this machine.
- fo_inclusion: Not scored. No F&O inclusion calendar is on this machine.
- rating_upgrade: Not scored. No rating feed was purchased.
- debt_reduction: Not scored. No balance-sheet history is on this machine.
- turnaround_profit: Not scored. No earnings history is on this machine.
- pli_award: Not scored. PLI award dates were not assembled.
- anti_dumping: Not scored. No anti-dumping notification list was assembled.
- input_cost_fall: Not scored. No commodity-input mapping with prices was assembled.
- news_sentiment: Not scored. No announcement archive or news feed history is on this machine.
- announcement_frequency: Not scored. Corporate announcement files are not on this machine.

Scored:

- high_breakout: FAIL. Trades 159. Profit factor 0.654. Average trade ₹-3273.490. Account net -0.315.
- volume_delivery: FAIL. Trades 77. Profit factor 0.486. Average trade ₹-6470.629. Account net -0.208.
- rs_rank: FAIL. Trades 29. Profit factor 1.815. Average trade ₹15451.802. Account net 0.835. Sample is too small for the 30-trade gate.
- ma_reclaim: FAIL. Trades 31. Profit factor 6.755. Average trade ₹35508.895. Account net 1.579.
- bulk_buyer: FAIL. Trades 5. Profit factor 0.002. Average trade ₹-13812.042. Account net 0.283. Sample is too small for the 30-trade gate.
- high_breakout__volume_delivery: FAIL. Trades 102. Profit factor 1.272. Average trade ₹2512.864. Account net 0.539.
- high_breakout__rs_rank: FAIL. Trades 151. Profit factor 0.606. Average trade ₹-3770.251. Account net -0.367.
- high_breakout__ma_reclaim: FAIL. Trades 4. Profit factor 2.526. Average trade ₹19498.625. Account net 0.441. Sample is too small for the 30-trade gate.
- high_breakout__bulk_buyer: FAIL. Trades 0. Profit factor —. Average trade ₹—. Account net 0.371. Sample is too small for the 30-trade gate.
- volume_delivery__rs_rank: FAIL. Trades 44. Profit factor 0.859. Average trade ₹-1581.862. Account net 0.264.
- volume_delivery__ma_reclaim: FAIL. Trades 51. Profit factor 0.989. Average trade ₹-141.020. Account net 0.416.
- volume_delivery__bulk_buyer: FAIL. Trades 6. Profit factor 0.003. Average trade ₹-18146.205. Account net 0.233. Sample is too small for the 30-trade gate.
- rs_rank__ma_reclaim: FAIL. Trades 12. Profit factor 5137.600. Average trade ₹61274.710. Account net 1.230. Sample is too small for the 30-trade gate.
- rs_rank__bulk_buyer: FAIL. Trades 0. Profit factor —. Average trade ₹—. Account net 0.371. Sample is too small for the 30-trade gate.
- ma_reclaim__bulk_buyer: FAIL. Trades 3. Profit factor 0.000. Average trade ₹-24240.240. Account net 0.272. Sample is too small for the 30-trade gate.
- all_five: FAIL. Trades 0. Profit factor —. Average trade ₹—. Account net 0.371. Sample is too small for the 30-trade gate.

Weights used on the daily score (rupees of own after-cost average trade, else zero):

- high_breakout: 0.0
- volume_delivery: 0.0
- rs_rank: 0.0
- ma_reclaim: 0.0
- bulk_buyer: 0.0

Enabled: none.
