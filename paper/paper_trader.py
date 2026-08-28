import sys
import time
import requests
import pandas as pd
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from strategy.ut_bot import calculate_ut_bot
from strategy.signals import build_garuda_signals

# ============================================================
# GARUDA CRYPTO v1.0
# STEP 86 - PAPER TRADING ENGINE
# ============================================================

SYMBOL = "BTCUSDT"
INTERVAL = "15m"
LIMIT = 300

BINANCE_URL = "https://api.binance.com/api/v3/klines"

MINIMUM_SCORE = 5

ATR_LENGTH = 10
UT_MULTIPLIER = 1.5

ATR_STOP_MULTIPLIER = 2.5
REWARD_RISK = 2.5

PAPER_CAPITAL = 1000.0

DATA_DIR = Path("data")
PAPER_DIR = Path("paper")

TRADE_LOG = PAPER_DIR / "paper_trades.csv"

POLL_SECONDS = 60


# ============================================================
# DISPLAY
# ============================================================

print()
print("GARUDA CRYPTO v1.0")
print("==================")
print("STEP 86 - PAPER TRADING ENGINE")
print("==================")
print()

print("MODE")
print("----")
print("PAPER TRADING ONLY")
print("NO REAL ORDERS")
print("NO REAL MONEY")
print()

print("CONFIGURATION")
print("-------------")
print(f"Symbol              : {SYMBOL}")
print(f"Interval            : {INTERVAL}")
print(f"Minimum score       : {MINIMUM_SCORE}")
print(f"UT ATR length       : {ATR_LENGTH}")
print(f"UT multiplier       : {UT_MULTIPLIER}")
print(f"ATR stop multiplier : {ATR_STOP_MULTIPLIER}")
print(f"Reward / Risk       : {REWARD_RISK}")
print(f"Paper capital       : ${PAPER_CAPITAL:.2f}")
print()


# ============================================================
# DIRECTORY
# ============================================================

PAPER_DIR.mkdir(
    parents=True,
    exist_ok=True
)


# ============================================================
# MARKET DATA
# ============================================================

def download_market_data():

    params = {
        "symbol": SYMBOL,
        "interval": INTERVAL,
        "limit": LIMIT
    }

    response = requests.get(
        BINANCE_URL,
        params=params,
        timeout=20
    )

    response.raise_for_status()

    raw_data = response.json()

    columns = [
        "open_time",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "close_time",
        "quote_volume",
        "trades",
        "taker_buy_base",
        "taker_buy_quote",
        "unused"
    ]

    df = pd.DataFrame(
        raw_data,
        columns=columns
    )

    df["open_time"] = pd.to_datetime(
        df["open_time"],
        unit="ms"
    )

    df["close_time"] = pd.to_datetime(
        df["close_time"],
        unit="ms"
    )

    numeric_columns = [
        "open",
        "high",
        "low",
        "close",
        "volume"
    ]

    for column in numeric_columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    return df[
        [
            "open_time",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "close_time"
        ]
    ].reset_index(drop=True)


# ============================================================
# INDICATORS + GARUDA SIGNALS
# ============================================================

def prepare_signals(df):

    df = df.copy()

    # --------------------------------------------------------
    # EMA 200
    # --------------------------------------------------------

    df["ema_200"] = (
        df["close"]
        .ewm(
            span=200,
            adjust=False
        )
        .mean()
    )

    # --------------------------------------------------------
    # ATR 14
    # --------------------------------------------------------

    true_range = pd.concat(
        [
            df["high"] - df["low"],

            (
                df["high"]
                - df["close"].shift(1)
            ).abs(),

            (
                df["low"]
                - df["close"].shift(1)
            ).abs(),
        ],
        axis=1
    ).max(axis=1)

    df["atr"] = (
        true_range
        .rolling(14)
        .mean()
    )

    # --------------------------------------------------------
    # Volume average
    # --------------------------------------------------------

    df["volume_average"] = (
        df["volume"]
        .rolling(20)
        .mean()
    )

    # --------------------------------------------------------
    # UT BOT
    # --------------------------------------------------------

    df = calculate_ut_bot(
        df,
        atr_length=ATR_LENGTH,
        multiplier=UT_MULTIPLIER
    )

    # --------------------------------------------------------
    # GARUDA
    # --------------------------------------------------------

    df = build_garuda_signals(
        df,
        minimum_score=MINIMUM_SCORE
    )

    return df


