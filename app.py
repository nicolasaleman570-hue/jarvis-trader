import time
from datetime import datetime, timezone

import ccxt
import pandas as pd
import streamlit as st
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="JARVIS TRADER", page_icon="🤖", layout="wide")

STARTING_BALANCE = 60.0
FEE_RATE = 0.001  # illustrative 0.10% per side
MAX_POSITIONS = 2
RISK_PER_TRADE = 0.01
SCAN_LIMIT = 100

st.markdown("""
<style>
.block-container {padding-top: 1.4rem; max-width: 1400px;}
.metric-card {padding: 16px; border: 1px solid rgba(128,128,128,.25); border-radius: 14px;}
.small-muted {color: #8b949e; font-size: .85rem;}
</style>
""", unsafe_allow_html=True)

if "cash" not in st.session_state:
    st.session_state.cash = STARTING_BALANCE
    st.session_state.positions = {}
    st.session_state.history = []
    st.session_state.last_scan = None
    st.session_state.scan_note = "Aún no se ha ejecutado el primer análisis."
    st.session_state.last_prices = {}

st.title("🤖 JARVIS TRADER")
st.caption("Paper trading · Simulación de posiciones SHORT · Sin órdenes reales ni conexión privada")

with st.sidebar:
    st.header("Configuración")
    exchange_id = st.selectbox("Fuente de precios", ["binance", "kraken", "coinbase"])
    scan_every = st.selectbox("Frecuencia de análisis", [15, 30, 60], index=0)
    universe_size = st.slider("Mercados a escanear", 20, 100, 60, 10)
    st.info("Solo se consultan datos públicos. No introduzcas API keys.")
    if st.button("Reiniciar simulación", type="secondary"):
        for key in ["cash", "positions", "history", "last_scan", "scan_note", "last_prices"]:
            if key in st.session_state:
                del st.session_state[key]
        st.rerun()

def make_exchange(exchange_name):
    cls = getattr(ccxt, exchange_name)
    return cls({"enableRateLimit": True, "timeout": 15000})

def fetch_universe(exchange, limit):
    markets = exchange.load_markets()
    symbols = [
        s for s, m in markets.items()
        if m.get("active") and m.get("spot") and s.endswith("/USDT")
        and not any(x in s for x in ["UP/", "DOWN/", "BULL/", "BEAR/"])
    ]
    # Keep a broad, liquid subset when tickers are available.
    try:
        tickers = exchange.fetch_tickers(symbols[: min(len(symbols), 180)])
        ranked = sorted(
            [(s, float(t.get("quoteVolume") or 0)) for s, t in tickers.items()],
            key=lambda x: x[1], reverse=True
        )
        return [s for s, _ in ranked[:limit]]
    except Exception:
        return symbols[:limit]

def get_signal(exchange, symbol):
    candles = exchange.fetch_ohlcv(symbol, timeframe="15m", limit=8)
    if len(candles) < 5:
        return None
    df = pd.DataFrame(candles, columns=["ts", "open", "high", "low", "close", "volume"])
    # Use completed candles only; the final candle may still be forming.
    completed = df.iloc[:-1]
    if len(completed) < 4:
        return None
    first = float(completed.iloc[-2]["close"])
    last = float(completed.iloc[-1]["close"])
    ret = (last / first) - 1
    # Basic filter: negative latest return and close below short rolling mean.
    mean3 = float(completed["close"].tail(3).mean())
    if ret >= 0 or last >= mean3:
        return None
    return {"symbol": symbol, "return": ret, "price": last}

def scan_market():
    exchange = make_exchange(exchange_id)
    symbols = fetch_universe(exchange, universe_size)
    signals = []
    errors = 0
    for symbol in symbols:
        try:
            signal = get_signal(exchange, symbol)
            if signal:
                signals.append(signal)
            time.sleep(exchange.rateLimit / 1000)
        except Exception:
            errors += 1
    signals.sort(key=lambda x: x["return"])  # most negative first
    return exchange, signals[:MAX_POSITIONS], len(symbols), errors

def mark_positions(exchange):
    prices = {}
    for symbol in list(st.session_state.positions):
        try:
            ticker = exchange.fetch_ticker(symbol)
            prices[symbol] = float(ticker["last"])
        except Exception:
            prices[symbol] = st.session_state.positions[symbol]["last_price"]
    st.session_state.last_prices = prices

def close_position(symbol, price, reason="Cierre manual"):
    pos = st.session_state.positions.pop(symbol)
    gross = pos["qty"] * (pos["entry"] - price)
    fees = (pos["qty"] * pos["entry"] + pos["qty"] * price) * FEE_RATE
    pnl = gross - fees
    st.session_state.cash += pos["margin"] + pnl
    st.session_state.history.insert(0, {
        "Hora UTC": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "Mercado": symbol, "Entrada": pos["entry"], "Salida": price,
        "P&L neto": pnl, "Motivo": reason
    })

