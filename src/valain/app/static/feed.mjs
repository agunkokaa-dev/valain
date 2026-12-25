/* The market and its live feed (P10.2). Nothing here touches the page, so node can test it.
   Live messages come straight from Binance; past data comes through our server (market.py). */

/* From which size, in dollars, a trade counts as big. */
export const COINS = { BTC: 250e3, ETH: 100e3, SOL: 50e3, WIF: 5e3 };
export const STREAM = 'wss://fstream.binance.com/';
export const S5 = 5000;
const HISTORY = 10 * 60e3, MAXBARS = 720, REACH = 0.01, SILENT = 9000;

export class Market {
  constructor(coin) {
    Object.assign(this, { coin, bids: new Map(), asks: new Map(), bookOk: false, tick: 0, base: 0, cols: new Map(), off: null,
      m1: [], m5: [], liqs: [], last: 0, chg: null, fund: null, next: 0, vol: 0 });
    this.clearTrades();
  }
  clearTrades() { this.s5 = []; this.tape = []; this.bigs = []; this.prof = new Map(); this.since = 0; }
  now() { return Date.now() + (this.off || 0); }
  /* How far Binance's clock is ahead of this PC's. */
  clock(E) { const d = E - Date.now(); this.off = this.off === null ? d : Math.max(d, this.off - 0.05); }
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
    if (this.base) this.addProfile(p, usd, sell);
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
  /* One look at the whole book, added to the column of these five seconds. */
  sample(at) {
    const [b, a] = this.best(); if (!b || a === Infinity) return;
    const mid = (a + b) / 2, t = Math.floor(at / S5) * S5; let c = this.cols.get(t);
    if (!c) {
      const lo = Math.floor(mid * (1 - REACH) / this.base);
      this.cols.set(t, c = { lo, a: new Float32Array(Math.ceil(mid * 2 * REACH / this.base)), n: 0 });
      if (this.cols.size > MAXBARS) this.cols.delete(this.cols.keys().next().value);
    }
    c.n++;
    for (const side of [this.bids, this.asks]) for (const [p, q] of side) {
      const i = Math.floor(p / this.base + 1e-6) - c.lo;
      if (i >= 0 && i < c.a.length) c.a[i] += p * q; else if (Math.abs(p / mid - 1) > 0.05) side.delete(p);
    }
  }
  setBar(name, bar) {
    const a = this[name], l = a[a.length - 1];
    if (l && bar.t === l.t) a[a.length - 1] = bar; else if (!l || bar.t > l.t) { a.push(bar); if (a.length > MAXBARS) a.shift(); }
  }
}

