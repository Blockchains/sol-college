"""Lesson reader: one curriculum, one reading layout for every lesson page.
Usage: python3 scripts/lesson_reader.py [site_dir]   (runs after core_lessons.py and before seo.py)

Post-processes the built site so the change applies to every generated lesson, not hand-edited pages:
* /lessons/path/            numbered curriculum index (modules → lessons) with device-local progress
* /lessons/                 course overview on top of the searchable catalogue
* /lessons/<slug>/ and the /explore/<slug>/ mirror of curriculum lessons: long-form reader layout
  (module + lesson number, reading time, what you'll learn, prerequisites, live app link, sticky contents,
  exercises, check your understanding, mark complete, previous/next)
* every other /explore/ source walkthrough, assessment rubric, glossary and concept page: the same type, colour
  and code styling plus reading time.
Curriculum order comes from dapps/lessons/reader.json + dapps/lessons/path.json + dapps/live.json.
Idempotent: CI runs it on the previously deployed artifact, so everything it adds carries data-rd / rd markers and is
replaced on the next run.
"""
import json, os, re, sys, html, glob, shutil, math
from bs4 import BeautifulSoup, NavigableString
from bs4.formatter import HTMLFormatter
from bs4.dammit import EntitySubstitution

class _Keep(HTMLFormatter):
  """Serialise in source attribute order, HTML void tags without a slash."""
  def attributes(self, tag):
    return list(tag.attrs.items()) if tag.attrs else []
FMT = _Keep(entity_substitution=EntitySubstitution.substitute_xml, void_element_close_prefix=None)

S = sys.argv[1] if len(sys.argv) > 1 else 'site'
HERE = os.path.dirname(os.path.abspath(__file__))
E = lambda s: html.escape(str(s if s is not None else ''), quote=True)
LIVE = json.load(open('dapps/live.json'))
LV = {x['slug']: x for x in LIVE}
PATH = json.load(open('dapps/lessons/path.json')) if os.path.exists('dapps/lessons/path.json') else {'stages': []}
R = json.load(open('dapps/lessons/reader.json'))
EXTRA = dict(R.get('lessons', {}))
# fuller per-lesson content (dapps/lessons/reader/<slug>.json) overrides the short entries in reader.json
CONTENT_DIR = 'dapps/lessons/reader'
CONTENT_ERR = {}
for _f in sorted(glob.glob(os.path.join(CONTENT_DIR, '*.json'))):
  _slug = os.path.basename(_f)[:-5]
  try: EXTRA[_slug] = {**EXTRA.get(_slug, {}), **json.load(open(_f))}
  except Exception as _e: CONTENT_ERR[_slug] = f'unreadable {_f}: {_e}'
ASSET_V = '3'

_LJ = {}
def lj(slug):
  if slug not in _LJ:
    f = f'dapps/lessons/{slug}.json'
    try: _LJ[slug] = json.load(open(f)) if os.path.exists(f) else {}
    except Exception: _LJ[slug] = {}
  return _LJ[slug]

def readiness(slug):
  """Same rule as core_lessons.readiness: no lesson file or draft → preview; partial core flow → challenge."""
  L = lj(slug); x = LV.get(slug, {})
  if not L or L.get('draft'): return 'preview'
  v = str(x.get('functional') or L.get('functional') or 'full').strip().lower()
  return 'challenge' if v in ('partial', 'part', 'debug', 'incomplete') else 'guided'

def page_path(slug):
  return os.path.join(S, 'lessons', slug, 'index.html')

def page_title(slug):
  p = page_path(slug)
  if os.path.exists(p):
    m = re.search(r'<h1[^>]*>(.*?)</h1>', open(p, encoding='utf-8').read(), re.S)
    if m: return ' '.join(html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).split())
  return slug

def mins_of(slug):
  m = re.search(r'(\d+)', str(lj(slug).get('time') or ''))
  return int(m.group(1)) if m else None

def first_sentence(t):
  t = ' '.join(str(t or '').split())
  m = re.match(r'(.+?[.!?])(\s|$)', t)
  return m.group(1) if m else t

