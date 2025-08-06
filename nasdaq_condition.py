import yfinance as yf
import pandas as pd
from datetime import datetime
import streamlit as st
import plotly.graph_objects as go
from functools import wraps
import time

# Retry decorator to handle rate limits
def retry_on_rate_limit(max_attempts=3, delay=60):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            attempts = 0
            while attempts < max_attempts:
                try:
                    return func(*args, **kwargs)
                except yf.exceptions.YFRateLimitError:
                    attempts += 1
                    if attempts == max_attempts:
                        raise Exception("Max retry attempts reached for yfinance rate limit.")
                    st.warning(f"Rate limit hit. Retrying in {delay} seconds... (Attempt {attempts}/{max_attempts})")
                    time.sleep(delay)
        return wrapper
    return decorator

# Fetch NASDAQ data with retry
@st.cache_data(ttl=7200)  # Cache for 2 hours
@retry_on_rate_limit(max_attempts=3, delay=60)
def get_nasdaq_data():
    nasdaq = yf.Ticker("^IXIC")
    data = nasdaq.history(period="100d")
    data["10_SMA"] = data["Close"].rolling(window=10).mean()
    data["21_EMA"] = data["Close"].ewm(span=21, adjust=False).mean()
    return data

# Determine market condition and target values
def determine_condition(data):
    fast_avg_trend = 0
    slow_avg_trend = 0
    price_trend = 0
    percent_band = 1

    today = data.iloc[-1]
    yesterday = data.iloc[-2]

    if today["10_SMA"] >= yesterday["10_SMA"]:
        fast_avg_trend = 1
    elif today["10_SMA"] < yesterday["10_SMA"]:
        fast_avg_trend = -1

    if today["21_EMA"] >= yesterday["21_EMA"]:
        slow_avg_trend = 1
    elif today["21_EMA"] < yesterday["21_EMA"]:
        slow_avg_trend = -1

    close_to_ema = round(today["Close"] / today["21_EMA"], 3)
    if close_to_ema >= 1 + (percent_band / 100):
        price_trend = 1
    elif close_to_ema <= 1 - (percent_band / 100):
        price_trend = -1

    if 'last_condition' not in st.session_state:
        st.session_state.last_condition = "Yellow"
    prev_condition = st.session_state.last_condition

    green_condition = False
    red_condition = False
    yellow_condition = False

    if prev_condition == "Yellow":
        if fast_avg_trend == 1 and slow_avg_trend == 1 and price_trend == 1:
            green_condition = True
            condition = "Green"
        elif fast_avg_trend == -1 and slow_avg_trend == -1 and price_trend == -1:
            red_condition = True
            condition = "Red"
        else:
            yellow_condition = True
            condition = "Yellow"
    elif prev_condition == "Green":
        if fast_avg_trend == -1 and slow_avg_trend == -1 and price_trend == -1:
            red_condition = True
            condition = "Red"
        elif fast_avg_trend == -1 and slow_avg_trend == -1 and price_trend == 0:
            yellow_condition = True
            condition = "Yellow"
        else:
            green_condition = True
            condition = "Green"
    elif prev_condition == "Red":
        if fast_avg_trend == 1 and slow_avg_trend == 1 and price_trend == 1:
            green_condition = True
            condition = "Green"
        elif fast_avg_trend == 1 and slow_avg_trend == 1 and price_trend == 0:
            yellow_condition = True
            condition = "Yellow"
        else:
            red_condition = True
            condition = "Red"

    st.session_state.last_condition = condition

    target_green = None
    target_red = None
    if condition == "Red":
        target_green = today["21_EMA"] * (1 + percent_band / 100)
    elif condition == "Green":
        target_red = today["21_EMA"] * (1 - percent_band / 100)

    return condition, today, yesterday, target_green, target_red

# Create interactive chart
def create_chart(data):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=data.index, y=data['Close'], mode='lines', name='Close', line=dict(color='blue')))
    fig.add_trace(go.Scatter(x=data.index, y=data['10_SMA'], mode='lines', name='10-SMA', line=dict(color='orange')))
    fig.add_trace(go.Scatter(x=data.index, y=data['21_EMA'], mode='lines', name='21-EMA', line=dict(color='green')))
    fig.update_layout(title='NASDAQ (^IXIC) - Last 100 Days',
                     xaxis_title='Date',
                     yaxis_title='Price',
                     hovermode='x unified')
    return fig

# Streamlit app layout
st.title("NASDAQ Market Condition Traffic Light")

try:
    data = get_nasdaq_data()
    condition, today, yesterday, target_green, target_red = determine_condition(data)

    today_date = datetime.now().strftime("%Y-%m-%d")
    st.subheader(f"Today ({today_date}):")
    st.write(f"**Close:** {today['Close']:.2f}")
    st.write(f"**10-SMA:** {today['10_SMA']:.2f} (Yesterday: {yesterday['10_SMA']:.2f})")
    st.write(f"**21-EMA:** {today['21_EMA']:.2f} (Yesterday: {yesterday['21_EMA']:.2f})")
    st.write(f"**Close/21-EMA Ratio:** {round(today['Close'] / today['21_EMA'], 3)}")

    st.subheader("NASDAQ Market Trend")
    if condition == "Green":
        st.markdown('<p style="color:green; font-weight:bold;">[Green]</p>', unsafe_allow_html=True)
        st.write("Yellow")
        st.write("Red")
        if target_red:
            st.write(f"**Target to turn Red:** {target_red:.2f}")
    elif condition == "Yellow":
        st.write("Green")
        st.markdown('<p style="color:yellow; font-weight:bold;">[Yellow]</p>', unsafe_allow_html=True)
        st.write("Red")
    elif condition == "Red":
        st.write("Green")
        st.write("Yellow")
        st.markdown('<p style="color:red; font-weight:bold;">[Red]</p>', unsafe_allow_html=True)
        if target_green:
            st.write(f"**Target to turn Green:** {target_green:.2f}")

    st.subheader("NASDAQ Chart")
    st.plotly_chart(create_chart(data), use_container_width=True)

    st.info("Data sourced from Yahoo Finance. Refresh the page for latest updates.")

except Exception as e:
    st.error(f"Error fetching data: {str(e)}. Please try again later.")