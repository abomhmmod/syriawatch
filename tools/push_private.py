# -*- coding: utf-8 -*-
"""يرفع البيانات الخاصّة إلى مجلّد البوت في Google Drive (عبر مستقبِل السؤال والجواب نفسه)، ولا يمرّ شيءٌ منها بالمستودع:
  - أرشيف منشورات فيسبوك وX التي يحفظها SocialWatch في archive/  ← ملفٌّ لكلّ يوم  social-YYYY-MM-DD.jsonl
    (مع بصمة معنًى لمنشورات آخر عشرة أيّام، حقل e، إن كان GEMINI_API_KEY في بيئة الحاسوب؛ انظر embed.py)
  - مداخل دليل الحيّ local/hay.jsonl (يبنيها tools/build_hay.py)      ← hay.jsonl
يُرفع ما تغيّر فقط (ببصمة كلّ ملفّ)، كلّ ملفٍّ في طلبٍ وحده والأحدث أوّلًا، ومرّةً في الساعة على الأكثر إلّا مع --force.
وإن لم يتمّ الرفع ستّ ساعاتٍ متتالية أخبر صاحب البوت مرّةً، ومرّةً حين يعود (الرمز ورقم المحادثة في secrets/).

الإعداد في local/push.json (خارج المستودع): {"url": "عنوان تطبيق الويب", "key": "مفتاح الرفع"}. المفتاح يولَّد هنا أوّل مرّة،
ويسجّله المستقبِل عند أوّل رفع ثمّ لا يقبل غيره.

  python tools/push_private.py            رفعٌ عاديّ
  python tools/push_private.py --force    الآن ولو لم تمضِ ساعة
  python tools/push_private.py --dry DIR  يكتب الملفّات في DIR بدل رفعها (للتجربة)
"""
import hashlib, json, os, re, secrets, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
LOCAL, ARCHIVE = BASE / 'local', BASE / 'archive'
TZ = timezone(timedelta(hours=3))
KEEP_DAYS, TEXT_MAX = 45, 1500
TIMEOUT, RUN_MAX = 360, 780   # مهلة الطلب (ثانية)، وبعد RUN_MAX لا يبدأ رفع ملفٍّ جديد (حدّ المهمّة 20 دقيقة)
TELL_AFTER = 6                # محاولاتٌ ساعيّة متتالية لم يتمّ فيها الرفع، يُخبر بعدها صاحب البوت مرّةً
EMB_DAYS, EMB_MAX, EMB_DAY_CAP = 10, 600, 900   # 900: من حصّة التضمين المجّانيّة اليوميّة (1000 لمشروع مفتاح الحاسوب)
#      # بصمات المعنى لآخر عشرة أيّام (ما يقرؤه مستقبِل الأسئلة)، و600 جديدٍ في الرفع على الأكثر (نحو ستّ دقائق)
EMB_SHORT = 60                                  # منشورٌ أقصر منه لا بصمة له: تجده الكلمات، والحصّة دون عدد المنشورات
NET = {'facebook': 'فيسبوك', 'x': 'X', 'instagram': 'إنستغرام', 'reddit': 'ريديت'}


def load(path, default):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def note(msg):
    """يُطبع ويُكتب في local/push.log (آخر 200 سطر): الرفع يجري في الخلفيّة بلا نافذة."""
    print(msg)
    try:
        log = LOCAL / 'push.log'
        old = log.read_text(encoding='utf-8').splitlines()[-200:] if log.exists() else []
        log.write_text('\n'.join(old + [f'{datetime.now(TZ):%Y-%m-%d %H:%M} {msg}']) + '\n', encoding='utf-8')
    except OSError:
        pass


def flat(v):
    """نصّ منشورٍ مشارَك أو مقتبَس: قائمة [الاسم، المعرّف، النصّ] أو نصّ."""
    if isinstance(v, (list, tuple)):
        return ' — '.join(str(x) for x in v if x and not str(x).startswith('http'))
    return str(v or '')


