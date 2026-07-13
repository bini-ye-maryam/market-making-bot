Limit Order Book Simulator & Avellaneda-Stoikov Market Making Bot

Full Project Design & Build Specification


This document is the single source of truth for building this project. It is meant to be used as a prompt/reference for an AI coding assistant (Claude) to build the project from scratch, step by step, in order.




1. Project Summary

Build a CLI-based simulated electronic exchange (a Limit Order Book) populated by randomly generated "noise traders," and a Market Making Bot that quotes bid/ask prices into that exchange using the Avellaneda-Stoikov market making model to manage inventory risk. The project ends with a stress-test (simulated market crash) and a CSV/graph report proving the bot's risk-management math works.

There is no "dumb bot" baseline in this project. We are building the Avellaneda-Stoikov-driven bot only.

This is a terminal/CLI application. No web server, no GUI framework, no database. The "interface" is a clean, professional, live-updating terminal dashboard.


2. Core Concepts (for context, not to re-explain in code)


Limit Order Book (LOB): a ledger of resting buy orders (bids) and sell orders (asks), matched by price-time priority.
Market Making: simultaneously quoting a bid and an ask to earn the spread between them, providing liquidity.
Inventory Risk: the danger of accumulating too many shares (or too short a position) when the market moves hard in one direction.
Avellaneda-Stoikov Model: the mathematical framework used here to dynamically adjust the bot's quotes based on its own inventory, so it protects itself during volatile/crashing markets.



3. The Exact Math To Implement

This is the no-time-horizon (steady-state) variant of the Avellaneda-Stoikov model. Use these formulas exactly — do not substitute the finite-horizon (T - t) version.

Reservation Price:

r = s - (q * γ * σ²)


s = current mid-price of the market
q = bot's current inventory (positive = long, negative = short, 0 = flat)
γ (gamma) = risk aversion constant
σ (sigma) = volatility of the asset (estimated from recent price history)


Optimal Spread:

δa + δb = γ*σ² + (2/γ) * ln(1 + γ/κ)


κ (kappa) = order book liquidity/depth constant


Final Quotes:

bot_bid = r - (δa + δb) / 2
bot_ask = r + (δa + δb) / 2

These constants (γ, σ, κ) should be configurable (top of file or a config section), not hardcoded deep in logic, so they can be explained and tuned live if needed.


4. Libraries / Tech Stack

No heavyweight frameworks. This is a from-scratch build so every mechanic can be explained line-by-line (important for walking through this in an interview).

PurposeLibraryNotesLanguagePython 3.11+Matches every reference implementation in the space (Hummingbot, JAX-LOB, etc.)Order/Book data structuresStandard library (dataclasses, bisect or manual sorted insertion)No external dependency needed — keeps the matching engine transparentTerminal dashboardrichLive-refreshing tables, panels, color-coding. rich.live.Live handles in-place tick updates (no scroll spam)Randomness (noise traders)random (standard library)—CSV loggingcsv (standard library)—ChartsmatplotlibFinal Inventory vs. Time and P&L vs. Time plotsNumeric helpersnumpy (optional, light use)Volatility (σ) estimation from recent price ticks

Explicitly not used: Hummingbot, JAX-LOB, or any external trading framework — those are reference reading only, not dependencies.


5. File Structure

market_makeing_bot/
│
├── main.py            # Entry point — wires everything together, runs the tick loop
├── orderbook.py        # Order class + OrderBook class + matching engine
├── simulator.py         # Tick loop + noise trader generator
├── bot.py              # Avellaneda-Stoikov Market Making Bot
├── dashboard.py         # rich-based live CLI dashboard (10 bids / 10 asks + stats panel)
├── stress_test.py       # Crash scenario (forces price $100 → $80)
├── analysis.py          # CSV logging + matplotlib chart generation
├── config.py            # All tunable constants (γ, σ, κ, tick speed, etc.)
├── requirements.txt
└── output/
    ├── simulation_log.csv
    └── performance_chart.png


6. Module-by-Module Design

6.1 orderbook.py


Order — a dataclass: id, side ("buy"/"sell"), price, quantity, timestamp
OrderBook:

bids: list[Order] — always sorted highest price → lowest; ties broken by earliest timestamp
asks: list[Order] — always sorted lowest price → highest; ties broken by earliest timestamp
process_order(order) — the matching engine:

If incoming buy order's price ≥ best ask price → execute trade(s), reduce/remove matched ask(s)
If incoming sell order's price ≤ best bid price → execute trade(s), reduce/remove matched bid(s)
Any unfilled remainder gets inserted into the correct sorted position



cancel_order(order_id) — removes a resting order (used by the bot to refresh quotes)
get_mid_price() — returns (best_bid + best_ask) / 2
get_top_n(n=10) — returns top N bids and asks for the dashboard





