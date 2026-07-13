# `config.py`

## What it does

Holds every tunable constant used anywhere in the project. No other file
should have a hardcoded number that belongs here — if you want to change
how the simulation behaves (risk aversion, tick speed, noise trader
aggressiveness, the crash schedule, etc.), this is the only file you should
need to touch.

## Line by line

```python
GAMMA = 0.1          # risk aversion
KAPPA = 1.5          # order book liquidity/depth constant
SIGMA_WINDOW = 50    # number of recent mid-price ticks used to estimate volatility
```

These three are the raw inputs to the Avellaneda-Stoikov formulas in
`bot.py`, exactly as named in the design doc (`γ`, `κ`) plus `SIGMA_WINDOW`,
which controls how many past mid-price ticks `simulator.py` looks back
across when estimating `σ` (volatility). A bigger window smooths the
volatility estimate out more; a smaller window reacts faster but noisier.

```python
SIGMA_FLOOR = 0.05
SIGMA_CEILING = 0.5
```

Not in the original formulas — added to keep the simulation numerically
stable. Volatility (`σ`) is estimated from the book's own recent mid-price
history, but the bot's own reservation-price formula also *moves* that mid
price (it's the tightest quote in the book most of the time). Without a
ceiling, a volatility spike can feed back into itself: bigger `σ` → bigger
reservation-price shift → bigger next-tick price move → even bigger `σ`,
compounding until the price overflows. `SIGMA_CEILING` caps that loop.
`SIGMA_FLOOR` exists so that in a perfectly flat market, `σ` never hits
exactly zero (which would collapse the bot's spread to zero too).

```python
TICK_INTERVAL_MS = 500
STARTING_MID_PRICE = 100.00
```

How long the live dashboard sleeps between ticks (`main.py` and
`stress_test.py` both do `time.sleep(config.TICK_INTERVAL_MS / 1000)`), and
where the book starts out.

```python
NOISE_TRADES_PER_TICK = (0, 3)
NOISE_ORDER_SIZE = (1, 10)
NOISE_LIMIT_PRICE_OFFSET_STD = 0.5
```

Control `simulator.NoiseTraderSimulator`: how many random orders it
generates per tick (0 to 3, inclusive), how big each one is (1 to 10
shares), and how far from the mid price a noise limit order can land (a
gaussian with this standard deviation, in dollars).

```python
INITIAL_BOOK_LEVELS = 10
INITIAL_BOOK_LEVEL_SPACING = 0.10
INITIAL_BOOK_LEVEL_SIZE = (5, 15)
```

Used once, by `NoiseTraderSimulator.seed_book()`, to populate an empty book
at startup so there's an actual mid price for tick 0. Creates 10 resting
price levels on each side, $0.10 apart, each sized 5-15 shares.

```python
BOT_ORDER_SIZE = 10
```

How many shares the bot quotes on each side, every time it refreshes its
orders (`bot.refresh_orders`).

```python
STRESS_TEST_TICKS = 150
STRESS_TEST_START_PRICE = 100.00
STRESS_TEST_END_PRICE = 80.00
STRESS_TEST_ANCHOR_SIZE = 100
```

The crash schedule used by `stress_test.py`: 150 ticks, linearly
interpolated from $100 down to $80. `STRESS_TEST_ANCHOR_SIZE` is the size of
the forcing order `CrashAnchor` places every tick to drag the book toward
that tick's target price (see `stress_test.py.md` for why it needs to be
that large).

```python
OUTPUT_DIR = "output"
CSV_LOG_PATH = "output/simulation_log.csv"
CHART_PATH = "output/performance_chart.png"
```

Where `analysis.py` writes the tick log and the final chart.
