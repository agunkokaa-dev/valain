dsl 1
strategy channel_breakout
timeframe 1h

let n    = ??(20..100, default 55)
let busy = volume > 1.5 * sma(volume, 24)

long when close > ago(highest(high, n), 1) and busy
short when close < ago(lowest(low, n), 1) and busy
exit long when close < ago(lowest(low, 20), 1)
exit short when close > ago(highest(high, 20), 1)

stoploss 8%
leverage 2
