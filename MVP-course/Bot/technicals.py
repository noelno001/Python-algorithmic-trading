def detect_fvg(last_3_candles):

    fvg = 0
    fvg_top = 0
    fvg_bottom = 0

    high = last_3_candles['high'].values
    low = last_3_candles['low'].values

    if low[-1] > high[0]:

        fvg = 1
        fvg_top = low[-1]
        fvg_bottom = high[0]
    
    elif high[-1] < low[0]:

        fvg = -1
        fvg_top = high[-1]
        fvg_bottom = low[0]
    
    return fvg, fvg_top, fvg_bottom

def detect_fractal(last_3_candles):

    fractal = 0
    fractal_level = 0

    high = last_3_candles['high'].values 
    low = last_3_candles['low'].values 

    if high[-2] > high[-1] and high[-2] > high[-3]:

        fractal += 1 
        fractal_level = high[-2]

    if low[-2] < low[-1] and low[-2] < low[-3]:

        fractal -= 1
        fractal_level = low[-2]

    return fractal, fractal_level