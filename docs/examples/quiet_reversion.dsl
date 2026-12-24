dsl 1
strategy quiet_reversion
timeframe 5m

let k     = ??(1.5..3.0, default 2.0)
let mid   = sma(close, 48)
let band  = k * stdev(close, 48)
let quiet = atr(14)@1h / close < 0.01 and weekday < 5

long when quiet and close < mid - band
short when quiet and close > mid + band
exit long when close >= mid
exit short when close <= mid

stoploss 1.5%
max_hold 8h
