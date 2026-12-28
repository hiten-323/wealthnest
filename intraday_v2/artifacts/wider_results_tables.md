### Wider-15 higher-volatility universe (15 stocks): Holdout 2022-01-01 to 2026-12-23

| Rule | HO Gross PF | HO Gross avg/trade | HO trades | HO win rate | HO after-cost PF | HO net P&L | HO max DD | HO WF positive | HO DSR | Gate (after cost) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `R01_ORB15_VOL_VIX` | 1.29 | Rs 35.35 | 457 | 37.2% | 0.84 | Rs -9,042.76 | -46.9% | 40% (10w) | 0.000 | **FAIL** |
| `R02_ORB30_GLOBAL_TAILWIND` | 1.04 | Rs 4.34 | 523 | 31.0% | 0.63 | Rs -17,311.27 | -69.4% | 10% (10w) | 0.000 | **FAIL** |
| `R03_VWAP_PULLBACK_TREND` | 1.01 | Rs 0.60 | 1356 | 35.2% | 0.54 | Rs -23,703.11 | -94.9% | 0% (10w) | 0.000 | **FAIL** |
| `R04_GAP_AND_GO_GLOBAL` | 1.26 | Rs 30.86 | 274 | 35.8% | 0.82 | Rs -6,393.15 | -34.3% | 20% (10w) | 0.000 | **FAIL** |
| `R05_GAP_FADE_OVEREXTENDED` | 1.09 | Rs 10.11 | 125 | 41.6% | 0.65 | Rs -5,272.82 | -21.6% | 20% (10w) | 0.000 | **FAIL** |
| `R06_RS_DOWN_MARKET` | 1.07 | Rs 7.74 | 217 | 35.5% | 0.65 | Rs -9,281.08 | -39.6% | 10% (10w) | 0.000 | **FAIL** |
| `R07_POST_ANN_MOMENTUM` | 1.44 | Rs 52.16 | 209 | 37.8% | 0.94 | Rs -1,532.31 | -15.4% | 50% (10w) | 0.000 | **FAIL** |
| `R08_BOARD_MEETING_DRIFT` | 1.28 | Rs 33.39 | 133 | 31.6% | 0.82 | Rs -3,567.19 | -18.1% | 30% (10w) | 0.000 | **FAIL** |
| `R09_AFTERNOON_BREAKOUT_TOD` | 1.35 | Rs 21.92 | 621 | 34.6% | 0.64 | Rs -15,526.46 | -63.6% | 10% (10w) | 0.000 | **FAIL** |
| `R10_DESK_CONFLUENCE_CHIEF` | 1.07 | Rs 7.58 | 511 | 37.0% | 0.63 | Rs -16,549.35 | -67.1% | 10% (10w) | 0.000 | **FAIL** |
| `R11_HIGH_VOL_ORB15_WIDE_STOP` | 1.24 | Rs 23.66 | 309 | 42.1% | 0.85 | Rs -4,920.68 | -27.7% | 40% (10w) | 0.000 | **FAIL** |
| `R12_EVENT_GAP_ORB15_CONTINUATION` | 1.71 | Rs 67.65 | 79 | 46.8% | 1.22 | Rs 1,743.78 | -5.0% | 40% (10w) | 0.006 | **FAIL** |
| `R13_OPENING_RANGE_EXPANSION_RS` | 1.58 | Rs 49.49 | 341 | 45.8% | 1.09 | Rs 2,703.24 | -17.8% | 70% (10w) | 0.004 | **FAIL** |
| `R14_BOARD_MEETING_HIGH_VOL_ORB` | 1.47 | Rs 51.58 | 35 | 37.1% | 1.07 | Rs 301.05 | -6.1% | 56% (9w) | 0.001 | **FAIL** |

### Wider-15 higher-volatility universe: Train 2016-10-03 to 2021-12-31 (gross and realistic after cost)