# ============================================================
# PAPER POSITION
# ============================================================

class PaperPosition:

    def __init__(
        self,
        side,
        entry,
        stop,
        target,
        entry_time
    ):

        self.side = side
        self.entry = entry
        self.stop = stop
        self.target = target
        self.entry_time = entry_time


# ============================================================
# TRADE LOG
# ============================================================

def save_trade(
    position,
    exit_price,
    exit_time,
    result,
    r_multiple
):

    file_exists = TRADE_LOG.exists()

    row = pd.DataFrame(
        [
            {
                "symbol": SYMBOL,
                "side": position.side,
                "entry_time": position.entry_time,
                "entry": position.entry,
                "stop": position.stop,
                "target": position.target,
                "exit_time": exit_time,
                "exit": exit_price,
                "result": result,
                "r_multiple": r_multiple
            }
        ]
    )

    row.to_csv(
        TRADE_LOG,
        mode="a",
        header=not file_exists,
        index=False
    )


# ============================================================
# EXIT CHECK
# ============================================================

def check_position_exit(
    position,
    candle
):

    high = float(candle["high"])
    low = float(candle["low"])

    # --------------------------------------------------------
    # LONG
    # --------------------------------------------------------

    if position.side == "LONG":

        stop_hit = (
            low <= position.stop
        )

        target_hit = (
            high >= position.target
        )

        # Conservative rule when both occur
        # inside the same candle.
        if stop_hit and target_hit:

            return (
                position.stop,
                "LOSS",
                -1.0
            )

        if stop_hit:

            return (
                position.stop,
                "LOSS",
                -1.0
            )

        if target_hit:

            return (
                position.target,
                "WIN",
                REWARD_RISK
            )

    # --------------------------------------------------------
    # SHORT
    # --------------------------------------------------------

    if position.side == "SHORT":

        stop_hit = (
            high >= position.stop
        )

        target_hit = (
            low <= position.target
        )

        if stop_hit and target_hit:

            return (
                position.stop,
                "LOSS",
                -1.0
            )

        if stop_hit:

            return (
                position.stop,
                "LOSS",
                -1.0
            )

        if target_hit:

            return (
                position.target,
                "WIN",
                REWARD_RISK
            )

    return None


# ============================================================
# CREATE POSITION
# ============================================================

def create_position(
    side,
    candle
):

    entry = float(
        candle["close"]
    )

    atr = float(
        candle["atr"]
    )

    if pd.isna(atr) or atr <= 0:

        return None

    risk = (
        atr
        * ATR_STOP_MULTIPLIER
    )

    if side == "LONG":

        stop = entry - risk

        target = (
            entry
            + risk * REWARD_RISK
        )

    else:

        stop = entry + risk

        target = (
            entry
            - risk * REWARD_RISK
        )

    return PaperPosition(
        side=side,
        entry=entry,
        stop=stop,
        target=target,
        entry_time=candle["close_time"]
    )


# ============================================================
# MAIN PAPER LOOP
# ============================================================

