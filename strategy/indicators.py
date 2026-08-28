import pandas as pd
import numpy as np


def add_ema(df, length=200):
    """Add EMA trend indicator."""
    df = df.copy()
    df["ema_200"] = df["close"].ewm(
        span=length,
        adjust=False
    ).mean()

    return df


def add_atr(df, length=14):
    """Add Average True Range."""
    df = df.copy()

    high_low = df["high"] - df["low"]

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

    df["atr"] = (
        true_range
        .rolling(length)
        .mean()
    )

    return df


def add_volume_average(df, length=20):
    """Add average volume."""
    df = df.copy()

    df["volume_average"] = (
        df["volume"]
        .rolling(length)
        .mean()
    )

    return df


def add_indicators(df):
    """Add all GARUDA base indicators."""

    df = add_ema(df)
    df = add_atr(df)
    df = add_volume_average(df)

    return df