import sys
import time
import requests
import pandas as pd
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# ============================================================
# GARUDA CRYPTO
# EMA 21 ONLY - PAPER TRADING ENGINE
# ============================================================

SYMBOL = "XRPUSDT"
INTERVAL = "15m"
LIMIT = 300

BINANCE_URL = "https://api.binance.com/api/v3/klines"

EMA_LENGTH = 21
REWARD_RISK = 3.0

PAPER_CAPITAL = 1000.0

PAPER_DIR = Path("paper")
TRADE_LOG = PAPER_DIR / "paper_trades.csv"

POLL_SECONDS = 60


# ============================================================
# DISPLAY
# ============================================================

print()
print("GARUDA CRYPTO")
print("=============")
print("EMA 21 ONLY - PAPER TRADING ENGINE")
print("==================================")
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
print(f"Indicator            : EMA {EMA_LENGTH} ONLY")
print(f"Reward / Risk       : 1:{REWARD_RISK:.0f}")
print(f"Paper capital       : ${PAPER_CAPITAL:.2f}")
print()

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
# EMA 21
# ============================================================

def prepare_ema(df):

    df = df.copy()

    df["ema21"] = (
        df["close"]
        .ewm(
            span=EMA_LENGTH,
            adjust=False
        )
        .mean()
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

    if position.side == "LONG":

        stop_hit = low <= position.stop
        target_hit = high >= position.target

        # Conservative same-candle rule:
        # if both stop and target are touched,
        # treat it as a loss.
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

    elif position.side == "SHORT":

        stop_hit = high >= position.stop
        target_hit = low <= position.target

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

    if side == "LONG":

        stop = float(
            candle["low"]
        )

        risk = entry - stop

        if risk <= 0:
            return None

        target = (
            entry
            + risk * REWARD_RISK
        )

    else:

        stop = float(
            candle["high"]
        )

        risk = stop - entry

        if risk <= 0:
            return None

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
# EMA 21 SIGNAL
# ============================================================

def get_signal(previous_candle, candle):

    previous_close = float(
        previous_candle["close"]
    )

    previous_ema = float(
        previous_candle["ema21"]
    )

    close = float(
        candle["close"]
    )

    ema = float(
        candle["ema21"]
    )

    # LONG:
    # Previous candle closed at/below EMA21
    # Current candle closed above EMA21.
    if (
        previous_close <= previous_ema
        and close > ema
    ):
        return "LONG"

    # SHORT:
    # Previous candle closed at/above EMA21
    # Current candle closed below EMA21.
    if (
        previous_close >= previous_ema
        and close < ema
    ):
        return "SHORT"

    return None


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

    print("Starting EMA 21 paper-trading monitor...")
    print()
    print("Press CTRL+C to stop.")
    print()

    while True:

        try:

            df = download_market_data()

            df = prepare_ema(df)

            if len(df) < EMA_LENGTH + 3:

                print(
                    "Not enough candles."
                )

                time.sleep(
                    POLL_SECONDS
                )

                continue

            # Latest CLOSED candle.
            candle = df.iloc[-2]

            # Candle immediately before it.
            previous_candle = df.iloc[-3]

            candle_time = (
                candle["close_time"]
            )

            # ==================================================
            # DUPLICATE-CANDLE PROTECTION
            # ==================================================

            if (
                last_processed_candle
                == candle_time
            ):

                time.sleep(
                    POLL_SECONDS
                )

                continue

            last_processed_candle = candle_time

            close = float(
                candle["close"]
            )

            ema21 = float(
                candle["ema21"]
            )

            print(
                f"[{candle_time}] "
                f"Close={close:.6f} "
                f"EMA21={ema21:.6f}"
            )

            # ==================================================
            # EXISTING POSITION
            # ==================================================

            if position is not None:

                exit_result = check_position_exit(
                    position,
                    candle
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
                    print("PAPER TRADE CLOSED")
                    print(
                        f"Side      : {position.side}"
                    )
                    print(
                        f"Entry     : {position.entry:.6f}"
                    )
                    print(
                        f"Exit      : {exit_price:.6f}"
                    )
                    print(
                        f"Result    : {result}"
                    )
                    print(
                        f"R         : {r_multiple:+.2f}R"
                    )
                    print(
                        f"Total R   : {total_r:+.2f}R"
                    )
                    print(
                        f"W/L       : {wins}/{losses}"
                    )
                    print()

                    # IMPORTANT:
                    # Position is now closed.
                    # A new position can only be considered
                    # on a future completed candle.
                    position = None

                else:

                    print(
                        f"Position  : {position.side}"
                    )

                    print(
                        f"Entry     : "
                        f"{position.entry:.6f}"
                    )

                    print(
                        f"Stop      : "
                        f"{position.stop:.6f}"
                    )

                    print(
                        f"Target    : "
                        f"{position.target:.6f}"
                    )

                    print()

            # ==================================================
            # NEW SIGNAL
            # ==================================================

            # Only one position at a time.
            if position is None:

                signal = get_signal(
                    previous_candle,
                    candle
                )

                if signal is not None:

                    position = create_position(
                        signal,
                        candle
                    )

                    if position is not None:

                        print()

                        if signal == "LONG":
                            print(
                                "PAPER LONG SIGNAL"
                            )
                        else:
                            print(
                                "PAPER SHORT SIGNAL"
                            )

                        print(
                            f"Entry  : "
                            f"{position.entry:.6f}"
                        )

                        print(
                            f"Stop   : "
                            f"{position.stop:.6f}"
                        )

                        print(
                            f"Target : "
                            f"{position.target:.6f}"
                        )

                        print(
                            "Risk/Reward : 1:3"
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
            print("ERROR:")
            print(str(exc))
            print()

        time.sleep(
            POLL_SECONDS
        )


# ============================================================
# PROGRAM ENTRY
# ============================================================

if __name__ == "__main__":
    main()