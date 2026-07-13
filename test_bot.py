"""Manual sanity check: run the bot + noise traders for a bunch of ticks, no dashboard yet."""

import config
from bot import MarketMakerBot
from orderbook import OrderBook
from simulator import NoiseTraderSimulator, run_tick


def test_formulas():
    print("-- formula sanity --")
    bot = MarketMakerBot(gamma=0.1, kappa=1.5)

    # flat inventory -> reservation price should equal mid price
    r = bot.calculate_reservation_price(mid_price=100.0, inventory=0, gamma=0.1, sigma=0.5)
    assert r == 100.0, r

    # long inventory should skew reservation price DOWN (bot wants to sell)
    r_long = bot.calculate_reservation_price(mid_price=100.0, inventory=10, gamma=0.1, sigma=0.5)
    assert r_long < 100.0, r_long

    # short inventory should skew reservation price UP (bot wants to buy)
    r_short = bot.calculate_reservation_price(mid_price=100.0, inventory=-10, gamma=0.1, sigma=0.5)
    assert r_short > 100.0, r_short

    spread = bot.calculate_spread(gamma=0.1, sigma=0.5, kappa=1.5)
    assert spread > 0

    bid, ask = bot.generate_quotes(mid_price=100.0, sigma=0.5)
    assert bid < 100.0 < ask
    print(f"  r={r}, r_long={r_long:.4f}, r_short={r_short:.4f}, spread={spread:.4f}, bid={bid:.4f}, ask={ask:.4f}")
    print("OK\n")


def test_running_simulation():
    print("-- run 200 ticks, print state every 20 --")
    book = OrderBook()
    noise = NoiseTraderSimulator(book)
    noise.seed_book()
    bot = MarketMakerBot(gamma=config.GAMMA, kappa=config.KAPPA)

    for tick in range(200):
        mid_price, sigma = run_tick(book, noise, bot, logger=None, tick_index=tick)
        if tick % 20 == 0:
            if mid_price is None:
                print(f"  tick={tick:4d} book empty on one side (no mid price) inv={bot.inventory} cash_pnl={bot.pnl:.2f}")
                continue
            print(
                f"  tick={tick:4d} mid={mid_price:.2f} sigma={sigma:.4f} "
                f"r={bot.last_reservation_price:.2f} bid={bot.last_bid:.2f} ask={bot.last_ask:.2f} "
                f"inv={bot.inventory:4d} cash_pnl={bot.pnl:8.2f} total_pnl={bot.total_pnl(mid_price):8.2f}"
            )

    print("OK\n")


if __name__ == "__main__":
    test_formulas()
    test_running_simulation()
    print("all bot tests passed")
