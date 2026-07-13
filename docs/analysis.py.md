# `analysis.py`

## What it does

Two responsibilities: `RunLogger` buffers every tick's state in memory
during a run and writes it out to `output/simulation_log.csv` at the end,
and `generate_performance_chart()` reads that CSV back and renders the
two-panel Inventory-vs-Time / P&L-vs-Time PNG.

## Line by line

```python
FIELDNAMES = ["tick", "mid_price", "bot_bid", "bot_ask", "inventory", "pnl"]
```

The CSV's column order, defined once and reused by both the writer
(`csv.DictWriter`) and implicitly expected by the reader
(`generate_performance_chart`'s `csv.DictReader`).

```python
class RunLogger:
    def __init__(self, csv_path: str = config.CSV_LOG_PATH):
        self.csv_path = csv_path
        self._rows: list[dict] = []
```

Just an in-memory list of row dicts, built up over the run and only
touched by disk I/O once, at the very end (`write_csv`) — there's no reason
to reopen and append to the file every tick when the whole simulation only
runs for a few hundred ticks total.

```python
    def log_tick(self, tick: int, mid_price: float | None, bot) -> None:
        pnl = bot.total_pnl(mid_price) if mid_price is not None else bot.pnl
        self._rows.append(
            {
                "tick": tick,
                "mid_price": mid_price if mid_price is not None else "",
                "bot_bid": bot.last_bid if bot.last_bid is not None else "",
                "bot_ask": bot.last_ask if bot.last_ask is not None else "",
                "inventory": bot.inventory,
                "pnl": pnl,
            }
        )
```

Called once per tick from `simulator.run_tick`. `pnl` is always
mark-to-market (`bot.total_pnl`) when a mid price is available — the same
number the dashboard shows — but falls back to raw realized cash
(`bot.pnl`) on the rare tick where the book is one-sided and there's no
mid price to mark against. Every field that might legitimately be missing
(`mid_price`, `bot_bid`, `bot_ask`) is written as an empty string rather
than `None`, since `csv.DictWriter` would otherwise write the literal text
`"None"` into the file.

```python
    def write_csv(self) -> None:
        os.makedirs(os.path.dirname(self.csv_path), exist_ok=True)
        with open(self.csv_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
            writer.writerows(self._rows)
```

`os.makedirs(..., exist_ok=True)` creates the `output/` directory if it
doesn't exist yet (so a fresh checkout doesn't need it pre-created).
`newline=""` on `open()` is required by the `csv` module on Windows —
without it, the csv writer's own line-ending handling fights with Python's
universal-newline translation and you get blank rows every other line.

```python
def generate_performance_chart(csv_path: str = config.CSV_LOG_PATH, chart_path: str = config.CHART_PATH) -> None:
    ticks, inventory, pnl = [], [], []

    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ticks.append(int(row["tick"]))
            inventory.append(int(row["inventory"]))
            pnl.append(float(row["pnl"]))
```

Reads the CSV back in as three parallel lists. Note it doesn't read
`mid_price`/`bot_bid`/`bot_ask` at all — the chart only needs `tick`,
`inventory`, and `pnl`, and both of those are always present (never the
empty-string case), so there's no need to handle missing values here.

```python
    fig, (ax_inventory, ax_pnl) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    ax_inventory.plot(ticks, inventory, color="tab:blue")
    ax_inventory.axhline(0, color="gray", linewidth=0.8, linestyle="--")
    ax_inventory.set_ylabel("Inventory (shares)")
    ax_inventory.set_title("Inventory vs. Time")

    ax_pnl.plot(ticks, pnl, color="tab:green")
    ax_pnl.axhline(0, color="gray", linewidth=0.8, linestyle="--")
    ax_pnl.set_ylabel("P&L ($)")
    ax_pnl.set_xlabel("Tick")
    ax_pnl.set_title("P&L vs. Time")
```

Two stacked subplots sharing the same x-axis (`sharex=True` — ticks line up
vertically between the two panels), exactly the two charts the design doc
asks for. The dashed gray line at `y=0` on both makes it easy to see at a
glance when inventory flips long/short or P&L goes negative.

```python
    fig.tight_layout()
    os.makedirs(os.path.dirname(chart_path), exist_ok=True)
    fig.savefig(chart_path)
    plt.close(fig)
```

`tight_layout()` avoids axis labels/titles overlapping between the two
panels. `plt.close(fig)` releases the figure from matplotlib's internal
state after saving — without it, repeated runs within the same Python
process (e.g. in a test) would leak figure objects in memory.
