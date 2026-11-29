"""Fill or verify the code excerpts in dapps/lessons/reader/<slug>.json from the forks at their pinned commits.
Usage: python3 scripts/reader_snippets.py SRC_DIR [--check] [slug ...]
SRC_DIR/<slug> must be a checkout of live.json's fork at live.json's commit. Each walk item names path, a, b;
--fill (default) writes the exact lines a..b into "code"; --check fails if any stored excerpt differs from the fork.
"""
import json, os, subprocess, sys, glob
args = [a for a in sys.argv[1:] if not a.startswith('--')]
check = '--check' in sys.argv
src, only = args[0], set(args[1:])
LV = {x['slug']: x for x in json.load(open('dapps/live.json'))}
bad = 0
for f in sorted(glob.glob('dapps/lessons/reader/*.json')):
  slug = os.path.basename(f)[:-5]
  if only and slug not in only: continue
  d = json.load(open(f)); repo = os.path.join(src, slug)
  head = subprocess.run(['git', '-C', repo, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
  if head != LV.get(slug, {}).get('commit'):
    print(f'{slug}: checkout {head[:7]} is not live.json commit'); bad += 1; continue
  for w in d.get('walk', []):
    p = os.path.join(repo, w['path'])
    if not os.path.exists(p): print(f'{slug}: no file {w["path"]}'); bad += 1; continue
    lines = open(p, encoding='utf-8').read().split('\n')
    a, b = int(w['a']), int(w['b'])
    if not (1 <= a <= b <= len(lines)): print(f'{slug}: {w["path"]} L{a}-{b} out of range ({len(lines)})'); bad += 1; continue
    code = '\n'.join(l.rstrip() for l in lines[a - 1:b])
    if check:
      if w.get('code') != code: print(f'{slug}: {w["path"]} L{a}-{b} differs from the fork'); bad += 1
    else: w['code'] = code
  if not check:
    with open(f, 'w') as o: json.dump(d, o, indent=1, ensure_ascii=False); o.write('\n')
print('reader_snippets:', 'FAIL' if bad else 'ok', bad)
sys.exit(1 if bad else 0)
