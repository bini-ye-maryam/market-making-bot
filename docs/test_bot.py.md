# `test_bot.py`

## What it does

A standalone sanity check for `bot.py`, run directly with
`python test_bot.py`. Split into two parts: pure formula checks (no
book, no randomness), then a 200-tick end-to-end run through
`simulator.run_tick` with no dashboard, to catch integration bugs between
the bot, the order book, and the noise trader simulator before wiring in
`dashboard.py`.

## Line by line

```python
def test_formulas():
    bot = MarketMakerBot(gamma=0.1, kappa=1.5)

    r = bot.calculate_reservation_price(mid_price=100.0, inventory=0, gamma=0.1, sigma=0.5)
    assert r == 100.0, r
```

With zero inventory, `r = s - (q * γ * σ²)` reduces to `r = s` exactly,
since `q = 0` zeroes out the whole skew term — the reservation price should
equal the mid price precisely.

```python
    r_long = bot.calculate_reservation_price(mid_price=100.0, inventory=10, gamma=0.1, sigma=0.5)
    assert r_long < 100.0, r_long

    r_short = bot.calculate_reservation_price(mid_price=100.0, inventory=-10, gamma=0.1, sigma=0.5)
    assert r_short > 100.0, r_short
```

This is the core behavioral claim of the whole model, so it gets tested
directly: positive (long) inventory must pull the reservation price *below*
the mid price (the bot should want to sell to reduce its position),
negative (short) inventory must push it *above* (the bot should want to
buy). Getting the sign of this backwards would silently break the bot's
entire risk-management premise while still "running" without error, which
is exactly the kind of bug a manual print-based test at this stage is meant
to catch early.

```python
    spread = bot.calculate_spread(gamma=0.1, sigma=0.5, kappa=1.5)
    assert spread > 0

    bid, ask = bot.generate_quotes(mid_price=100.0, sigma=0.5)
    assert bid < 100.0 < ask
```

The spread formula should always produce a positive number (a bot that
quotes a zero or negative spread is broken), and with flat inventory (this
`bot` was just constructed, so `inventory == 0`), the resulting bid/ask
should straddle the mid price symmetrically.

```python
def test_running_simulation():
    book = OrderBook()
    noise = NoiseTraderSimulator(book)
    noise.seed_book()
    bot = MarketMakerBot(gamma=config.GAMMA, kappa=config.KAPPA)

    for tick in range(200):
        mid_price, sigma = run_tick(book, noise, bot, logger=None, tick_index=tick)
        if tick % 20 == 0:
            if mid_price is None:
                print(f"  tick={tick:4d} book empty on one side (no mid price) inv={bot.inventory} cash_pnl={bot.pnl:.2f}")
                continue
            print(
                f"  tick={tick:4d} mid={mid_price:.2f} sigma={sigma:.4f} "
                f"r={bot.last_reservation_price:.2f} bid={bot.last_bid:.2f} ask={bot.last_ask:.2f} "
                f"inv={bot.inventory:4d} cash_pnl={bot.pnl:8.2f} total_pnl={bot.total_pnl(mid_price):8.2f}"
            )
```

Runs the real `simulator.run_tick` — the same function `main.py` uses — for
200 ticks with no dashboard and `logger=None` (since `run_tick` only logs
when it's given a real logger, `None` just skips that step), printing a
snapshot of the bot's full state every 20 ticks. This is a print-and-read
test rather than an `assert`-based one: there's no single "correct" outcome
for a randomized 200-tick simulation, so the point is to visually confirm
the numbers look sane (mid price staying in a believable range,
reservation price tracking inventory the way `test_formulas` proved it
should, P&L not doing anything absurd) rather than to assert a specific
value. This is also the test that originally caught several real bugs
during development — the market-order-resting-at-infinity bug, the
one-sided-book deadlock, and the σ-feedback overflow all first showed up as
`OverflowError`s or `None` mid-prices in this test's output before being
tracked down and fixed in `orderbook.py`/`simulator.py`.

```python
if __name__ == "__main__":
    test_formulas()
    test_running_simulation()
    print("all bot tests passed")
```

Runs both parts in sequence when executed directly.
