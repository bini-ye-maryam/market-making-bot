# `simulator.py`

## What it does

Two things: (1) `NoiseTraderSimulator`, which generates random buy/sell
activity every tick so the book behaves like a real, messy market, and
estimates volatility (`σ`) from recent price history; and (2) `run_tick()`,
the shared per-tick sequencing function used by both the standard run
(`main.py`) and the crash scenario (`stress_test.py`), so that logic isn't
duplicated between the two entry points.

## Line by line

### `NoiseTraderSimulator`

```python
    def __init__(self, book: OrderBook):
        self.book = book
        self.tick_count = 0
        self.price_history: deque[float] = deque(maxlen=config.SIGMA_WINDOW)
        self.last_known_mid_price = config.STARTING_MID_PRICE
```

Holds a reference to the shared `OrderBook`, a running tick counter, and a
fixed-size rolling window (`deque(maxlen=...)` automatically drops the
oldest entry once full) of recent mid prices — this is what
`estimate_sigma` computes volatility from. `last_known_mid_price` is a
fallback value used whenever `book.get_mid_price()` returns `None` (the
book is momentarily one-sided) — see below for why that matters.

```python
    def seed_book(self, mid_price: float = config.STARTING_MID_PRICE) -> None:
        for level in range(1, config.INITIAL_BOOK_LEVELS + 1):
            offset = level * config.INITIAL_BOOK_LEVEL_SPACING
            size = random.randint(*config.INITIAL_BOOK_LEVEL_SIZE)
            self.book.process_order(Order("buy", round(mid_price - offset, 2), size, timestamp=0))
            size = random.randint(*config.INITIAL_BOOK_LEVEL_SIZE)
            self.book.process_order(Order("sell", round(mid_price + offset, 2), size, timestamp=0))
        self.last_known_mid_price = self.book.get_mid_price()
        self.price_history.append(self.last_known_mid_price)
```

Called once before the tick loop starts. An empty `OrderBook` has no mid
price at all (`get_mid_price()` needs both sides populated), so this
places 10 resting levels on each side, $0.10 apart, sized 5-15 shares each
(all from `config.py`), giving the bot something to quote against and a
real mid price from tick 0 onward.

```python
    def generate_noise_trade(self, mid_price: float, timestamp: int) -> Order:
        side = random.choice(["buy", "sell"])
        qty = random.randint(*config.NOISE_ORDER_SIZE)

        if random.random() < 0.5:
            offset = random.gauss(0, config.NOISE_LIMIT_PRICE_OFFSET_STD)
            price = round(max(mid_price + offset, 0.01), 2)
        else:
            price = math.inf if side == "buy" else -math.inf

        return Order(side, price, qty, timestamp)
```

Matches the design doc's spec exactly: 50/50 buy or sell, 50% chance it's a
limit order placed near the current mid price (gaussian offset), 50%
chance it's a market order. Market orders use `math.inf`/`-math.inf` as a
deliberate sentinel price — an infinitely aggressive buy will cross *any*
resting ask, and an infinitely aggressive sell will cross *any* resting
bid, so `OrderBook.process_order`'s normal crossing logic sweeps through
however much liquidity is actually available without this function needing
to know what price levels currently exist.

```python
    def tick(self, reference_price_override: float | None = None) -> list[Trade]:
        trades: list[Trade] = []
        n_trades = random.randint(*config.NOISE_TRADES_PER_TICK)

        for _ in range(n_trades):
            mid_price = self.book.get_mid_price()
            if mid_price is not None:
                self.last_known_mid_price = mid_price

            if reference_price_override is not None:
                reference_price = reference_price_override
            else:
                reference_price = mid_price if mid_price is not None else self.last_known_mid_price

            order = self.generate_noise_trade(reference_price, self.tick_count)
            is_market_order = math.isinf(order.price)
            trades.extend(self.book.process_order(order, rest_remainder=not is_market_order))
```

Generates 0–3 noise orders (per `config.NOISE_TRADES_PER_TICK`) this tick.
For *each* one it re-checks the current mid price (since an earlier order
in this same loop may have just changed it) and updates
`last_known_mid_price` whenever a real mid price is available. The
`reference_price` actually used to generate the order is, in priority
order: an explicit override (only passed by the stress test — see
`stress_test.py.md`), else the live mid price, else the last known one as a
fallback. That fallback exists because without it, once the book goes
one-sided (`mid_price is None`), noise traders would have no reference
price at all and simply stop generating limit orders on the missing side —
a permanent deadlock, since nothing else would ever reseed it either.

