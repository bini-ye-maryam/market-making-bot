# Interview Prep: Limit Order Book Simulator & Avellaneda-Stoikov Market Making Bot

## 1. The 30-Second Pitch

"I built a simulated stock exchange from scratch in Python — an order book
that randomly generated 'noise traders' trade against — and then wrote a
market making bot that quotes buy/sell prices into it using the
**Avellaneda-Stoikov model**, an options/market-making formula from
quantitative finance that adjusts your quotes based on your own risk
(inventory) instead of just the raw market price. I proved it works by
running a simulated crash — price drops from $100 to $80 — and showing the
bot automatically defends itself: it skews its quotes to shed risk instead
of blindly accumulating a losing position."

---

## 2. The Problem This Solves

A market maker's job is to always be willing to buy *and* sell, profiting
from the small gap (the spread) between its buy price and its sell price.
The danger: if it keeps buying while the price falls, it ends up holding a
large position that's now worth less — that's **inventory risk**.

A naive bot just quotes a fixed spread around the market price and ignores
this. The Avellaneda-Stoikov model instead says: *shift your quotes based
on how much inventory you're already holding.* If you're long (bought too
much), quote lower — you become eager to sell and reluctant to buy more. If
you're short, do the opposite. This is the entire point of the project:
proving that a formula-driven bot manages risk better than a naive one
would.

---

## 3. Architecture, in One Picture

``` config.py  ──────────────►  every other file reads its constants from here

orderbook.py  (the exchange)
   ▲
   │  noise trades              bot's bid/ask
   │
simulator.py  (noise traders + the shared per-tick loop)
   │
   ▼
bot.py  (Avellaneda-Stoikov math + inventory/P&L)
   │
   ├──► dashboard.py   (live terminal UI, every tick)
   └──► analysis.py    (CSV log + chart, at the end)

stress_test.py  (a special run: forces a $100 → $80 crash)
main.py         (the entry point that wires it all together)
```

Everything flows through one function, `simulator.run_tick()`: generate
some noise trades → let them fill the bot's resting orders → have the bot
recompute its formulas and requote → log the result. Both the normal run
and the crash scenario call this same function every tick — the crash test
just also forces the price down and feeds the bot a target price to react
to.

---

## 4. File-by-File

### `config.py` — the control panel

**What it is:** every tunable number in the whole project, in one place —
nothing is hardcoded elsewhere. Risk aversion (`γ`), the liquidity constant
(`κ`), how many ticks of history volatility is estimated from, tick speed,
noise trader aggressiveness, the crash's start/end price, output paths.

**Why an interviewer cares:** this is a deliberate design choice — it means
you can look someone in the eye and say "if you want to see the bot behave
more conservatively, change one number, right here" — nothing is buried
inside logic. It also shows two constants (`SIGMA_FLOOR`/`SIGMA_CEILING`)
that *aren't* in the original textbook formula — good bridge into the
"what problems did you run into" conversation (section 6 below).

---

### `orderbook.py` — the exchange itself

**What it is:** the matching engine. Keeps two sorted lists — bids
(highest price first) and asks (lowest price first) — and matches incoming
orders against them by **price-time priority**: best price wins, ties go to
whoever arrived first.

**Key pieces:**
- `Order` — one buy or sell request (side, price, quantity, timestamp, a
  unique auto-assigned id).
- `Trade` — the record of one execution.
- `OrderBook.process_order()` — the core matching loop: does this order
  cross the best price on the other side? If so, execute (possibly against
  *multiple* price levels in one call — a big enough order "sweeps" the
  book), and rest whatever's left over.
- `cancel_order`, `get_mid_price`, `get_top_n` — supporting queries used
  everywhere else.

**Why an interviewer cares:** this file has **zero randomness and zero bot
logic** — pure mechanics, independently testable. That's a real software
engineering principle (separation of concerns) applied deliberately, and
it's why it was built and unit-tested (`test_orderbook.py`) *first*, before
anything else depended on it.

---

### `simulator.py` — the market's "noise"

**What it is:** two things bundled together —

1. `NoiseTraderSimulator`: generates random trading activity every tick (a
   coin flip on buy/sell, a coin flip on limit-vs-market order) so the
   order book behaves like a real, messy market instead of sitting empty.
   It also estimates **volatility (σ)** from how much the mid price has
   been moving recently — that's the `σ` term the bot's formulas need.
2. `run_tick()`: the shared per-tick sequence used by *both* the normal run
   and the crash test — noise trades happen, any that filled the bot's
   resting orders update its state, the bot recalculates and re-quotes,
   the tick gets logged.

