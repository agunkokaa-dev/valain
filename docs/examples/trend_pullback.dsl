dsl 1
strategy trend_pullback
timeframe 5m

let dip   = ??(20..40, default 30)
let trend = ema(close@1h, 50)

long when close > trend and crosses_above(rsi(close, 14), dip)
exit long when rsi(close, 14) > 65 or close < trend

stoploss 3%
max_hold 12h