def open_position(signal):
    symbol, price = signal["symbol"], signal["price"]
    if symbol in st.session_state.positions or len(st.session_state.positions) >= MAX_POSITIONS:
        return
    margin = min(st.session_state.cash / (MAX_POSITIONS - len(st.session_state.positions)),
                 st.session_state.cash * 0.5)
    if margin < 1:
        return
    qty = margin / price  # 1x notional; no leverage
    entry_fee = qty * price * FEE_RATE
    st.session_state.cash -= margin + entry_fee
    st.session_state.positions[symbol] = {
        "entry": price, "last_price": price, "qty": qty,
        "margin": margin, "opened": datetime.now(timezone.utc).strftime("%H:%M UTC"),
        "entry_fee": entry_fee
    }

def run_scan():
    try:
        exchange, top_signals, scanned, errors = scan_market()
        mark_positions(exchange)
        for symbol, price in st.session_state.last_prices.items():
            st.session_state.positions[symbol]["last_price"] = price

        # Exit when the price has rebounded 1.2% from entry or fallen 3% in our favor.
        for symbol, pos in list(st.session_state.positions.items()):
            price = st.session_state.last_prices.get(symbol, pos["last_price"])
            move = (pos["entry"] - price) / pos["entry"]
            if move <= -0.012:
                close_position(symbol, price, "Stop de pérdida -1.2%")
            elif move >= 0.03:
                close_position(symbol, price, "Objetivo +3%")

        for signal in top_signals:
            open_position(signal)

        st.session_state.last_scan = datetime.now(timezone.utc)
        st.session_state.scan_note = f"Escaneados: {scanned} · Señales bajistas: {len(top_signals)} · Errores: {errors}"
    except Exception as exc:
        st.session_state.scan_note = f"No se pudo actualizar el mercado: {type(exc).__name__}: {exc}"

def portfolio_value():
    equity = st.session_state.cash
    for symbol, pos in st.session_state.positions.items():
        price = st.session_state.last_prices.get(symbol, pos["last_price"])
        unrealized = pos["qty"] * (pos["entry"] - price) - pos["entry_fee"] - pos["qty"] * price * FEE_RATE
        equity += pos["margin"] + unrealized
    return equity

# Refresh dashboard on a timer; scan at most once per configured interval per active session.
st_autorefresh(interval=scan_every * 60 * 1000, key="jarvis_refresh")
now = time.time()
last = st.session_state.last_scan.timestamp() if st.session_state.last_scan else 0
if now - last >= scan_every * 60:
    run_scan()

equity = portfolio_value()
realized = sum(x["P&L neto"] for x in st.session_state.history)
unrealized = equity - st.session_state.cash - sum(p["margin"] for p in st.session_state.positions.values())

c1, c2, c3, c4 = st.columns(4)
c1.metric("Equidad simulada", f"${equity:,.2f}", f"{equity-STARTING_BALANCE:+.2f} vs inicio")
c2.metric("Efectivo disponible", f"${st.session_state.cash:,.2f}")
c3.metric("P&L realizado", f"${realized:+,.2f}")
c4.metric("Posiciones abiertas", f"{len(st.session_state.positions)} / {MAX_POSITIONS}")

st.caption(f"Estado: {st.session_state.scan_note} · Último análisis: " +
           (st.session_state.last_scan.strftime("%Y-%m-%d %H:%M:%S UTC") if st.session_state.last_scan else "pendiente"))

left, right = st.columns([1.2, 1])
with left:
    st.subheader("Posiciones SHORT abiertas")
    if st.session_state.positions:
        rows = []
        for symbol, p in st.session_state.positions.items():
            px = st.session_state.last_prices.get(symbol, p["last_price"])
            gross = p["qty"] * (p["entry"] - px)
            rows.append({"Mercado": symbol, "Entrada": p["entry"], "Precio": px,
                         "P&L bruto": gross, "Margen": p["margin"], "Abierta": p["opened"]})
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        chosen = st.selectbox("Cerrar posición", list(st.session_state.positions))
        if st.button("Cerrar SHORT seleccionado"):
            px = st.session_state.last_prices.get(chosen, st.session_state.positions[chosen]["last_price"])
            close_position(chosen, px)
            st.rerun()
    else:
        st.info("No hay posiciones abiertas. JARVIS esperará señales que cumplan los filtros.")
with right:
    st.subheader("Control de riesgo")
    st.write(f"- Apalancamiento: **1x**")
    st.write(f"- Riesgo objetivo por operación: **{RISK_PER_TRADE:.0%}**")
    st.write(f"- Comisión estimada: **{FEE_RATE:.2%} por lado**")
    st.write("- Stop de pérdida simulado: **1.2%**")
    st.write("- Objetivo simulado: **3%**")
    st.warning("Prototipo educativo. El stop se evalúa al escanear; no es una orden stop real ni garantiza el precio de salida.")

st.subheader("Historial de operaciones cerradas")
if st.session_state.history:
    st.dataframe(pd.DataFrame(st.session_state.history), use_container_width=True, hide_index=True)
else:
    st.caption("Todavía no hay operaciones cerradas.")

st.divider()
st.caption("JARVIS TRADER MVP · Datos públicos de mercado · Paper trading solamente · No es asesoramiento financiero.")
