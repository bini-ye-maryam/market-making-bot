# Limit Order Book Simulator & Avellaneda-Stoikov Market Making Bot

A from-scratch, CLI-based simulated exchange populated by randomly generated
"noise traders," plus a market making bot that quotes bid/ask prices into
that exchange using the **Avellaneda-Stoikov model** to manage inventory
risk. The project culminates in a stress test (simulated market crash from
$100 → $80) and a CSV/chart report proving the bot's risk-management math
actually works.

No web server, no GUI framework, no database — the interface is a live,
in-place-updating terminal dashboard.

---

## 1. Quick Start

### Requirements

- Python 3.11+
- Dependencies: `rich` (dashboard), `matplotlib` (charts)

### Install

```bash
pip install -r requirements.txt
```

### Run the standard simulation

Runs the order book + noise traders + Avellaneda-Stoikov bot live, with the
dashboard updating every tick (500ms by default, configurable via
`TICK_INTERVAL_MS` in `config.py`).

```bash
python main.py
```

Optional flags:

```bash
python main.py --ticks 500     # run a different number of ticks (default 300)
```

Press `Ctrl+C` to stop early. Either way, when the run ends it writes:

- `output/simulation_log.csv` — full tick-by-tick history
- `output/performance_chart.png` — Inventory vs. Time and P&L vs. Time charts

### Run the crash stress test

Runs the hardcoded scenario that drives the mid price from $100 down to $80
over 150 ticks, so you can watch the bot's reservation price skew and its
inventory get defended live on the dashboard.

```bash
python main.py --stress
```

This also produces `output/simulation_log.csv` and
`output/performance_chart.png` for that run.

### Run the isolated module tests

Each core module has a standalone, dependency-free test script (no
pytest needed — just run them):

```bash
python test_orderbook.py   # matching engine: sorting, fills, sweeps, cancels
python test_bot.py         # AS formulas + a 200-tick simulation sanity check
```

---

## 2. What the System Does

1. A **limit order book** (`orderbook.py`) matches buy/sell orders by
   price-time priority — pure mechanics, no randomness, no bot logic.
2. **Noise traders** (`simulator.py`) submit random limit and market orders
   every tick, so the book behaves like a real, messy, liquid market.
3. A **market making bot** (`bot.py`) continuously quotes a bid and an ask
   into that book. Instead of a fixed spread, it uses the Avellaneda-Stoikov
   model to widen its spread and skew its quotes based on its own inventory
   and the market's estimated volatility — so it defends itself
   automatically when it starts accumulating too much risk in one direction.
4. A **live dashboard** (`dashboard.py`) shows the top 10 bids/asks plus the
   bot's mid price, spread, reservation price, inventory, and P&L, updating
   in place every tick.
5. A **stress test** (`stress_test.py`) forces a $100 → $80 crash so you can
   watch the bot's reservation price skew downward as it's forced long, and
   watch it recover.
6. **Analysis** (`analysis.py`) logs every tick to CSV and renders a
   before/after chart proving the bot kept inventory bounded and P&L
   protected through the crash.

---

## 3. The Math (Avellaneda-Stoikov, steady-state variant)

Implemented exactly as specified, in `bot.py`, with no substitutions:

**Reservation price** — skews the bot's fair-value estimate away from the
market mid based on its own inventory:

```text
r = s - (q * γ * σ²)
```

**Optimal spread** — widens as risk aversion, volatility, or the book's
liquidity gets worse:

```
δa + δb = γσ² + (2/γ) * ln(1 + γ/κ)
```

**Final quotes:**

```
bot_bid = r - (δa + δb) / 2
bot_ask = r + (δa + δb) / 2
```

Where `s` = mid price, `q` = bot's inventory, `γ` = risk aversion, `σ` =
estimated volatility, `κ` = liquidity/depth constant. All of these are
configurable in `config.py`.

---

## 4. Architecture / Module Breakdown

Every file below has a companion line-by-line explainer in `docs/`, named
`<filename>.md` — e.g. the full breakdown of `main.py` lives in
[`docs/main.py.md`](docs/main.py.md). Start there if you want to understand
*why* a specific line of code is written the way it is, not just what the
module does at a glance.