| Rule | Train trades | Train Gross PF | Train Gross net | Train after-cost PF | Train after-cost win rate | Train after-cost net | Train after-cost max DD | Train WF positive |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `R01_ORB15_VOL_VIX` | 445 | 1.00 | Rs -273.57 | 0.70 | 31.0% | Rs -16,697.00 | -68.6% | 18% (11w) |
| `R02_ORB30_GLOBAL_TAILWIND` | 581 | 1.16 | Rs 11,832.38 | 0.72 | 29.3% | Rs -15,846.84 | -66.8% | 27% (11w) |
| `R03_VWAP_PULLBACK_TREND` | 1699 | 0.88 | Rs -14,043.76 | 0.46 | 31.8% | Rs -24,737.45 | -99.0% | 0% (11w) |
| `R04_GAP_AND_GO_GLOBAL` | 377 | 0.87 | Rs -6,762.77 | 0.59 | 28.9% | Rs -17,572.16 | -71.1% | 9% (11w) |
| `R05_GAP_FADE_OVEREXTENDED` | 166 | 1.47 | Rs 9,105.20 | 0.94 | 42.2% | Rs -1,341.17 | -16.1% | 45% (11w) |
| `R06_RS_DOWN_MARKET` | 329 | 0.75 | Rs -8,286.78 | 0.45 | 21.3% | Rs -17,638.17 | -71.1% | 9% (11w) |
| `R07_POST_ANN_MOMENTUM` | 200 | 0.62 | Rs -10,688.30 | 0.44 | 20.5% | Rs -15,936.39 | -63.7% | 9% (11w) |
| `R08_BOARD_MEETING_DRIFT` | 172 | 0.39 | Rs -11,989.45 | 0.24 | 16.3% | Rs -16,425.82 | -65.7% | 0% (11w) |
| `R09_AFTERNOON_BREAKOUT_TOD` | 693 | 1.38 | Rs 20,390.67 | 0.66 | 33.8% | Rs -15,056.34 | -63.7% | 18% (11w) |
| `R10_DESK_CONFLUENCE_CHIEF` | 460 | 0.92 | Rs -4,558.78 | 0.59 | 33.5% | Rs -18,371.43 | -74.4% | 9% (11w) |
| `R11_HIGH_VOL_ORB15_WIDE_STOP` | 272 | 0.95 | Rs -1,925.47 | 0.69 | 35.3% | Rs -11,403.77 | -49.6% | 18% (11w) |
| `R12_EVENT_GAP_ORB15_CONTINUATION` | 48 | 0.99 | Rs -32.62 | 0.76 | 29.2% | Rs -1,676.61 | -9.2% | 36% (11w) |
| `R13_OPENING_RANGE_EXPANSION_RS` | 372 | 1.06 | Rs 2,692.12 | 0.77 | 38.4% | Rs -10,739.42 | -47.6% | 27% (11w) |
| `R14_BOARD_MEETING_HIGH_VOL_ORB` | 50 | 0.27 | Rs -5,982.25 | 0.18 | 18.0% | Rs -7,018.50 | -28.1% | 9% (11w) |

### Wider-15 higher-volatility universe: Holdout at zero brokerage (Rs 43.87 RT, sensitivity only)

