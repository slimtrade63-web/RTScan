import json
import asyncio
import numpy as np
import pytz
from datetime import datetime, timedelta
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from alpaca.trading.client import TradingClient
from alpaca.trading.requests import GetAssetsRequest
from alpaca.trading.enums import AssetStatus, AssetExchange
from alpaca.data.enums import DataFeed 
from alpaca.data.live import StockDataStream
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame

# --- CONFIGURATION ---
API_KEY = "PKBULISCRAUSJDEXKH4ALTD7AC"
SECRET_KEY = "7YPeVm7vvxC7F7JKk6Mt12QZFoSnX1iopZ13oc4sN6Yu"

MIN_PRICE = 5.00
TOUCH_THRESHOLD = 0.02 
MARKET_TZ = pytz.timezone("US/Eastern")

# Data structures for resampling
one_min_buffer = {}  # Holds 1m closes until we hit 5 for a 5m bar
five_min_bars = {}   # Holds the actual 5m closes for MA calculation

class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        print("✅ Dashboard Linked")
    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)
    async def broadcast(self, message: str):
        for connection in self.active_connections:
            try: await connection.send_text(message)
            except: pass

manager = ConnectionManager()

async def handle_bars(data):
    symbol = data.symbol
    price = data.close
    
    if symbol not in one_min_buffer:
        one_min_buffer[symbol] = []
        five_min_bars[symbol] = []

    # 1. Add to 1-minute buffer
    one_min_buffer[symbol].append(price)

    # 2. Resample to 5-minute bar
    if len(one_min_buffer[symbol]) >= 5:
        # Use the close of the 5th 1-minute bar as the 5-minute close
        five_min_close = one_min_buffer[symbol][-1]
        five_min_bars[symbol].append(five_min_close)
        
        # Reset 1m buffer
        one_min_buffer[symbol] = []
        
        # Keep 5m history manageable
        if len(five_min_bars[symbol]) > 40:
            five_min_bars[symbol].pop(0)

    # 3. Strategy Logic (Requires 22 five-minute bars)
    if len(five_min_bars[symbol]) < 22:
        return

    # Time setup
    market_now = datetime.now(pytz.utc).astimezone(MARKET_TZ)
    timestamp_str = market_now.strftime('%H:%M:%S')

    # Current/Previous 5m data
    curr_5m = five_min_bars[symbol][-1]
    prev_5m = five_min_bars[symbol][-2]
    old_5m = five_min_bars[symbol][-3]
    
    # 5m SMA 20
    sma_20_5m = np.mean(five_min_bars[symbol][-20:])
    sma_20_prev_5m = np.mean(five_min_bars[symbol][-21:-1])
    is_uptrending = sma_20_5m > sma_20_prev_5m

    # --- STRATEGY 1: TURTLE (5m Strict) ---
    lookback_20 = five_min_bars[symbol][-21:-1]
    turtle_high = max(lookback_20)
    has_paused = prev_5m < old_5m # Momentum script logic
    
    if curr_5m > turtle_high and prev_5m <= turtle_high and has_paused:
        alert = {
            "symbol": symbol, "strategy": "TURTLE", "type": "5m Breakout",
            "price": round(float(curr_5m), 2), "timestamp": timestamp_str
        }
        print(f"🔥 {timestamp_str} | 5m BREAKOUT: {symbol}")
        await manager.broadcast(json.dumps(alert))

    # --- STRATEGY 2: 20MA TOUCH (5m Strict) ---
    price_diff = abs(curr_5m - sma_20_5m)
    if is_uptrending and price_diff <= TOUCH_THRESHOLD:
        alert = {
            "symbol": symbol, "strategy": "RETRACE", "type": "5m 20MA Touch",
            "price": round(float(curr_5m), 2), "timestamp": timestamp_str
        }
        print(f"📉 {timestamp_str} | 5m TOUCH: {symbol}")
        await manager.broadcast(json.dumps(alert))

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("🚀 Initializing RTScan (Live SIP Mode)...")
    trading_client = TradingClient(API_KEY, SECRET_KEY)
    hist_client = StockHistoricalDataClient(API_KEY, SECRET_KEY)
    
    try:
        all_assets = trading_client.get_all_assets(GetAssetsRequest(status=AssetStatus.ACTIVE))
        potential = [a for a in all_assets if a.tradable and a.exchange in [AssetExchange.NYSE, AssetExchange.NASDAQ]]
        targeted_symbols = [a.symbol for a in potential][:1200] 

        # Warmup: Need ~110 minutes of history to build 22 five-minute bars
        print(f"📊 Warming up {len(targeted_symbols)} symbols...")
        start_time = datetime.now(pytz.utc) - timedelta(minutes=150)
        
        chunk_size = 50 
        for i in range(0, len(targeted_symbols), chunk_size):
            chunk = targeted_symbols[i:i + chunk_size]
            try:
                history = hist_client.get_stock_bars(StockBarsRequest(
                    symbol_or_symbols=chunk, timeframe=TimeFrame.Minute, 
                    start=start_time, feed=DataFeed.SIP 
                ))
                if history.data:
                    for symbol, bars in history.data.items():
                        closes = [b.close for b in bars]
                        if len(closes) >= 110 and closes[-1] >= MIN_PRICE:
                            # Pre-resample history into 5m bars
                            five_min_bars[symbol] = [closes[j] for j in range(4, len(closes), 5)]
            except: continue

        active_list = list(five_min_bars.keys())
        print(f"✅ Scanning {len(active_list)} Stocks on 5m Timeframe")

        global stream
        stream = StockDataStream(API_KEY, SECRET_KEY)
        if active_list:
            for i in range(0, len(active_list), 100):
                stream.subscribe_bars(handle_bars, *active_list[i:i+100])
            asyncio.create_task(stream._run_forever())
            
    except Exception as e:
        print(f"❌ Startup Error: {e}")
    yield

app = FastAPI(lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True: await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)