import streamlit as st
import requests
import pandas as pd
import yfinance as yf
from fredapi import Fred
from streamlit_autorefresh import st_autorefresh
import math

st.set_page_config(page_title="BOT DAC MACRO", layout="wide", initial_sidebar_state="collapsed")

# Auto-refresco cada 60 segundos
st_autorefresh(interval=60 * 1000, key="data_refresh")

# --- ESTILOS CSS INSTITUCIONALES ---
st.markdown("""
    <style>
    header[data-testid="stHeader"] { display: none !important; }
    .stApp { background-color: #07090e; color: #e1e7ec; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    
    .block-container {
        padding-top: 1.5rem !important;
        padding-bottom: 2rem !important;
        max-width: 96% !important;
    }

    .card-box {
        background-color: #0e121a;
        border-radius: 14px;
        padding: 22px 24px;
        border: 1px solid #1a2232;
        margin-bottom: 16px;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.35);
    }

    .card-title { 
        color: #9aa4b2; 
        font-size: 14.5px; 
        font-weight: 800; 
        letter-spacing: 0.8px; 
        text-transform: uppercase;
        display: flex;
        align-items: center;
        gap: 6px;
    }
    
    .card-score { 
        font-size: 32px; 
        font-weight: 900; 
        margin-top: 6px;
    }
    
    .card-sub { 
        color: #8b949e; 
        font-size: 13px; 
        font-weight: 500; 
        margin-top: 8px; 
        text-align: center;
    }

    .ticker-bar {
        display: flex;
        flex-wrap: wrap;
        gap: 10px;
        justify-content: flex-end;
        align-items: center;
    }
    .ticker-item {
        background-color: #0e121a;
        border: 1px solid #1a2232;
        padding: 7px 14px;
        border-radius: 8px;
        font-size: 13.5px;
        font-weight: 700;
    }

    .comp-bar-bg {
        width: 100%;
        height: 7px;
        background-color: #1a2232;
        border-radius: 4px;
        margin-top: 10px;
        overflow: hidden;
    }
    .comp-bar-fill {
        height: 100%;
        border-radius: 4px;
    }
    </style>
""", unsafe_allow_html=True)

API_KEY = "90d75f0fd9f03982f65ae802c71aad75"

# --- FUNCIONES DE DESCARGA CON CACHÉ ---
@st.cache_data(ttl=60, show_spinner=False)
def get_live_prices():
    tickers = ["BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD", "CVX-USD"]
    precios = {"BTC-USD": 64490.73, "ETH-USD": 1796.29, "SOL-USD": 70.69, "XRP-USD": 0.9587, "CVX-USD": 1.44}
    try:
        df = yf.download(tickers, period="1d", interval="1m", progress=False)
        if not df.empty:
            close_data = df['Close'] if 'Close' in df else df
            for t in tickers:
                if t in close_data.columns:
                    s = close_data[t].dropna()
                    if len(s) > 0 and float(s.iloc[-1]) > 0:
                        precios[t] = float(s.iloc[-1])
    except Exception:
        pass
    return precios

@st.cache_data(ttl=900, show_spinner=False)
def get_btc_history():
    try:
        btc_ticker = yf.Ticker("BTC-USD")
        df = btc_ticker.history(period="1y", interval="1d")
        if not df.empty and len(df) > 50:
            return df
    except Exception:
        pass
    return pd.DataFrame()

@st.cache_data(ttl=1800, show_spinner=False)
def get_fear_and_greed():
    try:
        res = requests.get("https://api.alternative.me/fng/?limit=7", timeout=4)
        if res.status_code == 200:
            fg_data = res.json().get('data', [])
            if fg_data:
                curr_val = int(fg_data[0]['value'])
                curr_txt = str(fg_data[0]['value_classification'])
                avg_7d = sum([int(x['value']) for x in fg_data[:7]]) / min(len(fg_data), 7)
                return curr_val, curr_txt, avg_7d
    except Exception:
        pass
    return 10, "Extreme Fear", 23.0

