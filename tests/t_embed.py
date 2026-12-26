# -*- coding: utf-8 -*-
"""فحوص بصمات المعنى بلا شبكة: embed.py (الضغط، والإكمال اليوميّ، والحذف) وإضافتها إلى منشورات فيسبوك في tools/push_private.py.
  python tests/t_embed.py
"""
import json, shutil, sys, tempfile, time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / 'tools'))
import embed, push_private

fails = 0


def check(name, ok, extra=''):
    global fails
    print(('ok   ' if ok else 'FAIL ') + name + ('' if ok else f' {extra}'))
    fails += 0 if ok else 1


v = [0.5, -0.25, 0.0, 1.0]
p = embed.pack(v)
u = embed.unpack(p)
check('pack: largest value becomes ±127, signs kept, base64', u == [64, -32, 0, 127] and isinstance(p, str), u)
check('cosine survives the packing', abs(embed.cosine(v, u) - 1) < 1e-3)
check('doc text: source, title once, cut', embed.doc_text('سانا', 'عنوان الخبر', 'عنوان الخبر ونصّه') == 'سانا: عنوان الخبر ونصّه'
      and embed.doc_text('س', 'عنوان', 'نصّ') == 'س: عنوان — نصّ' and len(embed.doc_text('س', '', 'x' * 5000)) == embed.TEXT_CUT)

calls = []


def fake_post(url, body, key, timeout):
    calls.append(body)
    assert key == 'k' and url.endswith(':batchEmbedContents')
    return {'embeddings': [{'values': [float(len(r['content']['parts'][0]['text'])), 1.0, 0.0]} for r in body['requests']]}


out = embed.embed(['أ', 'بب'], 'k', post=fake_post)
check('embed: one request, document task, short vectors, order kept', len(calls) == 1 and calls[0]['requests'][0]['taskType'] == 'RETRIEVAL_DOCUMENT'
      and calls[0]['requests'][0]['outputDimensionality'] == embed.DIM and embed.unpack(out[1])[0] == 127, calls[0]['requests'][0])