/* Says 'live' once everything is there: the order book, the trades of the last minutes without a gap,
   and the candles. Says 'none' as soon as anything is missing, and then tries again until stop(). */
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
    this.close(); this.m.bookOk = false; this.on('none', why);
    this.again = setTimeout(() => this.open(), Math.min(20e3, 1500 * 2 ** this.tries++));
  }
  ready() {
    if (!this.isLive && this.m.bookOk && this.hasTrades && this.hasCandles) { this.isLive = true; this.tries = 0; this.on('live'); }
  }
  async get(path) {
    const r = await fetch('/binance' + path);
    if (!r.ok) throw Error('HTTP ' + r.status);
    return r.json();
  }
  open() {
    this.close(); const run = this.run, m = this.m, s = m.coin.toLowerCase() + 'usdt', S = m.coin + 'USDT';
    Object.assign(this, { queue: [], pending: [], missed: 0, lastId: null, lastU: null, checked: false, asking: false, asked: 0,
      filling: false, isLive: false, hasTrades: false, hasCandles: false });
    const heard = [];
    const sock = (path, streams, hear) => {
      const n = heard.push(Date.now()) - 1;
      let w; try { w = new WebSocket(STREAM + path + '/stream?streams=' + streams.map((x) => s + '@' + x).join('/')); } catch { this.again = setTimeout(() => this.fail('no connection')); return; }
      w.onmessage = (e) => { if (run !== this.run) return; heard[n] = Date.now(); hear(JSON.parse(e.data).data); };
      w.onerror = w.onclose = () => { if (run === this.run) this.fail('connection closed'); };
      this.ws.push(w);
    };
    sock('public', ['depth@100ms'], (d) => { m.clock(d.E); this.depth(d, S, run); });
    sock('market', ['aggTrade', 'markPrice@1s', 'ticker', 'forceOrder', 'kline_1m', 'kline_5m'], (d) => this.market(d, S, run));
    /* A socket can stay open and send nothing, so silence counts as a failure too: each of the two
       has something to say at least once a second. */
    this.watch = setInterval(() => { if (heard.some((t) => Date.now() - t > SILENT)) this.fail('silent'); }, 1000);
    for (const part of [this.history(S, run), this.candles(S, run)]) part.catch(() => { if (run === this.run) this.fail('no past data'); });
  }
  async depth(d, S, run) {
    const m = this.m;
    if (this.lastU === null) {
      this.pending.push(d);
      if (this.asking || Date.now() - this.asked < 1500 * 2 ** this.missed) return;   /* never hammer Binance */
      this.asking = true; this.asked = Date.now();
      let j; try { j = await this.get('/fapi/v1/depth?symbol=' + S + '&limit=1000'); } catch { if (run === this.run) { this.asking = false; if (++this.missed > 3) this.fail('no order book'); } return; }
      if (run !== this.run) return;
      this.asking = false;
      const rest = this.pending.filter((x) => x.u >= j.lastUpdateId); this.pending = [];
      if (rest.length && rest[0].U > j.lastUpdateId) return;   /* the snapshot is too old: ask again at a later message */
      m.bids = new Map(j.bids.map(([p, q]) => [+p, +q])); m.asks = new Map(j.asks.map(([p, q]) => [+p, +q]));
      if (!m.base) { m.setTick([...m.bids.keys(), ...m.asks.keys()]); for (const t of m.tape) if (!t.liq) m.addProfile(t.p, t.usd, t.sell); }
      this.lastU = j.lastUpdateId;
      for (const x of rest) { this.apply(x); this.lastU = x.u; }
      this.checked = rest.length > 0; m.bookOk = true; this.ready();
      return;
    }
    if (d.u < this.lastU) return;
    /* Every change names the one before it. If one is missing, the book is wrong from there on. */
    if (this.checked && d.pu !== this.lastU) { this.lastU = null; this.checked = false; m.bookOk = false; return this.depth(d, S, run); }
    this.checked = true; this.apply(d); this.lastU = d.u;
  }
  apply(d) {
    for (const [side, rows] of [[this.m.bids, d.b], [this.m.asks, d.a]]) for (const [p, q] of rows) +q ? side.set(+p, +q) : side.delete(+p);
  }
  market(d, S, run) {
    const m = this.m;
    if (d.e === 'aggTrade') { this.queue.push(d); this.drain(S, run); }
    else if (d.e === 'markPriceUpdate') { m.fund = +d.r; m.next = d.T; }
    else if (d.e === '24hrTicker') { m.chg = +d.P; m.vol = +d.q; m.last = m.last || +d.c; }
    else if (d.e === 'forceOrder') { const o = d.o, e = { T: o.T, p: +o.ap || +o.p, usd: (+o.ap || +o.p) * +o.z, sell: o.S === 'SELL', liq: true }; m.liqs.push(e); if (m.liqs.length > 2000) m.liqs.splice(0, 1000); m.tape.push(e); }
    else if (d.e === 'kline') { const k = d.k; m.setBar(k.i === '1m' ? 'm1' : 'm5', { t: k.t, o: +k.o, h: +k.h, l: +k.l, c: +k.c, b: +k.Q, s: k.q - k.Q }); }
  }
  agg(d) { if (d.a > this.lastId) { this.lastId = d.a; this.m.trade(d.T, +d.p, +d.q, d.m); } }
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
  /* The last ten minutes of trades, as far as ten requests reach. */
  async history(S, run) {
    let all = [];
    for (let i = 0; i < 10; i++) {
      const j = await this.get('/fapi/v1/aggTrades?symbol=' + S + '&limit=1000' + (all.length ? '&fromId=' + Math.max(0, all[0].a - 1000) : ''));
      if (run !== this.run) return;
      all = (all.length ? j.filter((x) => x.a < all[0].a) : j).concat(all);
      if (j.length < 1000 || all[0].T < Date.now() + (this.m.off || 0) - HISTORY) break;
    }
    if (!all.length) throw Error('no trades');
    const liqs = this.m.tape.filter((e) => e.liq);
    this.m.clearTrades(); this.lastId = all[0].a - 1;
    const from = Math.ceil(all[0].T / S5) * S5;   /* the first five seconds are only partly here */
    for (const x of all) if (x.T >= from) this.agg(x); else this.lastId = x.a;
    this.m.tape = this.m.tape.concat(liqs).sort((a, b) => a.T - b.T);
    await this.drain(S, run);
  }
  /* Just after a candle has ended, Binance may still answer with an unfinished one. Its amounts only
     grow, so the fuller one is right, and a second look a little later finds what was missing. */
  async bars(S, run) {
    for (const [name, i] of [['m1', '1m'], ['m5', '5m']]) {
      const j = await this.get('/fapi/v1/klines?symbol=' + S + '&interval=' + i + '&limit=300'); if (run !== this.run) return;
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
