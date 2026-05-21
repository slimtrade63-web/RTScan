# 20MA_retrace.py
import pandas as pd

class MARetraceScanner:
    def __init__(self):
        # Tracking the "State" of each stock
        # 0 = Below/Waiting for Cross, 1 = Above/Waiting for Retrace
        self.states = {} 

    def calculate_signal(self, symbol, df, current_bar):
        """
        current_bar: The live bar object from Alpaca (contains high, low, close)
        df: The historical dataframe for SMA calculation
        """
        if len(df) < 20:
            return None

        # 1. Setup Indicators
        # We calculate SMA on the historical window + current data
        sma20 = df['close'].rolling(window=20).mean().iloc[-1]
        
        # 0.1% Buffer calculation
        upper_threshold = sma20 * 1.001
        
        # Initialize state if it's the first time seeing this symbol
        if symbol not in self.states:
            # If we start the script and price is already above SMA, 
            # we'll assume it's in State 1 to avoid missing immediate retraces.
            self.states[symbol] = 1 if current_bar.close > sma20 else 0

        # --- STATE 0: The Breakout Watch ---
        if self.states[symbol] == 0:
            if current_bar.close > sma20:
                self.states[symbol] = 1
                print(f"✅ {symbol} Breakout! Now watching for 20MA retrace...")
        
        # --- STATE 1: The Retrace Watch (The "Grace" Logic) ---
        elif self.states[symbol] == 1:
            # If the price closes significantly below the SMA, reset state
            if current_bar.close < (sma20 * 0.998): 
                self.states[symbol] = 0
                return None

            # GRACE CONDITION: 
            # Trigger if the CLOSE is within 0.1% OR the LOW touched/pierced the SMA
            retrace_hit = (current_bar.close <= upper_threshold and current_bar.close >= sma20) or \
                          (current_bar.low <= upper_threshold and current_bar.low >= (sma20 * 0.999))

            if retrace_hit:
                # Trigger Signal
                self.states[symbol] = 0 # Reset to look for the next breakout
                return {
                    "symbol": symbol,
                    "strategy": "20MA_RETRACE",
                    "signal": "BUY",
                    "price": current_bar.close,
                    "sma_20": round(sma20, 2),
                    "type": "Grace Touch" if current_bar.low <= sma20 else "Close Proximity"
                }
        
        return None