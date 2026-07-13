# `dashboard.py`

## What it does

Renders the live, in-place-updating terminal UI using the `rich` library:
a stats panel (mid price, spread, reservation price, bot's bid/ask,
inventory, P&L) above a 10-bid/10-ask order book table. Both `main.py` and
`stress_test.py` create one `Dashboard` and call `.update()` on it every
tick.

## Line by line

```python
def _stats_panel(tick: int, mid_price: float | None, bot: MarketMakerBot, title: str) -> Panel:
    if mid_price is None:
        body = Text("waiting for order book liquidity on both sides...", style="yellow")
        return Panel(body, title=f"{title} - tick {tick}", border_style="cyan")
```

If the book happens to be one-sided this tick (rare, but possible for a
tick or two), show a plain message instead of trying to format numbers that
don't exist yet.

```python
    spread = None
    if bot.last_bid is not None and bot.last_ask is not None:
        spread = bot.last_ask - bot.last_bid

    pnl = bot.total_pnl(mid_price)
    pnl_style = "green" if pnl >= 0 else "red"
    inv_style = "green" if bot.inventory > 0 else ("red" if bot.inventory < 0 else "white")
```

Computes the spread from the bot's own last quotes (not from the book's
best bid/ask — this is specifically *the bot's* spread, per the design
doc). `pnl` is always the mark-to-market total (`bot.total_pnl`, from
`bot.py`), not just realized cash. Colors: green P&L when non-negative,
red otherwise; green inventory when long, red when short, plain white when
flat.

```python
    lines = Text()
    lines.append(f"Mid Price:  ${mid_price:8.2f}\n")
    lines.append(f"Spread:     ${spread:8.2f}\n" if spread is not None else "Spread:          n/a\n")
    lines.append(
        f"Reservation:${bot.last_reservation_price:8.2f}\n" if bot.last_reservation_price is not None else "Reservation:     n/a\n"
    )
    lines.append(f"Bot Bid:    ${bot.last_bid:8.2f}\n" if bot.last_bid is not None else "Bot Bid:         n/a\n")
    lines.append(f"Bot Ask:    ${bot.last_ask:8.2f}\n" if bot.last_ask is not None else "Bot Ask:         n/a\n")
    lines.append("Inventory:  ")
    lines.append(f"{bot.inventory:8d}\n", style=inv_style)
    lines.append("P&L:        ")
    lines.append(f"${pnl:8.2f}", style=pnl_style)

    return Panel(lines, title=f"{title} - tick {tick}", border_style="cyan")
```

Builds a single `rich.text.Text` object line by line (rather than one big
f-string) specifically so the inventory and P&L lines can each carry their
own color `style` while the rest of the panel stays plain — `Text.append`
lets you mix styled and unstyled runs in the same block. All the `None`
checks exist because early ticks (or a temporarily one-sided book) may not
have a reservation price or quotes yet. Wrapped in a bordered `Panel` with
the current tick number in the title.

```python
def _book_table(book: OrderBook, n: int = 10) -> Table:
    bids, asks = book.get_top_n(n)

    table = Table(title="Order Book (top 10)", show_lines=False)
    table.add_column("Bid Qty", justify="right", style="green")
    table.add_column("Bid Price", justify="right", style="green")
    table.add_column("Ask Price", justify="right", style="red")
    table.add_column("Ask Qty", justify="left", style="red")

    for i in range(n):
        bid_qty = f"{bids[i].quantity:g}" if i < len(bids) else ""
        bid_price = f"{bids[i].price:.2f}" if i < len(bids) else ""
        ask_price = f"{asks[i].price:.2f}" if i < len(asks) else ""
        ask_qty = f"{asks[i].quantity:g}" if i < len(asks) else ""
        table.add_row(bid_qty, bid_price, ask_price, ask_qty)

    return table
```

Four columns: bid quantity/price on the left (green), ask price/quantity on
the right (red) — bids and asks sit side by side as two "halves" of one
table, matching the design doc's "two columns side-by-side" spec. Since
`get_top_n` can return fewer than `n` orders on either side (e.g. early on,
or if one side is thin), each cell falls back to an empty string rather
than indexing out of range.

```python
class Dashboard:
    def __init__(self, title: str = "Market Making Bot"):
        self.title = title
        self.live = Live(refresh_per_second=12, screen=False)

    def __enter__(self) -> "Dashboard":
        self.live.__enter__()
        return self

    def __exit__(self, *exc_info) -> None:
        self.live.__exit__(*exc_info)

    def update(self, tick: int, book: OrderBook, bot: MarketMakerBot, mid_price: float | None) -> None:
        renderable = Group(_stats_panel(tick, mid_price, bot, self.title), _book_table(book))
        self.live.update(renderable)
```

A thin wrapper around `rich.live.Live`, used as a context manager:
`with Dashboard(...) as dashboard:` in `main.py`/`stress_test.py` starts the
live rendering region (`__enter__`) and cleanly restores the terminal when
the `with` block exits (`__exit__`), even if the loop is interrupted.
`screen=False` means it updates in place within the normal scrollback
rather than taking over the whole terminal screen. Each `.update()` call
rebuilds the panel and table fresh (both are cheap to construct) and hands
them to `Live` as a `Group` (rich's way of stacking multiple renderables
vertically) — `Live` then redraws only the changed region, avoiding the
scroll-spam a plain `print()` loop would produce.
