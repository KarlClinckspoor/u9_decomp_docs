#!/usr/bin/env python3
"""progress_page.py -> build/progress_page/index.html   (2026-12-17, maintainer request)

One self-contained HTML progress page for the u9.exe decomp, rebuilt from the last full build
(match/results.json via match/progress.compute) after every post:
  - a tile map, one tile per game function in address order, coloured by the four categories
    (like the u6 docs/progress.svg),
  - the category / goal tables and the batch history (model_eval/batch_history.tsv),
  - histograms of the sizes of what is left: open functions, and classes by their open bytes.
Publish with the artifacts tool (slug in model_eval/progress_page.slug once it exists).
"""
import collections, datetime, html, json, os, sys
ME = os.path.dirname(os.path.abspath(__file__)); U9E = os.path.dirname(os.path.dirname(ME)); M = f"{U9E}/tools"
sys.path.insert(0, M)
import progress

res = json.load(open(f"{U9E}/build/results.json"))
c = progress.compute(res)
tot = c["tot_b"]
CAT = [("byte-match", "b"), ("assembly", "a"), ("tables", "a"), ("behaviour-match", "e"), ("unused code", "u"), ("no-match", "n")]
code = dict(CAT)

# class of each function, from the index (source of truth)
cls = {}
for l in open(f"{U9E}/config/functions.tsv"):
    r = l.rstrip("\n").split("\t")
    if r[0] == "address" or len(r) < 5: continue
    cls[int(r[0], 16)] = r[4].strip()

fc = c["fcat"]
tiles = "".join(code[k] for _, _, k in fc)
vas = [va for va, _, _ in fc]
sizes = [s for _, s, _ in fc]
names = {}
for r in c["rows"]:
    if r["kind"] == "func": names[r["va"]] = r["name"]

# what is left: open C++ functions (no-match outside assembly) and classes by open bytes
open_f = [(va, s) for va, s, k in fc if k == "no-match"]
BINS = [(64, "≤ 64 B"), (128, "65–128"), (256, "129–256"), (512, "257–512"), (1024, "513 B–1 KB"),
        (2048, "1–2 KB"), (4096, "2–4 KB"), (8192, "4–8 KB"), (10 ** 9, "> 8 KB")]
def binned(items):
    out = [[lab, 0, 0] for _, lab in BINS]
    for s in items:
        i = next(j for j, (hi, _) in enumerate(BINS) if s <= hi)
        out[i][1] += 1; out[i][2] += s
    return out
fhist = binned([s for _, s in open_f])
cb = collections.defaultdict(lambda: [0, 0])
for va, s in open_f:
    k = cls.get(va, "")
    if k: cb[k][0] += 1; cb[k][1] += s
chist = binned([b for _, b in cb.values()])
free_open = sum(s for va, s in open_f if not cls.get(va))
top_cls = sorted(cb.items(), key=lambda x: -x[1][1])[:12]

hist = [l.rstrip("\n").split("\t") for l in open(f"{U9E}/reference/batch_history.tsv")][1:]
cat = c["cat"]
done_goal = c["clean_b"] + c["asm_done"] + c["tab_done"]
when = res.get("time", "")[:16].replace("T", " ")

def e(x): return html.escape(str(x))
def pct(b): return f"{100.0 * b / tot:.2f} %"

# byte map: game code laid end to end in 256-byte chunks, each coloured by the category with most bytes in it
CH = 256; btiles, bva = [], []; acc = collections.Counter(); fill = 0; start = None
for va, s, k in fc:
    off = 0
    while off < s:
        if start is None: start = va + off
        take = min(s - off, CH - fill); acc[k] += take; fill += take; off += take
        if fill == CH:
            btiles.append(code[acc.most_common(1)[0][0]]); bva.append(start); acc.clear(); fill = 0; start = None
if fill: btiles.append(code[acc.most_common(1)[0][0]]); bva.append(start)
data = json.dumps({"t": tiles, "v": vas, "s": sizes, "bt": "".join(btiles), "bv": bva,
                   "n": {f"{va:X}": names[va] for va in vas if va in names}}, separators=(",", ":"))