def compact(r):
    """سطرٌ صغير للبحث: المعرّف، الصفحة، الشبكة، النصّ (مع ما شاركه أو اقتبسه)، الرابط، الوقت."""
    text = '\n'.join(x for x in (r.get('title') or '', r.get('t') or '') if x).strip()
    for label, key in (('يشارك', 'shared'), ('يقتبس', 'quote')):
        if r.get(key):
            text += f'\n[{label}: {flat(r[key])}]'
    ts = r.get('pt') if isinstance(r.get('pt'), (int, float)) and r['pt'] > 1e9 else r.get('ts')
    if not text or len(text) < 15 or not isinstance(ts, (int, float)):
        return None
    return {'id': r.get('id'), 'n': r.get('n') or '', 'k': NET.get(r.get('k'), r.get('k') or ''), 't': text[:TEXT_MAX],
            'u': r.get('u') or '', 'ts': int(ts)}


def worth(r):
    """رتبة المنشور في البصمات (الأصغر أوّلًا)، أو None لما لا يستحقّها: المنشورات أكثر من الحصّة اليوميّة، فيتقدّم ما يُسأل عنه."""
    t = r['t'].strip()
    if len(t) < EMB_SHORT:
        return None
    return 0 if re.search('حماة|حماه', r['n'] + ' ' + t) else 1 if len(t) >= 140 else 2


def day_before(now, n):
    """اليوم الذي قبل n يومًا (نصًّا). الحدود بالأيّام لا بالساعات: حدٌّ يتحرّك مع الساعة يغيّر ملفّ يومه القديم فيُعاد رفعه كلّ ساعة."""
    return (datetime.fromtimestamp(now, TZ) - timedelta(days=n)).strftime('%Y-%m-%d')


def add_vectors(days, now=None, embed_fn=None, cache_path=None, limit=EMB_MAX):
    """بصمة معنًى (حقل e) لكلّ منشورٍ من آخر EMB_DAYS يومًا، يحسبها embed.py بمفتاح Gemini الذي في بيئة الحاسوب. المحسوب
    يُحفظ في local/social_emb.json فلا يُعاد، وlimit منشورًا جديدًا في الرفع على الأكثر (بترتيب worth ثمّ الأحدث)؛ والباقي في الرفع التالي.
    بلا مفتاح أو عند التعذّر تُرفع المنشورات بلا بصمة، ويبقى البحث بالكلمات. يعيد سطر سجلّ أو ''."""
    now = now or time.time()
    cache_path = cache_path or LOCAL / 'social_emb.json'
    cache = load(cache_path, {})
    use = cache.pop('_usage', {})
    sys.path.insert(0, str(BASE))
    import embed as _e
    pday = _e.pacific_day(now)
    used = use.get('n', 0) if use.get('day') == pday else 0
    limit = max(0, min(limit, EMB_DAY_CAP - used))
    first = day_before(now, EMB_DAYS - 1)
    todo = [r for d in days if d >= first for r in days[d] if r['id'] and r['id'] not in cache and worth(r) is not None]
    todo = sorted(todo, key=lambda r: (worth(r), -r['ts']))[:limit]
    msg = ''
    if todo:
        key = os.environ.get('GEMINI_API_KEY')
        if not key and not embed_fn:
            return ''
        if not embed_fn:
            sys.path.insert(0, str(BASE))
            import embed
            embed_fn = lambda texts: embed.embed(texts, key)
            doc = embed.doc_text
        else:
            doc = lambda n, ti, te: n + ': ' + te
        done = 0
        for i in range(0, len(todo), 100):
            part = todo[i:i + 100]
            try:
                vs = embed_fn([doc(r['n'], '', r['t']) for r in part])
            except Exception as ex:
                msg = f'بصمات المعنى توقّفت: {type(ex).__name__}: {str(ex)[:120]}'
                break
            cache.update(zip((r['id'] for r in part), vs))
            done += len(part)
        keep = {r['id'] for d in days.values() for r in d}
        cache = {k: v for k, v in cache.items() if k in keep}
        cache['_usage'] = {'day': pday, 'n': used + done}
        Path(cache_path).write_text(json.dumps(cache), encoding='utf-8')
        cache.pop('_usage')
        msg = msg or f'بصمات معنًى لـ{done} منشورًا'
    for d in days:
        for r in days[d] if d >= first else []:
            if r['id'] in cache:
                r['e'] = cache[r['id']]
    return msg


