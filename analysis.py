"""CSV logging of tick history + post-run performance chart generation."""

import csv
import os

import matplotlib.pyplot as plt

import config

FIELDNAMES = ["tick", "mid_price", "bot_bid", "bot_ask", "inventory", "pnl"]


class RunLogger:
    def __init__(self, csv_path: str = config.CSV_LOG_PATH):
        self.csv_path = csv_path
        self._rows: list[dict] = []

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

    def write_csv(self) -> None:
        os.makedirs(os.path.dirname(self.csv_path), exist_ok=True)
        with open(self.csv_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
            writer.writerows(self._rows)


def generate_performance_chart(csv_path: str = config.CSV_LOG_PATH, chart_path: str = config.CHART_PATH) -> None:
    ticks, inventory, pnl = [], [], []

    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ticks.append(int(row["tick"]))
            inventory.append(int(row["inventory"]))
            pnl.append(float(row["pnl"]))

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

    fig.tight_layout()
    os.makedirs(os.path.dirname(chart_path), exist_ok=True)
    fig.savefig(chart_path)
    plt.close(fig)
