"""Top-5 lesson showcase: visual, evidence-first sections for the five featured live lessons.
Usage: python3 scripts/top5_showcase.py   (writes dapps/lessons/showcase/<slug>.html; core_lessons.py embeds them)

Every number comes from a recorded source in this repo, never typed as a guess:
* dapps/lessons/showcase/evidence/snapshot.json  read-only devnet reads (vault balances, pool and state fields), with slot and time
* dapps/lessons/showcase/evidence/prs.json       upstream pull-request status fetched from GitHub (gh pr view), with time
* dapps/lessons/showcase/evidence/diffs/*.diff   the pull requests' own diffs (gh pr diff); excerpts are cut from these files
* dapps/live.json                            recorded devnet signatures and rejections
Charts are inline SVG with a viewBox, so they scale to any width; no images, no external assets.
"""
import json, html, math, re, os
E = lambda s: html.escape(str(s), quote=True)
D = 'dapps/lessons/showcase'
SNAP = json.load(open(f'{D}/evidence/snapshot.json'))
PRS = json.load(open(f'{D}/evidence/prs.json'))
LIVE = {x['slug']: x for x in json.load(open('dapps/live.json'))}
TOP5 = json.load(open('dapps/top5.json'))
TX = lambda s: f'https://explorer.solana.com/tx/{s}?cluster=devnet'
AD = lambda a: f'https://explorer.solana.com/address/{a}?cluster=devnet'
def md(s):
  s = E(s); s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s); s = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)
  return re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', r'<a href="\2">\1</a>', s)
def sig(s, label=None): return f'<a class=scx-sig href="{TX(s)}"><code>{E(label or (s[:10] + "…" + s[-6:]))}</code></a>'
def addr(a, label=None): return f'<a href="{AD(a)}"><code>{E(label or (a[:6] + "…" + a[-4:]))}</code></a>'
def fnum(v, d=2):
  s = f'{v:,.{d}f}'
  return s.rstrip('0').rstrip('.') if '.' in s else s
STYLE = '''<style>
.scx{--ink:#0f172a;--mut:#475569;--acc:#7c3aed;--acc2:#0ea5e9;--ok:#059669;--bad:#dc2626;--bg:#f8fafc;--line:#cbd5e1;margin:2rem 0}
.scx *{box-sizing:border-box}.scx figure{margin:1.2rem 0;max-width:100%}.scx svg{display:block;width:100%;max-width:640px;height:auto;margin:0 auto}
.scx figcaption{font-size:.85rem;color:var(--mut);margin-top:.4rem}.scx h2{scroll-margin-top:4rem}.scx h3{margin-top:1.4rem}
.scx pre{max-width:100%;overflow-x:auto;background:#0b1020;color:#e2e8f0;padding:.8rem;border-radius:10px;font-size:.78rem;line-height:1.45}
.scx pre .a{color:#86efac}.scx pre .d{color:#fca5a5}.scx pre .h{color:#93c5fd}
.scx code{overflow-wrap:anywhere}.scx .scx-sig code{font-size:.82em}
.scx-hero{background:linear-gradient(135deg,#1e1b4b,#4c1d95 55%,#0e7490);color:#fff;border-radius:16px;padding:1.1rem 1.1rem 1.2rem;margin:1.5rem 0}
.scx-hero h2{color:#fff;margin:.2rem 0 .5rem}.scx-hero p{margin:.4rem 0;color:#e9d5ff}.scx-hero a{color:#fff}
.scx-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:.6rem;margin:.8rem 0 0}
.scx-kpi{background:rgba(255,255,255,.12);border-radius:12px;padding:.6rem .7rem}.scx-kpi b{display:block;font-size:1.25rem;color:#fff}.scx-kpi span{font-size:.78rem;color:#ddd6fe}
.scx-pr{border:1px solid var(--line);border-radius:14px;padding:1rem;margin:1.2rem 0;background:#fff}
.scx-pr h3{margin:.1rem 0 .5rem;font-size:1.05rem}.scx-badge{display:inline-block;font-size:.72rem;font-weight:700;letter-spacing:.03em;border-radius:999px;padding:.15rem .55rem;margin-right:.35rem;vertical-align:middle}
.scx-open{background:#dcfce7;color:#166534}.scx-merged{background:#ede9fe;color:#5b21b6}.scx-closed{background:#fee2e2;color:#991b1b}.scx-prep{background:#fef3c7;color:#92400e}
.scx-ba{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:.7rem;margin:.8rem 0}
.scx-before,.scx-after{border-radius:12px;padding:.7rem .8rem;font-size:.9rem}.scx-before{background:#fef2f2;border:1px solid #fecaca}.scx-after{background:#ecfdf5;border:1px solid #a7f3d0}
.scx-before b{color:var(--bad)}.scx-after b{color:var(--ok)}
.scx-tw{max-width:100%;overflow-x:auto}.scx table{border-collapse:collapse;width:100%;font-size:.88rem}.scx th,.scx td{border-bottom:1px solid #e2e8f0;padding:.45rem .4rem;text-align:left;vertical-align:top}
.scx-steps{counter-reset:s;list-style:none;padding:0}.scx-steps>li{counter-increment:s;position:relative;padding:.1rem 0 .8rem 2.3rem}
.scx-steps>li:before{content:counter(s);position:absolute;left:0;top:0;width:1.7rem;height:1.7rem;border-radius:50%;background:var(--acc);color:#fff;font-weight:700;font-size:.85rem;display:flex;align-items:center;justify-content:center}
.scx-cta{display:flex;flex-wrap:wrap;gap:.5rem;margin:.8rem 0}.scx-cta a{display:inline-block;background:var(--acc);color:#fff;border-radius:10px;padding:.55rem .9rem;text-decoration:none;font-weight:600}
.scx-cta a.g{background:#fff;color:var(--acc);border:1px solid var(--acc)}
.scx-src{font-size:.8rem;color:var(--mut)}
.scx-rej li{margin:.35rem 0}
</style>'''
# ------------------------------------------------------------------ SVG helpers (viewBox width 360: readable at 320 px)
W = 360
def svg(h, body, title):
  return (f'<svg viewBox="0 0 {W} {h}" role="img" aria-label="{E(title)}" xmlns="http://www.w3.org/2000/svg" font-family="ui-sans-serif,system-ui,sans-serif">'
          f'<title>{E(title)}</title><defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" fill="#475569"/></marker></defs>{body}</svg>')
def txt(x, y, s, size=11, anchor='middle', fill='#0f172a', weight='400'):
  halo = '' if fill == '#fff' else ' stroke="#fff" stroke-width="3" stroke-linejoin="round" paint-order="stroke"'
  return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" font-weight="{weight}"{halo}>{E(s)}</text>'
KIND = {'program': ('#ede9fe', '#7c3aed'), 'pda': ('#e0f2fe', '#0284c7'), 'token': ('#dcfce7', '#16a34a'), 'user': ('#fef3c7', '#d97706'), 'acct': ('#f1f5f9', '#64748b'), 'bad': ('#fee2e2', '#dc2626')}
def box(x, y, w, h, title, sub='', kind='acct', sub2=''):
  f, s = KIND[kind]
  o = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{f}" stroke="{s}" stroke-width="1.4"/>'
  ty = y + (16 if (sub or sub2) else h / 2 + 4)
  o += txt(x + w / 2, ty, title, 11.5, weight='700').replace(' stroke="#fff"', ' stroke="none"')
  if sub: o += txt(x + w / 2, ty + 14, sub, 9.5, fill='#334155').replace(' stroke="#fff"', ' stroke="none"')
  if sub2: o += txt(x + w / 2, ty + 27, sub2, 9.5, fill='#334155').replace(' stroke="#fff"', ' stroke="none"')
  return o
def arrow(x1, y1, x2, y2, label='', dash=False, lx=None, ly=None):
  o = f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#475569" stroke-width="1.3" marker-end="url(#ah)"' + (' stroke-dasharray="4 3"' if dash else '') + '/>'
  if label: o += txt(lx if lx is not None else (x1 + x2) / 2 + 4, ly if ly is not None else (y1 + y2) / 2 - 4, label, 9.5, 'start' if lx is None else 'middle', '#334155')
  return o