# ---------------------------------------------------------------- curriculum
def build_curriculum():
  mods = []
  used = set()
  guided = [x['slug'] for x in LIVE if readiness(x['slug']) == 'guided']
  order = lambda s: (lj(s).get('path_order') or 1000, s)
  for m in R['modules']:
    mm = dict(m)
    if 'stage' in m:
      st = next((s for s in PATH.get('stages', []) if s['id'] == m['stage']), None)
      if not st: continue
      mm['title'] = mm.get('title') or st['name']
      mm['blurb'] = mm.get('blurb') or first_sentence(st.get('blurb'))
      slugs = sorted([s for s in guided if lj(s).get('path_stage') == m['stage']], key=order)
    elif m.get('challenges'):
      slugs = sorted([x['slug'] for x in LIVE if readiness(x['slug']) == 'challenge'], key=order)
    elif m.get('previews'):
      slugs = [x['slug'] for x in LIVE if readiness(x['slug']) == 'preview' and os.path.exists(page_path(x['slug']))]
    elif m['id'] == 'foundations':
      slugs = [s for s in m['slugs'] if os.path.exists(page_path(s))]
    else:
      slugs = [s for s in m.get('slugs', []) if s in guided]
    slugs = [s for s in slugs if s not in used]
    used.update(slugs)
    mm['slugs'] = slugs
    mods.append(mm)
  # guided lessons nobody placed yet go to the last elective module
  rest = [s for s in guided if s not in used]
  if rest:
    el = [m for m in mods if m.get('level') == 'Elective']
    (el[-1] if el else mods[-1])['slugs'].extend(sorted(rest, key=order))
  mods = [m for m in mods if m['slugs']]
  items, n = [], 0
  for mi, m in enumerate(mods, 1):
    m['n'] = mi
    m['items'] = []
    for li, s in enumerate(m['slugs'], 1):
      n += 1
      L = lj(s)
      it = dict(slug=s, href=f'/lessons/{s}/', mod=m, mn=mi, ln=li, num=f'{mi}.{li}', g=n,
                title=L.get('title') or page_title(s), summary=L.get('summary') or '', minutes=mins_of(s),
                app=(LV.get(s) or {}).get('app'), fork=(LV.get(s) or {}).get('fork'),
                kind='foundation' if m['id'] == 'foundations' else readiness(s))
      if it['kind'] == 'foundation': it['title'] = page_title(s)
      m['items'].append(it); items.append(it)
  for i, it in enumerate(items):
    it['prev'] = items[i - 1] if i else None
    it['next'] = items[i + 1] if i + 1 < len(items) else None
  return mods, items

MODS, ITEMS = build_curriculum()
BY = {it['slug']: it for it in ITEMS}

# ---------------------------------------------------------------- small helpers
def md_inline(s):
  """[text](url), `code`, **bold** → HTML (input is plain text from lesson JSON)."""
  s = E(s)
  s = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', s)
  s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s)
  s = re.sub(r'\*\*([^*]+)\*\*', r'<b>\1</b>', s)
  return s

def text_of(txt):
  return ' '.join(txt.split())

def reading_minutes(node):
  """Prose at 230 wpm plus code at ~2 s per line; excludes the interactive workspace and scripts."""
  words, code = 0, 0
  for el in node.find_all(string=True):
    if el.find_parent(['script', 'style', 'template']) or el.find_parent(class_='rd-lab') or el.find_parent(attrs={'data-rd': True}):
      continue
    if el.find_parent('pre') or el.find_parent('figure', class_='excerpt'):
      code += el.count('\n') + (1 if el.strip() else 0)
      continue
    words += len(el.split())
  return max(1, round(words / 230 + code * 2 / 60))

def learn_list(it):
  L = lj(it['slug']); X = EXTRA.get(it['slug'], {})
  if X.get('learn'): return X['learn']
  if L.get('objectives'): return L['objectives']
  out = []
  if L.get('accounts'): out.append('The accounts it uses: ' + '; '.join(str(a) for a in L['accounts'][:3]) + '.')
  if L.get('instructions'):
    names = [i if isinstance(i, str) else (i.get('name') or '') for i in L['instructions']]
    names = [n for n in names if n]
    if names: out.append('What each instruction does and checks: ' + ', '.join(f'`{n}`' for n in names[:6]) + '.')
  if L.get('innovation'): out.append(first_sentence(L['innovation']))
  return out

def prereq_list(it):
  L = lj(it['slug']); X = EXTRA.get(it['slug'], {})
  if X.get('prereqs'): return X['prereqs']
  if L.get('prereqs'): return L['prereqs']
  p = it['prev']
  out = ['A browser wallet (Phantom or Solflare) on Devnet with a little practice SOL.']
  if it['mod']['id'] not in ('foundations',):
    out.append('Foundations 1.1–1.3 (transactions, accounts, instructions) or equivalent experience.')
  if p and p['mod'] is it['mod']:
    out.append(f'Previous lesson: [{p["num"]} {p["title"]}]({p["href"]}).')
  return out

def check_list(it):
  L = lj(it['slug']); X = EXTRA.get(it['slug'], {})
  if X.get('check'): return [(c['q'], c.get('a')) for c in X['check']]
  out = []
  a = L.get('assessment')
  if isinstance(a, dict):
    for c in a.get('criteria') or []:
      if isinstance(c, dict) and c.get('question') and not re.search(r'\bthe (student|learner)\b', c['question'], re.I):
        out.append((c['question'], c.get('independent')))
  lp = L.get('learning_loop')
  if isinstance(lp, dict) and lp.get('predict_question') and len(out) < 4:
    opts = {o.get('id'): o.get('label') for o in lp.get('predict_options') or [] if isinstance(o, dict)}
    ans = opts.get(lp.get('predict_answer'))
    out.insert(0, (lp['predict_question'], (ans + '. ' if ans else '') + str(lp.get('predict_why') or '')))
  if not out:
    for ex in L.get('exercises') or []:
      if isinstance(ex, str): out.append((ex, None))
  return out[:4]

