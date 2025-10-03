def winrate(returns):
    return len([ret for ret in returns if ret > 0]) / len(returns) * 100




SYMBOL = 'BTCUSDT'