/* The market and its live feed (P10.2). Nothing here touches the page, so node can test it.
   Live messages come straight from Binance; past data comes through our server (market.py). */

/* From which size, in dollars, a trade counts as big. */
export const COINS = { BTC: 250e3, ETH: 100e3, SOL: 50e3, WIF: 5e3 };
export const STREAM = 'wss://fstream.binance.com/';
export const S5 = 5000;
const HISTORY = 10 * 60e3, MAXBARS = 720, REACH = 0.01, SILENT = 9000;

export class Market {
  constructor(coin) {
    Object.assign(this, { coin, bids: new Map(), asks: new Map(), bookOk: false, reach: null, tick: 0, base: 0, cols: new Map(), off: null, id: null, noAgg: 0,
      m1: [], m5: [], liqs: [], last: 0, chg: null, fund: null, next: 0, vol: 0 });
    this.clearTrades();
  }
  clearTrades() { this.s5 = []; this.tape = []; this.bigs = []; this.prof = new Map(); this.since = 0; }
  now() { return Date.now() + (this.off || 0); }
  /* How far Binance's clock is ahead of this PC's: as much as its fastest message says. It may slowly
     shrink again, half a millisecond per second, because clocks drift. If this PC's clock was set, it
     starts anew. */
  clock(E) {
    const t = Date.now(), d = E - t, set = t - performance.now();
    if (!(Math.abs(set - this.set) < 500)) { this.off = null; this.set = set; }
    this.off = this.off === null ? d : Math.max(d, this.off - Math.max(0, t - this.heard) * 0.0005); this.heard = t;
  }
  setTick(prices) {
    const a = [...new Set(prices)].sort((x, y) => x - y); let t = Infinity;
    for (let i = 1; i < a.length; i++) t = Math.min(t, a[i] - a[i - 1]);
    this.tick = Number(t.toPrecision(2));
    const want = a[a.length >> 1] * 4e-5, p = 10 ** Math.floor(Math.log10(want));
    this.base = Math.max(Number((want >= 5 * p ? 5 * p : p).toPrecision(1)), this.tick);
  }
  trade(T, p, q, sell) {
    const usd = p * q, t = Math.floor(T / S5) * S5, a = this.s5;
    let b = a[a.length - 1];
    if (b && t < a[0].t) return;   /* older than all that is kept */
    if (!this.since) this.since = T;
    if (b && t < b.t) b = a[Math.round((t - a[0].t) / S5)];
    else if (!b || t > b.t) {
      if (b && t - b.t > MAXBARS * S5) a.length = 0;
      else while (b && b.t + S5 < t) { b = { t: b.t + S5, o: b.c, h: b.c, l: b.c, c: b.c, b: 0, s: 0 }; a.push(b); }
      a.push(b = { t, o: p, h: p, l: p, c: p, b: 0, s: 0 });
      if (a.length > MAXBARS) a.splice(0, a.length - MAXBARS);
    }
    b.h = Math.max(b.h, p); b.l = Math.min(b.l, p); b.c = p; b[sell ? 's' : 'b'] += usd;
    this.addProfile(p, usd, sell);
    let e = this.tape[this.tape.length - 1];
    if (e && !e.liq && e.T === T && e.sell === sell) { e.usd += usd; e.p = p; }
    else { this.tape.push(e = { T, p, usd, sell }); if (this.tape.length > 3000) this.tape.splice(0, 1000); }
    if (!e.big && e.usd >= COINS[this.coin]) { e.big = true; this.bigs.push(e); if (this.bigs.length > 4000) this.bigs.splice(0, 1000); }
    this.last = p;
  }
  addProfile(p, usd, sell) {
    const k = Math.floor(p / this.base + 1e-6); let v = this.prof.get(k);
    if (!v) this.prof.set(k, v = [0, 0]);
    v[sell ? 1 : 0] += usd;
  }
  best() {
    let b = 0, a = Infinity;
    for (const p of this.bids.keys()) if (p > b) b = p;
    for (const p of this.asks.keys()) if (p < a) a = p;
    return [b, a];
  }
  /* Binance's answer has 1,000 prices per side. Farther ones are only known if they changed since, so
     they say nothing. reach: from where to where the book is complete, and the price at that time. */
  knows(p) { return this.bookOk && p >= this.reach.lo && p <= this.reach.hi; }
  /* The price has gone half the way to an end of what is known. */
  leaving() { const { lo, hi, mid } = this.reach, p = this.last; return p > 0 && (p - lo < (mid - lo) / 2 || hi - p < (hi - mid) / 2); }
  /* One look at the known part of the book, added to the column of these five seconds. */
  sample(at) {
    const [b, a] = this.best(); if (!b || a === Infinity) return;
    const mid = (a + b) / 2, t = Math.floor(at / S5) * S5; let c = this.cols.get(t);
    if (!c) {
      const lo = Math.floor(mid * (1 - REACH) / this.base);
      this.cols.set(t, c = { lo, a: new Float32Array(Math.ceil(mid * 2 * REACH / this.base)), n: 0 });
      if (this.cols.size > MAXBARS) this.cols.delete(this.cols.keys().next().value);
    }
    c.n++;
    for (const side of [this.bids, this.asks]) for (const [p, q] of side) if (this.knows(p)) {
      const i = Math.floor(p / this.base + 1e-6) - c.lo;
      if (i >= 0 && i < c.a.length) c.a[i] += p * q;
    } else if (Math.abs(p / mid - 1) > 0.05) side.delete(p);
  }
  setBar(name, bar) {
    const a = this[name], l = a[a.length - 1];
    if (l && bar.t === l.t) a[a.length - 1] = bar; else if (!l || bar.t > l.t) { a.push(bar); if (a.length > MAXBARS) a.shift(); }
  }
}