| File | Responsibility |
|---|---|
| `orderbook.py` | `Order`, `Trade` dataclasses + `OrderBook` matching engine. Sorted bid/ask insertion, price-time priority matching, partial fills, multi-level sweeps, cancellation, mid price, top-N. Zero randomness, zero bot logic — pure and independently testable. |
| `simulator.py` | `NoiseTraderSimulator`: seeds the book, generates random noise trades each tick (50% limit near mid, 50% market order), estimates volatility (σ) from recent mid-price history. Also owns `run_tick()`, the shared per-tick sequencing (noise → bot fills → bot requote → logging) used by both the standard run and the stress test. |
| `bot.py` | `MarketMakerBot`: implements the exact AS formulas, tracks inventory/cash P&L, and `refresh_orders()` cancels its previous quotes and places fresh ones every tick. `total_pnl()` returns mark-to-market P&L (cash + inventory × mid price) — the number that actually reflects whether the bot is being protected during a crash. |
| `dashboard.py` | `Dashboard`: a `rich.live.Live`-backed renderer — a stats panel (mid price, spread, reservation price, bot bid/ask, inventory, P&L) plus a 10-bid/10-ask book table, colour-coded green/red. |
| `stress_test.py` | The hardcoded crash scenario. `CrashAnchor` drags both sides of the book toward a linearly-interpolated $100→$80 target every tick, and feeds that same target to the bot/noise traders as their reference price for the tick, so the whole system tracks the crash schedule reliably instead of drifting. |
| `analysis.py` | `RunLogger` (buffers and writes `simulation_log.csv`) and `generate_performance_chart()` (reads the CSV back and renders the two-panel PNG). |
| `config.py` | Every tunable constant in one place: AS parameters, tick timing, noise trader behavior, book seeding, bot order size, stress test schedule, output paths. |
| `main.py` | Entry point. Wires everything together and runs the tick loop for either mode (`--stress` or standard, `--ticks N`). |
| `test_orderbook.py`, `test_bot.py` | Standalone manual test scripts (no framework) used to verify each module in isolation before wiring it into the next, per the intended build order. |

### Per-tick sequence (`simulator.run_tick`)

1. Noise traders generate 0–3 random orders and they're matched into the book.
2. Any of those trades that hit the bot's still-resting bid/ask update its
   inventory and P&L.
3. The bot recalculates `r` and the spread from the current mid price and
   volatility, cancels its old bid/ask, and places new ones.
4. Any immediate fills from placing those new quotes are applied too.
5. The tick's state (mid price, bot bid/ask, inventory, P&L) is logged.

---

## 5. Design Decisions Worth Knowing About

A few things came up during build/testing that aren't in the original spec
but were necessary for a stable simulation — useful to know if you're
tuning `config.py` or extending the system:

- **σ floor and ceiling** (`SIGMA_FLOOR` / `SIGMA_CEILING`): volatility is
  estimated from the book's own recent mid-price history. Because the bot's
  own reservation-price formula also moves that mid price, an unbounded σ
  estimate can feed back into itself and run away. The floor prevents a
  degenerate zero-spread in a flat market; the ceiling caps how much a
  single tick's inventory skew can move the price, keeping the loop stable.
- **Market orders don't rest in the book.** A market order that can't fully
  fill (no more liquidity on the other side) has its remainder discarded,
  not inserted at its sentinel price — otherwise it would sit in the book
  forever at an absurd price and corrupt the next trade.
- **Last-known-price fallback.** If the book is ever momentarily one-sided,
  both the noise traders and the bot fall back to the last observed mid
  price to keep quoting, rather than going dark — a real market maker
  doesn't stop quoting just because its own venue has a temporary gap, and
  it's the bot's own fresh quotes that reseed the missing side.
- **The stress test anchors to its own schedule.** Rather than relying on
  organic order flow to hit the $100→$80 target, `CrashAnchor` places one
  aggressive limit order per tick at that tick's target price (sweeping
  whichever side needs it, cancelling the previous tick's leftover first so
  it can't pile into a phantom wall), and feeds that same target price to
  the bot and noise traders as their quoting reference for the tick. This
  is what makes the crash **reliably** land within a few cents of $80 every
  run, as required by the project's definition of done.

---

## 6. Output

After any run:

```
output/
├── simulation_log.csv     # tick, mid_price, bot_bid, bot_ask, inventory, pnl
└── performance_chart.png  # Inventory vs. Time + P&L vs. Time
```

`pnl` in the CSV is **mark-to-market** total P&L (realized cash plus the
value of current inventory at that tick's mid price) — the number that
actually shows whether the bot's risk management is working, not just its
realized trades.