def main():

    position = None

    last_processed_candle = None

    total_r = 0.0
    total_trades = 0
    wins = 0
    losses = 0

    print("Starting paper-trading monitor...")
    print()
    print("Press CTRL+C to stop.")
    print()

    while True:

        try:

            df = download_market_data()

            df = prepare_signals(df)

            # Use the latest CLOSED candle.
            #
            # The final Binance kline can still be forming,
            # so we deliberately use the previous candle.

            if len(df) < 3:

                print(
                    "Not enough candles."
                )

                time.sleep(
                    POLL_SECONDS
                )

                continue

            candle = df.iloc[-2]

            candle_time = (
                candle["close_time"]
            )

            # ------------------------------------------------
            # Avoid processing the same candle repeatedly.
            # ------------------------------------------------

            if (
                last_processed_candle
                == candle_time
            ):

                time.sleep(
                    POLL_SECONDS
                )

                continue

            last_processed_candle = candle_time

            # ------------------------------------------------
            # Current market information.
            # ------------------------------------------------

            close = float(
                candle["close"]
            )

            print(
                f"[{candle_time}] "
                f"Close={close:.2f}"
            )

            # ------------------------------------------------
            # Existing position.
            # ------------------------------------------------

            if position is not None:

                exit_result = (
                    check_position_exit(
                        position,
                        candle
                    )
                )

                if exit_result is not None:

                    (
                        exit_price,
                        result,
                        r_multiple
                    ) = exit_result

                    total_trades += 1

                    total_r += r_multiple

                    if result == "WIN":

                        wins += 1

                    else:

                        losses += 1

                    save_trade(
                        position,
                        exit_price,
                        candle["close_time"],
                        result,
                        r_multiple
                    )

                    print()
                    print(
                        "PAPER TRADE CLOSED"
                    )
                    print(
                        f"Side      : "
                        f"{position.side}"
                    )
                    print(
                        f"Entry     : "
                        f"{position.entry:.2f}"
                    )
                    print(
                        f"Exit      : "
                        f"{exit_price:.2f}"
                    )
                    print(
                        f"Result    : "
                        f"{result}"
                    )
                    print(
                        f"R         : "
                        f"{r_multiple:+.2f}R"
                    )
                    print(
                        f"Total R   : "
                        f"{total_r:+.2f}R"
                    )
                    print(
                        f"W/L       : "
                        f"{wins}/{losses}"
                    )
                    print()

                    position = None

                else:

                    print(
                        f"Position   : "
                        f"{position.side}"
                    )

                    print(
                        f"Entry      : "
                        f"{position.entry:.2f}"
                    )

                    print(
                        f"Stop       : "
                        f"{position.stop:.2f}"
                    )

                    print(
                        f"Target     : "
                        f"{position.target:.2f}"
                    )

                    print()

            # ------------------------------------------------
            # New signal.
            #
            # Only enter when no position exists.
            # ------------------------------------------------

            if position is None:

                long_signal = bool(
                    candle["garuda_long"]
                )

                short_signal = bool(
                    candle["garuda_short"]
                )

                if long_signal:

                    position = create_position(
                        "LONG",
                        candle
                    )

                    if position is not None:

                        print()
                        print(
                            "PAPER LONG SIGNAL"
                        )
                        print(
                            f"Entry  : "
                            f"{position.entry:.2f}"
                        )
                        print(
                            f"Stop   : "
                            f"{position.stop:.2f}"
                        )
                        print(
                            f"Target : "
                            f"{position.target:.2f}"
                        )
                        print()

                elif short_signal:

                    position = create_position(
                        "SHORT",
                        candle
                    )

                    if position is not None:

                        print()
                        print(
                            "PAPER SHORT SIGNAL"
                        )
                        print(
                            f"Entry  : "
                            f"{position.entry:.2f}"
                        )
                        print(
                            f"Stop   : "
                            f"{position.stop:.2f}"
                        )
                        print(
                            f"Target : "
                            f"{position.target:.2f}"
                        )
                        print()

        except KeyboardInterrupt:

            print()
            print(
                "Paper trading stopped."
            )
            print(
                "No real order was placed."
            )
            break

        except Exception as exc:

            print()
            print(
                "ERROR:"
            )
            print(
                str(exc)
            )
            print()

        time.sleep(
            POLL_SECONDS
        )


# ============================================================
# PROGRAM ENTRY
# ============================================================

if __name__ == "__main__":
    main()