def seq(actors, msgs, title):
  """Sequence diagram: actors across the top, messages top to bottom. msgs: (from, to, label[, kind]) kind ok/bad/self."""
  n = len(actors); col = W / n; top = 44; step = 34
  h = top + step * len(msgs) + 22
  o = ''
  for i, (a, kind) in enumerate(actors):
    cx = col * i + col / 2; f, s = KIND[kind]
    o += f'<rect x="{cx - col / 2 + 6:.1f}" y="6" width="{col - 12:.1f}" height="26" rx="8" fill="{f}" stroke="{s}"/>' + txt(cx, 23, a, 10.5, weight='700')
    o += f'<line x1="{cx:.1f}" y1="32" x2="{cx:.1f}" y2="{h - 8}" stroke="#cbd5e1" stroke-dasharray="3 3"/>'
  for j, m in enumerate(msgs):
    a, b, label = m[0], m[1], m[2]; kind = m[3] if len(m) > 3 else ''
    y = top + step * j + 14; x1 = col * a + col / 2; x2 = col * b + col / 2
    color = '#dc2626' if kind == 'bad' else ('#059669' if kind == 'ok' else '#475569')
    if a == b:
      o += f'<path d="M{x1:.1f},{y - 6} h18 v12 h-16" fill="none" stroke="{color}" stroke-width="1.3" marker-end="url(#ah)"/>'
      o += txt(x1 + 22, y + 3, label, 9.5, 'start', color) if x1 < W * 0.55 else txt(x1 - 6, y + 3, label, 9.5, 'end', color)
    else:
      o += f'<line x1="{x1:.1f}" y1="{y}" x2="{x2 + (-3 if x2 > x1 else 3):.1f}" y2="{y}" stroke="{color}" stroke-width="1.4" marker-end="url(#ah)"/>'
      o += txt((x1 + x2) / 2, y - 5, label, 9.5, 'middle', color)
  return svg(h, o, title)
def chart(series, xr, yr, xlabel, ylabel, title, points=(), h=250, xt=None, yt=None, fmtx=None, fmty=None, bands=(), vlines=()):
  """Line chart. series: (label, [(x,y)], color, dash). points: (x, y, label, color). bands: (x0,x1,label,color). vlines: (x,label,color)."""
  L, R, T, B = 46, 12, 18, 40
  pw, ph = W - L - R, h - T - B
  X = lambda v: L + (v - xr[0]) / (xr[1] - xr[0]) * pw
  Y = lambda v: T + ph - (v - yr[0]) / (yr[1] - yr[0]) * ph
  fmtx = fmtx or (lambda v: fnum(v, 0)); fmty = fmty or (lambda v: fnum(v, 0))
  o = f'<rect x="{L}" y="{T}" width="{pw}" height="{ph}" fill="#f8fafc" stroke="#e2e8f0"/>'
  nb = len(bands)
  for bi, (x0, x1, lab, c) in enumerate(bands):
    rh = ph / max(nb, 1); y0 = T + rh * bi + 6
    o += f'<rect x="{X(x0):.1f}" y="{y0:.1f}" width="{X(x1) - X(x0):.1f}" height="{rh - 12:.1f}" rx="6" fill="{c}" opacity=".28" stroke="{c}"/>' + txt((X(x0) + X(x1)) / 2, y0 + (rh - 12) / 2 + 3, lab, 9.5, fill='#1e1b4b', weight='700')
  for v in (xt or []):
    o += f'<line x1="{X(v):.1f}" y1="{T}" x2="{X(v):.1f}" y2="{T + ph}" stroke="#e2e8f0"/>' + txt(X(v), T + ph + 13, fmtx(v), 9, fill='#475569')
  for v in (yt or []):
    o += f'<line x1="{L}" y1="{Y(v):.1f}" x2="{L + pw}" y2="{Y(v):.1f}" stroke="#e2e8f0"/>' + txt(L - 4, Y(v) + 3, fmty(v), 9, 'end', '#475569')
  for x, lab, c in vlines:
    o += f'<line x1="{X(x):.1f}" y1="{T}" x2="{X(x):.1f}" y2="{T + ph}" stroke="{c}" stroke-width="1.6" stroke-dasharray="5 3"/>' + txt(X(x) + 3, T + ph - 6, lab, 9, 'start', c, '700')
  for lab, pts, c, dash in series:
    d = ' '.join(f'{"M" if i == 0 else "L"}{X(x):.1f},{Y(y):.1f}' for i, (x, y) in enumerate(pts) if yr[0] - 1e-9 <= y <= yr[1] * 1.0001)
    o += f'<path d="{d}" fill="none" stroke="{c}" stroke-width="2.2"' + (' stroke-dasharray="6 4"' if dash else '') + '/>'
  for x, y, lab, c in points:
    o += f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="4.5" fill="{c}" stroke="#fff" stroke-width="1.5"/>'
    right = X(x) < L + pw * 0.6
    o += txt(X(x) + (7 if right else -7), Y(y) - 7, lab, 9.5, 'start' if right else 'end', c, '700')
  o += txt(L + pw / 2, h - 6, xlabel, 10, fill='#334155') + f'<text x="12" y="{T + ph / 2:.1f}" font-size="10" fill="#334155" text-anchor="middle" transform="rotate(-90 12 {T + ph / 2:.1f})">{E(ylabel)}</text>'
  lx = L + 6
  for lab, pts, c, dash in series:
    if not lab: continue
    o += f'<line x1="{lx}" y1="{T + 8}" x2="{lx + 14}" y2="{T + 8}" stroke="{c}" stroke-width="2.2"' + (' stroke-dasharray="6 4"' if dash else '') + '/>' + txt(lx + 18, T + 11, lab, 9, 'start', '#0f172a')
    lx += 18 + 6 * len(lab) + 10
  return svg(h, o, title)
def hbars(rows, title, unit='', log=False, h=None):
  """Horizontal bars: rows (label, value, color, note). Linear or log10 scale."""
  L = 8; top = 10; bh = 18; gap = 30
  h = h or top + gap * len(rows) + 10
  vals = [r[1] for r in rows]; mx = max(vals)
  sc = (lambda v: math.log10(max(v, 1)) / math.log10(mx)) if log else (lambda v: v / mx)
  o = ''
  for i, (lab, v, c, note) in enumerate(rows):
    y = top + gap * i
    o += txt(L, y + 8, lab, 9.5, 'start', '#334155', '600')
    w = max(2, (W - L - 12) * sc(v))
    o += f'<rect x="{L}" y="{y + 12}" width="{w:.1f}" height="{bh - 6}" rx="3" fill="{c}"/>'
    o += txt(W - 4, y + 22, note, 9, 'end', '#0f172a', '700') if L + w < W - 8 - 5.2 * len(note) else txt(W - 4, y + 8, note, 9, 'end', '#0f172a', '700')
  return svg(h, o, title)
def fig(svg_html, cap): return f'<figure>{svg_html}<figcaption>{cap}</figcaption></figure>'
# ------------------------------------------------------------------ diffs
def diff_excerpt(key, path=None, max_lines=24, hunks=None):
  raw = open(f'{D}/evidence/diffs/{key}.diff').read().split('\n')
  if path:
    out, on = [], False
    for ln in raw:
      if ln.startswith('diff --git'): on = (f' b/{path}' in ln)
      elif on: out.append(ln)
    raw = out
  lines = [l for l in raw if not l.startswith(('index ', '--- ', '+++ ', 'new file mode'))]
  if hunks is not None:
    hs, cur = [], []
    for l in lines:
      if l.startswith('@@'):
        if cur: hs.append(cur)
        cur = [l]
      elif cur is not None: cur.append(l)
    if cur: hs.append(cur)
    lines = [l for i in hunks if i < len(hs) for l in hs[i]]
  # keep changed lines plus two lines of context around them
  keep = set()
  for i, l in enumerate(lines):
    if l.startswith(('+', '-', '@@')):
      keep.update(range(max(0, i - 2), min(len(lines), i + 3)))
  sel = [lines[i] for i in sorted(keep)][:max_lines]
  def cls(l): return 'a' if l.startswith('+') else 'd' if l.startswith('-') else 'h' if l.startswith('@@') else ''
  body = '\n'.join(f'<span class={cls(l)}>{E(l)}</span>' if cls(l) else E(l) for l in sel)
  more = len(keep) > max_lines
  return f'<pre aria-label="diff excerpt">{body}</pre>' + (f'<p class=scx-src>Excerpt; the full diff is on the pull request.</p>' if more else '')
def badge(k):
  p = PRS['prs'][k]; st = p['state']
  if st == 'PREPARED': return '<span class="scx-badge scx-prep">Prepared, not opened upstream</span>'
  cls = {'OPEN': 'scx-open', 'MERGED': 'scx-merged', 'CLOSED': 'scx-closed'}.get(st, 'scx-open')
  rv = [r for r in p.get('reviews', []) if r['author'] not in ('coderabbitai', 'claude', 'vercel')]
  extra = 'awaiting maintainer review' if st == 'OPEN' and not rv else ''
  return f'<span class="scx-badge {cls}">{E(st.title())}</span>' + (f'<span class=scx-src>{E(extra)}</span>' if extra else '')