This module has zero randomness and zero bot logic — pure mechanics, testable in isolation.

6.2 simulator.py


Clock / tick loop — ticks every ~100ms (configurable in config.py)
generate_noise_trade(current_mid_price):

50% chance: submit a limit order near current mid-price (small random offset)
50% chance: submit a market order (instant fill against best available price)



Each tick: generate 0–N noise trades, feed them into OrderBook.process_order()


6.3 bot.py


MarketMakerBot:

State: inventory (starts 0), pnl (starts 0), active_orders (list of order IDs)
calculate_reservation_price(mid_price, inventory, gamma, sigma) → implements r = s - (q*γ*σ²)
calculate_spread(gamma, sigma, kappa) → implements δa+δb = γσ² + (2/γ)ln(1+γ/κ)
generate_quotes() → returns (bot_bid, bot_ask) from r and the spread
refresh_orders(orderbook) → cancels old active_orders, places new bid/ask into the book, updates active_orders
update_state_on_fill(trade) → updates inventory and pnl whenever one of the bot's resting orders gets filled by a noise trader





6.4 dashboard.py


Built with rich.live.Live so the whole screen updates in place each tick (no scrolling log spam)
Layout:

Top panel: mid-price, spread, bot's reservation price, bot inventory, bot P&L — all in a clean bordered rich.Panel
Main table: two columns side-by-side, 10 bids (left, sorted) and 10 asks (right, sorted), color-coded (e.g. green bids, red asks)



Should look like a professional trading terminal, not debug print statements


6.5 stress_test.py


Hardcoded scenario: injects a burst of aggressive simulated sell orders over a set number of ticks, engineered to push the mid-price from $100 down to $80
Runs the Avellaneda-Stoikov bot through this scenario live (dashboard visible) so you can watch the reservation price skew and the bot defend its inventory in real time


6.6 analysis.py


On every tick during any run: log timestamp, mid_price, bot_bid, bot_ask, inventory, pnl to output/simulation_log.csv
After a run completes: read the CSV back with matplotlib and produce:

Inventory vs. Time line chart
P&L vs. Time line chart
Save combined chart to output/performance_chart.png





6.7 config.py

All tunables in one place so they're easy to explain/adjust:

pythonGAMMA = ...      # risk aversion
KAPPA = ...      # liquidity/depth constant
TICK_INTERVAL_MS = 100
SIGMA_WINDOW = ...  # how many recent ticks used to estimate volatility
STARTING_MID_PRICE = 100.00


7. Build Order (do these in sequence, testing each before moving on)


orderbook.py — build and manually test the Order/OrderBook classes and matching engine with a handful of hardcoded orders (no simulation, no bot yet). Confirm sorting and matching logic is correct.
simulator.py — add the tick loop and noise trader generator on top of the working order book. Confirm the book fills up and behaves realistically over many ticks (print raw state to confirm before styling it).
dashboard.py — wire the rich live dashboard to the running simulator (still no bot). Confirm 10 bids/10 asks render cleanly and update every tick without flicker/scroll.
bot.py — implement the Avellaneda-Stoikov bot and plug it into the loop. Watch it quote, get filled by noise traders, and track inventory/P&L live on the dashboard.
config.py — extract all constants used so far into this file if not already done.
stress_test.py — build the crash scenario and run the bot through it, watching the dashboard to confirm the reservation price skews correctly as inventory builds.
analysis.py — add CSV logging throughout, then build the post-run chart generation. Run the stress test end-to-end and confirm the exported charts show inventory being controlled and P&L being protected.



8. Definition of Done


 Order book correctly matches and sorts orders under price-time priority
 Simulator generates realistic noise trader activity every tick
 Dashboard displays 10 bids / 10 asks + live stats panel, professional-looking, no flicker
 Bot calculates r and spread using the exact formulas in Section 3, every tick
 Bot's inventory and P&L update correctly on every fill
 Stress test scenario reliably drives price from $100 → $80
 CSV log captures full tick-by-tick history of a run
 Final chart clearly shows Inventory vs. Time and P&L vs. Time, demonstrating the bot skewing its quotes to protect itself during the crash



9. Notes for the Build Assistant (Claude)


Do not introduce a "dumb"/naive bot — this project uses the Avellaneda-Stoikov bot exclusively.
Do not substitute the finite-horizon (T - t) version of the formulas — use the steady-state version in Section 3 exactly as written.
Keep constants centralized in config.py, not scattered through the codebase — this project will be explained verbally (interview context), so traceability matters more than cleverness.
Favor standard library over external dependencies except where explicitly listed in Section 4.
Build and verify each module in isolation before wiring it into the next (see Section 7) rather than writing everything at once.