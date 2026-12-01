# Event engine

Paper only. Window through 2021-12-31. Nothing from 2022 was loaded.

Tried 400. Passed 0. Deflated Sharpe trials 573.
The 30-trade hurdle was not lowered. A hold that passed an earlier, smaller trial count does not stay passed at this count.

Benefit lists are the long book. Hurt lists are also bought, because the book cannot short, and each of those buys is a trial. Entry is the first open after the public timestamp. Names must already be listed and liquid. Holds of 1 to 20 sessions are separate trials. The 30-trade line was not lowered.

Not scored:

- rupee_it_pharma: Not scored. No single public timestamp for a rupee break was fixed in advance. The rupee's own price was not used as the event.
- china_slowdown: Not scored. No one dated China-slowdown announcement was pinned before the run.
- monsoon_agri: Not scored. IMD long-range forecast wording was not assembled year by year, so a 'good monsoon' flag was not inferred.
- auto_sales: Not scored. SIAM release clocks were not assembled. Monthly sales dates were not guessed.
- sector_strikes: Not scored. No dated strike list was assembled.
- heatwave: Not scored. No IMD heatwave declaration list was assembled.
- pli_schemes: Not scored. Cabinet dates for each PLI scheme were not assembled.
- export_bans: Not scored. Gazette clocks for export bans were not assembled.
- fed_hikes: Not scored. The 2016-2018 hike calendar was not entered. The two 2020 cuts are the Fed events that were.
- berger_paint: Berger Paints was not in the EQ panel under BERGERPAINT. Asian Paints is the paint name that was.

Mappings, fixed before the run:

- geo_defence (geopolitical, benefit): Border escalations, long the pre-declared defence and defence-supply names. Symbols: HAL, BEL, BDL, MAZDOCK, COCHINSHIP, GRSE, BEML, ASTRAMICRO, PARAS, SOLARINDS, BHARATFORG, DATAPATTNS. Events: uri_2016, surgical_strike_2016, doklam_statement_2017, doklam_disengagement_2017, pulwama_2019, balakot_2019, galwan_2020.
- oil_up_producers (geopolitical, benefit): Oil-supply shocks, long ONGC and Oil India. Symbols: ONGC, OIL. Events: abqaiq_2019, soleimani_2020.
- oil_up_users (geopolitical, hurt): Same oil shocks, long paints, airlines and OMCs. This is the hurt list, bought because the book cannot short. Symbols: ASIANPAINT, INDIGO, SPICEJET, BPCL, HINDPETRO, IOC. Events: abqaiq_2019, soleimani_2020.
- oil_down_users (global, benefit): Oil-pact collapse, long paints, airlines and OMCs. Symbols: ASIANPAINT, INDIGO, SPICEJET, BPCL, HINDPETRO, IOC. Events: opec_collapse_2020.
- oil_down_producers (global, hurt): Same oil collapse, long ONGC and Oil India. Symbols: ONGC, OIL. Events: opec_collapse_2020.
- rbi_rate_cut (domestic, benefit): RBI repo cuts, long banks, autos and realty. Symbols: HDFCBANK, ICICIBANK, SBIN, MARUTI, TATAMOTORS, DLF, GODREJPROP. Events: rbi_2016_10_04, rbi_2019_08_07, rbi_2019_10_04, rbi_2020_03_27, rbi_2020_05_22, rbi_2019_06_06.
- budget_defence (domestic, benefit): Union Budget speeches, long the defence names. Symbols: HAL, BEL, BDL, MAZDOCK, COCHINSHIP, GRSE, BEML, ASTRAMICRO, PARAS, SOLARINDS, BHARATFORG, DATAPATTNS. Events: budget_2016, budget_2017, budget_2018, budget_2019_interim, budget_2019, budget_2020, budget_2021.
- gst_fmcg (domestic, benefit): GST start, long the large FMCG names. Symbols: HINDUNILVR, ITC, NESTLEIND. Events: gst_2017.
- demonetisation_banks (domestic, benefit): 8 November 2016 address, long the large banks. Hypothesis fixed before the run. Symbols: HDFCBANK, ICICIBANK, SBIN. Events: demonetisation_2016.
- demonetisation_discretionary (domestic, hurt): Same address, long Titan and Jubilant FoodWorks. Symbols: TITAN, JUBLFOOD. Events: demonetisation_2016.
- covid_pharma (social, benefit): WHO pandemic call and the India lockdown, long pharma and diagnostics. Symbols: SUNPHARMA, DRREDDY, CIPLA, DIVISLAB, LALPATHLAB, METROPOLIS. Events: who_pandemic_2020, india_lockdown_2020.
- covid_travel (social, hurt): Same COVID dates, long airlines, hotels and cinemas. Symbols: INDIGO, SPICEJET, INDHOTEL, PVR. Events: who_pandemic_2020, india_lockdown_2020.
- fed_cut_banks (global, benefit): Fed emergency cuts, long the large Indian banks. Symbols: HDFCBANK, ICICIBANK, SBIN. Events: fed_cut_2020_03_03, fed_cut_2020_03_15.
- us_tariff_steel (global, hurt): US steel proclamation, long Tata Steel, JSW and Hindalco. Symbols: TATASTEEL, JSWSTEEL, HINDALCO. Events: us_steel_tariff_2018.
- election_2019 (political, benefit): 2019 counting day, long L&T and the large banks. Results were not known at the open. Symbols: LT, HDFCBANK, ICICIBANK, SBIN. Events: election_2019.