def day_files(archive=ARCHIVE, now=None, vectors=False):
    """{اسم الملفّ: نصّه} لأيّام آخر KEEP_DAYS يومًا، بلا تكرار (المعرّف، ثمّ الصفحة مع أوّل النصّ)."""
    now = now or time.time()
    days, seen, first = {}, set(), day_before(now, KEEP_DAYS)
    for f in sorted(Path(archive).glob('social-*.jsonl')):
        for line in f.read_text(encoding='utf-8').splitlines():
            try:
                c = compact(json.loads(line))
            except ValueError:
                continue
            if not c or day_before(c['ts'], 0) < first:
                continue
            twin = (c['n'], re.sub(r'\W+', '', c['t'])[:120])
            if c['id'] in seen or twin in seen:
                continue
            seen.update((c['id'], twin))
            days.setdefault(datetime.fromtimestamp(c['ts'], TZ).strftime('%Y-%m-%d'), []).append(c)
    if vectors:
        m = add_vectors(days, now)
        if m:
            note(m)
    return {f'social-{d}.jsonl': ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in sorted(rows, key=lambda r: r['ts']))
            for d, rows in days.items()}


def post(url, body, timeout=TIMEOUT):
    data = json.dumps(body, ensure_ascii=False, separators=(',', ':')).encode('utf-8')      # العربيّة بحروفها: نصف حجم \uXXXX
    req = urllib.request.Request(url, data, {'Content-Type': 'application/json; charset=utf-8'})
    with urllib.request.urlopen(req, timeout=timeout) as r:        # تطبيق الويب يجيب بتحويلٍ يتبعه urllib
        return json.loads(r.read().decode('utf-8'))