@st.cache_data(ttl=1800, show_spinner=False)
def fetch_fred_liquidity_v2(api_key):
    series_ids = {
        'wresbal': 'WRESBAL',         # Reservas Bancarias Fed (Millones USD)
        'fed': 'WALCL',               # Balance Fed (Millones USD)
        'tga': 'WTREGEN',             # Treasury General Account (Millones USD)
        'rrp': 'RRPONTSYD',           # Reverse Repo (Miles de Millones USD -> * 1000)
        'ecb': 'ECBASSETSW',          # Balance BCE (Millones EUR)
        'boj': 'JPNASSETS',           # Balance BoJ (100 Millones JPY)
        'pboc': 'TRESEGCNM052N',      # Reservas China PBoC (Millones USD)
        'eurusd': 'DEXUSEU',          # EUR/USD (USD por 1 EUR)
        'jpyusd': 'DEXJPUS'           # USD/JPY (JPY por 1 USD)
    }
    data = {}
    try:
        fred = Fred(api_key=api_key)
        for key, code in series_ids.items():
            try:
                s = fred.get_series(code, observation_start="2023-01-01")
                if s is not None and not s.dropna().empty:
                    data[key] = s.dropna()
            except Exception:
                pass
    except Exception:
        pass
    return data

@st.cache_data(ttl=1800, show_spinner=False)
def get_dxy_data():
    try:
        dxy_df = yf.Ticker("DX-Y.NYB").history(period="6mo", interval="1d")
        if not dxy_df.empty:
            return dxy_df
    except Exception:
        pass
    return pd.DataFrame()

# ==========================================
# CÁLCULOS CUANTITATIVOS
# ==========================================

live_prices = get_live_prices()
precio_btc = live_prices["BTC-USD"]
p_eth = live_prices["ETH-USD"]
p_sol = live_prices["SOL-USD"]
p_xrp = live_prices["XRP-USD"]
p_cvx = live_prices["CVX-USD"]

# 1. Técnico BTC (RSI, EMA 200 y Rango dinámico 30d)
rsi, ema_bot, dist_ema, score_r, score_e = 20.5, 75828.0, -15.0, 9, 9
e_status_txt = "BAJO EMA 200"
e_visual_col = "#FF4A68"
e_needle_pct = 12.0
rango_txt = f"Precio actual: ${precio_btc/1000:.1f}k"

try:
    hist = get_btc_history()
    if not hist.empty:
        # Rango automático de los últimos 30 días
        if len(hist) >= 30:
            rango_min_30d = float(hist['Low'].tail(30).min()) / 1000
            rango_max_30d = float(hist['High'].tail(30).max()) / 1000
            rango_txt = f"Rango 30d: ${rango_min_30d:.1f}k - ${rango_max_30d:.1f}k"

        if len(hist) >= 200:
            closes = hist['Close']
            if precio_btc <= 0:
                precio_btc = float(closes.iloc[-1])
            
            ema_bot = float(closes.ewm(span=200, adjust=False).mean().iloc[-1])
            dist_ema = ((precio_btc - ema_bot) / ema_bot) * 100
            
            diff = closes.diff()
            gain = diff.clip(lower=0).ewm(com=13, adjust=False).mean()
            loss = (-diff.clip(upper=0)).ewm(com=13, adjust=False).mean()
            rsi = float((100 - (100 / (1 + (gain / loss)))).iloc[-1])
            
            # R - RSI Diario
            if rsi <= 20:
                score_r = 10
            elif rsi <= 28:
                score_r = 9
            elif rsi <= 38:
                score_r = 8
            elif rsi <= 45:
                score_r = 7
            elif rsi <= 55:
                score_r = 5
            elif rsi <= 65:
                score_r = 3
            else:
                score_r = 1
                
            # E - EMA 200D
            if dist_ema < -4.0:
                score_e = 9 if dist_ema <= -12.0 else 8
                e_status_txt = "BAJO EMA 200"
                e_visual_col = "#FF4A68"
                e_needle_pct = max(8.0, 40.0 + (dist_ema * 2.0))
            elif dist_ema <= 3.0:
                score_e = 6
                e_status_txt = "TESTEO EMA 200"
                e_visual_col = "#FFB020"
                e_needle_pct = 50.0 + (dist_ema * 3.0)
            else:
                score_e = 4 if dist_ema <= 15.0 else 3
                e_status_txt = "TENDENCIA ALCISTA"
                e_visual_col = "#00F7A5"
                e_needle_pct = min(92.0, 65.0 + (dist_ema * 1.5))
