/* Against chance (P10.21): the result of P7.12, and its random rules as a yardstick. Nothing here touches a page, so node can test it.
   The numbers are the table in docs/spec/chance-check.md, line by line (test_the_app_has_the_numbers_of_the_check). */
import { ticks } from './runs.mjs';

/* Claude's idea, then its trades and USDT after real costs, then the same of its three random twins: the one with its number, and those 30 and 60 later. null: 10 trades or fewer, so there is no result. */
export const TABLE = [
  ["slow_breakout", 237, 6696.98, 99, 6003.77, 335, 3144.42, 104, 5257.03],
  ["crowded_side", 268, -1326.42, 778, -1197.93, 210, 415.28, 555, -842.07],
  ["forced_selling", 211, 333.75, 127, 388.29, 272, -1323.85, 178, 3368.17],
  ["calm_before_move", 544, 1534.81, 614, 13.54, 684, 2730.57, 247, -740.34],
  ["dip_in_trend", 48, -420.12, 121, 1032.39, 80, 160.95, null, null],
  ["weekend_back", 138, -2036.19, 522, 1575.55, 393, -3949.64, 310, -3886.25],
  ["paid_to_wait", 213, 1780.42, 387, -3636.75, 352, -1545.73, 163, 1360.44],
  ["failed_breakout", 888, -4372.85, 432, -3037.77, 928, -1160.67, 1257, -8182.17],
  ["loud_candle", 702, -247.18, 131, -1039.39, 301, -1055.83, 473, -1053.8],
  ["tired_rise", 189, -74.72, 333, -4441.49, 86, -586.58, 311, -5057.39],
  ["half_day_follow", 880, -4359.24, 970, -2681.36, 1547, -8384.37, 2756, -6290.4],
  ["flat_range", 653, -3710.54, 437, -56.5, 392, 4333.96, 1198, -150.46],
  ["smooth_path", 367, 3593.18, 270, 5667.35, 377, 13694.64, 469, 3532.76],
  ["after_the_storm", 83, -481.84, 84, 62.6, 17, 56.67, 28, 2331.64],
  ["morning_return", 208, -383.05, 75, -412.77, 374, -1661.57, 443, -662.22],
  ["funding_flip", 335, -1093.4, 475, 5825.45, 443, -299.22, 645, -4878.85],
  ["sold_bounces", 477, -99.73, 265, 9.76, 382, -33.34, 328, -682.11],
  ["after_payment", 778, -1190.4, 692, -2474.91, 1328, -2594.12, 658, -3089.34],
  ["long_wick", 448, -1283.28, 44, -336.38, 42, 466.13, 61, 192.36],
  ["weaker_lows", 994, -3315.71, 747, -3943.38, 779, -1027.94, 725, 2640.53],
  ["week_start", 251, 173.19, 301, 1140.21, 253, -857.6, 285, -4661.67],
  ["profit_takers", 187, -1445.87, 361, -1445.3, 133, 167.41, 133, 2163.55],
  ["no_sellers_left", 152, -446.81, 194, -670.11, 112, 1384.21, 183, -512.9],
  ["impatient_hour", 328, -799.45, 3468, -4231.01, 2309, -4071.55, 2578, -1973.55],
  ["averages_cross", 409, 9621.85, 253, 9469.86, 200, 2147.59, 530, -1564.08],
  ["rising_floor", 1398, -1125.28, 692, -697.75, 1017, -1666.17, 1379, 6245.54],
  ["friday_exit", 299, -2595.56, 320, -843.01, 489, -2014.96, 359, -705.34],
  ["unloved_rise", 225, 1768.9, 248, -1295.17, 361, 2286.55, null, null],
  ["old_ceiling", 510, 2470.61, 1190, 2121.47, 1128, 1868.18, 501, -4942.26],
  ["strong_finish", 280, -1577.03, 337, 723.76, 301, -719.14, 119, 317.19]
];
/* So many of Claude's 30 had to earn, against 34 of the 90: Fisher's exact test, fixed before the first run */
export const NEEDED = 18, LEAST = 30;

/* All 120: 30 ideas by Claude and 90 random texts. few: too few trades, so it can't count, whatever it made. */
export const TEXTS = TABLE.flatMap(([name, ...v], i) => [0, 1, 2, 3].map((k) => {
  const [trades, usdt] = [v[2 * k], v[2 * k + 1]], few = trades === null || trades < LEAST;
  return { claude: k === 0, number: k ? i + 1 + 30 * (k - 1) : i + 1, name: k ? 'random_' + String(i + 1 + 30 * (k - 1)).padStart(2, '0') : name, trades, usdt, few, earned: !few && usdt > 0 };
}));
export const RANDOM = TEXTS.filter((t) => !t.claude).sort((a, b) => a.number - b.number), CLAUDE = TEXTS.filter((t) => t.claude);
const earned = (list) => list.filter((t) => t.earned).length, named = (list) => list.map((t) => t.number).join(' and ');
export const twins = (number) => TEXTS.slice(4 * (number - 1), 4 * number);

export const answer = () => 'Claude’s ideas did not beat chance: ' + earned(CLAUDE) + ' of ' + CLAUDE.length + ' earned, ' + earned(RANDOM) + ' of ' + RANDOM.length + ' random rules did, and ' + NEEDED + ' were needed.';
export const missing = () => 'Hollow: fewer than ' + LEAST + ' trades, so it can’t count (random rules ' + named(RANDOM.filter((t) => t.usdt !== null && t.few)) + '). Random rules ' + named(RANDOM.filter((t) => t.usdt === null)) + ' have no dot: with 10 trades or fewer they have no result, so they didn’t earn.';

/* Dots piled up by result, each side for itself: how far right each lies (0 to 1), and how many levels are under it. Each takes the lowest level where no dot of its side is nearer than `room`, the width of a dot, so none hides another. more: results that must fit in, too */
export function piled(list, more, room) {
  const there = list.filter((t) => t.usdt !== null), all = [0, ...there.map((t) => t.usdt), ...more], marks = ticks(Math.min(...all), Math.max(...all)), wide = marks.at(-1) - marks[0], x = (v) => (v - marks[0]) / wide, levels = { random: [], claude: [] };
  const spots = there.map((t) => { const at = x(t.usdt), side = levels[t.claude ? 'claude' : 'random'], free = side.findIndex((level) => level.every((v) => Math.abs(v - at) >= room)), under = free < 0 ? side.length : free; (side[under] ??= []).push(at); return { t, x: at, under }; });
  return { spots, x, marks: marks.map((value) => ({ value, at: x(value) })), high: { random: levels.random.length, claude: levels.claude.length } };
}

/* The random rules are only fair beside a backtest on the same coins, days, candles and money */
const SAME = { kind: 'backtest', made_up: false, timeframe: '1h', wallet: 10000, stake_amount: 1000, max_open_trades: 3 };
export const alike = (job) => Object.entries(SAME).every(([k, v]) => job[k] === v) && [...job.pairs].sort().join() === 'BTCUSDT,SOLUSDT,SXPUSDT' && job.days?.join() === '2021-01-01,2023-12-31';
/* own: the run is one of the 90 itself */
export const yardstick = (profit, trades, own) => (own ? 'This run is one of the ' + RANDOM.length + ' random rules. On these coins and days ' + earned(RANDOM) + ' of them earned money.' : 'On these coins and days ' + earned(RANDOM) + ' of ' + RANDOM.length + ' random rules earned money' + (profit > 0 ? ', too' : '') + '.') + (trades < LEAST ? ' This run has fewer than ' + LEAST + ' trades. There, that was too few to count.' : '');
