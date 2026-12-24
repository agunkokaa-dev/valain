dsl 1
strategy funding_fade
timeframe 1h

let limit   = ??(0.0002..0.0020, default 0.0005)
let stretch = (close - sma(close, 48)) / atr(24)

short when funding_rate > limit and stretch > 2
exit short when funding_rate <= 0 or stretch < 0

stoploss 6%
take_profit 6%
max_hold 3d