cat_rows = "".join(
    f"<tr><td><i class='sw {code[k]}'></i>{e(k)}</td><td>{n:,}</td><td>{b:,}</td><td>{pct(b)}</td></tr>"
    for k, (n, b) in cat.items())
cpp_b = tot - c["asm_b"] - c["dead_b"] - c["tab_b"]
goal_rows = "".join(f"<tr><td>{e(a)}</td><td>{d:,}</td><td>{t:,}</td><td>{100.0 * d / t:.2f} %</td></tr>" for a, d, t in [
    ("C++ the game uses", c["clean_b"] - c["dead_done"], cpp_b),
    ("unused C++", c["dead_done"], c["dead_b"]),
    ("hand-written assembly", c["asm_done"], c["asm_b"]),
    ("tables, linker stubs", c["tab_done"], c["tab_b"]),
    ("whole goal", done_goal, tot)])
bh_rows = "".join(
    f"<tr><td>{e(b)}</td><td>{e(k)}</td><td>{e(w)}</td><td>{e(p)}/{e(a)}</td><td>+{e(po)}</td>"
    f"<td>{int(t) / 1e6:.2f} M</td><td>{(f'{int(t) / int(po) / 1000:.0f}k' if int(t) else '–')}</td><td>{int(af):,}</td></tr>"
    for b, k, w, a, p, po, t, cm, af in hist)
tok = sum(int(h[6]) for h in hist); posted = sum(int(h[5]) for h in hist)

def bars(rows, unit):
    mx_n = max(r[1] for r in rows) or 1; mx_b = max(r[2] for r in rows) or 1
    return "".join(
        f"<div class='hr'><span class='hl'>{e(l)}</span>"
        f"<span class='hb'><b style='width:{100 * n / mx_n:.1f}%'></b><em>{n:,} {unit}</em></span>"
        f"<span class='hb by'><b style='width:{100 * b / mx_b:.1f}%'></b><em>{b / 1024:,.0f} KB</em></span></div>"
        for l, n, b in rows)

# what the code is compared with (maintainer 2026-12-23: say on the page that the target is unpatched, with notes about GOG's hand patches)
kat = {va: k for va, _, k in fc}
def st(*vas): return ", ".join(dict.fromkeys(kat.get(v, "not in the index") for v in vas))
gog_rows = "".join(f"<tr><td>{e(a)}</td><td class='l'>{e(t)}</td><td>{e(k)}</td></tr>" for a, t, k in [
    ("49E110", "returns at once, so the mouse is no longer kept inside the window", st(0x49E110)),
    ("4E8800", "a test removed: one call now always happens", st(0x4E8800)),
    ("5848F0", "movie player: colour depth forced to 32 bits", st(0x5848F0)),
    ("599910", "one render-state call replaced by the result 0", st(0x599910)),
    ("59FFA0", "one call argument changed from 0 to 1", st(0x59FFA0)),
    ("5C3B20", "window procedure: losing focus handled differently, probably minimising the window", st(0x5C3B20)),
    ("745D50", "time constant 1000 changed to 100", "data"),
    ("753260", "mouse-position constant -0.5 changed to -0.25", "data"),
    ("file", "imports dshow.dll instead of ole32.dll; resources, header sizes and checksum differ", "not code")])

top_rows = "".join(f"<tr><td>{e(k)}</td><td>{n}</td><td>{b:,}</td></tr>" for k, (n, b) in top_cls)