# ---------------------------------------------------------------- head / assets
FONT = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Instrument+Sans:ital,wght@0,400;0,500;0,600;0,700;1,400&amp;display=swap">')
HEAD = f'<!--rd-head-->{FONT}<link rel="stylesheet" href="/assets/reader.css?v={ASSET_V}"><script src="/assets/reader.js?v={ASSET_V}" defer></script><!--/rd-head-->'
RX_HEAD = re.compile(r'<!--rd-head-->.*?<!--/rd-head-->', re.S)

def head_inject(s, body_cls, data=None):
  s = RX_HEAD.sub('', s)
  s = s.replace('</head>', HEAD + '</head>', 1)
  s = re.sub(r'<meta name=theme-color content="#0b0a14">', '<meta name=theme-color content="#f6f4fb">', s)
  def fix_body(m):
    attrs = m.group(1) or ''
    attrs = re.sub(r'\sclass="rd[^"]*"', '', attrs)
    attrs = re.sub(r'\sdata-rd-[a-z]+="[^"]*"', '', attrs)
    extra = ''.join(f' data-rd-{k}="{E(v)}"' for k, v in (data or {}).items())
    return f'<body{attrs} class="{body_cls}"{extra}>'
  return re.sub(r'<body([^>]*)>', fix_body, s, count=1)

# ---------------------------------------------------------------- lesson pages
WORKSPACE_SEL = ['section.preflight', 'aside.env-health', 'section.lab-workspace', 'section.stuck']
CLUTTER_SEL = ['p.status', 'nav.layers', 'aside.goals', 'p.meta-bar', 'div.dock', 'nav.foundations-seq', 'section.status-panel',
               'p#reference-layers']
SPEC_IDS = ['outcomes', 'scope', 'environment', 'sequence', 'assessment', 'recovery', 'gates']

def split_doc(s):
  """Only the <body> content goes through the parser; the head and the body tag stay byte-for-byte."""
  i = s.find('<body'); j = s.find('>', i) + 1; k = s.rfind('</body>')
  if i < 0 or k < j: return None
  return s[:j], BeautifulSoup(s[j:k], 'html.parser'), s[k:]

def join_doc(parts):
  pre, soup, post = parts
  out = soup.decode(formatter=FMT)
  # blank lines left behind by removed blocks; <pre> content is left alone
  out = ''.join(c if c.startswith('<pre') else re.sub(r'>\s*\n\s*\n\s*<', '>\n<', c)
                for c in re.split(r'(<pre\b.*?</pre>)', out, flags=re.S))
  return pre + out + post

def frag(h):
  return BeautifulSoup(h, 'html.parser')

def section_nodes(h2):
  """h2 plus its following siblings until the next h2 (same parent)."""
  out = [h2]
  for sib in list(h2.next_siblings):
    if getattr(sib, 'name', None) == 'h2': break
    out.append(sib)
  return out

def lesson_header(it, minutes, soup):
  m = it['mod']
  bits = [f'<span class="rd-pill">{minutes} min read</span>']
  if it['minutes']: bits.append(f'<span class="rd-pill">{it["minutes"]} min hands-on</span>')
  lvl = lj(it['slug']).get('difficulty') or m.get('level')
  if lvl: bits.append(f'<span class="rd-pill rd-lvl">{E(lvl)}</span>')
  acts = []
  if it['app'] and it['kind'] != 'foundation':
    acts.append(f'<a class="rd-btn" href="{E(it["app"])}">Try the live app <span aria-hidden="true">↗</span></a>')
  if it['fork']:
    acts.append(f'<a class="rd-btn ghost" href="{E(it["fork"])}">Source on GitHub</a>')
  kind_label = {'challenge': 'Debug challenge', 'preview': 'Project preview'}.get(it['kind'], '')
  eyebrow = (f'<a href="/lessons/path/#m-{E(m["id"])}">Module {it["mn"]} · {E(m["title"])}</a>'
             f'<span>Lesson {it["num"]}</span>' + (f'<span class="rd-kind">{kind_label}</span>' if kind_label else ''))
  return (f'<div class="rd-eyebrow" data-rd>{eyebrow}</div>',
          f'<div class="rd-meta" data-rd>{"".join(bits)}</div>' + (f'<div class="rd-actions" data-rd>{"".join(acts)}</div>' if acts else ''))

def intro_box(it):
  learn = learn_list(it); pre = prereq_list(it)
  X = EXTRA.get(it['slug'], {})
  h = '<section class="rd-intro" data-rd aria-label="Lesson overview">'
  if learn: h += '<div><h2 class="rd-h">What you’ll learn</h2><ul>' + ''.join(f'<li>{md_inline(x)}</li>' for x in learn) + '</ul></div>'
  if pre: h += '<div><h2 class="rd-h">Before you start</h2><ul>' + ''.join(f'<li>{md_inline(x)}</li>' for x in pre) + '</ul></div>'
  h += '</section>'
  if X.get('know'):
    h += f'<aside class="rd-callout rd-know" data-rd><b>If you already know…</b> {md_inline(X["know"])}</aside>'
  return h