tmp = Path(tempfile.mkdtemp())
try:
    now = time.time()
    day = lambda k: time.strftime('%Y-%m-%d', time.gmtime(now + 3 * 3600 - k * 86400))
    (tmp / 'news').mkdir()
    rows = [{'id': f'n{i}', 'name': 'سانا', 'title': f'خبر {i}', 'text': f'خبر {i} نصّ', 'ts': int(now)} for i in range(150)]
    (tmp / 'news' / f'{day(0)}.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
    (tmp / 'news' / f'{day(1)}.jsonl').write_text(json.dumps({'id': 'old1', 'name': 'س', 'title': '', 'text': 'أمس', 'ts': 1}) + '\n', encoding='utf-8')
    (tmp / 'emb').mkdir()
    (tmp / 'emb' / '2000-01-01.jsonl').write_text('{"id": "x", "v": "AA=="}\n', encoding='utf-8')
    calls.clear()
    log = embed.fill_news(tmp, 'k', now, post=fake_post)
    have = [json.loads(l)['id'] for l in (tmp / 'emb' / f'{day(0)}.jsonl').read_text(encoding='utf-8').splitlines()]
    check('fill: every post of today embedded in batches of 100, yesterday too', log == '151 new' and len(have) == 150 and len(calls) == 3
          and (tmp / 'emb' / f'{day(1)}.jsonl').exists(), log)
    check('fill: files older than the kept days are removed', not (tmp / 'emb' / '2000-01-01.jsonl').exists())
    calls.clear()
    check('fill: a second run embeds nothing again', embed.fill_news(tmp, 'k', now, post=fake_post) == '0 new' and not calls)
    with (tmp / 'news' / f'{day(0)}.jsonl').open('a', encoding='utf-8') as f:
        f.write(json.dumps({'id': 'n-new', 'name': 'س', 'title': '', 'text': 'جديد', 'ts': int(now)}) + '\n')

    def broken(url, body, key, timeout):
        raise RuntimeError('HTTP 429: EmbedContentRequestsPerDay')
    log = embed.fill_news(tmp, 'k', now, post=broken)
    check('fill: a refused request stops quietly and leaves the post for the next run', 'stopped' in log and 'PerDay' in log
          and 'n-new' not in (tmp / 'emb' / f'{day(0)}.jsonl').read_text(encoding='utf-8'), log)
    check('fill: the limit per run is kept', embed.fill_news(tmp, 'k', now, limit=0, post=fake_post) == '0 new')

    # منشورات فيسبوك: بصمةٌ لما في آخر عشرة أيّام، والمحسوب يُحفظ ولا يُعاد
    D0, D30, more = day(0), day(30), ' كلمةٌ في منشورٍ طويلٍ بما يكفي ليستحقّ بصمة' * 2
    days = {D0: [{'id': 'f1', 'n': 'صفحة', 't': 'نصّ أوّل' + more, 'ts': int(now)}, {'id': 'f2', 'n': 'صفحة', 't': 'نصّ ثانٍ' + more, 'ts': int(now) - 3600},
                 {'id': 'f0', 'n': 'صفحة', 't': 'صباح الخير', 'ts': int(now)}],
            D30: [{'id': 'f3', 'n': 'صفحة', 't': 'قديم' + more, 'ts': int(now) - 30 * 86400}]}
    seen = []
    fn = lambda texts: (seen.extend(texts), ['QUJD'] * len(texts))[1]
    cache = tmp / 'social_emb.json'
    m = push_private.add_vectors(days, now, embed_fn=fn, cache_path=cache)
    check('social: recent posts get a vector, old and very short ones none', days[D0][0].get('e') == 'QUJD' and days[D0][1].get('e') == 'QUJD'
          and 'e' not in days[D0][2] and 'e' not in days[D30][0] and len(seen) == 2 and '2' in m, (m, seen))
    seen.clear()
    for r in days[D0]:
        r.pop('e', None)
    push_private.add_vectors(days, now, embed_fn=fn, cache_path=cache)
    check('social: computed vectors come from the cache, not again from the model', not seen and days[D0][0].get('e') == 'QUJD')
    days2 = {D0: [{'id': 'f9', 'n': 'ص', 't': 'جديد' + more, 'ts': int(now)}]}

    def fail(texts):
        raise RuntimeError('quota')
    m = push_private.add_vectors(days2, now, embed_fn=fail, cache_path=cache)
    check('social: a failing model leaves the posts without a vector and says why', 'e' not in days2[D0][0] and 'توقّفت' in m, m)
    check('social: the cache drops posts no longer in the archive', set(json.loads(cache.read_text(encoding='utf-8'))) - {'_usage'} <= {'f9'}, cache.read_text(encoding='utf-8'))
    # الحصّة اليوميّة: لا يُتجاوز ما بقي منها
    (tmp / 'emb' / 'usage.json').write_text(json.dumps({'day': embed.pacific_day(now), 'n': embed.DAY_CAP}), encoding='utf-8')
    calls.clear()
    check('cap: once the daily share for news is spent nothing more is asked', embed.fill_news(tmp, 'k', now, post=fake_post).startswith('0 new') and not calls)
    (tmp / 'emb' / 'usage.json').write_text(json.dumps({'day': '2000-01-01', 'n': 999}), encoding='utf-8')
    check('cap: a new quota day starts again from zero', embed.fill_news(tmp, 'k', now, post=fake_post).startswith('1 new'))
    days3 = {D0: [{'id': f'g{i}', 'n': 'ص', 't': 'نصّ' + more, 'ts': int(now) - i} for i in range(5)]}
    days3[D0].append({'id': 'gh', 'n': 'محافظة حماة', 't': 'خبر' + more, 'ts': int(now) - 9000})
    c3 = tmp / 'c3.json'
    c3.write_text(json.dumps({'_usage': {'day': embed.pacific_day(now), 'n': push_private.EMB_DAY_CAP - 2}}), encoding='utf-8')
    seen.clear()
    push_private.add_vectors(days3, now, embed_fn=fn, cache_path=c3)
    check('cap: Facebook posts stop at the daily share too (Hama first, then the newest)', len(seen) == 2 and days3[D0][5].get('e') and days3[D0][0].get('e') and 'e' not in days3[D0][1]
          and json.loads(c3.read_text(encoding='utf-8'))['_usage']['n'] == push_private.EMB_DAY_CAP, seen)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print('\nFAILED: %d' % fails if fails else '\nALL PASSED')
sys.exit(1 if fails else 0)
