# Market-independent setups

Paper only. No live order was sent. The window is 2016-01-01 through 2021-12-31. Nothing from 2022 was loaded.

Signals use only the close already printed. The fill is the next session's open. The best stock on a down day is labelled unachievable and was not gated. A setup that failed is not a paper order.

Deflated Sharpe trials: 25 (7 + 9 + 3 + 18 + 4 + new_trials. Deflated Sharpe uses 22 + the setups actually run.).

Pass or fail, in plain terms:

- relative_strength_down_days: FAIL. Failed: profit factor was not above 1.3, the average trade did not make money, the deflated Sharpe probability was below 95%. 405 trades, profit factor 0.570, net 0.090.
  Average trade ₹-540.569. Account net 0.090 includes idle cash credited with Quantum Liquid Direct, so a positive account net is not a winning stock trade. Drawdown -0.097. Walk-forward windows 17, positive 0.765. Deflated Sharpe probability 3.39e-10.
  At ₹500 the rule placed no stock trade. The net 0.371 is the liquid-fund credit on idle cash, not a stock profit.
- low_beta_catalyst: FAIL. Failed: profit factor was not above 1.3, the average trade did not make money, the deflated Sharpe probability was below 95%. 445 trades, profit factor 0.435, net 0.104.
  Average trade ₹-505.099. Account net 0.104 includes idle cash credited with Quantum Liquid Direct, so a positive account net is not a winning stock trade. Drawdown -0.060. Walk-forward windows 17, positive 0.647. Deflated Sharpe probability 5.55e-17.
  At ₹500 the rule placed no stock trade. The net 0.371 is the liquid-fund credit on idle cash, not a stock profit.
- sector_rotation: not scored. No point-in-time membership file for FMCG, pharma, or IT. The current Nifty constituent lists are undated and were not used. Nifty FMCG, Pharma, IT, and Nifty50 USD closes were read and were not turned into a stock list.
- high_while_index_weak: FAIL. Failed: profit factor was not above 1.3, the average trade did not make money, the deflated Sharpe probability was below 95%. 160 trades, profit factor 0.818, net 0.341.
  Average trade ₹-143.837. Account net 0.341 includes idle cash credited with Quantum Liquid Direct, so a positive account net is not a winning stock trade. Drawdown -0.015. Walk-forward windows 17, positive 0.824. Deflated Sharpe probability 0.001554.
  At ₹500 the rule placed no stock trade. The net 0.371 is the liquid-fund credit on idle cash, not a stock profit.

## Upper bound (UNACHIEVABLE_IN_HINDSIGHT)

On each session the Nifty fell, the liquid EQ name with the highest close divided by the previous close. The name is known only after that close. This is an upper bound, not a setup.

Down days with a liquid name: 664.
Days on which at least one liquid name closed green: 664.
Average number of liquid names that closed green: 387.9.
Best same-day gross return, mean 0.103, median 0.100.
A close that moved more than 20% from the previous close was left out as a corporate-action print. The names that remain are often large up-moves, visible only after the close.
Mean rupees if the whole book had been that stock, after costs: ₹500 → ₹33.87, ₹1000000 → ₹99577.37.
This name is chosen from the close that already happened. It was not passed through the gate and it is not enabled.

Enabled for the daily pilot: none.