**Why an interviewer cares:** `run_tick()` being shared between two very
different modes (normal simulation vs. hardcoded crash) instead of copied
and duplicated is a "don't repeat yourself" call worth mentioning if asked
about code organization.

---

### `bot.py` — the actual Avellaneda-Stoikov bot

**What it is:** the star of the project. Implements the three formulas
exactly as specified (steady-state / no-time-horizon variant — deliberately
*not* the more complex finite-horizon version):

- **Reservation price**: `r = s - (q · γ · σ²)` — the bot's personal
  "fair value," skewed away from the market mid price based on its own
  inventory (`q`).
- **Optimal spread**: `δa + δb = γσ² + (2/γ)·ln(1 + γ/κ)` — how wide to
  quote, based on risk aversion, volatility, and market liquidity.
- **Final quotes**: bid = `r - spread/2`, ask = `r + spread/2`.

**Key pieces:**
- `refresh_orders()` — every tick: cancel last tick's quotes, compute new
  ones, place them.
- `update_state_on_fill()` — the only place inventory/P&L actually change,
  triggered whenever one of the bot's own resting orders gets hit.
- `total_pnl()` — **mark-to-market** P&L (realized cash + the value of
  whatever inventory it's still holding) rather than just cash — this is
  the number that actually proves the bot is protected, not just that it
  traded.

**Why an interviewer cares:** this is where you demonstrate you understand
*why* the formula works, not just that you typed it in. Be ready to explain
in your own words: "if I'm holding a lot of inventory, `q` is large and
positive, so `q·γ·σ²` is a bigger number subtracted from the mid price —
that pulls my reservation price down, which pulls both my bid and ask down,
making me quote a cheaper sale price (more likely to sell and offload risk)
and a cheaper buy price (less attractive to noise traders, so I'm less
likely to buy even more)."

---

### `dashboard.py` — the live terminal UI

**What it is:** a `rich`-library-powered live-updating terminal screen — a
stats panel (mid price, spread, reservation price, bot's bid/ask,
inventory, P&L, color-coded green/red) plus a 10-bid/10-ask order book
table, redrawn in place every tick (no scrolling spam).

**Why an interviewer cares:** shows attention to presentation — the spec
explicitly asked for something that "looks like a professional trading
terminal, not debug print statements," and this is the payoff. Good to
have it actually open and running when you talk about the project.

---

### `stress_test.py` — the crash scenario

**What it is:** the whole point of the project's "proof." Forces the mid
price from $100 down to $80 over 150 ticks while the bot keeps quoting
live, so you can watch its reservation price skew and its inventory get
defended in real time.

**Key piece — `CrashAnchor`:** each tick, places one aggressive limit order
priced exactly at that tick's target price. This single order does double
duty: it sweeps away any resting orders on the wrong side of the target
(pushing the market toward it), and whatever's left rests as the new best
quote on its own side — so *both* sides of the book move toward the target
together, instead of the price only getting pushed down on one side while
the other stays stuck.

**Why an interviewer cares:** this file's design went through several
iterations before landing here, and *that story* (section 6) is one of the
best things you can talk about — it shows real debugging, not just writing
code that happens to run once.

---

### `analysis.py` — proving it worked

**What it is:** two things —

1. `RunLogger` — a simple notebook that records every tick's state (mid
   price, bot bid/ask, inventory, P&L) in memory, then writes it all out to
   `output/simulation_log.csv` once the run finishes.
2. `generate_performance_chart()` — reads that CSV back and renders a
   two-panel chart with `matplotlib`: Inventory vs. Time on top, P&L vs.
   Time below, saved to `output/performance_chart.png`.

**Why an interviewer cares:** this is your evidence. The chart from a
stress-test run is the single image that proves the entire thesis of the
project — inventory stays bounded and P&L stays positive/recovers *through*
a 20% crash, instead of spiraling. Have this chart ready to show.

---

### `main.py` — the entry point

**What it is:** wires everything above together and runs the tick loop.
`python main.py` runs the normal simulation (`--ticks N` to control how
long); `python main.py --stress` runs the crash scenario instead.

**Why an interviewer cares:** it's intentionally thin — just
construction-and-orchestration, no business logic of its own. That's
deliberate: all the actual behavior lives in the modules it wires
together, which keeps each one independently testable and understandable.

---

### `test_orderbook.py` / `test_bot.py` — verification, not an afterthought

