"""يصنع عيّنة tests/sample التي يقرؤها tests/t_gs.js بدل الشبكة، من ملفّات المستودع نفسها (كلّها منشورة).
  python tests/make_sample.py        (من مجلّد البوت؛ يُعاد حين يتغيّر شكل state.json أو الأخبار)"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'tests' / 'sample'
OUT.mkdir(exist_ok=True)
s = json.loads((ROOT / 'state.json').read_text(encoding='utf-8'))
keep = ('cache', 'fail', 'adopted', 'pending', 'official', 'ref', 'basket', 'bulletin', 'started', 'last_run', 'gold')
t = {k: s[k] for k in keep if k in s}
t['days'] = {d: s['days'][d] for d in sorted(s['days'])[-8:]}
t['news'] = {'fail': {}}
t['radar'] = {k: s['radar'].get(k) for k in ('day', 'monthly_last')}
(OUT / 'state.json').write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding='utf-8', newline='\n')
rows = []
for f in sorted((ROOT / 'news').glob('*.jsonl'))[-3:]:
    rows += [json.loads(x) for x in f.read_text(encoding='utf-8').splitlines() if x.strip()]
hama = [r for r in rows if r.get('hama')][-40:]
rest = [r for r in rows if not r.get('hama')][-80:]
pick = sorted(hama + rest, key=lambda r: r['ts'])
for r in pick:
    r['text'] = r['text'][:300]
(OUT / 'news.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in pick), encoding='utf-8', newline='\n')
for f in sorted((ROOT / 'directory').glob('*.jsonl')):
    lines = f.read_text(encoding='utf-8').splitlines()[:6]
    if lines and f.stem not in ('cv', 'account'):          # بلا سير الأشخاص وحساباتهم: لا تلزم الفحوص
        (OUT / f'dir-{f.stem}.jsonl').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
print(len(pick), 'posts', ', '.join(f'{p.name} {p.stat().st_size}' for p in sorted(OUT.iterdir())))