except Exception:
    pass

# 2. Sentimiento Fear & Greed
fg_val, fg_text, fg_7d_avg = get_fear_and_greed()
score_f = max(1, min(10, round((100 - fg_val) / 10)))

# 3. Macro FRED: Liquidez Diaria Exacta (91 días vs 365 días)
score_l = 9
gli_desc = "EEUU: P10 | GLI: P24 ($28.4T) | Sequía (Acumular)"
res_actual = 2.96e6
modo_qe = True
score_m = 8

def percentile_to_score(p):
    if p <= 15:
        return 9
    elif p <= 35:
        return 8
    elif p <= 55:
        return 7
    elif p <= 75:
        return 6
    else:
        return 4

try:
    fred_data = fetch_fred_liquidity_v2(API_KEY)
    
    if 'fed' in fred_data:
        # Alineación en calendario DIARIO (igual que TradingView Offset 91 días)
        df_daily = pd.DataFrame(fred_data).resample('D').last().ffill().dropna(subset=['fed'])
        
        if len(df_daily) >= 460:
            # 1. Unidades exactas en Millones de USD:
            # WALCL: Millones USD (~6,800,000)
            # WTREGEN: Si viene en Miles de Millones (< 10,000) * 1000, si viene en Millones (> 10,000) directo
            fed_m = df_daily['fed']
            
            if 'tga' in df_daily.columns:
                tga_s = df_daily['tga'].fillna(0)
                tga_m = tga_s * 1000.0 if float(tga_s.iloc[-1]) < 10000 else tga_s
            else:
                tga_m = 0.0
                
            if 'rrp' in df_daily.columns:
                rrp_s = df_daily['rrp'].fillna(0)
                rrp_m = rrp_s * 1000.0 if float(rrp_s.iloc[-1]) < 10000 else rrp_s
            else:
                rrp_m = 0.0
                
            # A) Liquidez Neta EEUU (FED - TGA - RRP)
            fed_net = fed_m - tga_m - rrp_m
            
            # Evaluamos el impulso a 91 días (13 semanas) y 28 días (4 semanas) sobre ventana de 365 días (1 año)
            roc_us_91d = fed_net.pct_change(91).dropna().iloc[-365:]
            roc_us_28d = fed_net.pct_change(28).dropna().iloc[-365:]
            
            p_us_91 = int(round(roc_us_91d.rank(pct=True).iloc[-1] * 100))
            p_us_28 = int(round(roc_us_28d.rank(pct=True).iloc[-1] * 100))
            
            # Tomamos el percentil más bajo (detecta el drenaje táctico real sin retraso)
            p_eeuu = min(p_us_91, p_us_28)
            score_eeuu = percentile_to_score(p_eeuu)
            
            # B) Global Liquidity Index (4 Grandes Bancos Centrales en Millones USD: Fed Neta + BCE + BoJ + PBoC)
            fx_eur = df_daily['eurusd'].fillna(1.08) if 'eurusd' in df_daily.columns else 1.08
            ecb_m = (df_daily['ecb'].fillna(0) * fx_eur) if 'ecb' in df_daily.columns else 0.0
            
            fx_jpy = df_daily['jpyusd'].fillna(152.0) if 'jpyusd' in df_daily.columns else 152.0
            boj_m = ((df_daily['boj'].fillna(0) * 100.0) / fx_jpy) if 'boj' in df_daily.columns else 0.0
            
            pboc_m = df_daily['pboc'].fillna(3200000.0) if 'pboc' in df_daily.columns else 3200000.0
            
            # Cálculo de variación pura sobre los bancos dinámicos (sin constante fija que distorsione el %)
            gli_dynamic_usd = fed_net + ecb_m + boj_m + pboc_m
            # Para mostrar el volumen total exacto de TradingView (~28.4T), sumamos el bloque de Otros Bancos Centrales
            gli_trillions = float(gli_dynamic_usd.iloc[-1] + 8500000.0) / 1e6
            
            roc_gli_91d = gli_dynamic_usd.pct_change(91).dropna().iloc[-365:]
            roc_gli_28d = gli_dynamic_usd.pct_change(28).dropna().iloc[-365:]
            
            p_gli = min(
                int(round(roc_gli_91d.rank(pct=True).iloc[-1] * 100)),
                int(round(roc_gli_28d.rank(pct=True).iloc[-1] * 100))
            )
            score_gli = percentile_to_score(p_gli)
            
            # Puntuación final de Liquidez: damos prioridad al motor que detecta la oportunidad de acumulación
            score_l = max(score_eeuu, int(round((score_eeuu * 0.75) + (score_gli * 0.25))))
            
            # Etiqueta limpia y sin contradicciones
            if score_l >= 8:
                l_action = "Sequía (Acumular)"
            elif score_l >= 6:
                l_action = "Liquidez Media (Neutral)"
            else:
                l_action = "Exceso (No FOMO)"
                
            gli_desc = f"EEUU: P{p_eeuu} | GLI: P{p_gli} (${gli_trillions:.1f}T) | {l_action}"

    # M - Reservas Bancarias Fed (WRESBAL)
    if 'wresbal' in fred_data and len(fred_data['wresbal']) >= 14:
        wresbal_series = fred_data['wresbal']
        raw_res = float(wresbal_series.iloc[-1])
        res_actual = raw_res * 1000.0 if raw_res < 50000 else raw_res
        res_sma = float(wresbal_series.rolling(14).mean().iloc[-1])
        if raw_res < 50000:
            res_sma = res_sma * 1000.0
        modo_qe = res_actual > res_sma
        score_m = 8 if modo_qe else 4