**What they are:** standalone, dependency-free test scripts (no pytest
needed) written *during* the build, not after — per the project's build
order, each module was tested in isolation before the next one was wired
in. `test_orderbook.py` checks the matching engine's sorting/fills/sweeps
with hardcoded orders and `assert` statements. `test_bot.py` checks the
formulas' sign/behavior directly, then runs a real 200-tick simulation to
catch integration bugs.

**Why an interviewer cares:** this shows engineering discipline — build a
piece, prove it's correct in isolation, *then* build on top of it, rather
than writing everything at once and hoping it works.

---

## 5. The Math, Explained Simply (Say This Out Loud)

- **`s`** = the market's mid price right now.
- **`q`** = how much the bot is currently holding (positive = long,
  negative = short, zero = flat).
- **`γ` (gamma)** = how risk-averse the bot is. Higher = reacts more
  aggressively to inventory, and quotes a wider spread overall.
- **`σ` (sigma)** = how volatile the market currently is, measured from
  recent price swings. Higher volatility = wider spread (more uncertainty
  = demand more compensation to take on risk).
- **`κ` (kappa)** = how liquid/deep the order book is. A deeper book lets
  the bot quote a tighter spread and still expect to get filled.

**Reservation price** `r = s - q·γ·σ²`: your personal fair value, pulled
away from the market price by how much risk you're already carrying.

**Spread** `γσ² + (2/γ)·ln(1 + γ/κ)`: how wide to quote around that
reservation price — wider when volatile, tighter when liquid.

If asked "why this model and not a simpler one" — this is a well-known,
published model (Avellaneda & Stoikov, 2008) specifically because it gives
a *closed-form, explainable* answer to "how should inventory change my
quotes," rather than requiring a black-box or reinforcement-learning
approach.

---

## 6. Real Engineering Problems Found and Fixed (Great Interview Material)

These weren't in the original spec — they came up during testing, and
they're honestly the most interview-worthy part of the project, because
they show debugging and reasoning, not just following instructions.

1. **Market orders resting at an infinite price.** A market order is
   simulated as a buy/sell priced at `+∞`/`-∞` so it always crosses. But if
   it *didn't* find enough liquidity to fully fill, the leftover was
   resting in the book at that infinite price — corrupting the next trade
   that matched against it. **Fix:** market orders that don't fully fill
   just drop the remainder instead of resting it.

2. **The book could permanently freeze one-sided.** If one side of the
   book (say, all bids) ran dry, the mid price became undefined — and
   without a mid price, both the noise traders *and* the bot had no
   reference point to quote around, so nothing could ever reseed that
   side. Total deadlock. **Fix:** fall back to the last known price so
   quoting never stops — the bot's own fresh orders are exactly what
   reseeds the missing side.

3. **A volatility feedback loop that could spiral to `OverflowError`.**
   Volatility (`σ`) was estimated from the book's own recent mid-price
   history — but the bot's reservation-price formula is *also* what moves
   that mid price (since the bot is usually the tightest quote in the
   book). So: a volatility spike → bigger price shift → even bigger
   volatility next tick → runaway. **Fix:** added a σ ceiling — a
   real-world volatility estimator would need the same kind of sane bound
   in any live system.

4. **The stress test's crash mechanism didn't actually reach $80
   reliably.** First attempt only pushed the *bid* side down (aggressive
   sells only match against bids), leaving asks stuck high — so the
   *average* (mid price) barely moved without absurd sell volume, and the
   bot's inventory ballooned into the thousands. **Fix:** one limit order
   per tick, priced exactly at that tick's target, that pulls *both* sides
   toward it — plus cancelling the previous tick's leftover order first so
   unfilled remainders don't pile into a "phantom wall" that a later
   correction sweeps through all at once.

**The one-sentence version for an interview:** "The formulas themselves
were the easy part — the interesting engineering was making sure the
simulation stayed numerically stable and didn't create feedback loops
between the bot's own actions and the 'market' it was reacting to."

---

## 7. Likely Interview Questions

- **"Walk me through what happens in a single tick."** → Use the
  `run_tick()` sequence from section 3: noise trades → bot fills →
  bot requotes → log.
- **"Why mark-to-market P&L instead of just realized P&L?"** → Realized
  cash P&L looks terrible while holding a position, even a valuable one —
  it only counts money that's changed hands. Mark-to-market is the real
  economic picture.
- **"What would you change with more time?"** → Reasonable answers:
  configurable inventory limits (a hard cap the bot refuses to cross),
  multiple bots competing, a more realistic noise-trader model driven by a
  genuine external price process rather than the book's own mid.
- **"Why no database / web framework?"** → Deliberate scope: this is a
  from-scratch build specifically so every mechanic is transparent and
  explainable line-by-line, not hidden behind a framework.
