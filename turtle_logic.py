import pandas as pd

def check_turtle_breakout(symbol, df):
    # Need at least 21 bars to check a 20-period high
    if len(df) < 21:
        return None
    
    # Calculate the high of the previous 20 bars (excluding the current live bar)
    recent_high = df['high'].iloc[-21:-1].max()
    current_close = df['close'].iloc[-1]
    
    if current_close > recent_high:
        return {
            "symbol": symbol,
            "event": "TURTLE_BREAKOUT",
            "price": current_close,
            "breakout_level": recent_high
        }
    return None