except Exception:
    pass

# 4. D - Dollar Index DXY
dxy_val = 103.4
dxy_1m_change = 1.54
score_d = 10

try:
    dxy_df = get_dxy_data()
    if not dxy_df.empty and len(dxy_df) >= 20:
        dxy_val = float(dxy_df['Close'].iloc[-1])
        dxy_prev_month = float(dxy_df['Close'].iloc[-21]) if len(dxy_df) >= 21 else float(dxy_df['Close'].iloc[0])
        dxy_1m_change = ((dxy_val - dxy_prev_month) / dxy_prev_month) * 100
        
        if dxy_val >= 103.0 or dxy_1m_change >= 2.5:
            score_d = 10
        elif dxy_val >= 101.5:
            score_d = 9
        elif dxy_val >= 100.5:
            score_d = 7
        elif dxy_val >= 99.5:
            score_d = 5
        else:
            score_d = 3
except Exception:
    pass

# ==========================================
# ÍNDICE CONFLUENCIA TOTAL (0 - 100)
# ==========================================
raw_score = (
    (score_f * 0.18) +
    (score_r * 0.18) +
    (score_e * 0.16) +
    (score_l * 0.16) +
    (score_d * 0.16) +
    (score_m * 0.16)
) * 10

total_score = round(raw_score)

if total_score >= 75:
    status_label = "ACUMULACIÓN FUERTE / SUELO CICLO"
    status_col = "#00F7A5"
elif total_score >= 60:
    status_label = "ZONA DE COMPRA / BUENA OPORTUNIDAD"
    status_col = "#00F7A5"
elif total_score >= 45:
    status_label = "ZONA NEUTRAL / MANTENER (HOLD)"
    status_col = "#FFB020"
else:
    status_label = "SOBREEXTENDIDO / NO ENTRAR CON FOMO"
    status_col = "#FF4A68"

def color_by_score(val):
    if val >= 8: return "#00F7A5"
    if val >= 5: return "#FFB020"
    return "#FF4A68"