def pr_card(k, problem, found, fix_html, test, proof_html, ba=None, title=None):
  p = PRS['prs'][k]
  link = p['url']; num = f'#{p["number"]}' if p.get('number') else 'branch'
  repo = k.rsplit('_', 1)[0].replace('_', '/', 1)
  h = f'<article class=scx-pr><h3>{badge(k)}<a href="{E(link)}">{E(repo)} {E(num)}</a>: {E(title or p["title"])}</h3>'
  if p.get('number'): h += f'<p class=scx-src>Opened {E(p["created_at"][:10])} · +{p["additions"]} / −{p["deletions"]} lines in {len(p["files"])} file(s) · status fetched {E(PRS["fetched_at"])}</p>'
  else: h += f'<p class=scx-src>Branch <a href="{E(p["branch"])}">Blockchains/damm-v2 docs/readme-endpoints</a> @ <code>{E(p["commit"][:7])}</code>, one commit ahead of upstream main. Not opened as a pull request yet: GitHub refuses to create pull requests on this repository from the Blockchains account (CreatePullRequest permission), most recently on 2026-12-06.</p>'
  h += f'<p><b>Problem.</b> {md(problem)}</p><p><b>How we found it.</b> {md(found)}</p><p><b>The fix.</b></p>{fix_html}<p><b>The test.</b> {md(test)}</p><p><b>Devnet proof.</b> {proof_html}</p>'
  if ba: h += f'<div class=scx-ba><div class=scx-before><b>Before</b><br>{ba[0]}</div><div class=scx-after><b>After</b><br>{ba[1]}</div></div>'
  return h + '</article>'
def snap_note(): return f'Read from devnet at {E(SNAP["fetched_at"][:16].replace("T", " "))} UTC (slot {SNAP["slot"]:,}, epoch {SNAP["epoch"]}). Reads are free; refresh them with <code>dapps/lessons/showcase/fetch.mjs</code>.'
def outcomes(rows, rejections):
  t = '<div class=scx-tw><table><tr><th>You do</th><th>Instruction you sign</th><th>Success looks like</th><th>Our recorded run</th></tr>'
  t += ''.join(f'<tr><td>{md(a)}</td><td><code>{E(b)}</code></td><td>{md(c)}</td><td>{sig(d) if d else "—"}</td></tr>' for a, b, c, d in rows) + '</table></div>'
  r = '<h3>Intended failures: what a correct rejection looks like</h3><ul class=scx-rej>' + ''.join(f'<li>⛔ {md(x)}</li>' for x in rejections) + '</ul>'
  return t + r
def ship(steps):
  return '<ol class=scx-steps>' + ''.join(f'<li>{md(s)}</li>' for s in steps) + '</ol>'
def neg_with_sig(slug):
  out = []
  for n in LIVE[slug].get('negative', []):
    m = re.search(r'\(([1-9A-HJ-NP-Za-km-z]{60,90})\)', n)
    if m: out.append(md(n.replace(f'({m.group(1)})', '').strip()) + ' ' + sig(m.group(1)))
    else: out.append(md(n))
  return out
def section(slug, hero, parts):
  x = LIVE[slug]; rank = TOP5['order'].index(slug) + 1
  h = STYLE + f'<section class=scx id=scx-top5 data-top5="{rank}">'
  h += f'<div class=scx-hero><p><b>Top 5 · #{rank}</b> · live on Solana devnet</p><h2 id=sc-visual>{E(hero["title"])}</h2><p>{md(hero["lede"])}</p><div class=scx-kpis>' + ''.join(f'<div class=scx-kpi><b>{E(v)}</b><span>{E(k)}</span></div>' for k, v in hero['kpis']) + '</div>'
  h += f'<div class=scx-cta><a href="{E(x["app"])}">Open the live app</a><a class=g href="#sc-prs">See the pull requests</a><a class=g href="#sc-ship">Ship your own PR</a></div></div>'
  for pid, ptitle, body in parts:
    h += f'<h2 id={pid}>{E(ptitle)}</h2>{body}'
  return h + '</section>'
# ------------------------------------------------------------------ per-lesson content
def S(slug, prefix):
  for a, g in LIVE[slug]['steps']:
    if a.startswith(prefix): return g
  raise KeyError(f'{slug}: no step starting {prefix!r}')
SHIP_COMMON = [
  'Fork the project, add one **off-by-default** Cargo feature that swaps in your own devnet program id, and build for SBPF v3 (`--arch v3`, platform-tools v1.54). Devnet rejects v0–v2 since SIMD-0500.',
  'Deploy to devnet and drive every core flow from a script **and** from a browser wallet. Log each signature, then deliberately send the transactions that must fail and record the program error.',
  'Read the gap between what the docs, client or SDK *say* and what the program *does*: README vs `lib.rs`, client rounding vs program rounding, an SDK argument that never reaches the instruction.',
  'Write the failing test first. Run it on `main` and watch it fail, then make the smallest change that turns it green. No unrelated refactors.',
  'Prove it on devnet: the same command on `main` (error) and on your branch (signature). Put both in the PR.',
  'Before opening: read open PRs and issues so you do not duplicate work (we skipped a Marinade docs PR because #108 and #110 already cover it), match the repo\'s title style, keep sol-college code out of the diff, and disclose AI assistance.',
]
def amm_out(x, y, dx, fee=0.0025):
  dxf = dx - math.ceil(dx * fee * 1e9) / 1e9
  return dxf * y / (x + dxf)