def check_section(it):
  qs = check_list(it)
  if not qs: return ''
  li = ''
  for q, a in qs:
    ans = f'<details><summary>Show answer</summary><p>{md_inline(a)}</p></details>' if a else ''
    li += f'<li><p>{md_inline(q)}</p>{ans}</li>'
  return (f'<section class="rd-check" data-rd><h2 id="check">Check your understanding</h2>'
          f'<p class="rd-sub">Answer in your own words first, then open the answer.</p><ol>{li}</ol></section>')

def pn_nav(it):
  def card(x, rel):
    if not x: return '<span></span>'
    lab = 'Previous' if rel == 'prev' else 'Next'
    return (f'<a class="rd-pn-{rel}" rel="{rel}" href="{x["href"]}"><small>{lab} · Lesson {x["num"]}</small>'
            f'<b>{E(x["title"])}</b></a>')
  done = (f'<div class="rd-done" data-rd><button type="button" class="rd-btn" data-rd-done="{E(it["slug"])}" aria-pressed="false">'
          f'Mark lesson {it["num"]} complete</button><a href="/lessons/path/#m-{E(it["mod"]["id"])}">Back to Module {it["mn"]}</a>'
          + (f'<a href="/lessons/{E(it["slug"])}/assessment/">Assessment rubric</a>' if os.path.exists(os.path.join(S, 'lessons', it['slug'], 'assessment', 'index.html')) else '')
          + '</div>')
  return done + f'<nav class="rd-pn" aria-label="Lesson navigation" data-rd>{card(it["prev"], "prev")}{card(it["next"], "next")}</nav>'

# ---------------------------------------------------------------- fuller lesson content
def paras(body):
  """A list of strings → <p>s; a nested list → <ul>."""
  if isinstance(body, str): body = [body]
  out = ''
  for b in body or []:
    if isinstance(b, list): out += '<ul>' + ''.join(f'<li>{md_inline(x)}</li>' for x in b) + '</ul>'
    else: out += f'<p>{md_inline(b)}</p>'
  return out

def excerpt(it, w):
  fork = it.get('fork') or ''
  sha = (LV.get(it['slug']) or {}).get('commit') or ''
  a, b = int(w['a']), int(w['b'])
  url = f'{fork}/blob/{sha}/{w["path"]}#L{a}-L{b}' if fork and sha else fork
  repo = fork.replace('https://github.com/', '')
  lines = str(w.get('code') or '').split('\n')
  body = '\n'.join(f'<span class="ln" data-n="{a + i}">{E(l)}</span>' for i, l in enumerate(lines))
  return (f'<figure class="excerpt"><figcaption><a href="{E(url)}"><code>{E(w["path"])}</code> L{a}–L{b}</a>'
          f' · {E(repo)} @ <code>{E(sha[:7])}</code></figcaption><pre>{body}</pre></figure>')

def deep_sections(it):
  X = EXTRA.get(it['slug'], {})
  out = {}
  if X.get('concepts'):
    h = '<section class="rd-deep rd-concepts" data-rd><h2 id="concepts">The concepts</h2>'
    for c in X['concepts']:
      h += (f'<h3>{md_inline(c["h"])}</h3>' if c.get('h') else '') + paras(c.get('body'))
    out['concepts'] = h + '</section>'
  if X.get('walk'):
    h = '<section class="rd-deep rd-walk" data-rd><h2 id="walkthrough">Code walkthrough</h2>'
    if X.get('walk_intro'): h += paras(X['walk_intro'])
    for w in X['walk']:
      h += (f'<h3>{md_inline(w["h"])}</h3>' if w.get('h') else '') + paras(w.get('body')) + excerpt(it, w) + paras(w.get('after'))
    out['walk'] = h + '</section>'
  if X.get('pitfalls'):
    li = ''.join(f'<li class="{"rd-sec" if p.get("security") else ""}">' + ('<span class="rd-tag">Security</span> ' if p.get('security') else '')
                 + f'<b>{md_inline(p["t"])}</b> {md_inline(p["body"])}</li>' for p in X['pitfalls'])
    out['pitfalls'] = f'<section class="rd-deep rd-pits" data-rd><h2 id="pitfalls">Pitfalls and security notes</h2><ul>{li}</ul></section>'
  ex = X.get('exercise')
  if ex:
    h = f'<section class="rd-deep rd-hands" data-rd><h2 id="hands-on">Hands-on: {md_inline(ex.get("h") or "on the live devnet app")}</h2>'
    h += paras(ex.get('intro'))
    h += '<ol>' + ''.join(f'<li>{md_inline(x)}</li>' for x in ex.get('steps') or []) + '</ol>'
    if ex.get('expect'): h += '<div class="rd-expect"><b>What you should see</b><ul>' + ''.join(f'<li>{md_inline(x)}</li>' for x in ex['expect']) + '</ul></div>'
    if ex.get('stretch'): h += f'<p class="rd-stretch"><b>Stretch:</b> {md_inline(ex["stretch"])}</p>'
    out['hands'] = h + '</section>'
  return out