| Rule | Trades | PF | Net P&L | Max DD | WF positive | DSR | Gate |
|---|---:|---:|---:|---:|---:|---:|---|
| `R01_ORB15_VOL_VIX` | 457 | 0.95 | Rs -2,873.84 | -34.3% | 40% | 0.000 | FAIL |
| `R02_ORB30_GLOBAL_TAILWIND` | 523 | 0.73 | Rs -14,028.66 | -56.4% | 20% | 0.000 | FAIL |
| `R03_VWAP_PULLBACK_TREND` | 1365 | 0.64 | Rs -22,293.66 | -89.4% | 0% | 0.000 | FAIL |
| `R04_GAP_AND_GO_GLOBAL` | 274 | 0.92 | Rs -2,649.87 | -23.2% | 30% | 0.000 | FAIL |
| `R05_GAP_FADE_OVEREXTENDED` | 125 | 0.75 | Rs -3,525.27 | -15.1% | 20% | 0.000 | FAIL |
| `R06_RS_DOWN_MARKET` | 217 | 0.73 | Rs -6,779.04 | -32.7% | 20% | 0.000 | FAIL |
| `R07_POST_ANN_MOMENTUM` | 209 | 1.05 | Rs 1,381.07 | -12.0% | 70% | 0.002 | FAIL |
| `R08_BOARD_MEETING_DRIFT` | 133 | 0.93 | Rs -1,318.55 | -13.4% | 30% | 0.000 | FAIL |
| `R09_AFTERNOON_BREAKOUT_TOD` | 621 | 0.77 | Rs -10,459.62 | -44.5% | 20% | 0.000 | FAIL |
| `R10_DESK_CONFLUENCE_CHIEF` | 512 | 0.72 | Rs -12,987.00 | -54.2% | 10% | 0.000 | FAIL |
| `R11_HIGH_VOL_ORB15_WIDE_STOP` | 309 | 0.94 | Rs -1,774.09 | -21.6% | 40% | 0.000 | FAIL |
| `R12_EVENT_GAP_ORB15_CONTINUATION` | 79 | 1.34 | Rs 2,562.18 | -4.4% | 50% | 0.017 | FAIL |
| `R13_OPENING_RANGE_EXPANSION_RS` | 341 | 1.21 | Rs 6,082.23 | -13.5% | 70% | 0.033 | FAIL |
| `R14_BOARD_MEETING_HIGH_VOL_ORB` | 35 | 1.18 | Rs 689.66 | -5.2% | 56% | 0.002 | FAIL |

#### Wider-15 higher-volatility universe: gate failure reasons (realistic after cost)