def raydium():
  sl = 'raydium-cpmm'; r = SNAP['raydium']; x = r['wsol']['uiAmount']; y = r['scusdc']['uiAmount']; k = x * y; spot = y / x
  curve = [(v, k / v) for v in [20 + i * 0.5 for i in range(121)]]
  after_x = x + 5; after_y = k / after_x
  c1 = chart([('x·y = k (live)', curve, '#7c3aed', False)], (20, 80), (2000, 12000), 'SOL in the pool', 'scUSDC in the pool', 'Raydium CPMM constant-product curve from live reserves',
            points=[(x, y, f'now {fnum(x)} SOL / {fnum(y, 0)}', '#0ea5e9'), (after_x, after_y, 'after selling 5 SOL', '#dc2626')], xt=[20, 30, 40, 50, 60, 70, 80], yt=[2000, 4000, 6000, 8000, 10000, 12000], fmty=lambda v: f'{v / 1000:.0f}k')
  sizes = [0.05, 0.5, 1, 2, 5, 10]
  rows = []
  for s in sizes:
    out = amm_out(x, y, s); eff = out / s; rows.append((f'{fnum(s)} SOL in → {fnum(out, 3)} scUSDC', eff, '#7c3aed' if s < 5 else '#dc2626', f'{fnum(eff, 2)} per SOL ({(1 - eff / spot) * 100:.2f}% below spot)'))
  c2 = hbars(rows, 'Effective price per swap size on the live Raydium pool')
  arch = svg(300, box(110, 6, 140, 40, 'raydium_cp_swap', '2R1viURd…', 'program') + box(8, 72, 160, 46, 'AmmConfig PDA', '["amm_config", 0u16]', 'pda', 'fee 0.25% · 12% / 4%')
     + box(192, 72, 160, 46, 'PoolState PDA', '["pool", cfg, m0, m1]', 'pda', '7kWGbVw9…') + box(8, 150, 105, 46, 'WSOL vault', 'PDA AXLLuHKH…', 'token') + box(127, 150, 105, 46, 'scUSDC vault', 'PDA BuMkd4Ks…', 'token')
     + box(246, 150, 106, 46, 'LP mint', 'PDA 6cs7jMvM…', 'token') + box(60, 230, 240, 46, 'Authority PDA', '["vault_and_lp_mint_auth_seed"]', 'pda', 'signs vault transfers, mints / burns LP')
     + arrow(180, 46, 88, 72) + arrow(180, 46, 272, 72) + arrow(88, 118, 220, 118, 'config', True, 150, 132) + arrow(272, 118, 60, 150) + arrow(272, 118, 180, 150) + arrow(272, 118, 299, 150)
     + arrow(180, 230, 60, 196, '', True) + arrow(180, 230, 180, 196, '', True) + arrow(180, 230, 299, 196, '', True), 'Raydium CPMM account architecture')
  f_swap = seq([('You', 'user'), ('cp_swap', 'program'), ('Vaults', 'token')], [(0, 1, 'swap_base_input(Δx, min_out)'), (1, 1, 'fee = ceil(Δx·0.25%)'), (1, 1, 'Δy = floor(Δx′·y/(x+Δx′))'), (1, 1, 'require Δy ≥ min_out', 'bad'), (0, 2, 'Δx SOL → input vault'), (2, 0, 'Δy scUSDC (authority PDA signs)', 'ok')], 'swap_base_input flow')
  f_lp = seq([('You', 'user'), ('cp_swap', 'program'), ('Vaults + LP', 'token')], [(0, 1, 'deposit(lp, max0, max1)'), (1, 1, 'owe = lp·reserve/supply, round UP'), (0, 2, 'a0, a1 → vaults'), (2, 0, 'mint lp LP', 'ok'), (0, 1, 'withdraw(lp, min0, min1)'), (1, 1, 'pay = lp·reserve/supply, round DOWN'), (2, 0, 'a0, a1 back; burn LP', 'ok')], 'deposit and withdraw flow')
  pr = ''.join([
    pr_card('raydium-io_raydium-cp-swap_88', 'The CLI estimated withdraw payouts with `RoundDirection::Ceiling`, but the program pays with `Floor`. With `slippage = 0` every withdraw whose division has a remainder failed with `ExceededSlippage` (0x1775).',
            'Our own lesson teaches that deposit rounds up and withdraw rounds down. Running the upstream CLI against a devnet pool with slippage 0 hit 0x1775 on a perfectly normal withdraw.',
            diff_excerpt('raydium-io_raydium-cp-swap_88'), 'Same pool, same `withdraw … 1234567891`, slippage 0: Ceiling asks for one base unit more than the program pays; Floor matches it exactly.',
            f'Floor run {sig("3rAajDXS8WqTzcGHMfEtZyHFeroGLhMG8WLWmZ9QDoFutHGTF6VzHbMz87MZxNKF66S6xRgu3TfVUhquJzuFaUkp")} on devnet pool {addr("6AfQMuM2x6cZ7jDXeao32J4WgXBZMJds8WbbL9oBrbDH")}.',
            ('`amount_0_min: 1228528371` → <code>custom program error: 0x1775</code>', '`amount_0_min: 1228528370` → confirmed ' + sig('3rAajDXS8WqTzcGHMfEtZyHFeroGLhMG8WLWmZ9QDoFutHGTF6VzHbMz87MZxNKF66S6xRgu3TfVUhquJzuFaUkp'))),
    pr_card('raydium-io_raydium-cp-swap_87', '`withdraw`, `swap-base-in` and `swap-base-out` created the user\'s token accounts with the classic SPL Token program, so any pool with a Token-2022 mint failed before reaching the program.',
            'We built a devnet pool with one Token-2022 mint and one classic mint and ran each CLI command against it. Every command that touches a user ATA failed with `incorrect program id for instruction`.',
            diff_excerpt('raydium-io_raydium-cp-swap_87', 'client/src/main.rs', 26), 'Each command was re-run against that mixed pool on both branches; the table in the PR lists every result.',
            'Five confirmed transactions on the fix branch: ' + ', '.join(sig(s) for s in ['3DAF49XE5DcnULaYVUQGHxQJtomcuZRcvANm1uTn548jiy7bD8irFWoQXA34uKVrc4C36YpjF5nGVDVBvXe9CR6q', '8EgVNyr12wyCR5HbBcY5p4qegBdvJURnsAxTwYdiHkxFq9EAt87fchEUqM1jgPLq3BuvUkerg1fVGuKGGYs2Dwy', '5tjQGSNcsYq1wweB3Msu389TUeCofApcPSzm25Ck7A8Nweke9CZ2WuNoNbgBB2ukDEpijoCm4CY8Dra2WmsBLDmB', '5WUaMnc7ikvZxAVk6WFctqpFUAKCzibBCkwAEdYs4d9LPotEUuGJKBsDVVgTyNwwSKzLokL6YV2ah2Zwes19zAdz', '5aAAG4Eap8egTurJQ19BMtNaQFp8vZsfsEtgdQsXjARAsyeFF6LsxHcu5peboZjPmT4D5tNafg5anTZXX76FTqMn']) + '.',
            ('`swap-base-in` classic → Token-2022: <code>incorrect program id for instruction</code>', 'the same swap confirmed: ' + sig('3DAF49XE5DcnULaYVUQGHxQJtomcuZRcvANm1uTn548jiy7bD8irFWoQXA34uKVrc4C36YpjF5nGVDVBvXe9CR6q'))),
    pr_card('raydium-io_raydium-cp-swap_86', '`client_config.ini` and `SECURITY.md` still pointed at the retired devnet program `CPMDWB…`, while the `devnet` build uses `DRaycp…`. The default CLI config sent to a program that does not have the newer instructions.',
            'We simulated every instruction discriminator against both programs. The old one answers `101 InstructionFallbackNotFound` for `initialize_v2`, `collect_creator_fee` and `create_permission_pda`.',
            diff_excerpt('raydium-io_raydium-cp-swap_86', 'client_config.ini'), 'Simulation table (in the PR) for four instructions on both programs, then a pool created through the corrected config.',
            'Pool created on DRaycp with the new config: ' + sig('WVJLtYYrf1b3LKeYUkvWUFoCAcv854amgT9ci4YAHaqN1xhjhAdz5iX2226G8yh6vE9313QvZaQ3e6NHiTZau1L') + '.',
            ('`initialize_v2` on CPMDWB…: <code>101 InstructionFallbackNotFound</code>', '`initialize_v2` on DRaycp…: deserialises (102 with no accounts), pool created ' + sig('WVJLtYYrf1b3LKeYUkvWUFoCAcv854amgT9ci4YAHaqN1xhjhAdz5iX2226G8yh6vE9313QvZaQ3e6NHiTZau1L'))),
    pr_card('raydium-io_raydium-cp-swap_85', 'A plain `anchor test` silently skips the admin-gated suites, and the default build (SBPF v0) can no longer be deployed to devnet or testnet since SIMD-0500.',
            'Our first deploy of the default build failed with `invalid account data for instruction`. `solana feature status` showed SIMD-0500 active on devnet since epoch 1224.',
            diff_excerpt('raydium-io_raydium-cp-swap_85', 'README.md', 22), 'Docs-only: each documented command was run (v1.52 has no sbpfv3 target; `--tools-version v1.54 --arch v3` builds with ELF e_flags 3).',
            'The v3 build deployed as program ' + addr(LIVE[sl]['program']) + ': ' + sig(S(sl, 'Deploy')) + '.',
            ('default SBPF v0 build: <code>invalid account data for instruction</code>', '`--arch v3` build deployed ' + sig(S(sl, 'Deploy')))),
  ])
  out = outcomes([
    ('Swap 0.05 SOL for scUSDC', 'swap_base_input', 'Status says confirmed; scUSDC rises by the quote', S(sl, 'Hosted app, injected')),
    ('Swap 2 scUSDC back', 'swap_base_input', 'SOL arrives; unwrapped in the same transaction', S(sl, 'Hosted app: swap 2')),
    ('Add 0.02 SOL of liquidity', 'deposit', 'LP balance, pool share and worth appear', S(sl, 'Hosted app: add')),
    ('Remove 50%, then 100%', 'withdraw', 'LP halves, then reaches 0; tokens return', S(sl, 'Hosted app: remove the remaining')),
  ], neg_with_sig(sl))
  return section(sl, dict(title='Constant-product AMM, rebuilt and audited on devnet', lede=f'A SOL/scUSDC pool on our own deployment of Raydium\'s CPMM, priced live at **{fnum(spot)} scUSDC per SOL**. Four upstream pull requests came out of running it: two client bugs, one stale program id and the docs needed to build for devnet today.',
    kpis=[('SOL in pool (live)', fnum(x, 3)), ('scUSDC in pool (live)', fnum(y, 0)), ('spot price', fnum(spot)), ('upstream PRs', '4 open')]),
    [('sc-arch', 'Architecture at a glance', fig(arch, 'One program, one config per fee tier, one pool PDA per pair. The authority PDA owns both vaults and the LP mint, so only the program can move pool funds.')),
     ('sc-flows', 'Instruction flows', fig(f_swap, 'The fee is taken from the input before pricing, and rounding always favours the pool. The red check is the slippage guard you will trip on purpose.') + fig(f_lp, 'Deposit rounds what you owe up; withdraw rounds what you receive down. PR #88 below is the client forgetting the second rule.')),
     ('sc-data', 'Live numbers from devnet', f'<p>{snap_note()} Pool {addr(r["pool"])}.</p>' + fig(c1, f'k = {fnum(x, 3)} × {fnum(y, 2)}. Every trade moves the pool along this curve: selling 5 SOL moves it to the red point and the price falls to {fnum(after_y / after_x)}.') + fig(c2, 'Quotes computed from the live vault balances with the 0.25% fee. Price impact grows with size; the 5 and 10 SOL rows show why a 41 SOL pool is a practice pool.')),
     ('sc-prs', 'Engineering record: four pull requests', pr),
     ('sc-outcomes', 'Real outcomes: the transactions you will produce', out),
     ('sc-ship', 'Ship your own PR', ship(SHIP_COMMON + ['Template: [#88](https://github.com/raydium-io/raydium-cp-swap/pull/88) is a one-line fix with a before/after pair of devnet runs, the shape maintainers can review in a minute.']))])
