"""اختبارات البحث الشهريّ (tools/discovery/monthly.py) بلا شبكة ولا متصفّح ولا حسابات: أدوات فيسبوك بدائل مصنوعة.
ما يُفحص: أنّ الأداة المعطّلة لا تمرّ صامتة (تُكتب في السجلّ وفي ملاحظات الجولة التي يعرضها سطر البحث الشهريّ في رسالة
الجمعة)، وأنّ انقطاع الشبكة ما زال يُعاد، وأنّ أدوات فيسبوك لا تطلب من SocialWatch اسمًا لم يعد فيه.
  python tests/t_monthly.py            (من مجلّد البوت)"""
import ast, json, sys, tempfile
from pathlib import Path

sys.dont_write_bytecode = True          # لا يُكتب __pycache__ في مجلّد SocialWatch حين يُقرأ sw/api.py منه

HERE = Path(__file__).resolve().parent
DISC = HERE.parent / 'tools' / 'discovery'
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(DISC))
import monthly

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name, extra if not cond else '')
    if not cond:
        fails.append(name)


tmp = Path(tempfile.mkdtemp())
logs, slept, calls = [], [], []
monthly.log = lambda msg: logs.append(msg)
monthly.gap = lambda: slept.append('gap')
monthly.time.sleep = lambda s: slept.append(s)
monthly.queries = lambda offset: ([f'عبارة {i}' for i in range(25)], 25)       # دفعتان: 20 ثمّ 5
TRACE = ('Traceback (most recent call last):\n  File "fb_search.py", line 44, in <module>\n    if not sw.take_lock(wait=900):\n'
         "AttributeError: module 'socialwatch' has no attribute 'take_lock'\n")


def fresh(name):
    d = tmp / name
    d.mkdir()
    logs.clear(); slept.clear(); calls.clear()
    return {'id': '2026-12-27', 'stage': 'search', 'notes': [], 'offset': 0}, d


# ---------- أداةٌ معطّلة (خطأ في شيفرتها): لا تُعاد، وتُذكر
R, d = fresh('broken')
monthly.fb = lambda args, timeout=5400: (calls.append(args[0]), (1, TRACE))[1]
ok = monthly.stage_search(R, d, {})
check('search: a tool that crashes on its own code stops the Facebook stages at once', ok is False and len(calls) == 1 and not slept, (ok, calls, slept))
check('search: it is said in the run notes by tool and error name only',
      R['notes'] == ['فيسبوك: تعطّل البحث (fb_search.py: AttributeError)'], R['notes'])
check('search: and written to the log with the tool output', any('fb FAILED: fb_search.py rc=1' in l and 'take_lock' in l for l in logs)
      and not any('done' in l for l in logs), logs)

# ---------- انقطاعٌ عابر: يُعاد ويُكمل من حيث وقف
R, d = fresh('flaky')
state = {'n': 0}


def flaky(args, timeout=5400):
    calls.append(args[0])
    out, qs = Path(args[2]), json.loads(Path(args[3]).read_text(encoding='utf-8'))
    state['n'] += 1
    if state['n'] == 1:
        return 1, 'playwright._impl._errors.TimeoutError: Timeout 60000ms exceeded.\n'
    res = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {'search': {}, 'pages': {}, 'notes': []}
    res['search'].update({q: [] for q in qs})
    res['notes'].append('account ok')
    out.write_text(json.dumps(res, ensure_ascii=False), encoding='utf-8')
    return 0, ''


monthly.fb = flaky
ok = monthly.stage_search(R, d, {})
check('search: a passing network failure is retried and the round goes on', ok is True and len(calls) == 3 and R['notes'] == []
      and sum(1 for l in logs if 'done' in l) == 2 and 120 in slept and 'gap' in slept, (ok, calls, R['notes'], slept))

# ---------- أداةٌ لا تُتمّ دفعتها أبدًا: أربع محاولات ثمّ تُذكر (كانت تُحسب تامّة)
R, d = fresh('never')
monthly.fb = lambda args, timeout=5400: (calls.append(args[0]), (1, 'playwright._impl._errors.TimeoutError: Timeout 60000ms exceeded.\n'))[1]
ok = monthly.stage_search(R, d, {})
check('search: a chunk still incomplete after four tries is reported, not counted as done', ok is False and len(calls) == 4
      and R['notes'] == ['فيسبوك: تعطّل البحث (fb_search.py: TimeoutError)'] and not any('done' in l for l in logs), (ok, len(calls), R['notes']))
R, d = fresh('timeout')
monthly.fb = lambda args, timeout=5400: (-9, 'timeout')
monthly.stage_search(R, d, {})
check('search: a tool with no Python error is reported by its exit code', R['notes'] == ['فيسبوك: تعطّل البحث (fb_search.py: رمز الخروج -9)'], R['notes'])

# ---------- توقّفٌ يقوله فيسبوك نفسه (خروجٌ من الحساب) يبقى كما كان
R, d = fresh('loggedout')