Category pools at 1, 5, 10 and 20 sessions, plus any pass:

- event_pool_geopolitical_h1: FAIL. Trades 44. Profit factor 1.066. Average trade ₹119.299. Account net 0.372.
- event_pool_geopolitical_h5: FAIL. Trades 41. Profit factor 5.170. Average trade ₹7524.055. Account net 0.705.
- event_pool_geopolitical_h10: FAIL. Trades 39. Profit factor 4.106. Average trade ₹5785.932. Account net 0.602.
- event_pool_geopolitical_h20: FAIL. Trades 38. Profit factor 4.284. Average trade ₹11573.221. Account net 0.824.
- event_pool_global_h1: FAIL. Trades 7. Profit factor 0.418. Average trade ₹-2330.063. Account net 0.353. Sample is too small for the 30-trade gate.
- event_pool_global_h5: FAIL. Trades 7. Profit factor 0.000. Average trade ₹-21958.394. Account net 0.206. Sample is too small for the 30-trade gate.
- event_pool_global_h10: FAIL. Trades 7. Profit factor 0.000. Average trade ₹-52748.378. Account net -0.022. Sample is too small for the 30-trade gate.
- event_pool_global_h20: FAIL. Trades 7. Profit factor 0.000. Average trade ₹-50911.488. Account net -0.011. Sample is too small for the 30-trade gate.
- event_pool_domestic_h1: FAIL. Trades 86. Profit factor 0.908. Average trade ₹-206.731. Account net 0.353.
- event_pool_domestic_h5: FAIL. Trades 88. Profit factor 1.812. Average trade ₹2192.231. Account net 0.552.
- event_pool_domestic_h10: FAIL. Trades 88. Profit factor 1.646. Average trade ₹2535.596. Account net 0.559.
- event_pool_domestic_h20: FAIL. Trades 89. Profit factor 1.925. Average trade ₹5482.856. Account net 0.803.
- event_pool_social_h1: FAIL. Trades 9. Profit factor 0.452. Average trade ₹-6150.238. Account net 0.312. Sample is too small for the 30-trade gate.
- event_pool_social_h5: FAIL. Trades 10. Profit factor 0.654. Average trade ₹-4971.675. Account net 0.315. Sample is too small for the 30-trade gate.
- event_pool_social_h10: FAIL. Trades 6. Profit factor 0.013. Average trade ₹-14670.173. Account net 0.276. Sample is too small for the 30-trade gate.
- event_pool_social_h20: FAIL. Trades 6. Profit factor 3.822. Average trade ₹30701.486. Account net 0.560. Sample is too small for the 30-trade gate.
- event_pool_political_h1: FAIL. Trades 3. Profit factor —. Average trade ₹7344.630. Account net 0.395. Sample is too small for the 30-trade gate.
- event_pool_political_h5: FAIL. Trades 3. Profit factor —. Average trade ₹11246.974. Account net 0.407. Sample is too small for the 30-trade gate.
- event_pool_political_h10: FAIL. Trades 3. Profit factor —. Average trade ₹6716.023. Account net 0.390. Sample is too small for the 30-trade gate.
- event_pool_political_h20: FAIL. Trades 3. Profit factor —. Average trade ₹8710.969. Account net 0.394. Sample is too small for the 30-trade gate.