def meteora():
  sl = 'meteora-damm-v2'; m = SNAP['meteora']; r = SNAP['raydium']; o = SNAP['orca']
  mp = m['scusdc']['uiAmount'] / m['wsol']['uiAmount']; rp = r['scusdc']['uiAmount'] / r['wsol']['uiAmount']
  op = (int(o['sqrt_price_x64']) / 2 ** 64) ** 2 * 1000
  c1 = hbars([('Orca Whirlpool (concentrated)', o['vault_a_bal']['uiAmount'], '#0ea5e9', f'{fnum(o["vault_a_bal"]["uiAmount"], 2)} SOL · price {fnum(op)}'),
              ('Raydium CPMM (x·y=k)', r['wsol']['uiAmount'], '#7c3aed', f'{fnum(r["wsol"]["uiAmount"], 2)} SOL · price {fnum(rp)}'),
              ('Meteora DAMM v2 (full range)', m['wsol']['uiAmount'], '#f59e0b', f'{fnum(m["wsol"]["uiAmount"], 2)} SOL · price {fnum(mp)}')], 'Same SOL/scUSDC pair on three AMMs, live')
  arch = svg(300, box(110, 6, 140, 40, 'cp_amm', 'EJreiEga…', 'program') + box(8, 70, 160, 46, 'Operator account', 'admin-created, permission bits', 'pda', 'CreateConfigKey …') + box(192, 70, 160, 46, 'Config PDA', 'index 0 · 0.25% base fee', 'pda')
     + box(100, 140, 160, 46, 'Pool PDA', '44uZMymm…', 'pda', 'sqrt price, liquidity, fees') + box(8, 214, 105, 46, 'WSOL vault', 'CFBwfMu3…', 'token') + box(127, 214, 105, 46, 'scUSDC vault', '5Wr32GHW…', 'token') + box(246, 214, 106, 46, 'Position + NFT', 'Token-2022 NFT', 'user', 'holder = owner')
     + arrow(150, 46, 88, 70) + arrow(210, 46, 272, 70) + arrow(88, 116, 150, 140, 'gates create_config', True, 70, 132) + arrow(272, 116, 210, 140) + arrow(180, 186, 60, 214) + arrow(180, 186, 180, 214) + arrow(180, 186, 299, 214), 'Meteora DAMM v2 account architecture')
  f1 = seq([('Admin', 'user'), ('cp_amm', 'program'), ('Operator', 'pda'), ('Student', 'user')], [(0, 1, 'create_operator_account(bits)'), (1, 2, 'operator: CreateConfigKey', 'ok'), (2, 1, 'create_config index 0'), (1, 2, 'config created', 'ok'), (3, 1, 'create_config (no role)'), (1, 3, 'InvalidPermission 6054', 'bad')], 'Who may create a config')
  f2 = seq([('You', 'user'), ('cp_amm', 'program'), ('Pool', 'token')], [(0, 1, 'create_position'), (1, 0, 'Token-2022 position NFT', 'ok'), (0, 1, 'add_liquidity(ΔL, max a, max b)'), (0, 2, 'SOL + scUSDC in'), (0, 1, 'claim_position_fee (NFT holder only)'), (2, 0, 'fees since checkpoint', 'ok'), (0, 1, 'remove_liquidity · close_position'), (2, 0, 'tokens back, NFT burned', 'ok')], 'Position lifecycle')
  before_doc = 39 - 15; c2 = hbars([('Before: instructions documented', before_doc, '#dc2626', f'{before_doc} of 39 (+2 that no longer exist)'), ('After: instructions documented', 39, '#059669', '39 of 39, 0 stale')], 'README Endpoints coverage before and after')
  pr = pr_card('MeteoraAg_damm-v2_prepared', 'The README\'s **Endpoints** section says the Admin calls `create_config`, `close_config`, `create_token_badge` and the reward-admin instructions. In `lib.rs` those are gated by `is_valid_operator_role(…, OperatorPermission::X)`. It also lists two instructions that no longer exist and omits 15 that do.',
               'Deploying it ourselves, the README told us the admin creates configs. `lib.rs` says otherwise: the admin first had to run `create_operator_account` to give an operator the `CreateConfigKey` bit, and only that operator could create the config. A signer without the bit is refused on chain.',
               diff_excerpt('MeteoraAg_damm-v2_prepared', None, 26), 'A script compares every `pub fn` in `lib.rs` with the names in the README section: before `39 [15 missing] [2 stale]`, after `39 [] []`.',
               'Operator created ' + sig(S(sl, 'create_operator_account')) + ', config created by the operator ' + sig(S(sl, 'create_config')) + ', and a non-operator refused with InvalidPermission 6054 ' + sig('2yqSm7ExBDobZkuGdqbqEzn6gcTeBhSPM4fCKFaHzHMKzxCqhxg9EE2DbCG93Psb3qdNM5xeGN5UsFYBd2hfzeUj') + '.',
               ('README: "Admin: create_config"; the program checks an operator permission instead, and a signer without it gets InvalidPermission 6054 ' + sig('2yqSm7ExBDobZkuGdqbqEzn6gcTeBhSPM4fCKFaHzHMKzxCqhxg9EE2DbCG93Psb3qdNM5xeGN5UsFYBd2hfzeUj'), 'README names the permission bit per instruction; the operator path is the one that confirmed ' + sig(S(sl, 'create_config'))),
               title='docs: README endpoints match lib.rs (prepared)')
  out = outcomes([
    ('Swap 0.05 SOL for scUSDC', 'swap2 (exact in)', 'received = SDK quote', S(sl, 'Hosted app, injected')),
    ('Open a position with 0.02 SOL', 'create_position + add_liquidity', 'a position NFT appears in your wallet', S(sl, 'Hosted app: open')),
    ('Claim fees', 'claim_position_fee', 'small SOL + scUSDC amounts arrive', S(sl, 'Hosted app: claim')),
    ('Remove 100% and close', 'remove_liquidity + close_position', 'tokens back, NFT burned, rent refunded', S(sl, 'Hosted app: remove 100%')),
  ], neg_with_sig(sl))
  return section(sl, dict(title='Dynamic AMM with NFT positions, compared live with Raydium and Orca', lede=f'Meteora DAMM v2 on our own devnet deployment, priced live at **{fnum(mp)} scUSDC per SOL**. A liquidity position is an NFT, not an LP token. Deploying it exposed a README that sends admins down a path the program refuses.',
    kpis=[('SOL in pool (live)', fnum(m['wsol']['uiAmount'], 3)), ('scUSDC in pool (live)', fnum(m['scusdc']['uiAmount'], 0)), ('spot price', fnum(mp)), ('docs fix', 'prepared')]),
    [('sc-arch', 'Architecture at a glance', fig(arch, 'Admin → operator (with permission bits) → config → pool. Your position is an account plus a Token-2022 NFT, and whoever holds the NFT controls the position.')),
     ('sc-flows', 'Instruction flows', fig(f1, 'What our deployment showed: config creation is an operator permission, not an admin call. A student wallet without the bit was refused. This is the gap the prepared docs fix closes.') + fig(f2, 'Fees accrue per unit of liquidity and are claimed against a checkpoint stored in the position.')),
     ('sc-data', 'Live numbers from devnet', f'<p>{snap_note()} Pool {addr(m["pool"])}.</p>' + fig(c1, 'The three practice pools started from the same 150 scUSDC per SOL. Their prices have drifted apart because each has had different trades: arbitrage is what keeps real pools in line.')),
     ('sc-prs', 'Engineering record: the prepared docs fix', pr + fig(c2, 'Measured by the script in the PR body, run against lib.rs at the branch base.')),
     ('sc-outcomes', 'Real outcomes: the transactions you will produce', out),
     ('sc-ship', 'Ship your own PR', ship(SHIP_COMMON + ['This one is still a branch: [Blockchains/damm-v2 docs/readme-endpoints](https://github.com/Blockchains/damm-v2/tree/docs/readme-endpoints). Reviewing it against `lib.rs` yourself is a good first contribution exercise.']))])
