# `main.py`

## What it does

The entry point. Wires the order book, noise trader simulator, bot,
dashboard, and logger together and runs the standard (non-crash) tick loop.
Parses two command-line flags and dispatches to either this file's own
`run_standard()` or `stress_test.run_stress_test()`.

## Line by line

```python
def run_standard(ticks: int) -> None:
    book = OrderBook()
    noise = NoiseTraderSimulator(book)
    noise.seed_book()

    bot = MarketMakerBot(gamma=config.GAMMA, kappa=config.KAPPA)
    logger = RunLogger()
```

Constructs one fresh instance of everything for this run: an empty book,
a noise simulator wrapping it (then immediately `seed_book()`s it so
there's a real mid price from tick 0), a bot configured from
`config.GAMMA`/`config.KAPPA`, and a logger that will buffer this run's CSV
rows in memory.

```python
    with Dashboard(title="Market Making Bot") as dashboard:
        for tick in range(ticks):
            mid_price, _ = run_tick(book, noise, bot, logger, tick_index=tick)
            dashboard.update(tick, book, bot, mid_price)
            time.sleep(config.TICK_INTERVAL_MS / 1000)
```

The actual tick loop, guarded by the `Dashboard` context manager so the
terminal's live-rendering region is properly torn down even if the loop is
interrupted (e.g. `Ctrl+C`, which raises `KeyboardInterrupt` — note this
isn't caught here, so `logger.write_csv()` below only runs if the loop
completes all `ticks` iterations normally; interrupting early skips the
CSV/chart export).

Each iteration: `run_tick` (from `simulator.py`) does the entire per-tick
sequence — noise trading, bot fills, bot requoting, logging — and returns
the resulting mid price (the `_` throws away the returned `sigma`, which
`run_standard` doesn't need to display). The dashboard is redrawn with that
mid price, then the loop sleeps for one tick interval
(`config.TICK_INTERVAL_MS`, in milliseconds, divided by 1000 to get
seconds) before continuing — this is what makes it a "live," human-watchable
simulation rather than an instant batch run.

```python
    logger.write_csv()
    generate_performance_chart()
```

Once the loop finishes (all `ticks` ticks completed), write the buffered
log out to `output/simulation_log.csv` and render
`output/performance_chart.png` from it.

```python
def main() -> None:
    parser = argparse.ArgumentParser(description="Limit order book simulator + Avellaneda-Stoikov market maker")
    parser.add_argument("--ticks", type=int, default=300, help="number of ticks to run (standard mode)")
    parser.add_argument("--stress", action="store_true", help="run the crash stress-test scenario instead")
    args = parser.parse_args()

    if args.stress:
        run_stress_test()
    else:
        run_standard(args.ticks)
```

Standard-library `argparse` for two flags: `--ticks N` (defaults to 300,
only relevant in standard mode — the stress test always runs
`config.STRESS_TEST_TICKS` ticks regardless of this flag) and `--stress`, a
boolean switch (`action="store_true"` means its mere presence sets it
`True`, no value needed) that routes to the crash scenario instead. This is
why `python main.py --ticks 299` stopping after tick 299 isn't a bug —
`range(ticks)` produces exactly `ticks` iterations (0 through `ticks - 1`),
so it's just the loop reaching its configured length.

```python
if __name__ == "__main__":
    main()
```

Standard Python idiom: only calls `main()` when the file is run directly
(`python main.py`), not when it's imported — though nothing else in this
project imports `main.py`, since `stress_test.py` and `simulator.py` are
the ones other files depend on.