/* Says 'live' once everything is there: the order book, the trades of the last minutes without a gap,
   and the candles. Says 'none' if one of them is missing or old, and then tries again until stop(). */
export class LiveFeed {
  constructor(m, onStatus) { this.m = m; this.on = onStatus; this.dead = false; this.tries = 0; this.open(); }
  stop() { this.dead = true; this.close(); }
  close() {
    this.run = (this.run || 0) + 1; clearInterval(this.watch); clearTimeout(this.again); clearTimeout(this.second);
    for (const w of this.ws || []) { w.onclose = w.onmessage = w.onerror = null; try { w.close(); } catch {} }
    this.ws = [];
  }
  fail(why) {
    if (this.dead) return;
    if (this.isLive && Date.now() - this.liveAt > 60e3) this.tries = 0;   /* a connection that keeps dropping gets longer pauses */
    this.isLive = false; this.close(); this.m.bookOk = false; this.on('none', why);
    this.again = setTimeout(() => this.open(), Math.min(20e3, 1500 * 2 ** this.tries++));
  }
  ready() {
    if (!this.isLive && this.m.bookOk && this.hasTrades && this.hasCandles) { this.isLive = true; this.liveAt = Date.now(); this.on('live'); }
  }
  async get(path) {
    const r = await fetch('/binance' + path);
    if (!r.ok) throw Error('HTTP ' + r.status);
    return r.json();
  }
  open() {
    this.close(); const run = this.run, m = this.m, s = m.coin.toLowerCase() + 'usdt', S = m.coin + 'USDT';
    Object.assign(this, { queue: [], lastId: null, filling: false, done: 0, goal: 0, behind: 0,
      changes: [], lastU: null, answer: null, missed: 0, asking: false, asked: 0, noBook: Date.now(),
      isLive: false, hasTrades: false, hasCandles: false, heard: [] });
    const heard = this.heard;
    const sock = (path, streams, hear) => {
      const n = heard.push(Date.now()) - 1;
      let w; try { w = new WebSocket(STREAM + path + '/stream?streams=' + streams.map((x) => s + '@' + x).join('/')); } catch { this.again = setTimeout(() => this.fail('no connection')); return; }
      w.onmessage = (e) => { if (run !== this.run) return; const d = JSON.parse(e.data).data; m.clock(d.E); heard[n] = Math.min(Date.now(), d.E - m.off); hear(d); };
      w.onerror = w.onclose = () => { if (run === this.run) this.fail('connection closed'); };
      this.ws.push(w);
    };
    sock('public', ['depth@100ms'], (d) => this.depth(d, S, run));
    sock('market', ['aggTrade', 'markPrice@1s', 'ticker', 'forceOrder', 'kline_1m', 'kline_5m'], (d) => this.market(d, S, run));
    this.watch = setInterval(() => this.check(), 1000);
    for (const part of [this.history(S, run), this.candles(S, run)]) part.catch(() => { if (run === this.run) this.fail('no past data'); });
  }
  /* A connection can stay open and send nothing, or only old news. Each of the two has something to
     say every second or two. Trades can pause, but ticker and candles name the newest one. */
  check() {
    if (!this.ws.length) return;   /* it is waiting to try again */
    const old = (t) => t > 0 && Date.now() - t > SILENT;
    if (this.heard.some(old)) this.fail('silent or late');
    else if (old(this.behind)) { this.m.noAgg = this.goal; this.fail('trades are missing'); }
    else if (!this.m.bookOk && old(this.noBook)) this.fail('no order book');
  }
  /* The order book is a snapshot and the changes after it. Every change names the one before it. If
     one is missing, the book is wrong from there on, and a new snapshot is needed. */
  depth(d, S, run) {
    const m = this.m;
    if (this.lastU !== null && d.pu !== this.lastU) { this.changes = []; if (m.bookOk) { m.bookOk = false; this.noBook = Date.now(); } }
    this.lastU = d.u;
    if (m.bookOk) this.apply(d);
    if (m.bookOk && !m.leaving() && !this.asking && !this.answer) { this.changes = []; return; }
    this.changes.push(d); if (this.changes.length > 300) this.changes.shift();
    if (this.answer) this.join();
    else if (!this.asking && Date.now() - this.asked >= 1500 * 2 ** this.missed) this.snapshot(S, run);   /* never hammer Binance */
  }
  async snapshot(S, run) {
    this.asking = true; this.asked = Date.now();
    let j = null; try { j = await this.get('/fapi/v1/depth?symbol=' + S + '&limit=1000'); } catch {}
    if (run !== this.run) return;
    this.asking = false; this.answer = j;
    if (j) this.join(); else if (++this.missed > 3) { this.missed = 3; if (!this.m.bookOk) this.fail('no order book'); }
  }
  join() {
    const m = this.m, j = this.answer, rest = this.changes.filter((x) => x.u >= j.lastUpdateId);
    if (!rest.length) return;   /* the change that follows is still to come */
    this.answer = null;
    if (rest[0].U > j.lastUpdateId) return;   /* the snapshot is older than all changes that were kept: ask again, and keep these */
    this.changes = [];
    const sides = [j.bids, j.asks].map((side) => new Map(side.map(([p, q]) => [+p, +q])));
    if (!m.base) m.setTick([...sides[0].keys(), ...sides[1].keys()]);
    [m.bids, m.asks] = sides; for (const x of rest) this.apply(x);
    const [b, a] = m.best();
    m.reach = { lo: j.bids.length < 1000 ? 0 : +j.bids.at(-1)[0], hi: j.asks.length < 1000 ? Infinity : +j.asks.at(-1)[0], mid: m.last || (a + b) / 2 };
    this.missed = 0; m.bookOk = true; this.ready();
  }
  apply(d) {
    for (const [side, rows] of [[this.m.bids, d.b], [this.m.asks, d.a]]) for (const [p, q] of rows) +q ? side.set(+p, +q) : side.delete(+p);
  }
  market(d, S, run) {
    const m = this.m;
    if (d.e === 'aggTrade') { this.queue.push(d); this.drain(S, run); }
    else if (d.e === 'markPriceUpdate') { m.fund = +d.r; m.next = d.T; }
    else if (d.e === '24hrTicker') { m.chg = +d.P; m.vol = +d.q; m.last = m.last || +d.c; this.newest(d.L); }
    else if (d.e === 'forceOrder') { const o = d.o, e = { T: o.T, p: +o.ap || +o.p, usd: (+o.ap || +o.p) * +o.z, sell: o.S === 'SELL', liq: true }; m.liqs.push(e); if (m.liqs.length > 2000) m.liqs.splice(0, 1000); m.tape.push(e); }
    else if (d.e === 'kline') { const k = d.k; m.setBar(k.i === '1m' ? 'm1' : 'm5', { t: k.t, o: +k.o, h: +k.h, l: +k.l, c: +k.c, b: +k.Q, s: k.q - k.Q }); this.newest(k.L); }
  }
  /* L: the number of a trade that has happened. It must arrive here too. Binance leaves a few out, such
     as forced deleveraging. So what is still missing after a new start is none of ours (noAgg). */
  newest(L) { if (this.done && !this.goal && L > this.done && L > this.m.noAgg) { this.goal = L; this.behind = Date.now(); } }
  agg(d) {
    if (d.a > this.lastId) { this.lastId = this.m.id = d.a; this.m.trade(d.T, +d.p, +d.q, d.m); }
    this.done = Math.max(this.done, d.l); if (this.done >= this.goal) this.goal = this.behind = 0;
  }
  /* Trades are numbered without gaps. So a missing one shows, and is asked for before going on. */
  async drain(S, run) {
    if (this.lastId === null || this.filling) return;
    this.filling = true;
    for (let tries = 0; this.queue.length;) {
      const d = this.queue[0];
      if (d.a <= this.lastId + 1) { this.agg(this.queue.shift()); tries = 0; continue; }
      if (++tries > 8) return this.fail('trades are missing');
      let j = []; try { j = await this.get('/fapi/v1/aggTrades?symbol=' + S + '&limit=1000&fromId=' + (this.lastId + 1)); } catch {}
      if (run !== this.run) return;
      const before = this.lastId; for (const x of j) if (x.a < d.a) this.agg(x);
      if (this.lastId > before) tries = 0; else await new Promise((r) => setTimeout(r, 400));   /* its answer lags a little behind */
      if (run !== this.run) return;
    }
    this.filling = false;
    if (!this.hasTrades) { this.hasTrades = true; this.ready(); }
  }
  /* The last ten minutes of trades, or after a cut all since then, as far as ten requests reach. */
  async history(S, run) {
    const m = this.m, had = m.id; let all = [];
    for (let i = 0; i < 10; i++) {
      const j = await this.get('/fapi/v1/aggTrades?symbol=' + S + '&limit=1000' + (all.length ? '&fromId=' + Math.max(0, all[0].a - 1000) : ''));
      if (run !== this.run) return;
      all = (all.length ? j.filter((x) => x.a < all[0].a) : j).concat(all);
      if (j.length < 1000 || (had === null ? all[0].T < m.now() - HISTORY : all[0].a <= had + 1)) break;
    }
    if (!all.length) throw Error('no trades');
    while (!m.base) { await new Promise((r) => setTimeout(r, 100)); if (run !== this.run) return; }   /* the price steps come with the order book */
    let from = 0, liqs = [];
    if (had !== null && all[0].a <= had + 1) this.lastId = had;   /* nothing is missing in between: go on */
    else {
      liqs = m.tape.filter((e) => e.liq); m.clearTrades();
      this.lastId = all[0].a - 1; from = Math.ceil(all[0].T / S5) * S5;   /* the first five seconds are only partly here */
    }
    for (const x of all) if (x.T >= from) this.agg(x); else this.lastId = x.a;
    m.tape.push(...liqs); m.tape.sort((a, b) => a.T - b.T);
    await this.drain(S, run);
  }
  /* Just after a candle has ended, Binance may still answer with an unfinished one. Its amounts only
     grow, so the fuller one is right, and a second look a little later finds what was missing. */
  async bars(S, run) {
    for (const [name, i, n] of [['m1', '1m', 1000], ['m5', '5m', 300]]) {   /* about a day at most: older days are held back (D-036) */
      const j = await this.get('/fapi/v1/klines?symbol=' + S + '&interval=' + i + '&limit=' + n); if (run !== this.run) return;
      const have = new Map(this.m[name].map((b) => [b.t, b])), end = j[j.length - 1][0];
      this.m[name] = j.map((k) => { const b = { t: k[0], o: +k[1], h: +k[2], l: +k[3], c: +k[4], b: +k[10], s: k[7] - k[10] }, h = have.get(b.t); return h && h.b + h.s >= b.b + b.s ? h : b; }).concat(this.m[name].filter((b) => b.t > end));
    }
  }
  async candles(S, run) {
    await this.bars(S, run); if (run !== this.run) return;
    this.second = setTimeout(() => this.bars(S, run).catch(() => {}), 15e3);
    const j = await this.get('/fapi/v1/ticker/24hr?symbol=' + S); if (run !== this.run) return;
    if (this.m.chg === null) { this.m.chg = +j.priceChangePercent; this.m.vol = +j.quoteVolume; }
    this.hasCandles = true; this.ready();
  }
}