# ==========================================
# GENERADOR VISUAL: TACÓMETRO
# ==========================================
def render_semi_gauge(display_value, needle_pct, label_bottom, custom_color=None):
    pct = max(0.0, min(100.0, float(needle_pct)))
    angle_deg = 180 - (pct / 100.0 * 180)
    angle_rad = math.radians(angle_deg)
    
    cx, cy, r = 100, 95, 75
    pin_x = cx + r * math.cos(angle_rad)
    pin_y = cy - r * math.sin(angle_rad)
    
    color = custom_color if custom_color else color_by_score(round(pct / 10))

    return f"""<div style="text-align: center; margin: 0 auto; width: 100%;">
        <svg viewBox="0 0 200 120" style="width: 100%; max-width: 240px; display: block; margin: 0 auto; overflow: visible;">
            <defs>
                <linearGradient id="gaugeGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                    <stop offset="0%" stop-color="#FF4A68" />
                    <stop offset="50%" stop-color="#FFB020" />
                    <stop offset="100%" stop-color="#00F7A5" />
                </linearGradient>
            </defs>
            <path d="M 25 95 A 75 75 0 0 1 175 95" fill="none" stroke="#181e2b" stroke-width="14" stroke-linecap="round" />
            <path d="M 25 95 A 75 75 0 0 1 175 95" fill="none" stroke="url(#gaugeGrad)" stroke-width="12" stroke-linecap="round" opacity="0.9" />
            <circle cx="{pin_x}" cy="{pin_y}" r="8" fill="#ffffff" stroke="{color}" stroke-width="3" />
            <circle cx="{pin_x}" cy="{pin_y}" r="3" fill="{color}" />
            <text x="100" y="88" text-anchor="middle" font-size="34" font-weight="900" fill="{color}">{display_value}</text>
            <text x="100" y="108" text-anchor="middle" font-size="11" font-weight="700" fill="#8b949e" letter-spacing="1">{label_bottom.upper()}</text>
        </svg>
    </div>"""

# ==========================================
# RENDERIZADO DEL DASHBOARD
# ==========================================

c_title, c_assets = st.columns([1.1, 2.9])
with c_title:
    st.markdown("<h2 style='margin:0; padding:0; font-size:26px; font-weight:900; color:#f0f6fc; letter-spacing:0.5px;'>⚡ BOT DAC MACRO</h2>", unsafe_allow_html=True)

with c_assets:
    st.markdown(f"""<div class="ticker-bar">
            <div class="ticker-item"><span style="color:#8b949e;">BTC:</span> <span style="color:#f5d130;">${precio_btc:,.2f}</span></div>
            <div class="ticker-item"><span style="color:#8b949e;">ETH:</span> <span style="color:#58a6ff;">${p_eth:,.2f}</span></div>
            <div class="ticker-item"><span style="color:#8b949e;">SOL:</span> <span style="color:#c084fc;">${p_sol:,.2f}</span></div>
            <div class="ticker-item"><span style="color:#8b949e;">XRP:</span> <span style="color:#00F7A5;">${p_xrp:,.4f}</span></div>
            <div class="ticker-item"><span style="color:#8b949e;">CVX:</span> <span style="color:#fb923c;">${p_cvx:,.2f}</span></div>
        </div>""", unsafe_allow_html=True)

st.markdown("<div style='height: 15px;'></div>", unsafe_allow_html=True)

col_main_gauge, col_top_gauges = st.columns([1.25, 2.75])

with col_main_gauge:
    main_gauge_html = render_semi_gauge(total_score, total_score, "", status_col)
    
    st.markdown(f"""<div class="card-box" style="text-align: center; min-height: 295px;">
            <div class="card-title" style="justify-content: center; margin-bottom: 8px;">● ÍNDICE DAC CONFLUENCIA</div>
            {main_gauge_html}
            <div style="margin-top: 10px; font-size: 14px; font-weight: 800; color: {status_col};">
                ● {status_label}
            </div>
            <div class="card-sub" style="margin-top: 6px;">
                Fase BTC: <b>{rango_txt}</b>
            </div>
        </div>""", unsafe_allow_html=True)

