#!/usr/bin/env python3
"""Final site pass: all-time visit counter on every public HTML page, plus SEO gap fixes.

Runs after scripts/seo.py in the Pages build, including incremental builds that
start from the previous artifact, so it is idempotent.

Counter: same Abacus key as the homepage (sol.college/homepage), counted once per
browser session (sessionStorage 'sc-visits-counted'). Pages that already carry the
counter markup (the homepage, with its inline script) are left as they are.
The pass never calls the counter service.
"""
from __future__ import annotations
import html, json, os, re, sys

SITE = 'https://sol.college'
JS_REL = 'assets/sc-visits.js'
JS = """/* Sol.College all-time visit counter. Same count as the homepage: Abacus key sol.college/homepage.
   Counted once per browser session (sessionStorage 'sc-visits-counted'): first page in a session uses hit, later pages use get. */
(function () {
  var counted = 'sc-visits-counted';
  var base = 'https://abacus.jasoncameron.dev/';
  var key = 'sol.college/homepage';
  function ensure() {
    var box = document.getElementById('sc-visits');
    if (box && document.getElementById('sc-visits-n')) return box;
    if (!document.body || box) return null;
    box = document.createElement('p');
    box.id = 'sc-visits';
    box.className = 'visits';
    box.hidden = true;
    box.setAttribute('style', STYLE);
    var n = document.createElement('span');
    n.id = 'sc-visits-n';
    box.appendChild(n);
    box.appendChild(document.createTextNode(' visits'));
    var feet = document.getElementsByTagName('footer');
    if (feet.length) feet[feet.length - 1].appendChild(box); else document.body.appendChild(box);
    return box;
  }
  var STYLE = 'font-size:.8rem;line-height:1.4;opacity:.8;margin:.75rem auto;padding:0 16px;max-width:100%;overflow-wrap:anywhere;text-align:center';
  var started = false;
  function run() {
    if (started) return;
    var box = ensure();
    var num = document.getElementById('sc-visits-n');
    if (!box || !num) return;
    started = true;
    var already = false;
    try { already = !!sessionStorage.getItem(counted); } catch (e) {}
    fetch(base + (already ? 'get/' : 'hit/') + key).then(function (r) {
      if (!r.ok) throw new Error('bad');
      return r.json();
    }).then(function (d) {
      var n = d && Number(d.value);
      if (!isFinite(n) || n < 0) throw new Error('bad');
      try { sessionStorage.setItem(counted, '1'); } catch (e) {}
      num.textContent = n.toLocaleString('en-GB');
      box.hidden = false;
    }).catch(function () {});
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run); else run();
  // Client-rendered apps can replace the document after load; put the counter back without counting again.
  window.addEventListener('load', function () {
    run();
    setTimeout(function () {
      if (!document.getElementById('sc-visits')) { started = false; run(); }
    }, 1500);
  });
})();
"""
MARK = ('<p id="sc-visits" class="visits" hidden style="font-size:.8rem;line-height:1.4;opacity:.8;'
        'margin:.75rem auto;padding:0 16px;max-width:100%;overflow-wrap:anywhere;text-align:center">'
        '<span id="sc-visits-n"></span> visits</p>')
SCRIPT = '<script src="/assets/sc-visits.js" defer></script>'
FAVICON = ('<link rel="icon" href="/favicon.ico" sizes="48x48"><link rel="icon" href="/favicon.svg" type="image/svg+xml">'
           '<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png">'
           '<link rel="icon" type="image/png" sizes="16x16" href="/favicon-16x16.png">'
           '<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">')

META_RE = re.compile(r'<meta\b[^>]*>', re.I)
LINK_RE = re.compile(r'<link\b[^>]*>', re.I)
TITLE_RE = re.compile(r'<title\b[^>]*>(.*?)</title>', re.S | re.I)


def attr(tag, name):
    m = re.search(r'\b' + name + r'\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\'>]+))', tag, re.I)
    if not m:
        return None
    return next(g for g in m.groups() if g is not None)


def meta_key(tag):
    return (attr(tag, 'property') or attr(tag, 'name') or '').lower()


def find_meta(head, key):
    for m in META_RE.finditer(head):
        if meta_key(m.group(0)) == key:
            return m
    return None


def set_meta(head, key, kind, value):
    """Set content of meta property/name=key, or insert it before </head>."""
    m = find_meta(head, key)
    v = html.escape(value, quote=True)
    if m:
        tag = m.group(0)
        if attr(tag, 'content') is None:
            new = tag[:-1].rstrip('/') + f' content="{v}">'
        else:
            new = re.sub(r'\bcontent\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s"\'>]+)', lambda _: f'content="{v}"', tag, count=1, flags=re.I)
        return head[:m.start()] + new + head[m.end():]
    return insert_head(head, f'<meta {kind}="{key}" content="{v}">')