def orca():
  sl = 'orca-whirlpools'; o = SNAP['orca']; price = (int(o['sqrt_price_x64']) / 2 ** 64) ** 2 * 1000
  c1 = chart([], (90, 240), (0, 1), 'price (scUSDC per SOL)', '', 'Orca positions on the live pool price axis', xt=[100, 125, 150, 175, 200, 225],
             bands=[(100, 225, 'seed 100–225', '#7c3aed'), (130, 175, 'student-1 130–175', '#0ea5e9')], vlines=[(price, f'now {fnum(price)}', '#dc2626')], yt=[], fmty=lambda v: '', h=200)
  c2 = hbars([('Quote with the local clock (main)', 898839718999, '#dc2626', '898,839,718,999 units'), ('All that was in the reward vault', 172800000, '#64748b', '172,800,000 units'), ('Quote with the Clock sysvar (fix)', 172800000, '#059669', '= amount collected')], 'Reward quote vs reward vault, log scale (LiteSVM test in PR #1445)', log=True)
  arch = svg(300, box(110, 6, 140, 40, 'whirlpool', 'WhihafSA…', 'program') + box(8, 70, 160, 46, 'WhirlpoolsConfig', '31V55P1i…', 'acct', 'admin + fee authorities') + box(192, 70, 160, 46, 'FeeTier', 'spacing 64 · 0.30%', 'pda')
     + box(100, 140, 160, 46, 'Whirlpool PDA', '7FsZHheB…', 'pda', f'tick {o["tick_current"]} · L {int(o["liquidity"]):,}') + box(8, 214, 105, 46, 'Vault A (SOL)', '6xH7SkLW…', 'token') + box(127, 214, 105, 46, 'Tick arrays', '88 ticks each', 'pda') + box(246, 214, 106, 46, 'Position + NFT', 'tick range', 'user')
     + arrow(150, 46, 88, 70) + arrow(210, 46, 272, 70) + arrow(88, 116, 150, 140) + arrow(272, 116, 210, 140) + arrow(180, 186, 60, 214) + arrow(180, 186, 180, 214) + arrow(180, 186, 299, 214), 'Orca Whirlpools account architecture')
  f1 = seq([('You', 'user'), ('whirlpool', 'program'), ('Ticks', 'pda')], [(0, 1, 'swap_v2(amount, threshold, sqrt limit)'), (1, 2, 'walk ticks, cross ranges'), (2, 1, 'liquidity changes at each crossing'), (1, 1, 'require out ≥ threshold', 'bad'), (1, 0, 'tokens out', 'ok')], 'swap_v2 across tick arrays')
  f2 = seq([('You', 'user'), ('whirlpool', 'program'), ('Clock', 'acct')], [(0, 1, 'open_position(lower, upper)'), (0, 1, 'increase_liquidity'), (1, 2, 'reads unix_timestamp'), (1, 1, 'reward growth to now'), (0, 1, 'collect_fees_v2 + collect_reward_v2'), (1, 0, 'fees + rewards', 'ok')], 'position and reward flow')
  pr = pr_card('orca-so_whirlpools_1445', 'The TS and Rust SDKs quoted position rewards with the **local** clock (`Date.now()`, `SystemTime::now()`), but the program accrues rewards against the **Clock sysvar**. Whenever the two differ (local validators, LiteSVM, a skewed client), the quote is wrong; ahead of the cluster it over-quotes.',
               'Teaching reward emissions on devnet, we compared every reward quote with what the transaction actually moved. Our own recorded SDK run collected 59,068 units a few seconds after a quote of 53,161, so we went looking for where the quote\'s timestamp came from.',
               diff_excerpt('orca-so_whirlpools_1445', 'ts-sdk/whirlpool/src/harvest.ts'), 'New `rewards.test.ts` (TS SDK had no reward coverage) and `test_harvest_position_rewards_quote_uses_cluster_clock` (Rust): both fail on `main` and pass with the change. 477 TS and 198 Rust tests pass.',
               'The PR\'s tests run on LiteSVM; the patched SDK has <b>not</b> yet been run against devnet, and the PR says so. The motivating devnet reward collection from our lab: ' + sig(S(sl, 'SDK: position.collectRewards')) + '.',
               ('quote 898,839,718,999 units against a vault holding 172,800,000', 'quote = units collected, read from the same clock the program uses'))
  pr += pr_card('orca-so_whirlpools_1446', 'The `examples/ts-sdk/next` README described a different example (a SOL ↔ USDC swap app), named `next.config.js` instead of `next.config.mjs`, skipped `NEXT_PUBLIC_RPC_URL`, and its standalone steps could not build outside the monorepo.',
               'We copied the example out of the repo to use as our own starting point, followed the README and `next build` failed twice.',
               diff_excerpt('orca-so_whirlpools_1446', 'examples/ts-sdk/next/README.md', 22), 'The standalone path was rebuilt outside the monorepo with `@orca-so/whirlpools` 8.0.1: old steps fail (`TS5083`, missing wasm), new steps build.',
               'Docs only. The devnet pool the example swaps on (`Bz7wxD47…`, SOL/devUSDC `BRjpCHty…` on `whirLb…`) was checked read-only on devnet; no transaction needed.',
               ('<code>TS5083: Cannot read file \'/tsconfig.json\'</code>, then missing wasm', '`next build` succeeds standalone'))
  out = outcomes([
    ('Swap 0.05 SOL for scUSDC', 'swap_v2', 'scUSDC arrives; price moves slightly', S(sl, 'Hosted app (local build')),
    ('Open a ±10% position with 0.02 SOL', 'open_position + increase_liquidity_v2', 'a position NFT and a range on the chart', S(sl, 'Hosted app: Open position')),
    ('Harvest fees and rewards', 'collect_fees_v2 + collect_reward_v2', 'both arrive in one transaction', S(sl, 'Hosted app: Harvest')),
    ('Remove 100% and close', 'decrease_liquidity_v2 + close_position', 'NFT burned, Position account deleted', S(sl, 'Hosted app: Close position')),
  ], neg_with_sig(sl))
  return section(sl, dict(title='Concentrated liquidity, rewards and the clock they run on', lede=f'Orca\'s Whirlpools on our devnet deployment, priced live at **{fnum(price)} scUSDC per SOL** (tick {o["tick_current"]}). Liquidity only earns while the price is inside its range, and rewards accrue on the cluster clock. That second fact became an SDK fix.',
    kpis=[('price (from sqrt_price)', fnum(price)), ('active liquidity L', f'{int(o["liquidity"]):,}'), ('SOL in vault', fnum(o['vault_a_bal']['uiAmount'], 2)), ('upstream PRs', '2 open')]),
    [('sc-arch', 'Architecture at a glance', fig(arch, 'Config → fee tier → pool. Liquidity lives in tick arrays between your position\'s lower and upper tick, so a swap walks ticks rather than one curve.')),
     ('sc-flows', 'Instruction flows', fig(f1, 'swap_v2 crosses initialised ticks, adding or removing liquidity as ranges start and end. The red check is the threshold you trip on purpose (AmountOutBelowMinimum 6036).') + fig(f2, 'Reward growth is computed up to the Clock sysvar time. A client quoting with its own clock quotes a different amount.')),
     ('sc-data', 'Live numbers from devnet', f'<p>{snap_note()} Pool {addr(o["pool"])}: sqrt_price_x64 = {E(o["sqrt_price_x64"])}, so price = (sqrt/2⁶⁴)² × 10³ = {fnum(price, 3)}.</p>' + fig(c1, 'Recorded ranges with known bounds. The current price sits inside both, so both earn fees right now. A range the price leaves stops earning until it comes back.')),
     ('sc-prs', 'Engineering record: two pull requests', pr + fig(c2, 'Numbers from the LiteSVM test in #1445: 1,000 units/s of emissions with the cluster clock warped 600 s.')),
     ('sc-outcomes', 'Real outcomes: the transactions you will produce', out),
     ('sc-ship', 'Ship your own PR', ship(SHIP_COMMON + ['Template: [#1445](https://github.com/orca-so/whirlpools/pull/1445) pairs a new failing test in both SDKs with the fix, and states plainly what was and was not run against a live cluster.']))])
