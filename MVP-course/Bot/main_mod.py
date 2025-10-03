from constants import API_KEY, API_SECRET
from pybit.unified_trading import HTTP
from Utils.data_preprocessing import get_historical_ohlc

from backtest_mod import *
from strategy_mod import *


session = HTTP(demo=True, api_key=API_KEY, api_secret=API_SECRET)
ohlc = get_historical_ohlc(session=session, symbol='BTCUSDT', interval='1')
strategy = Strategy(s_sma_per=28, f_sma_per=14)
bt = Backtester(
    tp_sl_priority="sl_first",          # консервативно
    process_positions_first=True,       # сначала закрываем старые позиции
    cancel_pending_if_tp_touched=True   # «рынок убежал» — снять лимитку
)

for i, bar in enumerate(ohlc.itertuples()):  
    sig = strategy.on_bar(Candle(bar.open, bar.high, bar.low, bar.close))
    if sig["signal"] in ("long", "short"):
        side = Side.LONG if sig["signal"] == "long" else Side.SHORT
        bt.submit_limit(
            bar_idx=i,                 # на закрытии i-го бара
            side=side,
            entry=sig["entry"],
            sl=sig["stop_loss"],
            tp=sig["take_profit"],
            tag="fvg_sma"              # ярлык, если нужно
        )

    bt.on_bar(bar_idx=i, bar=Bar(bar.open, bar.high, bar.low, bar.close))

df_trades = bt.trades_df()
print(df_trades.tail())
