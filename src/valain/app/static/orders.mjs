/* The days of a run in another order, many times (P10.29): how far the account could have fallen. For information only (D-044). Nothing here touches a page, so node can test it. */
import { scale } from './account.mjs';

export const MANY = 500, BLOCK = 10, DRAWN = 90, LEAST = 180, MOST = 40; // BLOCK: days that stay together. LEAST: fewer tested days aren't mixed. MOST: the largest limit on the slider, in percent
const POINTS = 150, PRIME = 2147483647; // POINTS: of a line in the picture

/* The same number `mix` always gives the same accounts. Each has as many days as the run, in pieces of BLOCK days that begin anywhere: some come twice, others never, and after the last day comes the first. What a day won or lost stays the same in USDT, because the money per trade is fixed.
   falls: the largest fall of each account from its highest balance, as a share of that, as fall_shares() in honest.py. lines: of the first DRAWN, what they had won or lost, at POINTS places at most. */
export function mixed(days, wallet, mix) {
  let dice = 1; for (let i = 0; i < mix; i += 1) dice = dice * 48271 % PRIME; // far apart, so that two mixes have nothing in common
  const step = Math.ceil(days.length / POINTS), falls = [], lines = [];
  for (let k = 0; k < MANY; k += 1) {
    let now = wallet, top = wallet, fall = 0, at = 0; const line = [];
    for (let i = 0; i < days.length; i += 1) {
      if (i % BLOCK) at = (at + 1) % days.length; else { dice = dice * 16807 % PRIME; at = Math.floor(dice / PRIME * days.length); }
      now = now > 0 ? Math.max(0, now + days[at]) : 0; top = Math.max(top, now); fall = Math.max(fall, (top - now) / top); // what is gone can't come back
      if (k < DRAWN && drawn(i, days.length, step)) line.push(now - wallet);
    }
    falls.push(fall); if (k < DRAWN) lines.push(line);
  }
  return { falls, lines, own: own(days, step) };
}
const drawn = (i, all, step) => (all - 1 - i) % step === 0; // the last day is always one of them
const own = (days, step) => { let sum = 0; return days.map((v) => { sum += v; return sum; }).filter((_, i) => drawn(i, days.length, step)); };

export const hit = (fall, limit) => fall >= limit - 1e-9; // exactly the limit counts, as in months()
/* The fall of the account in the middle, and the one that 1 in 20 reached or passed */
export function deep(falls) {
  const all = [...falls].sort((a, b) => a - b); return { middle: all[Math.floor(all.length / 2)], bad: all[Math.floor(all.length * .95)] };
}
/* How many accounts fell by 0%, 1%, 2%, … and, as the last one, by MOST or more. The slider goes in whole percents, so a limit is always the edge of a bar. */
export function counted(falls) {
  const found = new Array(MOST + 1).fill(0); for (const v of falls) found[Math.min(MOST, Math.floor(100 * v + 1e-7))] += 1; return found;
}
/* What an account had won or lost, as a line that begins at 0, in a picture of 1000 by 1000. y: the place of a value, as scale() gives it */
const p = (v) => (v * 1000).toFixed(1);
export const way = (line, y) => 'M0 ' + p(y(0)) + line.map((v, i) => 'L' + p((i + 1) / line.length) + ' ' + p(y(v))).join('');
/* What the page needs of a mix: its lines on one scale with the backtest, the height of the picture with the bars, so that it stays the same while the accounts come one by one, and the two falls */
export function view({ falls, lines, own }) {
  const { marks, y } = scale([...own, ...lines.flat()]); return { marks, y, falls, lines: lines.map((l) => way(l, y)), own: way(own, y), high: 1.2 * Math.max(...counted(falls)), ...deep(falls) };
}
/* The bars from `from` to before `to`, in a picture of 1000 by 1000 where `high` accounts fill the height */
export const pillars = (found, high, from, to) => found.slice(from, to).map((n, i) => n ? 'M' + p((from + i + .1) / found.length) + ' 1000V' + p(1 - n / high) + 'h' + p(.8 / found.length) + 'V1000Z' : '').join('');