def marinade():
  sl = 'marinade'; s = SNAP['marinade']
  mx, mn, tgt = s['lp_max_bp'], s['lp_min_bp'], int(s['lp_target']) / 1e9
  fee = lambda l: mn if l >= tgt else mx - math.floor((mx - mn) * l / tgt)
  avail = (s['sol_leg'] - int(s['rent_exempt_for_token_acc'])) / 1e9
  curve = [(l, fee(l) / 100) for l in [i * 0.25 for i in range(241)]]
  c1 = chart([('linear_fee (live params)', curve, '#7c3aed', False)], (0, 60), (0, 3.2), 'SOL left in the pool after your unstake', 'fee %', 'Marinade liquid-unstake fee curve',
            points=[(0.9, fee(0.9) / 100, 'tx 59wyvSXc: 2.96%', '#dc2626'), (avail, fee(avail) / 100, f'now: {fee(avail) / 100:.2f}%', '#0ea5e9'), (tgt, mn / 100, f'target {fnum(tgt, 0)} SOL: {mn / 100:.2f}%', '#059669')],
            xt=[0, 10, 20, 30, 40, 50, 60], yt=[0, 1, 2, 3], fmty=lambda v: f'{v:.0f}%')
  act, res, tick = int(s['total_active']) / 1e9, int(s['available_reserve']) / 1e9, int(s['circulating_ticket_balance']) / 1e9
  virt = act + res - tick; sup = int(s['msol_supply']) / 1e9
  c2 = hbars([('Active stake (validator_system)', act, '#7c3aed', f'{fnum(act, 9)} SOL'), ('Available reserve', res, '#0ea5e9', f'{fnum(res, 9)} SOL'), ('Owed to tickets (subtract)', tick, '#dc2626', f'−{fnum(tick, 9)} SOL'), ('= total_virtual_staked', virt, '#059669', f'{fnum(virt, 9)} SOL'), ('mSOL supply', sup, '#f59e0b', f'{fnum(sup, 9)} mSOL → price {virt / sup:.9f}')], 'What backs mSOL right now')
  arch = svg(300, box(110, 6, 140, 40, 'marinade_finance', '2TxjisCZ…', 'program') + box(8, 70, 160, 46, 'State', 'F5XM3QKY…', 'acct', 'totals that price mSOL') + box(192, 70, 160, 46, 'mSOL mint', 'auth PDA [state,"st_mint"]', 'token')
     + box(8, 140, 160, 46, 'Reserve PDA', '[state,"reserve"]', 'pda', 'SOL waiting / paying tickets') + box(192, 140, 160, 46, 'Unstake pool', 'SOL leg PDA + mSOL leg', 'pda', 'LP mint [state,"liq_mint"]')
     + box(8, 214, 160, 46, 'Stake accounts', 'delegated by stake_reserve', 'token', '4fZeCaDs…') + box(192, 214, 160, 46, 'Tickets', '88-byte accounts', 'user', 'lamports owed + epoch')
     + arrow(150, 46, 88, 70) + arrow(210, 46, 272, 70) + arrow(88, 116, 88, 140) + arrow(272, 116, 272, 140) + arrow(88, 186, 88, 214, 'crank') + arrow(168, 163, 192, 237, '', True), 'Marinade account architecture')
  f1 = seq([('You', 'user'), ('marinade', 'program'), ('Pool / Reserve', 'token')], [(0, 1, 'deposit(lamports)'), (1, 2, 'buy pool mSOL first (no fee)'), (1, 0, 'mint the rest: SOL·supply/total', 'ok'), (0, 1, 'liquid_unstake(mSOL)'), (1, 1, 'fee = linear_fee(left after you)'), (2, 0, 'SOL now, minus fee', 'ok'), (0, 1, 'order_unstake(mSOL)'), (1, 0, 'ticket: due next epoch + 30 min', 'ok'), (0, 1, 'claim (too early)'), (1, 0, 'TicketNotDue 6020', 'bad')], 'Marinade stake and unstake flows')
  pr = pr_card('marinade-finance_liquid-staking-program_113', 'The fee curve, `Fee` / `FeeCents` and the share maths price every deposit, instant unstake and LP mint, but the crate\'s unit tests covered only `checks.rs` and `List`. A rounding change would pass unnoticed.',
               'Building the app, we quote every instant unstake with the program\'s own formula. Our quote for student-1\'s 0.1 mSOL unstake had to match the program log exactly, so we turned that real transaction into a test vector.',
               diff_excerpt('marinade-finance_liquid-staking-program_113', 'programs/marinade-finance/src/state/liq_pool.rs', 26, hunks=[0]), '15 new unit tests (fee curve endpoints, rounding direction, monotonicity, share-maths rounding in the pool\'s favour) plus `liquid_unstake_fee_matches_devnet_trace`: 20/20 pass, fmt clean, no new clippy warnings.',
               'The replayed transaction ' + sig('59wyvSXcecRMMfMug8MTgoWzd7gMkfodUP2oKiuukrqVv4d7EVU3J2Ep8wxc3kDuY5q8caMJxd8GFtJk4EANQium') + ' logged `msol_fee 2960000` and `treasury_msol_cut 740000`, and its SOL leg paid 97,040,000 lamports. The test computes the same three numbers from `linear_fee(1 SOL − 0.1 SOL)` = 296 bp.',
               ('no test pins `linear_fee`; on chain: `msol_fee 2960000`', 'test asserts 296 bp → 2,960,000 fee → 740,000 treasury → 97,040,000 paid'))
  pr += '<p class=scx-src>Bot reviews only so far: CodeRabbit flagged the repository\'s title rule (a ticket reference). No maintainer review yet.</p>'
  out = outcomes([
    ('Stake 0.1 SOL', 'deposit', 'about 0.1 mSOL arrives (price 1.0 until rewards are booked)', S(sl, 'Hosted app, injected test wallet 6qhT3WSH…: stake')),
    ('Unstake 0.02 mSOL now', 'liquid_unstake', 'about 0.0194 SOL: the fee is near 3% because the pool is far below target', S(sl, 'Hosted app, injected test wallet 6qhT3WSH…: unstake')),
    ('Order a delayed unstake', 'order_unstake', 'a ticket with "claimable in epoch N"', S(sl, 'Hosted app, injected test wallet 6qhT3WSH…: order')),
    ('Add, then remove liquidity', 'add_liquidity / remove_liquidity', 'LP share shown; SOL + a little mSOL back', S(sl, 'Hosted app, injected test wallet 6qhT3WSH…: remove the remaining')),
  ], neg_with_sig(sl))
  return section(sl, dict(title='Liquid staking: what backs mSOL and what it costs to leave', lede=f'Our devnet Marinade instance holds **{fnum(virt, 4)} SOL** behind **{fnum(sup, 4)} mSOL**. Leaving now costs **{fee(avail) / 100:.2f}%**, set by a fee curve we turned into upstream unit tests with a real devnet transaction as the test vector.',
    kpis=[('mSOL price', f'{virt / sup:.4f} SOL'), ('instant-unstake fee now', f'{fee(avail) / 100:.2f}%'), ('SOL in unstake pool', fnum(avail, 4)), ('upstream PR', '#113 open')]),
    [('sc-arch', 'Architecture at a glance', fig(arch, 'Deposits land in the reserve (or buy the pool\'s mSOL). The permissionless crank stakes the reserve. Two exits: the pool (now, with a fee) or a ticket (later, at full value).')),
     ('sc-flows', 'Instruction flows', fig(f1, 'Every arrow is a transaction you will sign in the app. The red one is the early claim the program refuses until the ticket\'s epoch plus 30 minutes.')),
     ('sc-data', 'Live numbers from devnet', f'<p>{snap_note()} State {addr(s["state"])}.</p>' + fig(c2, 'Read straight from the State account. Price = total_virtual_staked / supply; it changes only when the update crank books rewards, never on deposit or unstake.') + fig(c1, f'lp_max_fee {mx} bp, lp_min_fee {mn} bp, target {fnum(tgt, 0)} SOL, all read from State. The red point is the real transaction used as the test vector in PR #113.')),
     ('sc-prs', 'Engineering record: one pull request (and two we chose not to open)', pr + '<p>We also checked what not to send: upstream PR #108 already moves the program to SBPF v3 / Anchor 0.32.1, and #110 removes `order_unstake` on mainnet. A docs PR on either would duplicate or conflict, so we did not open one.</p>'),
     ('sc-outcomes', 'Real outcomes: the transactions you will produce', out),
     ('sc-ship', 'Ship your own PR', ship(SHIP_COMMON + ['Template: [#113](https://github.com/marinade-finance/liquid-staking-program/pull/113) turns one real devnet transaction into a unit test, so the test and the chain agree on every lamport.']))])