REQUIRED = ('learn', 'prereqs', 'concepts', 'walk', 'pitfalls', 'exercise', 'check')
def content_problems(it):
  """Why a curriculum lesson's fuller content is missing or incomplete ('' when complete)."""
  if it['kind'] == 'foundation': return ''
  s = it['slug']
  if s in CONTENT_ERR: return CONTENT_ERR[s]
  if not os.path.exists(os.path.join(CONTENT_DIR, s + '.json')): return 'no content file'
  X = EXTRA.get(s, {})
  miss = [k for k in REQUIRED if not X.get(k)]
  if miss: return 'missing ' + ', '.join(miss)
  if not 3 <= len(X['check']) <= 5: return f'{len(X["check"])} check questions (want 3-5)'
  if any(not c.get('a') for c in X['check']): return 'check question without an answer'
  if any(not w.get('code') or not w.get('path') for w in X['walk']): return 'walkthrough excerpt without code/path'
  return ''

def h2_label(h):
  t = h.get_text(' ', strip=True)
  num = h.find('span', class_='num')
  if num: t = t.replace(num.get_text(strip=True), '', 1).strip()
  return re.sub(r'^\d+\.\s*', '', t)

def transform_lesson(path, it):
  s = open(path, encoding='utf-8').read()
  s = head_inject(s, 'rd rd-lesson', {'slug': it['slug'], 'mod': it['mod']['id']})
  parts = split_doc(s)
  if not parts: return False
  soup = parts[1]
  main = soup.select_one('.lesson-main')
  if not main: return False
  old = main.find('header', class_='rd-head')
  if old is not None:  # a previous run: give back the page's own crumbs/title/lead before dropping reader blocks
    for el in (old.find('nav', class_='crumbs'), old.find('h1'), old.find('p', class_='lead')):
      if el is not None: old.insert_before(el.extract())
  for el in soup.select('[data-rd]'): el.decompose()
  for sel in CLUTTER_SEL:
    for el in soup.select('.lesson ' + sel): el.decompose()
  # old button rows (prev/next/path/rubric) are replaced by the reader's own navigation
  for el in main.find_all('p', recursive=False):
    if len(el.select('a.btn')) >= 2: el.decompose()
  if it['kind'] == 'foundation':
    h = main.find('h2', id='next', recursive=False)
    if h:
      for n in section_nodes(h): n.extract()
  for el in main.find_all('p', class_='note', recursive=False):
    if el.get('id') != 'step-status': el.decompose()
  # eyebrows directly in the column (status lines and section labels) go: the reader eyebrow replaces them
  for el in main.find_all('p', class_='eyebrow', recursive=False): el.decompose()
  h1 = main.find('h1'); lead = main.find('p', class_='lead', recursive=False)
  crumbs = main.find('nav', class_='crumbs')
  # interactive workspace → one collapsible block
  lab = main.find('details', class_='rd-lab')
  ws = [el for sel in WORKSPACE_SEL for el in main.select(':scope > ' + sel)]
  if ws:
    if not lab:
      lab = frag('<details class="rd-lab"><summary><b>Interactive workspace</b><span>Predict, run the app, inspect the accounts, record what you saw.</span></summary><div class="rd-lab-body"></div></details>').details
    inner = lab.find('div', class_='rd-lab-body')
    for el in ws: inner.append(el.extract())
  # header
  minutes = reading_minutes(main)
  eb, meta = lesson_header(it, minutes, soup)
  hdr = frag(f'<header class="rd-head" data-rd>{eb}</header>').header
  if crumbs: hdr.insert(0, crumbs.extract())
  if h1: hdr.append(h1.extract())
  if lead: hdr.append(lead.extract())
  hdr.append(frag(meta))
  main.insert(0, hdr)
  intro = frag(intro_box(it))
  hdr.insert_after(intro)
  anchor = main.find('section', class_='rd-intro') or hdr
  for el in list(anchor.find_next_siblings('aside', class_='rd-know')): anchor = el
  limit = main.find('p', class_='limit', recursive=False)
  if limit:
    limit['class'] = ['limit', 'rd-callout', 'rd-warn']
    anchor.insert_after(limit.extract()); anchor = limit
  # where the workspace goes
  if lab is not None and lab.parent is None:
    if it['kind'] == 'foundation':
      lab['open'] = ''
      anchor.insert_after(lab)
    else:
      try_h = main.find('h2', id='try')
      tgt = None
      if try_h:
        tgt = try_h.find_next_sibling(['ol', 'div', 'h2'])
        while tgt is not None and tgt.name != 'ol' and not (tgt.name == 'div' and 'layer-block' in (tgt.get('class') or [])) and tgt.name != 'h2':
          tgt = tgt.find_next_sibling()
      if tgt is not None and tgt.name == 'ol': tgt.insert_after(lab)
      elif tgt is not None: tgt.insert_before(lab)
      else: anchor.insert_after(lab)
  # foundations: specification sections fold into one block at the end
  if it['kind'] == 'foundation' and not main.find('details', class_='rd-spec'):
    spec = frag('<details class="rd-spec"><summary><b>Teaching specification</b><span>Outcomes, scope, environment, assessment and release gates for instructors.</span></summary><div></div></details>').details
    box = spec.div
    for sid in SPEC_IDS:
      h = main.find('h2', id=sid, recursive=False)
      if h:
        for n in section_nodes(h): box.append(n.extract())
    if box.contents:
      nxt = main.find('h2', id='next', recursive=False)
      (nxt.insert_before(spec) if nxt else main.append(spec))
  # numbered h2s: the reader numbers nothing by hand
  for h in main.find_all('h2'):
    num = h.find('span', class_='num')
    if num: num.decompose()
    first = h.contents[0] if h.contents else None
    if isinstance(first, NavigableString) and re.match(r'^\s*\d+\.\s+', first):
      first.replace_with(re.sub(r'^\s*\d+\.\s+', '', first))
  # fuller content: concepts before "Try it", walkthrough after "How it works", pitfalls after the key idea,
  # the devnet exercise before the exercise list
  deep = deep_sections(it)
  if os.sep + 'explore' + os.sep in path and deep:
    # the /explore/ mirror links to the full lesson instead of repeating its long-form sections
    deep = {'walk': f'<p class="rd-more" data-rd>The full lesson adds the concepts, a code walkthrough of the fork, pitfalls and a devnet exercise: <a href="/lessons/{E(it["slug"])}/">open it in Lessons</a>.</p>'}
  def put(key, before_ids, after_ids=()):
    if key not in deep: return
    node = frag(deep[key])
    for i in after_ids:
      h = main.find('h2', id=i, recursive=False)
      if h:
        nodes = section_nodes(h)
        last = nodes[-1]
        # stop before a collapsible lab that belongs between sections
        last.insert_after(node); return
    for i in before_ids:
      h = main.find('h2', id=i, recursive=False)
      if h: h.insert_before(node); return
    b = main.find('h2', id='build', recursive=False)
    (b.insert_before(node) if b else main.append(node))
  put('concepts', ['try', 'how'])
  put('walk', ['key', 'frontend', 'proof', 'exercises'], ['how'])
  put('pitfalls', ['frontend', 'proof', 'exercises'])
  put('hands', ['exercises', 'build'])
  # check your understanding: after exercises, before the local build lab
  chk = check_section(it)
  if chk:
    b = main.find('h2', id='build', recursive=False)
    nxt = main.find('h2', id='next', recursive=False)
    spec = main.find('details', class_='rd-spec')
    tgt = b or spec or nxt
    node = frag(chk)
    if tgt is not None:
      # the eyebrow label before #build was removed above; insert right before the heading
      tgt.insert_before(node)
    else: main.append(node)
  main.append(frag(pn_nav(it)))
  # contents rail
  rail = soup.select_one('nav.rail')
  heads = [h for h in main.find_all('h2') if h.get('id') and not h.find_parent('details') and not h.find_parent(class_='rd-intro')]
  toc = ''.join(f'<li><a href="#{E(h["id"])}">{E(h2_label(h))}</a></li>' for h in heads)
  if rail is not None:
    rail.clear(); rail['class'] = ['rail', 'rd-toc']
    rail.append(frag(f'<p class="rd-toc-t">On this page</p><ol>{toc}</ol><div class="rd-toc-prog" data-rd-prog><span></span></div>'))
  mob = frag(f'<details class="rd-toc-m" data-rd><summary>On this page</summary><ol>{toc}</ol></details>')
  (main.find('section', class_='rd-intro') or hdr).insert_before(mob)
  open(path, 'w', encoding='utf-8').write(join_doc(parts))
  return True

