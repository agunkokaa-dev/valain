dsl 1
strategy ema_cross
timeframe 1h

let n    = ??(5..20, default 9)   # tunable
let fast = ema(close, n)
let slow = ema(close, 50)

long when crosses_above(fast, slow)
short when crosses_below(fast, slow)
exit long when crosses_below(fast, slow)
exit short when crosses_above(fast, slow)

stoploss 5%
leverage 2
