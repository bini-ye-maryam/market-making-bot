"""Entry point: wires the order book, noise traders, bot, and dashboard
together and runs the tick loop."""

import argparse
import time

import config
from analysis import RunLogger, generate_performance_chart
from bot import MarketMakerBot
from dashboard import Dashboard
from orderbook import OrderBook
from simulator import NoiseTraderSimulator, run_tick
from stress_test import run_stress_test


def run_standard(ticks: int) -> None:
    book = OrderBook()
    noise = NoiseTraderSimulator(book)
    noise.seed_book()

    bot = MarketMakerBot(gamma=config.GAMMA, kappa=config.KAPPA)
    logger = RunLogger()

    with Dashboard(title="Market Making Bot") as dashboard:
        for tick in range(ticks):
            mid_price, _ = run_tick(book, noise, bot, logger, tick_index=tick)
            dashboard.update(tick, book, bot, mid_price)
            time.sleep(config.TICK_INTERVAL_MS / 1000)

    logger.write_csv()
    generate_performance_chart()


def main() -> None:
    parser = argparse.ArgumentParser(description="Limit order book simulator + Avellaneda-Stoikov market maker")
    parser.add_argument("--ticks", type=int, default=300, help="number of ticks to run (standard mode)")
    parser.add_argument("--stress", action="store_true", help="run the crash stress-test scenario instead")
    args = parser.parse_args()

    if args.stress:
        run_stress_test()
    else:
        run_standard(args.ticks)


if __name__ == "__main__":
    main()
