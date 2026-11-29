/* Sol.College lesson reader: copy buttons, code highlighting, contents scroll-spy and device-local progress. */
(function () {
  var DONE = 'sc-reader-done', LAST = 'sc-reader-last';
  function load(k) { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } }
  function save(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
  function $$(s, r) { return [].slice.call((r || document).querySelectorAll(s)); }
  function ready(fn) { if (document.readyState !== 'loading') fn(); else document.addEventListener('DOMContentLoaded', fn); }

  /* ---------- highlighting (small, dependency-free; Rust / TypeScript / shell) ---------- */
  var KW = {
    rs: 'as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move mut pub ref return self Self static struct super trait true type unsafe use where while',
    ts: 'as async await break case catch class const continue default delete do else export extends false finally for from function if import in instanceof let new null of return static super switch this throw true try typeof undefined var void while yield interface type implements readonly',
    sh: 'if then else fi for do done case esac function export cd echo sudo npm npx yarn pnpm anchor solana cargo git curl'
  };
  var SETS = {};
  Object.keys(KW).forEach(function (k) { SETS[k] = {}; KW[k].split(' ').forEach(function (w) { SETS[k][w] = 1; }); });
  function esc(s) { return s.replace(/[&<>]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]; }); }
  var RX = /(\/\/.*$|#!?\[[^\]]*\]|\/\*.*?\*\/|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)'|`(?:[^`\\]|\\.)*`|\b\d[\d_]*(?:\.\d+)?(?:u8|u16|u32|u64|u128|i64|f64|n)?\b|[A-Za-z_][A-Za-z0-9_]*!?)/g;
  function hl(line, lang) {
    var set = SETS[lang] || SETS.rs, out = '', last = 0, m;
    if (lang === 'sh' && /^\s*#/.test(line)) return '<span class="tk-c">' + esc(line) + '</span>';
    RX.lastIndex = 0;
    while ((m = RX.exec(line))) {
      var t = m[0], cls = '';
      out += esc(line.slice(last, m.index)); last = m.index + t.length;
      if (t.slice(0, 2) === '//' || t.slice(0, 2) === '/*') cls = 'tk-c';
      else if (t[0] === '#' && lang === 'rs') cls = 'tk-a';
      else if (t[0] === '"' || t[0] === "'" || t[0] === '`') cls = 'tk-s';
      else if (/^\d/.test(t)) cls = 'tk-n';
      else if (t[t.length - 1] === '!') cls = 'tk-m';
      else if (set[t]) cls = 'tk-k';
      else if (/^[A-Z]/.test(t)) cls = 'tk-t';
      else if (line.charAt(last) === '(') cls = 'tk-f';
      out += cls ? '<span class="' + cls + '">' + esc(t) + '</span>' : esc(t);
    }
    return out + esc(line.slice(last));
  }
  function langOf(name) {
    name = (name || '').toLowerCase();
    if (/\.rs\b/.test(name)) return 'rs';
    if (/\.(ts|tsx|js|jsx|mjs|cjs)\b/.test(name)) return 'ts';
    if (/\.(sh|bash)\b|shell|bash/.test(name)) return 'sh';
    return '';
  }
  function highlight() {
    $$('figure.excerpt').forEach(function (fig) {
      var cap = fig.querySelector('figcaption'), lang = langOf(cap ? cap.textContent : '');
      if (!lang) return;
      $$('.ln', fig).forEach(function (ln) { if (!ln.dataset.hl) { ln.innerHTML = hl(ln.textContent, lang); ln.dataset.hl = 1; } });
    });
    $$('pre > code[class*="language-"], pre[data-lang]').forEach(function (el) {
      var lang = langOf('.' + ((el.className.match(/language-(\w+)/) || [])[1] || el.getAttribute('data-lang') || ''));
      if (!lang || el.dataset.hl) return;
      el.innerHTML = el.textContent.split('\n').map(function (l) { return hl(l, lang); }).join('\n'); el.dataset.hl = 1;
    });
  }

  /* ---------- copy buttons ---------- */
  function copyText(text, btn) {
    function done() { btn.textContent = 'Copied'; btn.classList.add('is-done'); setTimeout(function () { btn.textContent = 'Copy'; btn.classList.remove('is-done'); }, 1600); }
    if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(done, function () {});
    else { var ta = document.createElement('textarea'); ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0'; document.body.appendChild(ta); ta.select(); try { document.execCommand('copy'); done(); } catch (e) {} ta.remove(); }
  }
  function addCopy() {
    $$('main pre').forEach(function (pre) {
      if (pre.dataset.rdCopy || pre.closest('.rd-lab')) return;
      pre.dataset.rdCopy = 1;
      var host = pre.closest('figure.excerpt') || pre;
      if (host === pre) {
        if (pre.parentNode.classList && pre.parentNode.classList.contains('rd-code')) host = pre.parentNode;
        else { var w = document.createElement('div'); w.className = 'rd-code'; pre.parentNode.insertBefore(w, pre); w.appendChild(pre); host = w; }
      } else { host.style.position = 'relative'; }
      if (host.querySelector(':scope > .rd-copy')) return;
      var b = document.createElement('button'); b.type = 'button'; b.className = 'rd-copy'; b.textContent = 'Copy';
      b.setAttribute('aria-label', 'Copy code');
      b.addEventListener('click', function () {
        var lines = pre.querySelectorAll('.ln');
        var t;
        if (lines.length) t = [].map.call(lines, function (l) { return l.textContent; }).join('\n');
        else { var c = pre.cloneNode(true); [].forEach.call(c.querySelectorAll('button'), function (x) { x.remove(); }); t = c.textContent; }
        copyText(t, b);
      });
      host.appendChild(b);
    });
  }

  /* ---------- contents: scroll-spy + reading progress ---------- */
  function toc() {
    var links = $$('.rd-toc a[href^="#"]'); var bar = document.querySelector('[data-rd-prog] span');
    var main = document.querySelector('.lesson-main');
    if (!main) return;
    var map = {};
    links.forEach(function (a) { var el = document.getElementById(a.getAttribute('href').slice(1)); if (el) map[el.id] = a; });
    var heads = Object.keys(map).map(function (id) { return document.getElementById(id); });
    var tick = false;
    function onScroll() {
      if (tick) return; tick = true;
      requestAnimationFrame(function () {
        tick = false;
        var y = 120, cur = null;
        heads.forEach(function (h) { if (h.getBoundingClientRect().top < y) cur = h; });
        links.forEach(function (a) { a.classList.remove('is-active'); a.removeAttribute('aria-current'); });
        if (cur && map[cur.id]) { map[cur.id].classList.add('is-active'); map[cur.id].setAttribute('aria-current', 'true'); }
        if (bar) {
          var r = main.getBoundingClientRect(), h = main.offsetHeight - window.innerHeight;
          bar.style.width = (h > 0 ? Math.min(1, Math.max(0, -r.top / h)) * 100 : 0) + '%';
        }
      });
    }
    document.addEventListener('scroll', onScroll, { passive: true }); onScroll();
    $$('.rd-toc-m a').forEach(function (a) { a.addEventListener('click', function () { var d = a.closest('details'); if (d) d.open = false; }); });
  }

  /* ---------- progress ---------- */
  function lessonPage() {
    var slug = document.body.getAttribute('data-rd-slug');
    if (!slug) return;
    var h1 = document.querySelector('.rd-head h1');
    save(LAST, { slug: slug, href: location.pathname, title: h1 ? h1.textContent.trim() : slug, at: Date.now() });
    var done = load(DONE) || {};
    $$('[data-rd-done]').forEach(function (b) {
      var label = b.textContent;
      function paint() { var on = !!done[slug]; b.setAttribute('aria-pressed', on ? 'true' : 'false'); b.textContent = on ? 'Completed' : label; }
      paint();
      b.addEventListener('click', function () {
        done = load(DONE) || {};
        if (done[slug]) delete done[slug]; else done[slug] = Date.now();
        save(DONE, done); paint();
      });
    });
  }
  function indexPage() {
    var data = document.getElementById('rd-course');
    if (!data) return;
    var course; try { course = JSON.parse(data.textContent); } catch (e) { return; }
    var done = load(DONE) || {}, last = load(LAST), total = 0, n = 0, all = [];
    course.modules.forEach(function (m) {
      var c = 0;
      m.items.forEach(function (it) { all.push(it); total++; if (done[it[0]]) { c++; n++; } });
      $$('[data-rd-module="' + m.id + '"]').forEach(function (el) {
        var cnt = el.querySelector('[data-rd-count]'); if (cnt) cnt.textContent = c;
        var bar = el.querySelector('.rd-bar'); if (bar) { bar.setAttribute('aria-valuenow', c); var s = bar.querySelector('span'); if (s) s.style.width = (m.items.length ? c / m.items.length * 100 : 0) + '%'; }
        if (bar && !bar.getAttribute('role')) { var s2 = bar.querySelector('span'); if (s2) s2.style.width = (m.items.length ? c / m.items.length * 100 : 0) + '%'; }
      });
    });
    $$('[data-rd-item]').forEach(function (li) { if (done[li.getAttribute('data-rd-item')]) { li.classList.add('is-done'); var a = li.querySelector('a'); if (a) a.setAttribute('aria-label', a.textContent.trim() + ' (completed)'); } });
    $$('[data-rd-total]').forEach(function (el) { el.textContent = n; });
    var ob = document.querySelector('.rd-overall .rd-bar');
    if (ob) { ob.setAttribute('aria-valuenow', n); ob.querySelector('span').style.width = (total ? n / total * 100 : 0) + '%'; }
    var target = null;
    if (last && last.slug && !done[last.slug]) target = all.filter(function (it) { return it[0] === last.slug; })[0];
    if (!target && last && last.slug) {
      var at = -1; all.forEach(function (it, i) { if (it[0] === last.slug) at = i; });
      if (at >= 0) target = all.slice(at + 1).filter(function (it) { return !done[it[0]]; })[0];
    }
    if (!target && n) target = all.filter(function (it) { return !done[it[0]]; })[0];
    if (target) $$('[data-rd-continue]').forEach(function (a) { a.href = target[3]; a.textContent = 'Continue: Lesson ' + target[1] + ' ' + target[2]; });
  }

  ready(function () {
    try { highlight(); } catch (e) {}
    addCopy(); toc(); lessonPage(); indexPage();
  });
})();
