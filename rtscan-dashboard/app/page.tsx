"use client";
import { useEffect, useState } from 'react';

interface Signal {
  symbol: string;
  strategy: string;
  type: string;
  price: number;
  time: string;
}

export default function Dashboard() {
  const [signals, setSignals] = useState<Signal[]>([]);
  const [status, setStatus] = useState("Connecting...");

  useEffect(() => {
    const socket = new WebSocket('ws://127.0.0.1:8000/ws');

    socket.onopen = () => setStatus("Live");
    socket.onclose = () => setStatus("Disconnected");
    socket.onerror = () => setStatus("Connection Error");

    socket.onmessage = (event) => {
      const data = JSON.parse(event.data);
      const newSignal: Signal = {
        ...data,
        time: new Date().toLocaleTimeString(),
      };
      setSignals((prev) => [newSignal, ...prev].slice(0, 50));
    };

    return () => socket.close();
  }, []);

  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 p-8">
      <div className="max-w-5xl mx-auto">
        <div className="flex justify-between items-center mb-10 border-b border-slate-800 pb-6">
          <h1 className="text-4xl font-black tracking-tighter">RT<span className="text-blue-500">SCAN</span></h1>
          <div className="flex items-center gap-3 bg-slate-900 px-5 py-2 rounded-full border border-slate-700">
            <span className={`h-3 w-3 rounded-full ${status === "Live" ? "bg-green-500 animate-pulse" : "bg-red-500"}`}></span>
            <span className="text-sm font-bold uppercase tracking-widest">{status}</span>
          </div>
        </div>

        <div className="space-y-4">
          {signals.map((sig, i) => (
            <div key={i} className="flex justify-between items-center bg-slate-900 p-5 rounded-xl border border-slate-800 shadow-xl animate-in slide-in-from-top duration-500">
              <div className="flex flex-col">
                <span className="text-xs text-slate-500 font-mono mb-1">{sig.time}</span>
                <span className="text-2xl font-bold">{sig.symbol}</span>
              </div>
              <div className="flex gap-4 items-center">
                <div className="text-right">
                  <div className="text-xs text-blue-400 font-bold uppercase">{sig.strategy}</div>
                  <div className="text-sm text-slate-400">{sig.type}</div>
                </div>
                <div className="text-2xl font-mono text-green-400 font-bold ml-4">
                  ${sig.price.toFixed(2)}
                </div>
              </div>
            </div>
          ))}
          {signals.length === 0 && (
            <div className="text-center py-20 border-2 border-dashed border-slate-800 rounded-2xl text-slate-600 italic">
              Listening for {status === "Live" ? "market signals..." : "broadcaster connection..."}
            </div>
          )}
        </div>
      </div>
    </main>
  );
}