# ---------------------------------------------------------------- light pages (library, rubrics, glossary)
RX_RT = re.compile(r'<!--rd-rt-->.*?<!--/rd-rt-->', re.S)
def light_page(path, cls='rd rd-lib', drop_status=False):
  s = open(path, encoding='utf-8').read()
  if '<header class=top' not in s and '<header class="top"' not in s: return False
  s = head_inject(s, cls)
  s = RX_RT.sub('', s)
  if drop_status:
    s = re.sub(r'<!--sc-status-->.*?<!--/sc-status-->', '', s, flags=re.S)
  m = re.search(r'<main[^>]*>(.*?)</main>', s, re.S)
  if m:
    txt = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', m.group(1), flags=re.S)
    code_lines = sum(x.count('\n') + 1 for x in re.findall(r'<pre[^>]*>(.*?)</pre>', txt, re.S))
    prose = re.sub(r'<pre[^>]*>.*?</pre>', ' ', txt, flags=re.S)
    words = len(html.unescape(re.sub(r'<[^>]+>', ' ', prose)).split())
    mins = max(1, round(words / 230 + code_lines * 2 / 60))
    tgt = r'(</h1>\s*<p class=lead>.*?</p>)' if re.search(r'</h1>\s*<p class=lead>', s) else r'(</h1>)'
    s = re.sub(tgt, r'\1' + f'<!--rd-rt--><p class="rd-meta"><span class="rd-pill">{mins} min read</span></p><!--/rd-rt-->', s, count=1, flags=re.S)
  open(path, 'w', encoding='utf-8').write(s)
  return True

