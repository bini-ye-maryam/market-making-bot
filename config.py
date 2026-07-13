"""All tunable constants for the simulator and the Avellaneda-Stoikov bot."""

# --- Avellaneda-Stoikov model parameters (Section 3 of the design doc) ---
GAMMA = 0.1          # risk aversion
KAPPA = 1.5          # order book liquidity/depth constant
SIGMA_WINDOW = 50    # number of recent mid-price ticks used to estimate volatility
SIGMA_FLOOR = 0.05   # minimum sigma so quotes don't collapse to zero spread in a flat market
SIGMA_CEILING = 0.5  # maximum sigma, so a volatility spike can't feed back into itself and run away

# --- Simulation clock ---
TICK_INTERVAL_MS = 500
STARTING_MID_PRICE = 100.00

# --- Noise trader behavior ---
NOISE_TRADES_PER_TICK = (0, 3)          # inclusive random range of noise orders generated per tick
NOISE_ORDER_SIZE = (1, 10)              # shares per noise order
NOISE_LIMIT_PRICE_OFFSET_STD = 0.5      # gaussian stdev ($) around mid price for noise limit orders

# --- Initial book seeding (so the bot has something to quote against at tick 0) ---
INITIAL_BOOK_LEVELS = 10
INITIAL_BOOK_LEVEL_SPACING = 0.10       # $ between seeded price levels
INITIAL_BOOK_LEVEL_SIZE = (5, 15)       # size range for each seeded resting order

# --- Bot order sizing ---
BOT_ORDER_SIZE = 10                     # shares quoted on each side, per refresh

# --- Stress test (crash scenario) ---
STRESS_TEST_TICKS = 150
STRESS_TEST_START_PRICE = 100.00
STRESS_TEST_END_PRICE = 80.00
STRESS_TEST_ANCHOR_SIZE = 100           # size of the per-tick sell limit order that drags both bid and ask down to target

# --- Output ---
OUTPUT_DIR = "output"
CSV_LOG_PATH = "output/simulation_log.csv"
CHART_PATH = "output/performance_chart.png"
