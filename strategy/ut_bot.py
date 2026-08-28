import pandas as pd


def calculate_ut_bot(
    df,
    atr_length=10,
    multiplier=1.5
):
    """
    Calculate UT Bot style ATR trailing stop.

    Returns the dataframe with:
        ut_atr
        ut_loss
        ut_stop
        ut_direction
        ut_long_signal
        ut_short_signal
    """

    df = df.copy()

    # ---------------------------------------------
    # True Range
    # ---------------------------------------------

    high_low = (
        df["high"] - df["low"]
    )

    high_close = (
        df["high"] - df["close"].shift(1)
    ).abs()

    low_close = (
        df["low"] - df["close"].shift(1)
    ).abs()

    true_range = pd.concat(
        [
            high_low,
            high_close,
            low_close
        ],
        axis=1
    ).max(axis=1)

    # ---------------------------------------------
    # ATR
    # ---------------------------------------------

    df["ut_atr"] = (
        true_range
        .rolling(atr_length)
        .mean()
    )

    df["ut_loss"] = (
        multiplier * df["ut_atr"]
    )

    # ---------------------------------------------
    # UT trailing stop
    # ---------------------------------------------

    stops = [float("nan")] * len(df)

    closes = df["close"].to_numpy()
    losses = df["ut_loss"].to_numpy()

    for i in range(len(df)):

        if i == 0:
            stops[i] = closes[i] - losses[i]
            continue

        previous_stop = stops[i - 1]

        if pd.isna(losses[i]):
            stops[i] = previous_stop
            continue

        if (
            closes[i] > previous_stop
            and closes[i - 1] > previous_stop
        ):
            stops[i] = max(
                previous_stop,
                closes[i] - losses[i]
            )

        elif (
            closes[i] < previous_stop
            and closes[i - 1] < previous_stop
        ):
            stops[i] = min(
                previous_stop,
                closes[i] + losses[i]
            )

        elif closes[i] > previous_stop:
            stops[i] = (
                closes[i] - losses[i]
            )

        else:
            stops[i] = (
                closes[i] + losses[i]
            )

    df["ut_stop"] = stops

    # ---------------------------------------------
    # Direction
    # ---------------------------------------------

    df["ut_direction"] = 0

    df.loc[
        df["close"] > df["ut_stop"],
        "ut_direction"
    ] = 1

    df.loc[
        df["close"] < df["ut_stop"],
        "ut_direction"
    ] = -1

    # ---------------------------------------------
    # Signals
    # ---------------------------------------------

    previous_direction = (
        df["ut_direction"].shift(1)
    )

    df["ut_long_signal"] = (
        (df["ut_direction"] == 1)
        & (previous_direction == -1)
    )

    df["ut_short_signal"] = (
        (df["ut_direction"] == -1)
        & (previous_direction == 1)
    )

    return df