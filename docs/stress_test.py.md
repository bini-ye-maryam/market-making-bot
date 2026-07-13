# `stress_test.py`

## What it does

The hardcoded crash scenario: drives the mid price from $100 down to $80
over 150 ticks (both from `config.py`) while the bot quotes live, so you
can watch its reservation price skew and its inventory get defended in real
time on the dashboard. This file went through the most redesign during
development — see the "why" notes below, they explain real bugs that were
found and fixed, not just how the final code works.

## Line by line

```python
class CrashAnchor:
    def __init__(self):
        self.order_id: int | None = None

    def apply(self, book: OrderBook, bot: MarketMakerBot, target_price: float, tick: int, fallback_reference: float) -> float | None:
        if self.order_id is not None:
            book.cancel_order(self.order_id)
            self.order_id = None

        mid_price = book.get_mid_price()
        reference = mid_price if mid_price is not None else fallback_reference
        if reference == target_price:
            return mid_price

        side = "sell" if reference > target_price else "buy"
        order = Order(side, target_price, config.STRESS_TEST_ANCHOR_SIZE, timestamp=tick)
        trades = book.process_order(order)
        apply_bot_fills(trades, bot)
        self.order_id = order.id

        return book.get_mid_price()
```

This is the mechanism that actually forces the crash to happen, tick by
tick. Broken down:

- **Cancel-then-replace, every tick.** The *first* version of this class
  placed a fresh order each tick without cancelling the previous one. Since
  each `Order()` gets a new unique `id`, any unfilled remainder from a prior
  tick just sat there forever, and multiple ticks' worth of leftovers piled
  up into a growing wall of resting orders at old target prices. When the
  price direction ever flipped (see below), a later correction would sweep
  through that *entire accumulated wall* in one shot — this is what caused
  bot inventory to explode into the hundreds or low thousands during
  testing. Cancelling the previous anchor order first means there's only
  ever one of these resting at a time.

- **One order, both sides.** A single limit order priced exactly at
  `target_price` does double duty: as an aggressive sell, it sweeps through
  any resting bids still priced *above* target (pulling the bid side down),
  and whatever quantity is left over after that rests as the new best ask
  — pulling that side down too, in the same operation. The very first
  version of this only ever sent aggressive sell *market* orders
  (`price=-inf`) trying to force the mid price down by brute-force
  consuming bids — but since sells only ever match against bids, the ask
  side was left completely untouched at its old, higher level. To move the
  *average* of the two down to the target, that meant crushing the bid side
  to absurd, unrealistic depths. Anchoring a limit order exactly at the
  target price fixes this by moving both sides together.

- **Bidirectional correction.** `side = "sell" if reference > target_price else "buy"` —
  normally the market is above target and this sells to push it down. But
  the bot's own reservation-price formula also moves the market (see
  `bot.py.md`), and if the bot's own inventory-driven quoting pushes the
  price *below* the tick's target before the anchor runs, a plain one-way
  "always sell" anchor could never pull it back — it would just keep
  drifting further off schedule. Comparing `reference` to `target_price`
  and choosing the opposite direction when needed keeps the crash tracking
  its intended trajectory instead of overshooting.

- **`fallback_reference` parameter.** If the book is currently one-sided
  (`mid_price is None`), there's no live number to compare against target —
  this falls back to a reference the caller already knows is sane (the
  stress test always passes the current tick's own `target_price` as this
  fallback), rather than doing nothing and leaving the book stuck.

```python
def run_stress_test() -> None:
    book = OrderBook()
    noise = NoiseTraderSimulator(book)
    noise.seed_book(config.STRESS_TEST_START_PRICE)

    bot = MarketMakerBot(gamma=config.GAMMA, kappa=config.KAPPA)
    logger = RunLogger()
    anchor = CrashAnchor()
```

Wires up a fresh, independent set of objects for this run — same pattern as
`main.run_standard`, just seeded at `STRESS_TEST_START_PRICE` ($100)
instead of the default starting price (they happen to be equal, but this
keeps the stress test's own constants self-contained).

```python
    with Dashboard(title="STRESS TEST - Simulated Crash ($100 -> $80)") as dashboard:
        for tick in range(config.STRESS_TEST_TICKS):
            progress = (tick + 1) / config.STRESS_TEST_TICKS
            target_price = config.STRESS_TEST_START_PRICE + (config.STRESS_TEST_END_PRICE - config.STRESS_TEST_START_PRICE) * progress

            run_tick(book, noise, bot, logger, tick_index=tick, reference_price_override=target_price)
            mid_price = anchor.apply(book, bot, target_price, tick, fallback_reference=target_price)

            dashboard.update(tick, book, bot, mid_price)
            time.sleep(config.TICK_INTERVAL_MS / 1000)
```

`progress` goes from `1/150` up to `150/150` (i.e. reaches exactly 1.0 on
the final tick), giving `target_price` a straight linear interpolation from
$100 to $80. Each tick:

1. `run_tick(..., reference_price_override=target_price)` runs the normal
   noise-trader/bot-requote sequence from `simulator.py`, but with the
   bot and noise traders quoting around this tick's *known* target price
   rather than the book's organically-observed mid. This was the key fix
   that made the crash reliable: earlier versions let the bot and noise
   traders fall back to a *stale* last-known price whenever the book went
   one-sided, which could drift arbitrarily far from where the crash
   schedule actually wanted the market to be, and the anchor alone couldn't
   always close that gap without extreme measures.
2. `anchor.apply(...)` then does the actual forcing of the book toward
   `target_price`, as described above.
3. The dashboard is updated and the loop sleeps for one tick interval,
   exactly like the standard run.

```python
    logger.write_csv()
    generate_performance_chart()
```

Same as `main.run_standard` — write the full tick log and render the
before/after chart once the loop (all 150 ticks) finishes.