def logged_out(args, timeout=5400):
    Path(args[2]).write_text(json.dumps({'search': {}, 'pages': {}, 'notes': ['logged out']}), encoding='utf-8')
    return 0, ''


monthly.fb = logged_out
ok = monthly.stage_search(R, d, {})
check('search: a logged-out account is still reported as a stop', ok is False and R['notes'] == ['فيسبوك: توقّف البحث (logged out)'], R['notes'])

# ---------- فحص الصفحات والمتابعة: الأداة المعطّلة تُذكر هناك أيضًا
R, d = fresh('pages')
R['cands'] = [{'slug': f's{i}', 'url': f'https://www.facebook.com/s{i}', 'name': f'مديرية {i}', 'strong': True} for i in range(3)]
st = {'fb_visited': {}}
monthly.fb = lambda args, timeout=5400: (calls.append(args[0]), (1, TRACE))[1]
ok = monthly.stage_pages(R, d, st)
check('pages: a broken tool is reported and stops the Facebook stages', ok is False and len(calls) == 1
      and R['notes'] == ['فيسبوك: تعطّل فحص الصفحات (fb_search.py: AttributeError)'], (ok, calls, R['notes']))
R, d = fresh('follow')
R['cands'] = [{'slug': 's1', 'url': 'https://www.facebook.com/s1', 'name': 'مديرية 1', 'strong': True}]
R['to_follow'] = [{'slug': 's1', 'url': 'https://www.facebook.com/s1', 'name': 'مديرية 1'}]
monthly.fb = lambda args, timeout=3600: (calls.append(args[0]), (1, TRACE.replace('fb_search', 'fb_follow')))[1]
ok = monthly.stage_follow(R, d, {})
check('follow: a broken tool is reported, and nothing is claimed as followed', ok is True and R['fb'] == []
      and R['notes'] == ['فيسبوك: تعطّلت متابعة الصفحات (fb_follow.py: AttributeError)'], (ok, R.get('fb'), R['notes']))


def followed(args, timeout=3600):
    Path(args[1]).write_text(json.dumps({'pages': {'s1': {'status': 'followed', 'name': 'مديرية 1'}}, 'notes': ['finished']}, ensure_ascii=False), encoding='utf-8')
    return 0, ''


R, d = fresh('follow_ok')
R['cands'] = [{'slug': 's1', 'url': 'https://www.facebook.com/s1', 'name': 'مديرية 1', 'strong': True}]
R['to_follow'] = [{'slug': 's1', 'url': 'https://www.facebook.com/s1', 'name': 'مديرية 1'}]
monthly.fb = followed
monthly.stage_follow(R, d, {})
check('follow: a tool that did its work leaves no note', R['notes'] == [] and [x['url'] for x in R['fb']] == ['https://www.facebook.com/s1'], (R['notes'], R.get('fb')))

# ---------- ما يُرفع إلى المستودع العامّ: اسم الخطأ وحده، لا نصّ المخرج
check('notes: the error is named, the output text never copied', monthly.tool_error(1, TRACE) == 'AttributeError'
      and monthly.tool_error(1, 'C:\\Users\\x\\secret.txt: boom') == 'رمز الخروج 1' and monthly.tool_error(0, '') == 'رمز الخروج 0')

# ---------- أدوات فيسبوك وSocialWatch: لا اسم يُطلب منه إلّا ما يعرضه sw/api.py (إن كان SocialWatch على هذا الحاسوب)
SW = Path(r'D:\Work\Bots\SocialWatch')
TOOLS = ['fb_search.py', 'fb_follow.py', 'fb_unfollow.py']
used = {}
for name in TOOLS:
    tree = ast.parse((DISC / name).read_text(encoding='utf-8'))
    imp = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == 'sw' and any(a.name == 'api' and a.asname == 'sw' for a in n.names)]
    old = [n for n in ast.walk(tree) if isinstance(n, ast.Import) and any(a.name == 'socialwatch' for a in n.names)]
    used[name] = sorted({n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == 'sw'})
    check(f'{name}: takes SocialWatch from its sw.api, not from the old single file', len(imp) == 1 and not old, (len(imp), len(old)))
tree = ast.parse((DISC / 'sw_add_names.py').read_text(encoding='utf-8'))
mods = sorted({a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)})
check('sw_add_names.py: standard library only (it edits the settings file, imports nothing of SocialWatch)', mods == ['json', 'pathlib', 'sys'], mods)
if (SW / 'sw' / 'api.py').exists():
    sys.path.insert(0, str(SW))
    from sw import api
    for name in TOOLS:
        missing = [a for a in used[name] if not hasattr(api, a)]
        check(f'{name}: every name it uses exists in sw.api', not missing, missing)
else:
    print('skip SocialWatch is not on this machine: its names are not checked')

print('\nFAILED: ' + ', '.join(fails) if fails else '\nALL PASSED')
sys.exit(1 if fails else 0)