page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>u9 decomp progress</title>
<meta name="claude:search" content="Progress report for a byte-matching decompilation of an old Windows game executable. A tile map shows every function coloured by whether it is byte-matched, assembly, behaviour-matched or still open, with tables of totals and batch history and histograms of the remaining function and class sizes. Also called a decomp progress dashboard or matching status map.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Spectral:wght@500&family=Inter:wght@400;600&display=swap" rel="stylesheet">
<style>
:root{{color-scheme:light dark;--bg:light-dark(#fff,#0d0e18);--ink:light-dark(#14110f,#ecebf3);--mut:light-dark(#5d6170,#9a9db0);--rule:light-dark(#e3e5ea,#262838);
--b:light-dark(#1d2bd8,#6f7bff);--a:light-dark(#7d8fb3,#55648a);--e:light-dark(#f2a33a,#e89b2f);--n:light-dark(#e6e8ee,#22243a);--u:light-dark(#9fd3c7,#2f6f64)}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif;overflow-x:clip}}
.band{{padding-block:clamp(24px,4vw,56px);padding-inline:max(5vw,16px)}}
.w{{max-width:1240px;margin:0 auto}}
h1,h2{{font-family:Spectral,Georgia,serif;font-weight:500;line-height:1.05;margin:0 0 .4em}}
h1{{font-size:clamp(32px,5vw,50px)}}h2{{font-size:clamp(24px,3vw,32px);margin-top:.2em}}
p{{max-width:70ch;margin:.3em 0 1em}}.mut{{color:var(--mut);font-size:14px}}
.figs{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px 28px;margin:18px 0 22px;border-top:1px solid var(--rule);padding-top:14px}}
.figs div b{{display:block;font:500 clamp(28px,3.6vw,40px)/1.1 Spectral,Georgia,serif}}.figs div span{{font-size:14px;color:var(--mut)}}
.figs .k b{{color:var(--b)}}
canvas{{width:100%;display:block;border-radius:4px}}
.maps{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,520px),1fr));gap:20px 32px;margin-top:12px}}
figure{{margin:0}}figcaption{{font-size:15px;margin:0 0 8px}}
.leg{{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:14px;margin:10px 0 0}}
.sw{{display:inline-block;width:12px;height:12px;border-radius:2px;margin-right:7px;vertical-align:-1px}}
.sw.b{{background:var(--b)}}.sw.a{{background:var(--a)}}.sw.e{{background:var(--e)}}.sw.u{{background:var(--u)}}.sw.n{{background:var(--n);outline:1px solid var(--rule)}}
#tip{{position:fixed;pointer-events:none;background:var(--ink);color:var(--bg);font-size:13px;padding:5px 8px;border-radius:4px;display:none;z-index:2;white-space:nowrap}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:28px 48px}}
.scroll{{overflow-x:auto}}
table{{border-collapse:collapse;width:100%;font-size:15px}}
th,td{{text-align:right;padding:6px 10px;border-bottom:1px solid var(--rule);white-space:nowrap}}
th:first-child,td:first-child{{text-align:left}}th{{font-weight:600;font-size:14px;color:var(--mut)}}
tr.tot td{{font-weight:600}}
th.l,td.l{{text-align:left}}.gog td.l{{white-space:normal;min-width:16em}}
.hr{{display:grid;grid-template-columns:7.5em minmax(0,1fr) minmax(0,1fr);gap:10px;align-items:center;font-size:14px;margin:5px 0}}
.hb{{position:relative;height:22px}}.hb b{{position:absolute;inset:0 auto 0 0;background:var(--b);border-radius:2px;opacity:.85}}
.hb.by b{{background:var(--a)}}.hb em{{position:relative;font-style:normal;padding-left:6px;line-height:22px;text-shadow:0 0 3px var(--bg)}}
.hh{{display:grid;grid-template-columns:7.5em minmax(0,1fr) minmax(0,1fr);gap:10px;font-size:13px;color:var(--mut)}}
.alt{{background:light-dark(#f4f5f8,#121424)}}
</style></head><body>
<section class="band"><div class="w">
<h1>{100.0 * c['clean_b'] / tot:.1f} % of u9.exe now compiles back byte for byte</h1>
<p>Counting the hand-written assembly and jump tables, {100.0 * done_goal / tot:.1f} % of the goal is done. Of the code the game uses, {100.0 * (c['clean_b'] - c['dead_done']) / cpp_b:.1f} % of the C++ matches. The rest is mostly unused code: compiled functions that nothing calls, {c['dead_mn']:,} of {c['dead_n']:,} matched so far. Until 23 December it was counted as done because its bytes are kept; now it counts only once it matches from source, so the total went down. Built from the full build of {e(when)}.</p>
<div class="figs">
<div class="k"><b>{cat['byte-match'][0]:,}</b><span>functions byte-matched</span></div>
<div><b>{100.0 * done_goal / tot:.1f} %</b><span>whole goal (C++ + assembly)</span></div>
<div><b>{cat['behaviour-match'][0]}</b><span>behaviour-matched, not counted as byte-match</span></div>
<div><b>{cat['no-match'][0]:,}</b><span>used functions still open ({cat['no-match'][1] / 1024:,.0f} KB)</span></div>
</div>
<div class="leg"><span><i class="sw b"></i>byte-match</span><span><i class="sw a"></i>assembly, tables</span><span><i class="sw e"></i>behaviour-match</span><span><i class="sw u"></i>unused code, not matched yet</span><span><i class="sw n"></i>no match yet</span><span class="mut">point at a tile for details</span></div>
<div class="maps">
<figure><figcaption><b>By function</b> <span class="mut">one tile per function, in address order: {100.0 * (cat['byte-match'][0] + cat['assembly'][0] + cat['tables'][0]) / len(fc):.0f} % of tiles done</span></figcaption>
<canvas id="map" aria-label="Tile map of all game functions by matching status"></canvas></figure>
<figure><figcaption><b>By bytes</b> <span class="mut">one tile per 256 bytes of code, in address order: {100.0 * done_goal / tot:.0f} % of tiles done; big open functions show as grey blocks</span></figcaption>
<canvas id="bmap" aria-label="Tile map of game code in 256-byte blocks by matching status"></canvas></figure>
</div>
</div></section>

<section class="band alt"><div class="w grid">
<div><h2>Where the bytes stand</h2><div class="scroll"><table>
<thead><tr><th>category</th><th>functions</th><th>bytes</th><th>share</th></tr></thead><tbody>{cat_rows}</tbody></table></div></div>
<div><h2>Progress against the goal</h2><div class="scroll"><table>
<thead><tr><th>part</th><th>done B</th><th>total B</th><th>%</th></tr></thead><tbody>{goal_rows}</tbody></table></div></div>
</div></section>

<section class="band"><div class="w">
<h2>What the code is compared with</h2>
<p>The target is the <b>unpatched</b> 1.19f u9.exe, linked on 31 January 2000. 1.19f is the unofficial patch that followed the last official one, 1.18f; "unpatched" here means without the later changes described below. The copy sold by GOG is that same program with a few later changes made directly in the finished file, very probably by GOG. Until 23 December that GOG copy was the target, and four of the changed functions (4E8800, 5848F0, 599910 and 5C3B20) could not match it.</p>
<p>All the changed functions are now matched against the original code, so none of them needs a hand patch any more. GOG's changes are recorded separately, and the project can produce the exact GOG file from 1.19f.</p>
<div class="scroll"><table class="gog"><thead><tr><th>address</th><th class="l">what GOG's copy changes</th><th>original version here</th></tr></thead><tbody>{gog_rows}</tbody></table></div>
<p class="mut" style="margin-top:14px">Not a GOG change: in 567350 (5.5 KB) two instructions come out in another order than in the original. We can only fix that by adjusting the order ourselves after compiling, so it is never counted as a byte match. Its status here: {st(0x567350)}.</p>
</div></section>

<section class="band alt"><div class="w">
<h2>Batches since 16 December</h2>
<p class="mut">Sonnet workers first, mostly Opus since 22 December; "passed" counts the worker's own try.py passes, "posted" what reached the build. {posted:,} functions for {tok / 1e6:.1f} M tokens, {tok / max(posted, 1) / 1000:.0f}k per posted function.</p>
<div class="scroll"><table>
<thead><tr><th>batch</th><th>kind</th><th>workers</th><th>passed</th><th>posted</th><th>tokens</th><th>per pass</th><th>total after</th></tr></thead>
<tbody>{bh_rows}</tbody></table></div>
</div></section>

<section class="band"><div class="w grid">
<div><h2>What is left: functions by size</h2>
<p class="mut">{len(open_f):,} open functions, {sum(s for _, s in open_f) / 1024:,.0f} KB.</p>
<div class="hh"><span>size</span><span>functions</span><span>bytes</span></div>{bars(fhist, '')}</div>
<div><h2>What is left: classes by open bytes</h2>
<p class="mut">{len(cb):,} classes with open methods; functions with no class hold {free_open / 1024:,.0f} KB more.</p>
<div class="hh"><span>open bytes</span><span>classes</span><span>bytes</span></div>{bars(chist, '')}</div>
</div>
<div class="w" style="margin-top:28px"><h2>Largest open classes</h2><div class="scroll"><table>
<thead><tr><th>class</th><th>open functions</th><th>open bytes</th></tr></thead><tbody>{top_rows}</tbody></table></div></div>
</section>
<div id="tip"></div>
<script>
{{
const D={data};
const tip=document.getElementById('tip');
const lab={{b:'byte-match',a:'assembly or table',e:'behaviour-match',u:'unused code, not matched yet',n:'no match yet'}};
const hex=v=>'0x'+v.toString(16).toUpperCase().padStart(8,'0');
const maps=[
  {{cv:document.getElementById('map'),t:D.t,info:i=>{{const nm=D.n[D.v[i].toString(16).toUpperCase()]||'';return hex(D.v[i])+'  '+D.s[i]+' B  '+lab[D.t[i]]+(nm?'  '+nm:'')}}}},
  {{cv:document.getElementById('bmap'),t:D.bt,info:i=>hex(D.bv[i])+'  256 B block  '+lab[D.bt[i]]}}];
const colors=()=>{{const cs=getComputedStyle(document.documentElement),col={{}},probe=document.createElement('i');document.body.appendChild(probe);
  for(const k of 'baenu'){{probe.style.color=cs.getPropertyValue('--'+k).trim();col[k]=getComputedStyle(probe).color}}probe.remove();return col}};
const draw=()=>{{const col=colors();for(const m of maps){{
  const w=m.cv.clientWidth,N=m.t.length;m.sz=w<500?4:w<700?5:6;m.cols=Math.floor(w/m.sz);
  const rows=Math.ceil(N/m.cols),dpr=window.devicePixelRatio||1;
  m.cv.style.height=rows*m.sz+'px';m.cv.width=w*dpr;m.cv.height=rows*m.sz*dpr;
  const g=m.cv.getContext('2d');g.scale(dpr,dpr);
  for(let i=0;i<N;i++){{g.fillStyle=col[m.t[i]];g.fillRect((i%m.cols)*m.sz,Math.floor(i/m.cols)*m.sz,m.sz-1,m.sz-1)}}}}}};
const ro=new ResizeObserver(draw);for(const m of maps)ro.observe(m.cv);
matchMedia('(prefers-color-scheme: dark)').addEventListener('change',draw);
new MutationObserver(draw).observe(document.documentElement,{{attributes:true,attributeFilter:['data-theme']}});
for(const m of maps){{
  m.cv.addEventListener('mousemove',ev=>{{
    const r=m.cv.getBoundingClientRect(),x=ev.clientX-r.left,i=Math.floor((ev.clientY-r.top)/m.sz)*m.cols+Math.floor(x/m.sz);
    if(i<0||i>=m.t.length||x>=m.cols*m.sz){{tip.style.display='none';return}}
    tip.textContent=m.info(i);tip.style.display='block';
    tip.style.left=Math.min(ev.clientX+12,innerWidth-tip.offsetWidth-8)+'px';tip.style.top=(ev.clientY+14)+'px'}});
  m.cv.addEventListener('mouseleave',()=>tip.style.display='none')}}
}}
</script>
</body></html>
"""
out = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "build", "progress_page"); os.makedirs(out, exist_ok=True)
open(f"{out}/index.html", "w").write(page)
print(f"{out}/index.html  {len(page):,} B  ({len(fc)} tiles, {len(open_f)} open functions, {len(cb)} open classes)")