def squads():
  sl = 'squads-v4'; q = SNAP['squads']; n = len(q['members']); th = q['threshold']; cutoff = n - th + 1
  arch = svg(300, box(110, 6, 140, 40, 'squads_multisig', 'TZNQuhC8…', 'program') + box(8, 70, 160, 46, 'Multisig PDA', '["multisig","multisig",key]', 'pda', f'{n} members · threshold {th}') + box(192, 70, 160, 46, 'Vault PDA', '[…, multisig, "vault", 0]', 'token', f'{fnum(q["vault_balance"] / 1e9, 3)} SOL now')
     + box(8, 140, 160, 46, 'Transaction PDA', '[…, multisig, "transaction", i]', 'pda', 'the message to run') + box(192, 140, 160, 46, 'Proposal PDA', '[…, "transaction", i, "proposal"]', 'pda', 'votes + status')
     + box(60, 214, 240, 46, 'vault_transaction_execute', 'vault signs via invoke_signed', 'program', 'only when status = Approved')
     + arrow(150, 46, 88, 70) + arrow(210, 46, 272, 70) + arrow(88, 116, 88, 140) + arrow(168, 163, 192, 163) + arrow(272, 186, 220, 214) + arrow(272, 116, 150, 214, '', True), 'Squads V4 account architecture')
  f1 = seq([('Member A', 'user'), ('Member B', 'user'), ('Member C', 'user'), ('squads', 'program'), ('Vault', 'token')], [(0, 3, 'create #2 + proposal'), (0, 3, 'approve (1 of 2)'), (3, 3, 'execute now → InvalidProposalStatus', 'bad'), (1, 3, 'approve (2 of 2) → Approved'), (2, 3, 'vault_transaction_execute'), (3, 4, 'vault signs', 'ok')], 'Squads approve and execute flow, proposal #2')
  # state machine
  sm = (box(130, 6, 100, 34, 'Active', 'proposal_create') + box(8, 86, 100, 40, 'Approved', f'{th} approvals') + box(130, 86, 100, 40, 'Rejected', f'{cutoff} rejections', 'bad') + box(252, 86, 100, 40, 'Cancelled', f'{th} cancels', 'bad')
        + box(8, 170, 100, 40, 'Executed', 'any Execute member', 'token') + arrow(160, 40, 58, 86) + arrow(180, 40, 180, 86) + arrow(200, 40, 302, 86, '', True) + arrow(58, 126, 58, 170)
        + arrow(100, 106, 252, 106, 'cancel after approval', True, 176, 152) + txt(244, 192, f'real runs: #2 Executed, #3 Rejected,', 9.5, 'middle', '#334155') + txt(244, 206, '#4 Cancelled after Approved', 9.5, 'middle', '#334155'))
  c_sm = svg(220, sm, 'Squads proposal state machine with the recorded outcomes')
  c_th = hbars([('Members (all permissions)', n, '#7c3aed', f'{n}'), ('Approvals needed (threshold)', th, '#059669', f'{th}'), ('Rejections that kill it (cutoff = n − t + 1)', cutoff, '#dc2626', f'{cutoff}')], 'Live multisig voting maths')
  pr = pr_card('Squads-Protocol_v4_208', '`rpc.proposalCreate` accepts a `rentPayer` signer but never passes it to `transactions.proposalCreate`, so the instruction falls back to `rentPayer: creator`. Passing a rent payer fails before sending with `Cannot sign with non signer key`.',
               'Our lab funds proposals from the deployer instead of each member. The SDK\'s `rpc` layer threw on the first `proposalCreate` with a rent payer; the `transactions` and `instructions` layers already supported it, and `batchCreate` forwards it.',
               diff_excerpt('Squads-Protocol_v4_208', 'sdk/multisig/src/rpc/proposalCreate.ts'), 'New `proposal_create › rent payer pays for the proposal account`: fails on main with `Cannot sign with non signer key`, passes with the fix. Full suite: 161 passing (3 failures pre-exist on main, caused by a newer local validator\'s error text).',
               'On a separate devnet deployment, proposal ' + addr('8v31fBAvDLU99yqMwfnXWxk2eCiFYTBLDM9LN7e3zaYN') + ' was created with a rent payer: ' + sig('5cAEifcepUJyPduHrNDZrQy7c7HM9tK38gdDZ22qJhVVWN4MhofYQdfWo6CLCCv53vSMLZo9wCC8M5wYqMeQoRgC') + '. Rent 1,493,520 lamports came from the rent payer; the creator\'s balance changed by 0.',
               ('<code>Error: Cannot sign with non signer key &lt;rentPayer&gt;</code>', 'rent payer −1,493,520 lamports, creator ±0 ' + sig('5cAEifcepUJyPduHrNDZrQy7c7HM9tK38gdDZ22qJhVVWN4MhofYQdfWo6CLCCv53vSMLZo9wCC8M5wYqMeQoRgC')))
  pr += '<p class=scx-src>The only comment so far is Vercel asking a Squads team member to authorise a preview deploy. No maintainer review yet.</p>'
  pr += pr_card('Squads-Protocol_v4_209', 'Issue [#174](https://github.com/Squads-Protocol/v4/issues/174): `multisigCreateV2` crashed when `treasury` was `null`, and the workaround suggested in the issue (pass the creator) fails too. The program only accepts the `treasury` stored in `ProgramConfig` (`require_keys_eq!` in multisig_create.rs), even when the creation fee is 0, and neither the SDK nor its README said so.',
               'We read the issue against the program source, then checked it on our devnet deployment by simulating the same transaction with two different treasury keys.',
               diff_excerpt('Squads-Protocol_v4_209', 'tests/suites/instructions/multisigCreateV2.ts', 26), 'New test `multisig_create_v2 › error: treasury is not the program config treasury` passes on a local validator with the `--features testing` build (15 passing; the one failure is an existing test whose expected error text changed in newer validators). JSDoc on all three SDK layers and a README example that reads the treasury from `ProgramConfig`.',
               'Simulation only, no SOL spent, against our devnet program ' + addr(LIVE[sl]['program']) + ': with the creator as `treasury` the program returns `InvalidAccount` (6014) at multisig_create.rs:69; with `ProgramConfig.treasury` the same transaction succeeds.',
               ('`treasury: creator` → <code>InvalidAccount</code> (6014), with no hint in the SDK why', 'JSDoc and README name the one accepted key, and a test pins the rejection'))
  out = outcomes([
    ('Propose a 0.005 SOL transfer (member A)', 'vault_transaction_create + proposal_create', 'a proposal in Active', S(sl, 'UI (browser, member A)')),
    ('Approve as member A', 'proposal_approve', '1 of 2 approvals', S(sl, 'UI: approve by member A')),
    ('Approve as member B', 'proposal_approve', 'status Approved', S(sl, 'UI: approve by member B')),
    ('Execute as member B', 'vault_transaction_execute', 'recipient receives exactly 0.005 SOL from the vault', S(sl, 'UI: execute by member B')),
  ], neg_with_sig(sl))
  return section(sl, dict(title='Multisig treasury: proposals, votes and the vault that signs', lede=f'A {th}-of-{n} Squads V4 multisig on our devnet deployment. Its vault PDA holds **{fnum(q["vault_balance"] / 1e9, 3)} SOL** right now and has run {int(q["transaction_index"])} transactions. Using the SDK as a team would exposed a dropped `rentPayer` argument.',
    kpis=[('members', str(n)), ('threshold', f'{th} of {n}'), ('transactions so far', q['transaction_index']), ('upstream PRs', '2 open')]),
    [('sc-arch', 'Architecture at a glance', fig(arch, 'The multisig account holds members and the threshold; funds live in the vault PDA. Each transaction and its proposal are separate PDAs indexed by a counter.')),
     ('sc-flows', 'Instruction flows', fig(f1, 'Proposal #2 as recorded: with threshold 2, executing after one approval was refused (InvalidProposalStatus). After B\'s approval, member C executed it: any member with Execute permission can.') + fig(c_sm, 'The status enum from proposal.rs, with the paths our recorded proposals actually took.')),
     ('sc-data', 'Live numbers from devnet', f'<p>{snap_note()} Multisig {addr(q["multisig"])}, vault {addr(q["vault"])}.</p>' + fig(c_th, f'Read from the Multisig account: {n} members with permission mask 7 (initiate, vote, execute), threshold {th}. cutoff() = members − threshold + 1, which is why the second rejection on #3 killed it.')),
     ('sc-prs', 'Engineering record: two pull requests', pr),
     ('sc-outcomes', 'Real outcomes: the transactions you will produce', out),
     ('sc-ship', 'Ship your own PR', ship(SHIP_COMMON + ['Template: [#208](https://github.com/Squads-Protocol/v4/pull/208) is a one-line SDK fix with a failing-then-passing test and a devnet balance check that shows who paid the rent.']))])
BUILD = {'orca-whirlpools': orca, 'raydium-cpmm': raydium, 'meteora-damm-v2': meteora, 'marinade': marinade, 'squads-v4': squads}
if __name__ == '__main__':
  for slug in TOP5['order']:
    h = BUILD[slug]()
    open(f'{D}/{slug}.html', 'w').write(h + '\n')
    print(slug, len(h))
def top5_block(heading_tag='h2'):
  """Featured top-5 strip for the lessons index, the source library and anywhere else that lists lessons."""
  css = ('<style>.scx-t5{margin:1.5rem 0 2rem}.scx-t5 ol{list-style:none;padding:0;margin:.8rem 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:.7rem}'
         '.scx-t5 li{border:1px solid #cbd5e1;border-radius:14px;padding:.8rem .9rem;background:#fff;position:relative}.scx-t5 .r{display:inline-flex;width:1.7rem;height:1.7rem;border-radius:50%;background:#7c3aed;color:#fff;font-weight:700;align-items:center;justify-content:center;font-size:.85rem;margin-right:.4rem}'
         '.scx-t5 h3{margin:.1rem 0 .3rem;font-size:1.02rem}.scx-t5 .k{font-size:.8rem;color:#475569;margin:0}.scx-t5 p{margin:.35rem 0;font-size:.9rem}.scx-t5 .b{font-size:.75rem;font-weight:700;color:#166534;background:#dcfce7;border-radius:999px;padding:.1rem .5rem}'
         '.scx-t5 .go a{font-weight:600}</style>')
  lis = ''
  for i, s in enumerate(TOP5['order'], 1):
    c = TOP5['cards'][s]; x = LIVE[s]
    lis += (f'<li data-top5="{i}"><h3><span class=r>{i}</span><a href="/explore/{s}/">{E(c["name"])}</a></h3><p class=k>{E(c["kind"])} · live on devnet · <span class=b>{E(c["prs"])}</span></p>'
            f'<p>{E(c["pitch"])}</p><p class=go><a href="/explore/{s}/">Open the lesson</a> · <a href="{E(x["app"])}">Open the app</a></p></li>')
  return (f'<!--scx-top5--><section class=scx-t5 aria-labelledby=scx-t5-h>{css}<{heading_tag} id=scx-t5-h>Top 5 live lessons</{heading_tag}>'
          f'<p>The five most-starred Solana programs we have running end to end on devnet, each with diagrams, live on-chain numbers and the upstream pull requests that came out of the work.</p><ol>{lis}</ol></section><!--/scx-top5-->')