Mapping results at a 5-session hold:

- event_geo_defence_h5: FAIL. Trades 39. Profit factor 10.417. Average trade ₹8109.284. Account net 0.715. By event: balakot_2019 8, doklam_disengagement_2017 4, doklam_statement_2017 5, galwan_2020 5, pulwama_2019 8, surgical_strike_2016 4, uri_2016 5.
- event_oil_up_producers_h5: FAIL. Trades 2. Profit factor 0.826. Average trade ₹-3059.849. Account net 0.364. Sample is too small for the 30-trade gate. By event: abqaiq_2019 1, soleimani_2020 1.
- event_oil_up_users_h5: FAIL. Trades 9. Profit factor 3.214. Average trade ₹6675.820. Account net 0.434. Sample is too small for the 30-trade gate. By event: abqaiq_2019 4, soleimani_2020 5.
- event_oil_down_users_h5: FAIL. Trades 5. Profit factor 0.000. Average trade ₹-28218.435. Account net 0.220. Sample is too small for the 30-trade gate. By event: opec_collapse_2020 5.
- event_oil_down_producers_h5: FAIL. Trades 1. Profit factor 0.000. Average trade ₹-167735.309. Account net 0.192. Sample is too small for the 30-trade gate. By event: opec_collapse_2020 1.
- event_rbi_rate_cut_h5: FAIL. Trades 36. Profit factor 2.932. Average trade ₹4395.921. Account net 0.522. By event: rbi_2016_10_04 7, rbi_2019_06_06 7, rbi_2019_08_07 7, rbi_2019_10_04 7, rbi_2020_03_27 1, rbi_2020_05_22 7.
- event_budget_defence_h5: FAIL. Trades 48. Profit factor 0.869. Average trade ₹-412.828. Account net 0.337. By event: budget_2016 4, budget_2017 5, budget_2018 5, budget_2019 9, budget_2019_interim 8, budget_2020 8, budget_2021 9.
- event_gst_fmcg_h5: FAIL. Trades 3. Profit factor 3.716. Average trade ₹6007.733. Account net 0.392. Sample is too small for the 30-trade gate. By event: gst_2017 3.
- event_demonetisation_banks_h5: FAIL. Trades 2. Profit factor —. Average trade ₹13346.523. Account net 0.404. Sample is too small for the 30-trade gate. By event: demonetisation_2016 2.
- event_demonetisation_discretionary_h5: FAIL. Trades 1. Profit factor 0.000. Average trade ₹-24244.900. Account net 0.338. Sample is too small for the 30-trade gate. By event: demonetisation_2016 1.
- event_covid_pharma_h5: FAIL. Trades 10. Profit factor 0.654. Average trade ₹-4971.675. Account net 0.315. Sample is too small for the 30-trade gate. By event: india_lockdown_2020 4, who_pandemic_2020 6.
- event_covid_travel_h5: FAIL. Trades 4. Profit factor 0.567. Average trade ₹-25292.603. Account net 0.262. Sample is too small for the 30-trade gate. By event: india_lockdown_2020 1, who_pandemic_2020 3.
- event_fed_cut_banks_h5: FAIL. Trades 2. Profit factor 0.000. Average trade ₹-53419.020. Account net 0.256. Sample is too small for the 30-trade gate. By event: fed_cut_2020_03_03 2.
- event_us_tariff_steel_h5: FAIL. Trades 2. Profit factor 0.211. Average trade ₹-7198.621. Account net 0.352. Sample is too small for the 30-trade gate. By event: us_steel_tariff_2018 2.
- event_election_2019_h5: FAIL. Trades 3. Profit factor —. Average trade ₹11246.974. Account net 0.407. Sample is too small for the 30-trade gate. By event: election_2019 3.

Enabled ids: none.
Enabled categories for a paper order: none. Other headline tags are review flags.