def tell(text):
    """رسالةٌ إلى صاحب البوت ببوته نفسه (secrets/token.txt وsecrets/chat_id.txt). True إن وصلت."""
    try:
        token, chat = ((BASE / 'secrets' / f).read_text(encoding='utf-8').strip() for f in ('token.txt', 'chat_id.txt'))
        req = urllib.request.Request(f'https://api.telegram.org/bot{token}/sendMessage', json.dumps({'chat_id': chat, 'text': text}).encode('utf-8'),
                                     {'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=30) as r:
            return bool(json.loads(r.read())['ok'])
    except Exception as ex:
        note(f'لم تصل رسالة حال الرفع: {type(ex).__name__}')      # نصّ الخطأ قد يحمل الرمز في عنوانه، فلا يُكتب
        return False


def stamp(at):
    return f'{datetime.fromtimestamp(at, TZ):%d/%m %H:%M}'


def judge(state, done, now=None):
    """يعدّ الرفعات المتتالية التي لم تتمّ، ويُخبر مرّةً حين تبلغ TELL_AFTER، ومرّةً حين يعود."""
    now = now or time.time()
    if done:
        if state.get('told') and tell('✅ عاد رفع منشورات فيسبوك وX من حاسوبك، وأجوبتي منها محدَّثة.'):
            state.pop('told')
        state.update(ok_at=now, fails=0)
        return
    state['fails'] = state.get('fails', 0) + 1
    if state['fails'] >= TELL_AFTER and not state.get('told'):
        last = state.get('ok_at') or state.get('at')
        if tell('⚠️ منشورات فيسبوك وX لا تُرفع من حاسوبك' + (f' كاملةً منذ {stamp(last)}' if last else '')
                + '، فأجوبتي منها قد تكون قديمة. السبب غالبًا بطء الإنترنت؛ أعيد المحاولة كلّ ساعة، وسأخبرك حين تعود.'):
            state['told'] = now


def send(cfg, state, files, sums, todo, began=None, clock=time.time):
    """يرفع كلّ ملفٍّ وحده، الأحدث أوّلًا، ويحفظ ما وصل بعد كلٍّ منها: انقطاعٌ لا يُضيع إلّا الملفّ الذي كان يُرفع. يعيد (ما رُفع، الخطأ)."""
    began, known, sent, err = began or clock(), state.setdefault('sums', {}), 0, ''
    for name in sorted(todo, key=lambda n: (n != 'hay.jsonl', n), reverse=True):
        for attempt in (1, 2):
            if clock() - began > RUN_MAX:
                return sent, err or 'انتهى وقت الرفع'
            try:
                r = post(cfg['url'], {'key': cfg['key'], 'files': [{'name': name, 'text': files[name]}], 'keep': sorted(files)})
            except Exception as ex:
                err = f'{type(ex).__name__}: {str(ex)[:160]}'
                continue
            if not r.get('ok') or name not in r.get('saved', []):
                return sent, f'رُفض {name}: {r.get("error") or "لم يُحفظ"}'
            known[name], err = sums[name], ''
            sent += 1
            state['at'] = began
            (LOCAL / 'push_state.json').write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
            break
        else:
            return sent, err                                        # مرّتان: الخطّ مقطوعٌ الآن، والباقي في الساعة القادمة
    return sent, ''


def main(argv):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    began = time.time()                             # من بدء التشغيل لا من نهايته: وإلّا فاتت الساعة التالية بعد رفعٍ طويل
    dry = Path(argv[argv.index('--dry') + 1]) if '--dry' in argv else None
    cfg, state = load(LOCAL / 'push.json', {}), load(LOCAL / 'push_state.json', {})
    if not dry and not cfg.get('url'):
        print('لا عنوان للرفع في local/push.json بعد.')
        return 0
    if not dry and '--force' not in argv and time.time() - state.get('at', 0) < 3300:
        return 0
    if not dry and not cfg.get('key'):
        cfg['key'] = secrets.token_urlsafe(32)
        (LOCAL / 'push.json').write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding='utf-8')
    files = day_files(vectors=not dry or '--vectors' in argv)
    hay = LOCAL / 'hay.jsonl'
    if hay.exists():
        files['hay.jsonl'] = hay.read_text(encoding='utf-8')
    sums = {name: hashlib.sha1(text.encode('utf-8')).hexdigest() for name, text in files.items()}
    known = state.get('sums', {}) if not dry else {}
    todo = [name for name in sorted(files) if known.get(name) != sums[name]]
    if dry:
        dry.mkdir(parents=True, exist_ok=True)
        for name in todo:
            (dry / name).write_text(files[name], encoding='utf-8', newline='\n')
        print(f'{len(todo)} ملفًّا في {dry} ({sum(len(files[n]) for n in todo):,} حرفًا)')
        return 0
    sent, err = send(cfg, state, files, sums, todo, began)
    state['sums'] = {n: s for n, s in state.get('sums', {}).items() if n in files}
    if not todo:
        state['at'] = began
    if sent:
        note(f'رُفع {sent} ملفًّا من {len(files)}.')
    if err:
        note(f'تعذّر الرفع: {err}' + (f' (بقي {len(todo) - sent})' if sent else ''))
    if not todo:
        print('لا جديد يُرفع.')
    judge(state, not err)
    (LOCAL / 'push_state.json').write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
    return 1 if err else 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as ex:
        note(f'تعذّر الرفع: {type(ex).__name__}: {str(ex)[:200]}')
        sys.exit(1)
