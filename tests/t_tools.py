"""اختبارات أدوات الحاسوب (tools/): دليل الحيّ واستيراد القسم الخاصّ والبحث في تيليغرام. بلا شبكة، وفي مجلّدٍ مؤقّت، وببياناتٍ مصنوعة.
  python tests/t_tools.py            (من مجلّد البوت)"""
import asyncio, contextlib, io, json, sqlite3, subprocess, sys, tempfile, types
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'tools'), str(ROOT / 'tools' / 'discovery')]
import build_hay, hay_week, tg_discover, vault_import

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name, extra if not cond else '')
    if not cond:
        fails.append(name)


def quiet(fn, *a):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a)
    return r, buf.getvalue()


def ts(day, hm='10:00'):
    return int(datetime.strptime(f'{day} {hm}', '%Y-%m-%d %H:%M').timestamp())


with tempfile.TemporaryDirectory() as tmpdir:
    tmp = Path(tmpdir)

    # ---------- بناء الدليل
    li = lambda n: ''.join(f'<li>بندٌ عاديّ في الدليل رقمه {i}</li>' for i in range(n))
    page = tmp / 'guide.html'
    page.write_text(f'<h1>دليل</h1><h2>طوارئ</h2><ul><li>إسعاف: 110</li><li>نعم</li>{li(20)}</ul>', encoding='utf-8')
    rows = build_hay.build(page)
    check('guide: a short line with a number stays, a short line without one goes', any(r['text'] == 'إسعاف: 110' for r in rows) and not any(r['text'] == 'نعم' for r in rows))
    dst = tmp / 'hay.jsonl'
    go = lambda *a: subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_hay.py'), str(page), str(dst), *a], capture_output=True).returncode
    check('guide: first build writes', go() == 0 and len(dst.read_text(encoding='utf-8').splitlines()) == 21)
    page.write_text(f'<h1>دليل</h1><h2>طوارئ</h2><ul>{li(9)}</ul>', encoding='utf-8')
    check('guide: a build that lost more than a third stops, and the last good file stays', go() == 1 and len(dst.read_text(encoding='utf-8').splitlines()) == 21)
    check('guide: --force writes it', go('--force') == 0 and len(dst.read_text(encoding='utf-8').splitlines()) == 9)

    # ---------- التصدير الأسبوعيّ
    h = hay_week
    h.LOCAL, h.GUIDE, h.NEW, h.WEEKS, h.BACKUPS, h.STATE, h.GROUPS, h.DB = (tmp, tmp / 'g.html', tmp / 'new.txt', tmp / 'weeks', tmp / 'back', tmp / 'st.json',
                                                                          tmp / 'groups.json', tmp / 'a.sqlite3')
    h.WEEKS.mkdir()
    h.GUIDE.write_text('x', encoding='utf-8')
    h.save(h.GROUPS, {'groups': {'g1': 'الأوّل'}})
    con = sqlite3.connect(h.DB)
    con.execute('create table messages (platform, chat_id, sender, date, text, media, transcript, deleted_at)')
    add = lambda day, text, transcript=None: con.execute('insert into messages values (?,?,?,?,?,?,?,?)', ('wa', 'g1', 'جار', ts(day), text, None, transcript, None))
    add('2026-12-10', 'قديمةٌ قُرئت'); add('2026-12-12', 'صوتيّة'); add('2026-12-14', 'آخر ما قُرئ')
    con.commit()
    h.save(h.STATE, {'last_ts': ts('2026-12-09')})
    n, _ = quiet(h.export)
    (h.WEEKS / '2026-12-14-1000.txt').write_text(h.NEW.read_text(encoding='utf-8'), encoding='utf-8')
    check('hay: the first export has the three messages', n == 3)
    st = h.load(h.STATE, {})
    h.save(h.STATE, {'last_ts': st['pending_to']})
    add('2026-12-11', 'وصلت الأرشيف متأخّرة'); add('2026-12-15', 'جديدة')
    con.execute("update messages set transcript = 'نصّها' where text = 'صوتيّة'")
    con.commit(); con.close()
    n, _ = quiet(h.export)
    text = h.NEW.read_text(encoding='utf-8')
    check('hay: a message that reached the archive late, and a voice note written later, are exported; what was read is not repeated',
          n == 3 and 'متأخّرة' in text and 'نصّها' in text and 'جديدة' in text and 'قديمةٌ قُرئت' not in text and 'آخر ما قُرئ' not in text, text)
    check('hay: the reading position is still the newest message', h.load(h.STATE, {})['pending_to'] == ts('2026-12-15'))

    # ---------- فحص الأرقام
    h.NEW.write_text('[2026-12-15 10:17] جار: الإسعاف 110، والمركز ٠٣٣ ٢٥١ ٢٣٤٥، والجوّال 0999123456\n', encoding='utf-8')
    num = lambda *xs: h.GUIDE.write_text(''.join(f'<b class="num">{x}</b>' for x in xs), encoding='utf-8')
    num('110', '0332512345', '0999123456', '+963 999 123 456')
    check('hay: right numbers pass, short and long, however they are spaced', quiet(h.check)[0] is True)
    for wrong in ('101', '017', '999', '0999123457'):
        num('110', wrong)
        ok, said = quiet(h.check)
        check(f'hay: {wrong} is refused (a piece of another number, or of the hour, is not a number)', ok is False and wrong in said)

    # ---------- حذف ملفّات التصدير
    a, b = tmp / 'a.csv', tmp / 'b.csv'
    a.write_text('x'); b.mkdir()                         # مجلّدٌ لا يُحذف بـunlink: بديلُ ملفٍّ مفتوحٍ في برنامج
    check('vault: the files that could not be deleted are named', vault_import.remove([a, b]) == [str(b)] and not a.exists())
    check('vault: what was kept beside another value is said', 'نسخة 2' in vault_import.summary(1, 2, 3, 9) and 'نسخة 2' not in vault_import.summary(1, 2, 0, 9))

    # ---------- البحث في تيليغرام: مهلةٌ قصيرة تُعاد، وفشلٌ لا يُعدّ بحثًا
    class Flood(Exception):
        seconds = 3

    asked = []

    class Client:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False

        async def __call__(self, q):
            asked.append(q)
            if q == 'ب' and asked.count('ب') == 1:
                raise Flood()
            if q == 'ج':
                raise OSError()
            return types.SimpleNamespace(chats=[types.SimpleNamespace(username='chan_' + str(len(asked)), broadcast=True, title='قناة')])

    errs = types.ModuleType('telethon.errors'); errs.FloodWaitError = Flood
    sess = types.ModuleType('telethon.sessions')
    sess.SQLiteSession = lambda p: types.SimpleNamespace(close=lambda: None)
    sess.StringSession = type('S', (), {'__init__': lambda s, *a: None, 'save': staticmethod(lambda s: '')})
    tele = types.ModuleType('telethon')
    tele.TelegramClient = Client
    tele.functions = types.SimpleNamespace(contacts=types.SimpleNamespace(SearchRequest=lambda q, limit: q))
    sys.modules.update({'telethon': tele, 'telethon.errors': errs, 'telethon.sessions': sess})
    tg_discover.MK = tmp
    (tmp / 'config.json').write_text('{"api_id": 1, "api_hash": "x"}'); (tmp / 'telegram.session').write_text('')

    async def no_sleep(s): pass
    real_sleep, tg_discover.asyncio.sleep = asyncio.sleep, no_sleep
    try:
        (found, done), _ = quiet(lambda: asyncio.run(tg_discover.search(['أ', 'ب', 'ج'])))
    finally:
        asyncio.sleep = real_sleep
    check('telegram search: a short wait repeats the same query; an error is not a search', asked == ['أ', 'ب', 'ب', 'ج'] and done == 2 and len(found) == 2, (asked, done))

print('\nFAILED: ' + ', '.join(fails) if fails else '\nALL PASSED')
sys.exit(1 if fails else 0)