# ---------------------------------------------------------------- index pages
def module_html(m, full=True):
  mins = sum(i['minutes'] or 0 for i in m['items'])
  lis = ''
  for it in m['items']:
    meta = []
    if it['minutes']: meta.append(f'{it["minutes"]} min')
    if it['kind'] == 'foundation': meta.append('Concept lab')
    elif it['app']: meta.append('Live app')
    sub = f'<small>{E(it["summary"])}</small>' if (full and it['summary']) else ''
    lis += (f'<li data-rd-item="{E(it["slug"])}"><a href="{it["href"]}"><span class="rd-n">{it["num"]}</span>'
            f'<span class="rd-t"><b>{E(it["title"])}</b>{sub}</span><span class="rd-m">{" · ".join(meta)}</span>'
            f'<span class="rd-tick" aria-hidden="true"></span></a></li>')
  hrs = f' · about {round(mins / 60, 1):g} h hands-on' if mins >= 60 else (f' · about {mins} min hands-on' if mins else '')
  return (f'<section class="rd-module" id="m-{E(m["id"])}" data-rd-module="{E(m["id"])}">'
          f'<header><p class="rd-mnum">Module {m["n"]}<span class="rd-lvl">{E(m.get("level") or "")}</span></p>'
          f'<h2>{E(m["title"])}</h2><p>{md_inline(m.get("blurb") or "")}</p>'
          f'<p class="rd-mstat"><span data-rd-count>0</span> of {len(m["items"])} complete{hrs}</p>'
          f'<div class="rd-bar" role="progressbar" aria-label="Module {m["n"]} progress" aria-valuemin="0" aria-valuemax="{len(m["items"])}" aria-valuenow="0"><span></span></div></header>'
          f'<ol class="rd-list">{lis}</ol></section>')

def course_json():
  return json.dumps({'modules': [{'id': m['id'], 'n': m['n'], 'title': m['title'],
                                  'items': [[i['slug'], i['num'], i['title'], i['href']] for i in m['items']]} for m in MODS]}).replace('<', '\\u003c')

def index_page(path):
  if not os.path.exists(path): return False
  parts = split_doc(head_inject(open(path, encoding='utf-8').read(), 'rd rd-index'))
  if not parts: return False
  soup = parts[1]
  main = soup.find('main')
  if not main: return False
  keep = [c for c in main.children if getattr(c, 'name', None) in ('style', 'script') and c.get('id') != 'rd-course']
  crumbs = main.find('nav', class_='crumbs')
  main.clear()
  if crumbs: main.append(crumbs)
  for k in keep: main.append(k)
  total = len(ITEMS); core = sum(len(m['items']) for m in MODS if m['id'] in ('foundations', 'stage-1', 'stage-2', 'stage-3'))
  hours = round(sum(i['minutes'] or 0 for i in ITEMS) / 60)
  jump = ''.join(f'<a href="#m-{E(m["id"])}"><b>{m["n"]}</b>{E(m["title"])}</a>' for m in MODS)
  first = ITEMS[0]
  html_ = (f'<section class="rd-ihero"><p class="rd-kicker">Sol.College curriculum</p><h1>{E(R["course"]["title"])}</h1>'
           f'<p class="lead">{E(R["course"]["intro"])}</p>'
           f'<p class="rd-stats"><span><b>{len(MODS)}</b> modules</span><span><b>{total}</b> lessons</span><span><b>{core}</b> in the core path</span><span><b>{hours} h</b> hands-on</span></p>'
           f'<div class="rd-cta"><a class="rd-btn" data-rd-continue href="{first["href"]}">Start with Lesson {first["num"]}</a>'
           f'<a class="rd-btn ghost" href="/lessons/">Search all lessons</a></div>'
           f'<div class="rd-overall"><div class="rd-bar" role="progressbar" aria-label="Course progress" aria-valuemin="0" aria-valuemax="{total}" aria-valuenow="0"><span></span></div>'
           f'<p><span data-rd-total>0</span> of {total} lessons complete · saved in this browser</p></div></section>'
           f'<nav class="rd-jump" aria-label="Modules">{jump}</nav>'
           + ''.join(module_html(m) for m in MODS) +
           '<section class="rd-more"><h2>Keep going</h2><ul>'
           '<li><a href="/lessons/glossary/">Glossary</a>: every term used in the lessons, with links to where it appears.</li>'
           '<li><a href="/explore/">Source library</a>: generated code walkthroughs of 2,000+ Solana repositories, for reading alongside the lessons.</li>'
           '<li><a href="/live/">Live apps</a>: every devnet app behind these lessons.</li></ul></section>'
           f'<script type="application/json" id="rd-course">{course_json()}</script>')
  main.append(frag(html_))
  open(path, 'w', encoding='utf-8').write(join_doc(parts))
  return True

