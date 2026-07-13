"""rich-based live CLI dashboard: stats panel + 10 bids / 10 asks."""

from rich.console import Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from bot import MarketMakerBot
from orderbook import OrderBook


def _stats_panel(tick: int, mid_price: float | None, bot: MarketMakerBot, title: str) -> Panel:
    if mid_price is None:
        body = Text("waiting for order book liquidity on both sides...", style="yellow")
        return Panel(body, title=f"{title} - tick {tick}", border_style="cyan")

    spread = None
    if bot.last_bid is not None and bot.last_ask is not None:
        spread = bot.last_ask - bot.last_bid

    pnl = bot.total_pnl(mid_price)
    pnl_style = "green" if pnl >= 0 else "red"
    inv_style = "green" if bot.inventory > 0 else ("red" if bot.inventory < 0 else "white")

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