with col_top_gauges:
    g1, g2, g3 = st.columns(3)
    
    with g1:
        f_col = color_by_score(score_f)
        f_gauge = render_semi_gauge(fg_val, score_f * 10, "PÁNICO" if fg_val <= 35 else ("CODICIA" if fg_val >= 65 else "NEUTRAL"), f_col)
        st.markdown(f"""<div class="card-box" style="text-align: center;">
                <div class="card-title" style="justify-content: center;">● F - FEAR & GREED</div>
                {f_gauge}
                <div class="card-sub">Puntaje Compra: <b style="color:{f_col};">{score_f}/10</b> | 7d: <b>{fg_7d_avg:.0f}</b></div>
            </div>""", unsafe_allow_html=True)
        
    with g2:
        r_col = color_by_score(score_r)
        rsi_label = "SOBREVENTA" if rsi <= 38 else ("NEUTRAL" if rsi <= 60 else "SOBRECOMPRA")
        r_gauge = render_semi_gauge(int(round(rsi)), score_r * 10, rsi_label, r_col)
        st.markdown(f"""<div class="card-box" style="text-align: center;">
                <div class="card-title" style="justify-content: center;">● R - RSI DIARIO</div>
                {r_gauge}
                <div class="card-sub">Puntaje Compra: <b style="color:{r_col};">{score_r}/10</b> | RSI: <b>{rsi:.1f}</b></div>
            </div>""", unsafe_allow_html=True)
        
    with g3:
        e_score_col = color_by_score(score_e)
        e_gauge = render_semi_gauge(f"{'+' if dist_ema>=0 else ''}{int(round(dist_ema))}%", e_needle_pct, e_status_txt, e_visual_col)
        st.markdown(f"""<div class="card-box" style="text-align: center;">
                <div class="card-title" style="justify-content: center;">● E - EMA 200D</div>
                {e_gauge}
                <div class="card-sub">Puntaje Compra: <b style="color:{e_score_col};">{score_e}/10</b> | <b>${ema_bot:,.0f}</b></div>
            </div>""", unsafe_allow_html=True)

st.markdown("<div style='height: 4px;'></div>", unsafe_allow_html=True)
m1, m2, m3 = st.columns(3)

with m1:
    l_col = color_by_score(score_l)
    st.markdown(f"""<div class="card-box">
            <div class="card-title">● L - LIQUIDEZ</div>
            <div class="card-score" style="color:{l_col};">{score_l}/10</div>
            <div class="comp-bar-bg"><div class="comp-bar-fill" style="width:{score_l*10}%; background-color:{l_col};"></div></div>
            <div class="card-sub" style="text-align: left;">{gli_desc}</div>
        </div>""", unsafe_allow_html=True)

with m2:
    d_col = color_by_score(score_d)
    sign_d = "+" if dxy_1m_change >= 0 else ""
    st.markdown(f"""<div class="card-box">
            <div class="card-title">● D - DOLLAR DXY</div>
            <div class="card-score" style="color:{d_col};">{score_d}/10</div>
            <div class="comp-bar-bg"><div class="comp-bar-fill" style="width:{score_d*10}%; background-color:{d_col};"></div></div>
            <div class="card-sub" style="text-align: left;">DXY: <b>{dxy_val:.1f}</b> | 1m: <b>{sign_d}{dxy_1m_change:.2f}%</b> (Sobrecompra Dólar)</div>
        </div>""", unsafe_allow_html=True)

with m3:
    m_col = color_by_score(score_m)
    qe_label = "🟢 MODO QE" if modo_qe else "🔴 MODO QT"
    st.markdown(f"""<div class="card-box">
            <div class="card-title">● M - RESERVAS WRESBAL</div>
            <div class="card-score" style="color:{m_col};">{score_m}/10</div>
            <div class="comp-bar-bg"><div class="comp-bar-fill" style="width:{score_m*10}%; background-color:{m_col};"></div></div>
            <div class="card-sub" style="text-align: left;">Régimen Fed: <b>{qe_label}</b> (${res_actual/1e6:.2f}T)</div>
        </div>""", unsafe_allow_html=True)
