import pandas as pd


def add_market_structure(
    df,
    left_bars=5,
    right_bars=5
):
    df = df.copy()

    swing_high_values = [float("nan")] * len(df)
    swing_low_values = [float("nan")] * len(df)

    highs = df["high"].to_numpy()
    lows = df["low"].to_numpy()

    for i in range(
        left_bars,
        len(df) - right_bars
    ):

        current_high = highs[i]

        left_highs = highs[
            i - left_bars:i
        ]

        right_highs = highs[
            i + 1:i + right_bars + 1
        ]

        if (
            current_high > left_highs.max()
            and current_high > right_highs.max()
        ):
            swing_high_values[
                i + right_bars
            ] = current_high

        current_low = lows[i]

        left_lows = lows[
            i - left_bars:i
        ]

        right_lows = lows[
            i + 1:i + right_bars + 1
        ]

        if (
            current_low < left_lows.min()
            and current_low < right_lows.min()
        ):
            swing_low_values[
                i + right_bars
            ] = current_low

    df["confirmed_swing_high"] = (
        pd.Series(
            swing_high_values,
            index=df.index
        ).ffill()
    )

    df["confirmed_swing_low"] = (
        pd.Series(
            swing_low_values,
            index=df.index
        ).ffill()
    )

    return df


def add_breakout_signals(df):

    df = df.copy()

    # Previous confirmed swing levels.
    # Using shift(1) prevents the current candle from
    # defining its own breakout level.
    previous_high = (
        df["confirmed_swing_high"].shift(1)
    )

    previous_low = (
        df["confirmed_swing_low"].shift(1)
    )

    # ==========================================
    # BASIC STRUCTURE BREAK
    # ==========================================

    df["bullish_breakout"] = (
        (df["close"] > previous_high)
        &
        (df["close"].shift(1) <= previous_high)
    )

    df["bearish_breakout"] = (
        (df["close"] < previous_low)
        &
        (df["close"].shift(1) >= previous_low)
    )

    # ==========================================
    # BREAKOUT DISTANCE
    # ==========================================

    # Require price to move meaningfully beyond
    # the structure level rather than barely crossing it.
    breakout_buffer = df["atr"] * 0.35

    df["strong_bullish_breakout"] = (
        df["close"]
        >
        (
            previous_high
            + breakout_buffer
        )
    )

    df["strong_bearish_breakout"] = (
        df["close"]
        <
        (
            previous_low
            - breakout_buffer
        )
    )

    return df


def add_volatility_filter(
    df,
    atr_average_length=50,
    atr_multiplier=1.0
):

    df = df.copy()

    df["atr_average"] = (
        df["atr"]
        .rolling(atr_average_length)
        .mean()
    )

    df["strong_volatility"] = (
        df["atr"]
        >=
        (
            df["atr_average"]
            * atr_multiplier
        )
    )

    return df


def add_volume_filter(
    df,
    volume_multiplier=1.2
):

    df = df.copy()

    df["strong_volume"] = (
        df["volume"]
        >=
        (
            df["volume_average"]
            * volume_multiplier
        )
    )

    return df


def add_momentum_filter(
    df,
    body_ratio=0.55
):

    df = df.copy()

    candle_range = (
        df["high"] - df["low"]
    )

    candle_body = (
        df["close"] - df["open"]
    ).abs()

    safe_range = candle_range.replace(
        0,
        float("nan")
    )

    df["body_ratio"] = (
        candle_body / safe_range
    )

    df["bullish_momentum"] = (
        (df["close"] > df["open"])
        &
        (df["body_ratio"] >= body_ratio)
    )

    df["bearish_momentum"] = (
        (df["close"] < df["open"])
        &
        (df["body_ratio"] >= body_ratio)
    )

    return df


def build_garuda_signals(
    df,
    minimum_score=4
):

    df = df.copy()

    # ==========================================
    # TREND
    # ==========================================

    df["bull_trend"] = (
        df["close"] > df["ema_200"]
    )

    df["bear_trend"] = (
        df["close"] < df["ema_200"]
    )

    # ==========================================
    # STRUCTURE
    # ==========================================

    df = add_market_structure(df)

    df = add_breakout_signals(df)

    # ==========================================
    # VOLATILITY
    # ==========================================

    df = add_volatility_filter(df)

    # ==========================================
    # VOLUME
    # ==========================================

    df = add_volume_filter(df)

    # ==========================================
    # MOMENTUM
    # ==========================================

    df = add_momentum_filter(
        df,
        body_ratio=0.55
    )

    # ==========================================
    # SCORE
    # ==========================================

    df["long_score"] = (
        df["bull_trend"].astype(int)
        +
        df["strong_bullish_breakout"].astype(int)
        +
        df["strong_volatility"].astype(int)
        +
        df["strong_volume"].astype(int)
        +
        df["bullish_momentum"].astype(int)
    )

    df["short_score"] = (
        df["bear_trend"].astype(int)
        +
        df["strong_bearish_breakout"].astype(int)
        +
        df["strong_volatility"].astype(int)
        +
        df["strong_volume"].astype(int)
        +
        df["bearish_momentum"].astype(int)
    )

    # ==========================================
    # FINAL SIGNAL
    # ==========================================

    df["garuda_long"] = (
        df["ut_long_signal"]
        &
        (df["long_score"] >= minimum_score)
    )

    df["garuda_short"] = (
        df["ut_short_signal"]
        &
        (df["short_score"] >= minimum_score)
    )

    return df