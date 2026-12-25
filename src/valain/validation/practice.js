// The candle viewer of the practice page (practice.py). It gets its data from the page itself.
{
const $=id=>document.getElementById(id),D=JSON.parse($('data').textContent),K=D.lines.length;
const box=$('chart'),pen=box.getContext('2d'),[START,END]=D.days,RIGHT=74,FOOT=24,PAGE=25;
const SIZES=[5,15,60,240,1440,4320,10080,40320].filter(s=>s>=D.step);
// T: coin, short, opened, closed, open price, close price, stop, target, exit, profit, flag
const T=D.trades,by=D.coins.map(()=>[]);T.forEach((t,i)=>by[t[0]].push(i));
let coin=0,from=START,to=END,now=-1,list=0,at=null,ink={};

// Times are minutes since 1970, prices whole price steps until they are shown.
const unpack=(runs,size)=>{const n=runs.reduce((a,r)=>a+r.c.length/4,0);
const f={n,t:new Float64Array(n),s:new Uint16Array(n).fill(size),
v:Array.from({length:4+K},()=>new Float64Array(n))};let i=0;
for(const r of runs){const m=r.c.length/4;let last=0;
for(let j=0;j<m;j++){const o=last+r.c[4*j],c=o+r.c[4*j+3];f.t[i+j]=r.t+j*size;f.v[0][i+j]=o;
f.v[1][i+j]=Math.max(o,c)+r.c[4*j+1];f.v[2][i+j]=Math.min(o,c)-r.c[4*j+2];f.v[3][i+j]=c;last=c}
r.l.forEach((l,k)=>{let x=0;for(let j=0;j<m;j++)f.v[4+k][i+j]=l[j]===null?NaN:x+=l[j]});i+=m}
return f};
// The strategy's own candles where they are, and the larger ones in between.
const join=(a,b)=>{const pick=[];let i=0;
for(let j=0;j<b.n;j++){const end=b.t[j]+D.rough;
if(i<a.n&&a.t[i]<end)while(i<a.n&&a.t[i]<end)pick.push([a,i++]);else pick.push([b,j])}
const n=pick.length,f={n,t:new Float64Array(n),s:new Uint16Array(n),
v:Array.from({length:4+K},()=>new Float64Array(n))};
pick.forEach(([x,i],j)=>{f.t[j]=x.t[i];f.s[j]=x.s[i];f.v.forEach((v,k)=>v[j]=x.v[k][i])});return f};
const ready=[],candles=c=>{if(!ready[c]){const d=D.coins[c],fine=unpack(d.fine,D.step);
if(d.rough.length){const rough=unpack(d.rough,D.rough);ready[c]={rough,all:join(fine,rough)}}
else ready[c]={all:fine};d.fine=d.rough=null}return ready[c]};
const first=(t,x)=>{let a=0,b=t.length;while(a<b){const m=a+b>>1;t[m]<x?a=m+1:b=m}return a};

// The candles to draw: so few that each is at least 4 pixels wide. Several make a larger one.
const view=wide=>{const want=(to-from)/Math.max(20,wide/4);
const size=SIZES.find(s=>s>=want)||SIZES.at(-1),c=candles(coin);
const f=c.rough&&size>=D.rough?c.rough:c.all,out=[];let last;
// A larger candle that opened before the left edge can still reach into the view.
for(let i=first(f.t,Math.min(Math.floor(from/size)*size,from-D.rough));i<f.n&&f.t[i]<to;i++){
const s=Math.max(size,f.s[i]),t=Math.floor(f.t[i]/s)*s;if(t+s<=from)continue;
const v=f.v.map(x=>x[i]);
if(last&&last.t===t&&last.s===s){last.v[1]=Math.max(last.v[1],v[1]);
last.v[2]=Math.min(last.v[2],v[2]);last.v[3]=v[3];for(let k=4;k<4+K;k++)last.v[k]=v[k]}
else out.push(last={t,s,v})}return out};

const two=x=>String(x).padStart(2,'0'),when=(m,time=true)=>{const d=new Date(m*6e4);
return d.toISOString().slice(0,10)+(time?' '+two(d.getUTCHours())+':'+two(d.getUTCMinutes()):'')};
const span=m=>m<60?m+' min':m<1440?m/60+' h':m/1440+(m===1440?' day':' days');
const cash=x=>x.toLocaleString('en',{minimumFractionDigits:2,maximumFractionDigits:2});
const price=(x,c=coin)=>x.toFixed(D.coins[c].digits),scale=()=>10**D.coins[coin].digits;
const colours=()=>{const probe=document.createElement('i');document.body.append(probe);
for(const name of['ink','soft','grid','axis','card','ok','bad','rise','sink',
...D.lines.map((_,k)=>'l'+k)]){probe.style.color=`var(--${name})`;
ink[name]=getComputedStyle(probe).color}probe.remove()};

let seen=[],place=null;
const part=t=>D.parts.findLastIndex(p=>p[0]<=t);
const tell=near=>{const sizes=new Set(seen.map(b=>b.s));
const q=D.parts[part(Math.max(from,START))]||D.parts[0];
$('seen').textContent=`${when(from)} to ${when(to)} UTC. `+(sizes.size?'One candle: '+
[...sizes].sort((a,b)=>a-b).map(span).join(' or '):'No candles here')+'. '+
(near.length===1?'1 trade':near.length.toLocaleString('en')+' trades')+' in view'+
(near.length>300?', marked at the bottom: zoom in to see them':'')+'.'+(q[1]?' Values: '+q[1]+'.':'');
$('in').disabled=to-from<=D.step*12;$('out').disabled=$('whole').disabled=from<=START&&to>=END;
$('left').disabled=from<=START;$('right').disabled=to>=END};
const draw=()=>{const W=box.clientWidth-RIGHT,Y=box.clientHeight-FOOT,dpr=devicePixelRatio||1;
if(W<50)return;box.width=box.clientWidth*dpr;box.height=box.clientHeight*dpr;
pen.setTransform(dpr,0,0,dpr,0,0);pen.font='12px system-ui,sans-serif';pen.textBaseline='middle';
const u=scale(),bars=seen=view(W),x=t=>(t-from)/(to-from)*W;
const near=by[coin].filter(i=>T[i][3]>=from&&T[i][2]<=to),few=near.length<=40;
tell(near);if(!bars.length){place=null;pen.textAlign='center';pen.fillStyle=ink.soft;
pen.fillText('No candles here',W/2,Y/2);return}
let low=Infinity,high=-Infinity;const fit=v=>{if(v<low)low=v;if(v>high)high=v};
for(const b of bars){fit(b.v[2]);fit(b.v[1])}
const room=high-low;for(const b of bars)for(let k=4;k<4+K;k++){const v=b.v[k];
if(v>low-room&&v<high+room)fit(v)}
// A stop far away would press the candles flat, so it is only named then.
if(now>=0&&T[now][0]===coin)for(const v of[T[now][6],T[now][7]])
if(v!==null&&v*u>low-room&&v*u<high+room)fit(v*u);
const edge=(high-low||1)*.06;low-=edge;high+=edge;const y=v=>(high-v)/(high-low)*Y;
place={x,y,W,Y,low,high};
const line=(a,b,c,d,colour,dash=[],w=1)=>{pen.strokeStyle=colour;pen.lineWidth=w;
pen.setLineDash(dash);pen.beginPath();pen.moveTo(a,b);pen.lineTo(c,d);pen.stroke();
pen.setLineDash([])};
// scales
const raw=(high-low)/u/5,p=10**Math.floor(Math.log10(raw)),tick=[1,2,5,10].find(m=>m*p>=raw)*p;
pen.textAlign='left';for(let v=Math.ceil(low/u/tick)*tick;v*u<high;v+=tick){
line(0,y(v*u),W,y(v*u),ink.grid);pen.fillStyle=ink.soft;
pen.fillText(price(v),W+8,Math.max(7,y(v*u)))}
const each=[5,15,30,60,180,360,720,1440,2880,7200,14400,43200,129600,525600]
.find(s=>s/(to-from)*W>=(to-from<2880*4?105:90))||525600;
pen.textAlign='center';for(let t=Math.ceil(from/each)*each;t<to;t+=each){const X=x(t);
if(X<40||X>W-40)continue;line(X,Y,X,Y+4,ink.axis);pen.fillStyle=ink.soft;
pen.fillText(each<1440?when(t).slice(5):when(t,false),X,Y+14)}
pen.save();pen.beginPath();pen.rect(0,0,W,Y);pen.clip();
for(const[t]of D.parts.slice(1))line(x(t),0,x(t),Y,ink.axis,[2,4]);
for(const b of bars){const[o,h,l,c]=b.v,X=x(b.t+b.s/2),w=Math.max(1,b.s/(to-from)*W*.7);
const colour=c>=o?ink.rise:ink.sink;line(X,y(h),X,y(l),colour);pen.fillStyle=colour;
pen.fillRect(X-w/2,Math.min(y(o),y(c)),w,Math.max(1,Math.abs(y(o)-y(c))));
if(c>=o&&w>4){pen.fillStyle=ink.card;pen.fillRect(X-w/2+1,y(c)+1,w-2,y(o)-y(c)-2)}}
for(let k=K-1;k>=0;k--){pen.strokeStyle=ink['l'+k];pen.lineWidth=2;pen.beginPath();let on=-1,end=0;
for(const b of bars){const v=b.v[4+k];if(Number.isNaN(v)){on=-1;continue}
const X=x(b.t+b.s/2),q=part(b.t);on===q&&b.t<=end?pen.lineTo(X,y(v)):pen.moveTo(X,y(v));
on=q;end=b.t+b.s}pen.stroke()}
// trades
const middle=t=>{let b=null;for(const c of bars){if(c.t>t)break;b=c}
return x(b&&t<b.t+b.s?b.t+b.s/2:t)};
const mark=(X,Y,draw)=>{for(const[w,c]of[[6,ink.card],[2.5,ink.ink]]){pen.lineWidth=w;
pen.strokeStyle=c;pen.lineJoin='round';pen.beginPath();draw(X,Y);pen.stroke()}};
const up=(X,Y)=>{pen.moveTo(X-6,Y+13);pen.lineTo(X,Y+3);pen.lineTo(X+6,Y+13);pen.closePath()};
const down=(X,Y)=>{pen.moveTo(X-6,Y-13);pen.lineTo(X,Y-3);pen.lineTo(X+6,Y-13);pen.closePath()};
const cross=(X,Y)=>{pen.moveTo(X-5,Y-5);pen.lineTo(X+5,Y+5);pen.moveTo(X+5,Y-5);pen.lineTo(X-5,Y+5)};
if(near.length>300){pen.fillStyle=ink.ink;for(const i of near)pen.fillRect(x(T[i][2]),Y-8,1,8)}
else for(const i of near){const t=T[i],a=middle(t[2]),b=middle(t[3]),sel=i===now;
if(sel||few){for(const[v,c]of[[t[6],ink.bad],[t[7],ink.ok]])
if(v!==null)line(a,y(v*u),Math.max(b,a+8),y(v*u),c,[6,4],sel?2:1);
line(a,y(t[4]*u),b,y(t[5]*u),ink.ink,[2,3],sel?2:1)}
if(near.length<=120||sel){mark(a,y(t[4]*u),t[1]?down:up);mark(b,y(t[5]*u),cross)}
else{pen.fillStyle=ink.ink;pen.fillRect(a-1,y(t[4]*u)-4,2,8)}}
if(now>=0&&T[now][0]===coin){const t=T[now],a=Math.max(4,Math.min(W-150,middle(t[2])));
pen.textAlign='left';for(const[v,name,c]of[[t[6],'stop','bad'],[t[7],'take-profit','ok']]){
if(v===null)continue;const Y0=y(v*u),out=Y0<0?-1:Y0>Y?1:0,words=name+' '+price(v)+
(out?out<0?' (above)':' (below)':''),Yt=out<0?10:out>0?Y-10:Y0+(v>t[4]?-10:10);
pen.lineWidth=4;pen.strokeStyle=ink.card;pen.strokeText(words,a,Yt);pen.fillStyle=ink[c];
pen.fillText(words,a,Yt)}}
if(at!==null)line(at,0,at,Y,ink.soft);pen.restore();line(0,Y,W,Y,ink.axis)};
let waiting=0;const redraw=()=>{waiting||=requestAnimationFrame(()=>{waiting=0;draw()})};

const read=X=>{at=X;let words='Point at a candle to read it.';
if(X!==null&&place){const t=from+X/place.W*(to-from),b=seen.findLast(b=>b.t<=t);
if(b&&t<b.t+b.s){const u=scale(),[o,h,l,c]=b.v.map(v=>v/u);
words=`${when(b.t)}, ${span(b.s)}: open ${price(o)}, high ${price(h)}, low ${price(l)}, close ${
price(c)}`+D.lines.map((n,k)=>Number.isNaN(b.v[4+k])?'':`; ${n} ${price(b.v[4+k]/u)}`).join('')}
else words=when(Math.floor(t))+': no candle here'}$('read').textContent=words;redraw()};
const go=(a,b)=>{const least=D.step*12,full=END-START;let w=Math.min(full,Math.max(least,b-a));
const mid=(a+b)/2;from=Math.max(START,Math.min(END-w,mid-w/2));to=from+w;at=null;read(null)};
const zoom=f=>{const m=(from+to)/2,w=(to-from)*f/2;go(m-w,m+w)};
const move=f=>{const w=(to-from)*f;if(f<0)go(Math.max(START,from+w),Math.max(START,from+w)+to-from);
else go(Math.min(END,to+w)-(to-from),Math.min(END,to+w))};
const show=(i,look=true)=>{now=i;const t=T[i];coin=t[0];$('coin').value=coin;
const m=Math.max(30*D.step,(t[3]-t[2])*.4);go(t[2]-m,t[3]+D.step+m);
const one=`Trade ${i+1}: ${t[1]?'short':'long'} ${D.coins[coin].pair}, ${when(t[2])} at ${
price(t[4])} to ${when(t[3])} at ${price(t[5])}. Ended by: ${D.exits[t[8]]}. ${cash(t[9])} USDT ${
''}after real costs.`+(t[10]?` At real costs: ${D.flags[t[10]]}.`:'');$('one').textContent=one;
const rows=shown();list=Math.floor(Math.max(0,rows.indexOf(i))/PAGE);table();
if(look)$('box').scrollIntoView({block:'center'})};
const step=d=>{const rows=by[coin];if(!rows.length)return;
let i=now>=0&&T[now][0]===coin?rows.indexOf(now)+d:d>0?rows.findIndex(i=>T[i][2]>=from):
rows.findLastIndex(i=>T[i][2]<to);if(i<0)i=d>0?rows.length-1:0;show(rows[Math.min(rows.length-1,i)],false)};

const shown=()=>$('which').value==='all'?T.map((_,i)=>i):by[+$('which').value];
const table=()=>{const rows=shown(),pages=Math.max(1,Math.ceil(rows.length/PAGE));
list=Math.max(0,Math.min(pages-1,list));const body=$('rows');body.replaceChildren();
for(const i of rows.slice(list*PAGE,(list+1)*PAGE)){const t=T[i],r=body.insertRow(),c=t[0];
if(i===now)r.className='now';const b=document.createElement('button');b.textContent=i+1;
b.setAttribute('aria-label',`Show trade ${i+1}`);b.onclick=()=>show(i);r.insertCell().append(b);
[D.coins[c].pair,t[1]?'short':'long',when(t[2]),when(t[3]),price(t[4],c),price(t[5],c),
price(t[6],c),t[7]===null?'none':price(t[7],c),D.exits[t[8]],cash(t[9]),D.flags[t[10]]||''
].forEach((x,k)=>{const d=r.insertCell();d.textContent=x;if(k>3&&k<8||k===9)d.className='n'})}
$('page').textContent=rows.length?`${(list*PAGE+1).toLocaleString('en')} to ${
Math.min(rows.length,(list+1)*PAGE).toLocaleString('en')} of ${rows.length.toLocaleString('en')
}`:'No trades';$('back').disabled=!list;$('next').disabled=list>=pages-1};

D.coins.forEach((c,i)=>{for(const id of['coin','which'])$(id).add(new Option(c.pair,i))});
const hint=$('one').textContent;
$('coin').onchange=e=>{coin=+e.target.value;now=-1;$('one').textContent=hint;table();read(null)};
$('which').onchange=()=>{list=0;table()};
$('in').onclick=()=>zoom(.5);$('out').onclick=()=>zoom(2);$('whole').onclick=()=>go(START,END);
$('left').onclick=()=>move(-.5);$('right').onclick=()=>move(.5);
$('before').onclick=()=>step(-1);$('after').onclick=()=>step(1);
$('back').onclick=()=>{list--;table()};$('next').onclick=()=>{list++;table()};
let held=null;
box.onpointerdown=e=>{held={x:e.offsetX,from,to};if(e.pointerType==='mouse')
box.setPointerCapture(e.pointerId)};
box.onpointerup=box.onpointercancel=()=>{held=null};
box.onpointermove=e=>{if(held&&Math.abs(e.offsetX-held.x)>3&&place){
const d=(held.x-e.offsetX)/place.W*(held.to-held.from),a=Math.max(START,Math.min(END-(held.to-
held.from),held.from+d));go(a,a+held.to-held.from)}
else read(place&&e.offsetX<=place.W?e.offsetX:null)};
box.onpointerleave=()=>{if(!held)read(null)};
box.onkeydown=e=>{const f={ArrowLeft:()=>move(-.25),ArrowRight:()=>move(.25),'+':()=>zoom(.5),
'=':()=>zoom(.5),'-':()=>zoom(2)}[e.key];if(f){e.preventDefault();f()}};
new ResizeObserver(redraw).observe(box);
matchMedia('(prefers-color-scheme:dark)').addEventListener('change',()=>{colours();redraw()});
colours();table();read(null)}