def insert_head(head, snippet):
    i = head.lower().rfind('</head>')
    if i < 0:
        return head
    return head[:i] + snippet + head[i:]


def url_path(site, fp):
    rel = os.path.relpath(fp, site).replace(os.sep, '/')
    if rel == 'index.html':
        return '/'
    if rel.endswith('/index.html'):
        return '/' + rel[:-len('index.html')]
    return '/' + rel


def page_desc(head, title):
    m = find_meta(head, 'description')
    d = attr(m.group(0), 'content') if m else None
    if d and d.strip():
        return html.unescape(d).strip()
    base = html.unescape(title).strip()
    if 'sol.college' in base.lower():
        return base
    return (base + ' on Sol.College.') if base else 'Sol.College'


def fix_seo(text, path, site, stats):
    low = text.lower()
    hi = low.find('</head>')
    if hi < 0 or '<title' not in low:
        return text
    head, rest = text[:hi + 7], text[hi + 7:]
    orig = head
    dapps = path.startswith('/dapps/')

    tm = TITLE_RE.search(head)
    title = tm.group(1).strip()
    if 'sol.college' not in html.unescape(title).lower():
        title = (title + ' | Sol.College') if title else 'Sol.College'
        head = head[:tm.start(1)] + title + head[tm.end(1):]
        stats['titles_branded'] += 1
    plain_title = html.unescape(title)

    # Share titles that belong to a different page.
    if True:
        for key, kind in (('og:title', 'property'), ('twitter:title', 'name')):
            m = find_meta(head, key)
            if m is None or html.unescape(attr(m.group(0), 'content') or '').strip() != plain_title:
                head = set_meta(head, key, kind, plain_title)
                stats['share_titles_fixed'] += 1
    if find_meta(head, 'description') is None:
        head = set_meta(head, 'description', 'name', page_desc(head, title))
        stats['description_added'] += 1
    desc = page_desc(head, title)
    for key, kind in (('og:description', 'property'), ('twitter:description', 'name')):
        m = find_meta(head, key)
        if m is None:
            head = set_meta(head, key, kind, desc)
            stats['share_desc_added'] += 1
        elif not dapps and key == 'og:description':
            dm = find_meta(head, 'description')
            if dm and html.unescape(attr(m.group(0), 'content') or '').strip() != html.unescape(attr(dm.group(0), 'content') or '').strip():
                head = set_meta(head, key, kind, desc)
                stats['share_desc_fixed'] += 1
    if not dapps:
        m = find_meta(head, 'twitter:description')
        om = find_meta(head, 'og:description')
        if m and om and (attr(m.group(0), 'content') or '') != (attr(om.group(0), 'content') or ''):
            head = set_meta(head, 'twitter:description', 'name', html.unescape(attr(om.group(0), 'content') or ''))

    canon = None
    for m in LINK_RE.finditer(head):
        if 'canonical' in (attr(m.group(0), 'rel') or '').lower().split():
            canon = attr(m.group(0), 'href')
            break
    self_url = SITE + path
    if canon is None:
        head = insert_head(head, f'<link rel="canonical" href="{self_url}">')
        canon = self_url
        stats['canonical_added'] += 1
    url = canon if canon.startswith(SITE) else self_url
    m = find_meta(head, 'og:url')
    if m is None:
        head = set_meta(head, 'og:url', 'property', url)
        stats['og_added'] += 1
    elif not (attr(m.group(0), 'href') or attr(m.group(0), 'content') or '').startswith(SITE):
        head = set_meta(head, 'og:url', 'property', url)
        stats['og_url_fixed'] += 1
    if find_meta(head, 'og:site_name') is None:
        head = set_meta(head, 'og:site_name', 'property', 'Sol.College')
        stats['og_added'] += 1
    if find_meta(head, 'og:type') is None:
        head = set_meta(head, 'og:type', 'property', 'website')
    m = find_meta(head, 'og:image')
    img = (attr(m.group(0), 'content') or '') if m else ''
    img_path = img.replace(SITE, '') if img.startswith(SITE) else img
    img_ok = img.startswith(SITE) and os.path.isfile(os.path.join(site, img_path.lstrip('/').split('?')[0]))
    if not img_ok:
        head = set_meta(head, 'og:image', 'property', SITE + '/og.png')
        head = set_meta(head, 'og:image:width', 'property', '1200')
        head = set_meta(head, 'og:image:height', 'property', '630')
        stats['og_image_fixed'] += 1
    m = find_meta(head, 'twitter:card')
    if m is None or (attr(m.group(0), 'content') or '') != 'summary_large_image':
        head = set_meta(head, 'twitter:card', 'name', 'summary_large_image')
        stats['twitter_fixed'] += 1
    m = find_meta(head, 'twitter:image')
    timg = (attr(m.group(0), 'content') or '') if m else ''
    if not timg.startswith(SITE) or not os.path.isfile(os.path.join(site, timg.replace(SITE, '').lstrip('/').split('?')[0])):
        om = find_meta(head, 'og:image')
        head = set_meta(head, 'twitter:image', 'name', attr(om.group(0), 'content') if om else SITE + '/og.png')
        stats['twitter_fixed'] += 1

    # Favicon: add the site icons when the page has none, or when its icon files are missing.
    icons = [m.group(0) for m in LINK_RE.finditer(head) if 'icon' in (attr(m.group(0), 'rel') or '').lower()]
    need = not icons
    if icons and '/favicon.ico' not in head:
        base_dir = os.path.dirname(path)
        for tag in icons:
            href = attr(tag, 'href') or ''
            if not href or href.startswith('data:'):
                continue
            if href.startswith('http'):
                if not href.startswith(SITE):
                    continue
                fp = os.path.join(site, href[len(SITE):].lstrip('/').split('?')[0])
            elif href.startswith('/'):
                fp = os.path.join(site, href.lstrip('/').split('?')[0])
            else:
                fp = os.path.normpath(os.path.join(site, base_dir.lstrip('/'), href.split('?')[0]))
            if not os.path.isfile(fp):
                need = True
    if need and '/favicon.ico' not in ''.join(icons):
        head = insert_head(head, FAVICON)
        stats['favicon_added'] += 1

    if 'application/ld+json' not in head.lower() and 'application/ld+json' not in rest.lower():
        robots = find_meta(head, 'robots')
        ld = {'@context': 'https://schema.org', '@type': 'WebPage', 'url': url,
              'name': re.sub(r'\s*\|\s*Sol\.College\s*$', '', plain_title) or 'Sol.College',
              'description': desc, 'isPartOf': {'@type': 'WebSite', 'name': 'Sol.College', 'url': SITE + '/'},
              'inLanguage': 'en-GB'}
        head = insert_head(head, '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace('</', '<\\/') + '</script>')
        stats['jsonld_added'] += 1
    if head != orig:
        stats['seo_pages_changed'] += 1
    return head + rest


def add_counter(text, stats):
    if 'id="sc-visits"' in text or 'id=sc-visits' in text or '/assets/sc-visits.js' in text:
        stats['counter_present'] += 1
        return text
    low = text.lower()
    i = low.rfind('</body>')
    if i < 0:
        stats['no_body'].append(None)
        return text
    j = low.rfind('</footer>', 0, i)
    if j >= 0:
        text = text[:j] + MARK + text[j:]
    else:
        text = text[:i] + MARK + text[i:]
    i = text.lower().rfind('</body>')
    text = text[:i] + SCRIPT + text[i:]
    stats['counter_added'] += 1
    return text


def fix_links(text, stats):
    n = len(re.findall(r'href=(["\']?)/events/archive-', text))
    if n:
        text = re.sub(r'href=(["\']?)/events/archive-', r'href=\1/events/archive/', text)
        stats['archive_links_fixed'] += n
    return text


def apply(site):
    os.makedirs(os.path.join(site, 'assets'), exist_ok=True)
    with open(os.path.join(site, JS_REL), 'w', encoding='utf-8') as f:
        f.write(JS)
    stats = {'html': 0, 'counter_added': 0, 'counter_present': 0, 'titles_branded': 0, 'share_titles_fixed': 0,
             'share_desc_added': 0, 'description_added': 0, 'share_desc_fixed': 0, 'canonical_added': 0, 'og_added': 0, 'og_url_fixed': 0,
             'og_image_fixed': 0, 'twitter_fixed': 0, 'favicon_added': 0, 'jsonld_added': 0, 'seo_pages_changed': 0,
             'archive_links_fixed': 0, 'no_body': []}
    for d, _, fs in os.walk(site):
        for fn in fs:
            if not fn.endswith('.html'):
                continue
            fp = os.path.join(d, fn)
            stats['html'] += 1
            raw = open(fp, 'rb').read()
            try:
                text = raw.decode('utf-8')
                enc = 'utf-8'
            except UnicodeDecodeError:
                text = raw.decode('utf-8', 'surrogateescape')
                enc = 'surrogateescape'
            path = url_path(site, fp)
            new = fix_links(text, stats)
            new = fix_seo(new, path, site, stats)
            before = len(stats['no_body'])
            new = add_counter(new, stats)
            if len(stats['no_body']) > before:
                stats['no_body'][-1] = path
            if new != text:
                open(fp, 'wb').write(new.encode('utf-8', enc))
    print('counter_seo: ' + ' '.join(f'{k}={v if k != "no_body" else len(v)}' for k, v in stats.items()))
    if stats['no_body']:
        print('counter_seo no </body>:', stats['no_body'][:20])


if __name__ == '__main__':
    apply(sys.argv[1] if len(sys.argv) > 1 else 'site')