def catalogue_page(path):
  if not os.path.exists(path): return False
  parts = split_doc(head_inject(open(path, encoding='utf-8').read(), 'rd rd-cat'))
  if not parts: return False
  soup = parts[1]
  main = soup.find('main')
  if not main: return False
  for el in main.select('[data-rd]'): el.decompose()
  for sel in ['p.counts', 'p.resume', 'section.path-progress', 'section#entry-routes', 'section.next-step', 'section.choose', 'div.index-intro']:
    for el in main.select(':scope > ' + sel): el.decompose()
  comm = main.find('section', id='community')
  h1 = main.find('h1')
  lead = main.find('p', class_='lead')
  if h1: h1.string = 'Lessons'
  if lead: lead.string = 'Every lesson runs against a real app on Solana devnet. Follow the numbered path, or search the full catalogue below.'
  cards = ''.join(
    f'<a class="rd-mcard" href="/lessons/path/#m-{E(m["id"])}" data-rd-module="{E(m["id"])}"><small>Module {m["n"]} · {E(m.get("level") or "")}</small>'
    f'<b>{E(m["title"])}</b><span>{len(m["items"])} lessons</span><span class="rd-bar"><span></span></span></a>' for m in MODS)
  first = ITEMS[0]
  block = (f'<div class="rd-cta" data-rd><a class="rd-btn" data-rd-continue href="{first["href"]}">Start with Lesson {first["num"]}</a>'
           f'<a class="rd-btn ghost" href="/lessons/path/">See the full curriculum</a></div>'
           f'<section class="rd-mgrid" data-rd aria-label="Modules">{cards}</section>'
           f'<script type="application/json" id="rd-course" data-rd>{course_json()}</script>')
  (lead or h1).insert_after(frag(block))
  if comm: main.append(comm.extract())
  open(path, 'w', encoding='utf-8').write(join_doc(parts))
  return True

# ---------------------------------------------------------------- run
def minify(src, css):
  """Small, safe minifier for the two reader assets: CSS loses comments and spacing; JS loses
  whole-line comments, indentation and blank lines (no tokenising, so strings and regexes are untouched)."""
  if css:
    src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
    src = re.sub(r'\s+', ' ', src)
    src = re.sub(r'\s*([{}:;,>])\s*', r'\1', src).replace(';}', '}')
    return src.strip() + '\n'
  out = []
  for l in src.split('\n'):
    t = l.strip()
    if not t or t.startswith('//') or (t.startswith('/*') and t.endswith('*/')): continue
    out.append(t)
  return '\n'.join(out) + '\n'

def main():
  if not os.path.isdir(S): raise SystemExit('lesson_reader: missing site directory ' + S)
  os.makedirs(os.path.join(S, 'assets'), exist_ok=True)
  for f in ('reader.css', 'reader.js'):
    with open(os.path.join(HERE, f), encoding='utf-8') as i, open(os.path.join(S, 'assets', f), 'w', encoding='utf-8') as o:
      o.write(minify(i.read(), f.endswith('.css')))
  n_lesson = n_light = 0
  for it in ITEMS:
    for p in (os.path.join(S, 'lessons', it['slug'], 'index.html'), os.path.join(S, 'explore', it['slug'], 'index.html')):
      if os.path.exists(p) and transform_lesson(p, it): n_lesson += 1
  index_page(os.path.join(S, 'lessons', 'path', 'index.html'))
  catalogue_page(os.path.join(S, 'lessons', 'index.html'))
  for p in glob.glob(os.path.join(S, 'explore', '*', 'index.html')):
    if os.path.basename(os.path.dirname(p)) in BY: continue
    if light_page(p, drop_status=True): n_light += 1
  for pat in ('lessons/*/assessment/index.html', 'lessons/glossary/index.html', 'learn-by-example/*/index.html', 'learn-by-example/index.html', 'explore/index.html'):
    for p in glob.glob(os.path.join(S, pat)):
      if light_page(p): n_light += 1
  probs = [(it, content_problems(it)) for it in ITEMS]
  probs = [(it, p) for it, p in probs if p]
  done = sum(1 for it in ITEMS if it['kind'] != 'foundation') - len(probs)
  print(f'lesson_reader: fuller content for {done} of {sum(1 for it in ITEMS if it["kind"] != "foundation")} non-foundation lessons')
  for it, p in probs:
    print(f'::error title=lesson_reader content missing::Lesson {it["num"]} {it["slug"]}: {p}')
  print(f'lesson_reader: {len(MODS)} modules, {len(ITEMS)} curriculum lessons; reader layout on {n_lesson} pages, reader styling on {n_light} pages')

if __name__ == '__main__':
  main()
  missing = [it['slug'] for it in ITEMS if content_problems(it)]
  if missing:
    # pages are already written; a non-zero exit marks the (continue-on-error) step red so the gap is visible
    print(f'lesson_reader: FAIL - {len(missing)} lessons lack full reader content in {CONTENT_DIR}/', file=sys.stderr)
    sys.exit(1)