Market orders are passed with `rest_remainder=not is_market_order`, i.e.
`rest_remainder=False` — if there isn't enough opposing liquidity to fully
fill a market order, the leftover is discarded rather than resting in the
book at its `±inf` sentinel price (which would otherwise sit there and
corrupt the price of the next trade that matches against it).

```python
        self.tick_count += 1
        mid_price = self.book.get_mid_price()
        if mid_price is not None:
            self.last_known_mid_price = mid_price
            self.price_history.append(mid_price)
        elif reference_price_override is not None:
            self.last_known_mid_price = reference_price_override

        return trades
```

After generating this tick's orders: advance the tick counter, and if the
book now has a real mid price, record it into `price_history` (feeding
`estimate_sigma`) and refresh `last_known_mid_price`. If the book is
*still* one-sided at the end of the tick but the caller supplied an
override (the stress test always does), fall back to that override instead
of leaving `last_known_mid_price` stale — otherwise the next tick's
fallback logic would be working off an increasingly outdated number.

```python
    def estimate_sigma(self) -> float:
        if len(self.price_history) < 2:
            return config.SIGMA_FLOOR

        prices = list(self.price_history)
        diffs = [prices[i] - prices[i - 1] for i in range(1, len(prices))]
        mean = sum(diffs) / len(diffs)
        variance = sum(min((d - mean) ** 2, 1e12) for d in diffs) / len(diffs)
        sigma = variance ** 0.5

        return min(max(sigma, config.SIGMA_FLOOR), config.SIGMA_CEILING)
```

A plain population-standard-deviation calculation over tick-to-tick price
*differences* (not the raw prices), using nothing but the standard library
— no numpy needed at this scale. `min((d - mean) ** 2, 1e12)` clips each
squared term before summing, so one freak outlier in the historical window
can't overflow a Python float outright. The final `min(max(...))` clamps
the result between `SIGMA_FLOOR` and `SIGMA_CEILING` from `config.py` — see
`config.py.md` for why the ceiling in particular is necessary (it prevents
a volatility-feedback runaway loop).

### Module-level helpers

```python
def apply_bot_fills(trades: list[Trade], bot) -> None:
    for trade in trades:
        bot.update_state_on_fill(trade)
```

A one-line loop, but centralizing it means every call site — noise trades,
the bot's own requote, the crash anchor — feeds trades to the bot the same
way, rather than duplicating this loop in three places.

```python
def run_tick(book: OrderBook, noise: NoiseTraderSimulator, bot, logger, tick_index: int, reference_price_override: float | None = None):
    noise_trades = noise.tick(reference_price_override)
    apply_bot_fills(noise_trades, bot)

    sigma = noise.estimate_sigma()

    if reference_price_override is not None:
        reference_price = reference_price_override
    else:
        reference_price = book.get_mid_price()
        if reference_price is None:
            reference_price = noise.last_known_mid_price

    requote_trades = bot.refresh_orders(book, reference_price, sigma, timestamp=tick_index, order_size=config.BOT_ORDER_SIZE)
    apply_bot_fills(requote_trades, bot)

    mid_price = book.get_mid_price()
    if logger is not None:
        logger.log_tick(tick_index, mid_price, bot)

    return mid_price, sigma
```

This is the entire per-tick lifecycle, in order:

1. **Noise trades first.** They're matched against whatever the bot quoted
   *last* tick (its orders are still resting from the previous
   `refresh_orders` call) — this is what lets the bot's quotes actually get
   filled by the market.
2. Any of those trades that hit the bot's resting bid/ask update its
   inventory and P&L immediately, *before* it recalculates anything —
   so this tick's requote reacts to the fill that just happened.
3. `estimate_sigma()` is computed fresh each tick from the rolling window.
4. The reference price for the bot's own quoting follows the same
   override-then-live-then-fallback priority as noise generation.
5. `bot.refresh_orders(...)` cancels the old quotes and places new ones —
   any trades from *that* (e.g. if the new ask happens to undercut a
   resting bid) are applied the same way.
6. Finally the resulting mid price is logged (if a logger was passed —
   `test_bot.py` passes `None` and just inspects the return value directly)
   and returned to the caller, along with `sigma`, for the dashboard to
   display.