- `R01_ORB15_VOL_VIX`: pf<=1.30 (0.837); max_dd<-25% (-46.9%); wf_pos<60% (40.0%); dsr<0.95 (0.0000)
- `R02_ORB30_GLOBAL_TAILWIND`: pf<=1.30 (0.634); max_dd<-25% (-69.4%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R03_VWAP_PULLBACK_TREND`: pf<=1.30 (0.539); max_dd<-25% (-94.9%); wf_pos<60% (0.0%); dsr<0.95 (0.0000)
- `R04_GAP_AND_GO_GLOBAL`: pf<=1.30 (0.816); max_dd<-25% (-34.3%); wf_pos<60% (20.0%); dsr<0.95 (0.0000)
- `R05_GAP_FADE_OVEREXTENDED`: pf<=1.30 (0.645); wf_pos<60% (20.0%); dsr<0.95 (0.0000)
- `R06_RS_DOWN_MARKET`: pf<=1.30 (0.645); max_dd<-25% (-39.6%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R07_POST_ANN_MOMENTUM`: pf<=1.30 (0.943); wf_pos<60% (50.0%); dsr<0.95 (0.0002)
- `R08_BOARD_MEETING_DRIFT`: pf<=1.30 (0.819); wf_pos<60% (30.0%); dsr<0.95 (0.0000)
- `R09_AFTERNOON_BREAKOUT_TOD`: pf<=1.30 (0.639); max_dd<-25% (-63.6%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R10_DESK_CONFLUENCE_CHIEF`: pf<=1.30 (0.626); max_dd<-25% (-67.1%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R11_HIGH_VOL_ORB15_WIDE_STOP`: pf<=1.30 (0.847); max_dd<-25% (-27.7%); wf_pos<60% (40.0%); dsr<0.95 (0.0000)
- `R12_EVENT_GAP_ORB15_CONTINUATION`: pf<=1.30 (1.221); wf_pos<60% (40.0%); dsr<0.95 (0.0064)
- `R13_OPENING_RANGE_EXPANSION_RS`: pf<=1.30 (1.087); dsr<0.95 (0.0044)
- `R14_BOARD_MEETING_HIGH_VOL_ORB`: pf<=1.30 (1.075); wf_pos<60% (55.6%); dsr<0.95 (0.0012)

### Combined-30 universe (30 stocks): Holdout 2022-01-01 to 2026-12-23

| Rule | HO Gross PF | HO Gross avg/trade | HO trades | HO win rate | HO after-cost PF | HO net P&L | HO max DD | HO WF positive | HO DSR | Gate (after cost) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `R01_ORB15_VOL_VIX` | 1.29 | Rs 30.67 | 667 | 38.5% | 0.79 | Rs -13,484.22 | -61.8% | 20% (10w) | 0.000 | **FAIL** |
| `R02_ORB30_GLOBAL_TAILWIND` | 1.10 | Rs 9.49 | 563 | 32.9% | 0.62 | Rs -17,045.35 | -69.8% | 0% (10w) | 0.000 | **FAIL** |
| `R03_VWAP_PULLBACK_TREND` | 0.94 | Rs -4.35 | 1466 | 34.2% | 0.47 | Rs -24,136.29 | -96.6% | 0% (10w) | 0.000 | **FAIL** |
| `R04_GAP_AND_GO_GLOBAL` | 1.28 | Rs 30.51 | 338 | 35.5% | 0.80 | Rs -7,860.85 | -41.7% | 10% (10w) | 0.000 | **FAIL** |
| `R05_GAP_FADE_OVEREXTENDED` | 1.10 | Rs 10.16 | 183 | 41.0% | 0.63 | Rs -7,533.34 | -30.2% | 10% (10w) | 0.000 | **FAIL** |
| `R06_RS_DOWN_MARKET` | 1.01 | Rs 0.77 | 316 | 33.2% | 0.59 | Rs -13,183.88 | -54.6% | 0% (10w) | 0.000 | **FAIL** |
| `R07_POST_ANN_MOMENTUM` | 1.33 | Rs 36.04 | 404 | 37.9% | 0.82 | Rs -7,957.54 | -36.5% | 30% (10w) | 0.000 | **FAIL** |
| `R08_BOARD_MEETING_DRIFT` | 1.19 | Rs 20.48 | 225 | 33.8% | 0.72 | Rs -8,026.61 | -35.6% | 20% (10w) | 0.000 | **FAIL** |
| `R09_AFTERNOON_BREAKOUT_TOD` | 1.40 | Rs 20.76 | 719 | 33.5% | 0.58 | Rs -16,824.49 | -67.6% | 10% (10w) | 0.000 | **FAIL** |
| `R10_DESK_CONFLUENCE_CHIEF` | 1.01 | Rs 1.13 | 580 | 34.3% | 0.59 | Rs -18,616.01 | -75.3% | 0% (10w) | 0.000 | **FAIL** |
| `R11_HIGH_VOL_ORB15_WIDE_STOP` | 1.37 | Rs 31.28 | 472 | 44.1% | 0.90 | Rs -4,442.05 | -33.4% | 50% (10w) | 0.000 | **FAIL** |
| `R12_EVENT_GAP_ORB15_CONTINUATION` | 1.48 | Rs 45.24 | 138 | 46.4% | 1.02 | Rs 261.88 | -10.0% | 30% (10w) | 0.001 | **FAIL** |
| `R13_OPENING_RANGE_EXPANSION_RS` | 1.40 | Rs 31.91 | 508 | 43.5% | 0.92 | Rs -3,385.79 | -28.6% | 40% (10w) | 0.000 | **FAIL** |
| `R14_BOARD_MEETING_HIGH_VOL_ORB` | 1.26 | Rs 28.43 | 58 | 37.9% | 0.83 | Rs -1,137.21 | -10.9% | 30% (10w) | 0.000 | **FAIL** |

### Combined-30 universe: Train 2016-10-03 to 2021-12-31 (gross and realistic after cost)

| Rule | Train trades | Train Gross PF | Train Gross net | Train after-cost PF | Train after-cost win rate | Train after-cost net | Train after-cost max DD | Train WF positive |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `R01_ORB15_VOL_VIX` | 587 | 1.13 | Rs 9,758.79 | 0.77 | 33.7% | Rs -15,758.85 | -69.6% | 27% (11w) |
| `R02_ORB30_GLOBAL_TAILWIND` | 631 | 1.18 | Rs 11,643.09 | 0.66 | 29.9% | Rs -17,081.60 | -70.7% | 18% (11w) |
| `R03_VWAP_PULLBACK_TREND` | 1820 | 0.95 | Rs -6,809.58 | 0.46 | 31.6% | Rs -24,752.20 | -99.0% | 0% (11w) |
| `R04_GAP_AND_GO_GLOBAL` | 467 | 1.06 | Rs 4,004.36 | 0.71 | 31.3% | Rs -15,602.30 | -64.3% | 18% (11w) |
| `R05_GAP_FADE_OVEREXTENDED` | 211 | 1.37 | Rs 8,751.19 | 0.84 | 37.9% | Rs -4,379.91 | -25.2% | 18% (11w) |
| `R06_RS_DOWN_MARKET` | 436 | 0.92 | Rs -3,050.30 | 0.50 | 26.8% | Rs -17,092.51 | -70.9% | 9% (11w) |
| `R07_POST_ANN_MOMENTUM` | 458 | 0.97 | Rs -1,891.62 | 0.70 | 29.9% | Rs -17,081.77 | -69.3% | 18% (11w) |
| `R08_BOARD_MEETING_DRIFT` | 276 | 0.63 | Rs -11,254.85 | 0.41 | 21.4% | Rs -17,888.22 | -71.5% | 0% (11w) |
| `R09_AFTERNOON_BREAKOUT_TOD` | 832 | 1.36 | Rs 20,923.75 | 0.63 | 34.9% | Rs -17,575.52 | -70.6% | 9% (11w) |
| `R10_DESK_CONFLUENCE_CHIEF` | 503 | 0.92 | Rs -4,276.44 | 0.55 | 34.2% | Rs -18,570.79 | -74.7% | 18% (11w) |
| `R11_HIGH_VOL_ORB15_WIDE_STOP` | 398 | 1.35 | Rs 14,927.38 | 0.95 | 41.5% | Rs -2,347.68 | -26.0% | 55% (11w) |
| `R12_EVENT_GAP_ORB15_CONTINUATION` | 119 | 1.25 | Rs 3,447.98 | 0.91 | 37.8% | Rs -1,307.62 | -16.0% | 45% (11w) |
| `R13_OPENING_RANGE_EXPANSION_RS` | 583 | 1.21 | Rs 13,239.52 | 0.87 | 40.0% | Rs -8,921.45 | -44.5% | 36% (11w) |
| `R14_BOARD_MEETING_HIGH_VOL_ORB` | 87 | 0.39 | Rs -8,086.41 | 0.26 | 24.1% | Rs -10,309.08 | -41.2% | 9% (11w) |

### Combined-30 universe: Holdout at zero brokerage (Rs 43.87 RT, sensitivity only)

| Rule | Trades | PF | Net P&L | Max DD | WF positive | DSR | Gate |
|---|---:|---:|---:|---:|---:|---:|---|
| `R01_ORB15_VOL_VIX` | 667 | 0.90 | Rs -6,532.03 | -43.0% | 30% | 0.000 | FAIL |
| `R02_ORB30_GLOBAL_TAILWIND` | 562 | 0.72 | Rs -13,376.31 | -56.7% | 10% | 0.000 | FAIL |
| `R03_VWAP_PULLBACK_TREND` | 1487 | 0.57 | Rs -23,147.45 | -92.7% | 0% | 0.000 | FAIL |
| `R04_GAP_AND_GO_GLOBAL` | 338 | 0.91 | Rs -3,337.94 | -28.7% | 40% | 0.000 | FAIL |
| `R05_GAP_FADE_OVEREXTENDED` | 183 | 0.73 | Rs -5,236.98 | -21.2% | 30% | 0.000 | FAIL |
| `R06_RS_DOWN_MARKET` | 316 | 0.68 | Rs -10,475.08 | -44.9% | 10% | 0.000 | FAIL |
| `R07_POST_ANN_MOMENTUM` | 404 | 0.94 | Rs -2,647.70 | -19.8% | 40% | 0.000 | FAIL |
| `R08_BOARD_MEETING_DRIFT` | 225 | 0.82 | Rs -5,096.48 | -24.8% | 30% | 0.000 | FAIL |
| `R09_AFTERNOON_BREAKOUT_TOD` | 719 | 0.73 | Rs -11,685.36 | -47.8% | 20% | 0.000 | FAIL |
| `R10_DESK_CONFLUENCE_CHIEF` | 580 | 0.69 | Rs -15,671.63 | -64.2% | 10% | 0.000 | FAIL |
| `R11_HIGH_VOL_ORB15_WIDE_STOP` | 472 | 1.01 | Rs 293.75 | -23.9% | 50% | 0.001 | FAIL |
| `R12_EVENT_GAP_ORB15_CONTINUATION` | 138 | 1.14 | Rs 1,736.91 | -9.1% | 50% | 0.005 | FAIL |
| `R13_OPENING_RANGE_EXPANSION_RS` | 509 | 1.04 | Rs 1,542.88 | -20.4% | 70% | 0.002 | FAIL |
| `R14_BOARD_MEETING_HIGH_VOL_ORB` | 58 | 0.93 | Rs -453.52 | -9.5% | 40% | 0.000 | FAIL |

#### Combined-30 universe: gate failure reasons (realistic after cost)

- `R01_ORB15_VOL_VIX`: pf<=1.30 (0.792); max_dd<-25% (-61.8%); wf_pos<60% (20.0%); dsr<0.95 (0.0000)
- `R02_ORB30_GLOBAL_TAILWIND`: pf<=1.30 (0.62); max_dd<-25% (-69.8%); wf_pos<60% (0.0%); dsr<0.95 (0.0000)
- `R03_VWAP_PULLBACK_TREND`: pf<=1.30 (0.471); max_dd<-25% (-96.6%); wf_pos<60% (0.0%); dsr<0.95 (0.0000)
- `R04_GAP_AND_GO_GLOBAL`: pf<=1.30 (0.802); max_dd<-25% (-41.7%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R05_GAP_FADE_OVEREXTENDED`: pf<=1.30 (0.629); max_dd<-25% (-30.2%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R06_RS_DOWN_MARKET`: pf<=1.30 (0.586); max_dd<-25% (-54.6%); wf_pos<60% (0.0%); dsr<0.95 (0.0000)
- `R07_POST_ANN_MOMENTUM`: pf<=1.30 (0.822); max_dd<-25% (-36.5%); wf_pos<60% (30.0%); dsr<0.95 (0.0000)
- `R08_BOARD_MEETING_DRIFT`: pf<=1.30 (0.716); max_dd<-25% (-35.6%); wf_pos<60% (20.0%); dsr<0.95 (0.0000)
- `R09_AFTERNOON_BREAKOUT_TOD`: pf<=1.30 (0.578); max_dd<-25% (-67.6%); wf_pos<60% (10.0%); dsr<0.95 (0.0000)
- `R10_DESK_CONFLUENCE_CHIEF`: pf<=1.30 (0.593); max_dd<-25% (-75.3%); wf_pos<60% (0.0%); dsr<0.95 (0.0000)
- `R11_HIGH_VOL_ORB15_WIDE_STOP`: pf<=1.30 (0.897); max_dd<-25% (-33.4%); wf_pos<60% (50.0%); dsr<0.95 (0.0000)
- `R12_EVENT_GAP_ORB15_CONTINUATION`: pf<=1.30 (1.019); wf_pos<60% (30.0%); dsr<0.95 (0.0009)
- `R13_OPENING_RANGE_EXPANSION_RS`: pf<=1.30 (0.923); max_dd<-25% (-28.6%); wf_pos<60% (40.0%); dsr<0.95 (0.0001)
- `R14_BOARD_MEETING_HIGH_VOL_ORB`: pf<=1.30 (0.829); wf_pos<60% (30.0%); dsr<0.95 (0.0001)
