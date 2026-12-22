# -*- coding: utf-8 -*-
"""البحث الشهريّ عن مصادر مراقب سوريا داخل تيليغرام وفيسبوك، على هذا الحاسوب: بحثٌ بحسابين لا تصل إليهما GitHub
(جلسة MsgKeeper في تيليغرام، وحساب SocialWatch في فيسبوك). قرار صاحبه 2026-11-27: شهريًّا، تلقائيًّا متى كان الحاسوب يعمل،
والواضح الرسميّ يُضاف بلا سؤال.

تشغّله المهمّة المجدولة «SyriaWatch Discovery» كلّ يومٍ وعند الدخول، فإن لم يمضِ 30 يومًا على آخر جولةٍ تامّة خرج فورًا.
والجولة تُستأنف من مرحلتها إن أُطفئ الحاسوب في وسطها. وقبل كلّ جولةٍ يسحب المستودع (git pull --ff-only) حتّى لا يقرأ
نسخةً قديمة من sources.json؛ وإن تعذّر السحب أخذ الملفّ من GitHub مباشرةً.

المراحل:
  tg        tg_discover.py (بمفسّر MsgKeeper): قنوات الجهات → تُرسل إلى الرادار بدرجة دليلها، وهو يحكم كما يحكم على غيرها
            (3 موثّقة، أو في وصفها موقعٌ حكوميّ والموقع نفسه يربط إليها: تُضاف · 2 أعادت نشرها قناةٌ رسميّة: تُضاف غير موثّقة إن وصفت نفسها بالرسميّة · 1 مرجَّحة: تُعرض عليه برقم)
  search    fb_search.py deep: 120 عبارة في الشهر بالتناوب، دفعات 20 تحت قفل SocialWatch، وفحصٌ له بين كلّ دفعتين
  pages     fb_search.py pages: نشاط المرشّحين (fb_rank.rank مع الجهات الوطنيّة، ونطاق الرادار: لا ريف حماة ولا محافظةٌ أخرى ولا خاصّ ولا أجنبيّ)
  follow    fb_follow.py: ما نشر في 45 يومًا وصنّفه فيسبوك جهةً حكوميّة واسمه اسم جهة؛ حتّى 40 في الشهر، دفعات 20.
            وما لم تُفتح صفحته (انقطاع الخطّ) يُعاد وحده مرّتين، فإن بقي عاد مرشّحًا في الجولة القادمة وذُكر في ملاحظاتها
  topic     sw_add_names.py: أسماؤها في تبويب «سوريا» في SocialWatch (بعد نسخةٍ احتياطيّة من إعداده)
  inbox     radar_inbox.json في المستودع ورفعه؛ يقرؤه الرادار في تشغيله اليوميّ ويذكر الجولة في رسالة الجمعة

  pyw -3 monthly.py           (المهمّة المجدولة)
  py -3 monthly.py --now      جولةٌ الآن وإن لم يحن موعدها
  py -3 monthly.py --status   أين بلغت
"""
import base64, json, os, re, shutil, subprocess, sys, time, urllib.request
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent                        # tools/discovery/ → جذر المستودع
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE))
import radar                                    # noqa: E402  نطاق الرادار نفسه
import fb_rank, fb_pages_report                 # noqa: E402

STATE = HERE / 'monthly_state.json'
LOGF = HERE / 'monthly.log'
LOCKF = HERE / 'monthly.lock'
QFILE = HERE / 'monthly_queries.json'
NEVER = HERE / 'monthly_never.json'             # صفحاتٌ لا تُتابع أبدًا (تُكتب باليد)
SW = Path(r'D:\Work\Bots\SocialWatch')
SW_LOG = SW / 'socialwatch.log'
MK_PY = Path(r'D:\Work\Bots\MsgKeeper\.venv\Scripts\python.exe')
PY = Path(sys.executable).with_name('python.exe') if Path(sys.executable).name.lower() == 'pythonw.exe' else Path(sys.executable)
EVERY_DAYS, QUERIES_A_MONTH, CHUNK, PAGES_MAX, PAGE_CHUNK, FOLLOW_MAX, FOLLOW_CHUNK = 30, 120, 20, 60, 15, 40, 20
NO_WINDOW = 0x08000000
PRIVATE_FB = re.compile(r'تخصص|خاص|الدولي|عياد[ةه]|مركز طبي|مجمع طبي|صيدلي[ةه]|مختبر|شرك[ةه] (?!العام[ةه]|السوري[ةه])')   # ليست جهةً عامّة
GH_REPO = 'abomhmmod/syriawatch'
GH = shutil.which('gh') or r'C:\Program Files\GitHub CLI\gh.exe'
GIT = shutil.which('git') or r'C:\Program Files\Git\cmd\git.exe'
SOURCES = REPO / 'sources.json'                  # يحدّده refresh_sources() قبل أيّ قراءة
NATIONAL_Q = ['وزارة الداخلية السورية', 'وزارة الصحة السورية', 'وزارة التربية السورية', 'وزارة التعليم العالي السورية', 'وزارة الطاقة السورية',
              'وزارة الاقتصاد والصناعة السورية', 'وزارة المالية السورية', 'وزارة العدل السورية', 'وزارة الأوقاف السورية', 'وزارة النقل السورية',
              'وزارة الاتصالات وتقانة المعلومات السورية', 'وزارة الزراعة السورية', 'وزارة الإدارة المحلية والبيئة', 'وزارة الأشغال العامة والإسكان',
              'وزارة السياحة السورية', 'وزارة الثقافة السورية', 'وزارة الإعلام السورية', 'وزارة الشؤون الاجتماعية والعمل', 'وزارة الطوارئ وإدارة الكوارث',
              'وزارة الرياضة والشباب', 'وزارة التنمية الإدارية', 'الهيئة العامة السورية', 'المؤسسة العامة السورية', 'الشركة السورية', 'مصرف سورية المركزي',
              'الهيئة العامة للمنافذ البرية والبحرية', 'الهيئة العامة للطيران المدني السوري', 'هيئة الاستثمار السورية', 'الإدارة العامة للشؤون المدنية',
              'إدارة الهجرة والجوازات سوريا', 'الجمارك السورية', 'السورية للمخابز', 'السورية للتجارة', 'محروقات سوريا', 'السورية للاتصالات',
              'هيئة تنمية المشروعات الصغيرة والمتوسطة', 'الهيئة العامة للإحصاء سوريا', 'منصة حكومية سورية', 'رئاسة الجمهورية العربية السورية',
              'الأمانة العامة لرئاسة الجمهورية']


# ------------------------------------------------------------------ أدوات
def log(msg):
    line = f'{datetime.now():%Y-%m-%d %H:%M:%S} {msg}'
    with LOGF.open('a', encoding='utf-8') as f:
        f.write(line + '\n')
    try:
        print(line, flush=True)
    except Exception:
        pass


def load(p, default):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def save(p, data):
    tmp = Path(str(p) + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, p)


def run(cmd, timeout=3600, cwd=HERE):
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    try:
        r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, timeout=timeout, env=env, creationflags=NO_WINDOW)
        out = (r.stdout + r.stderr).decode('utf-8', 'replace')
        return r.returncode, out
    except subprocess.TimeoutExpired:
        return -9, 'timeout'


def pid_alive(pid):
    try:
        out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, timeout=30, creationflags=NO_WINDOW).stdout
        return str(pid).encode() in out
    except Exception:
        return True


def take_lock():
    if LOCKF.exists():
        try:
            pid = int(LOCKF.read_text().strip() or 0)
        except ValueError:
            pid = 0
        if pid and pid_alive(pid):
            return False
        LOCKF.unlink(missing_ok=True)
    LOCKF.write_text(str(os.getpid()))
    return True


def gap():
    """فسحةٌ لفحص SocialWatch بين دفعتين: ينتظر سطرًا جديدًا في سجلّه (فحصٌ بدأ) حتّى 17 دقيقة، ثمّ دقيقتين ونصفًا ليتمّه."""
    try:
        m0 = SW_LOG.stat().st_mtime
    except OSError:
        time.sleep(300)
        return
    for _ in range(102):
        time.sleep(10)
        try:
            if SW_LOG.stat().st_mtime != m0:
                break
        except OSError:
            break
    time.sleep(150)


def fb(cmd_args, timeout=5400):
    """أداةٌ من أدوات فيسبوك، تُعاد ما دام قفل SocialWatch مشغولًا (رمز الخروج 2)."""
    for _ in range(8):
        rc, out = run([PY] + cmd_args, timeout=timeout)
        if rc != 2:
            return rc, out
        time.sleep(90)
    return 2, 'lock busy'


BROKEN = re.compile(r'\b(ModuleNotFoundError|ImportError|AttributeError|NameError|SyntaxError|TypeError|FileNotFoundError)\b')


def tool_error(rc, out):
    """اسم الخطأ إن انتهت أداةٌ بخطأ بايثون (آخر ما ذُكر في مخرجها)، وإلّا رمز خروجها. لا شيء من نصّ المخرج نفسه: ما يُعاد يُرفع إلى مستودعٍ عامّ."""
    names = re.findall(r'^(\w+(?:\.\w+)*(?:Error|Exception))\b', out or '', re.M)
    return names[-1].split('.')[-1] if names else f'رمز الخروج {rc}'


def fb_failed(R, what, tool, rc, out):
    """أداة فيسبوك لم تُتمّ عملها: يُكتب في السجلّ بمخرجها، ويُذكر في ملاحظات الجولة فيظهر في سطر البحث الشهريّ من رسالة الجمعة.
    (كانت الأداة المعطّلة تمرّ صامتة: تُعاد أربع مرّات ثمّ تُحسب الدفعة تامّة، فتنتهي الجولة «بلا صفحات» ولا يعلم أحد.)"""
    R['notes'].append(f'فيسبوك: {what} ({tool}: {tool_error(rc, out)})')
    log(f'fb FAILED: {tool} rc={rc}: {(out or "").strip()[-600:]}')


def slug_keys(slug):
    m = re.match(r'profile\.php\?id=(\d+)', slug)
    return {slug.lower(), m.group(1)} if m else {slug.lower()}


def queries(offset):
    allq = load(QFILE, None)
    if not allq:
        s = set()
        for f in sorted(HERE.glob('*quer*.json')) + sorted(HERE.glob('*_q[0-9].json')):
            if f.name != QFILE.name:
                s |= set(load(f, []))
        allq = sorted(s) + [q for q in NATIONAL_Q if q not in s]
        save(QFILE, allq)
    n = min(QUERIES_A_MONTH, len(allq))
    return [allq[(offset + i) % len(allq)] for i in range(n)], (offset + n) % len(allq)


# ------------------------------------------------------------------ المراحل
def site_links_back(desc, handle):
    """الموقع الحكوميّ (gov.sy / edu.sy) المكتوب في وصف القناة إن كانت صفحته الأولى تربط إليها هي، وإلّا ''. الوصف يكتبه
    صاحب القناة أيًّا كان، فلا يكفي وحده دليلًا؛ والموقع لا يكتب فيه إلّا جهته."""
    for host in dict.fromkeys(m.lower() for m in re.findall(r'[\w.-]+\.(?:gov|edu)\.sy', desc or '', re.I)):
        for scheme in ('https://', 'http://'):
            try:
                _, page = radar.fetch(scheme + host + '/')
            except Exception:
                continue
            if re.search(r'(?:t\.me|telegram\.me)/(?:s/)?' + re.escape(handle) + r'(?![A-Za-z0-9_])', page, re.I):
                return host
            break
    return ''


def stage_tg(R, d, st):
    if 'tg_known' not in st:                      # بذرة: ما رُوجع باليد في جولة 2026-11-23 (قبل أن يُكتب فوقه)
        st['tg_known'] = sorted({x['id'].lower() for x in load(HERE / 'tg_candidates.json', {}).get('channels', [])})
    known = set(st['tg_known'])
    if not MK_PY.exists():
        R['notes'].append('تيليغرام: بيئة MsgKeeper غير موجودة')
        return
    t0 = time.time() - 5                     # دقّة ساعة الملفّات أدنى من time.time()
    rc, out = run([MK_PY, HERE / 'tg_discover.py'], timeout=3600)
    data = load(HERE / 'tg_candidates.json', {})
    fresh = (HERE / 'tg_candidates.json').exists() and (HERE / 'tg_candidates.json').stat().st_mtime >= t0
    if rc not in (0, 3) or not fresh:
        R['notes'].append('تيليغرام: تعذّر البحث')
        log(f'tg failed rc={rc}: {out[-400:]}')
        return
    shutil.copy(HERE / 'tg_candidates.json', d / 'tg_candidates.json')
    chans = data.get('channels', [])
    R['tg_seen'] = len(chans)
    if rc == 3:
        m = re.search(r'search: (\d+) of (\d+) queries', out)
        R['notes'].append('تيليغرام: بحثٌ ناقص' + (f' ({m.group(1)} عبارة من {m.group(2)})' if m else ''))
        log(f'tg incomplete: {out[-400:]}')
    elif 'flood wait' in out:
        R['notes'].append('تيليغرام: أوقف البحث قبل تمامه (حدّ تيليغرام)')
    sent = []
    for x in chans:
        if not x.get('level') or x.get('age_days', 9999) > 60 or x.get('subs', 0) < 50:
            continue
        if radar.scope(x.get('name', ''), x.get('desc', '') + ' ' + x['id']):
            continue
        site = site_links_back(x.get('desc'), x['id']) if x.get('gov_link') and not x.get('verified') else ''
        if x.get('verified') or site:
            proof, via = 3, 'موثّقة من تيليغرام' if x.get('verified') else f'يربط إليها موقعها الحكوميّ {site}'
        elif x.get('referred_by'):
            proof, via = 2, 'أعادت نشرها ' + x['referred_by'][0]
        elif (x['level'] == 'مرجَّح' or x.get('gov_link')) and x['id'].lower() not in known:     # الضعيف يُعرض عليه مرّةً واحدة
            proof, via = 1, ('في وصفها موقعٌ حكوميّ، ولم أجد في الموقع رابطًا إليها' if x.get('gov_link')
                             else 'وجدها البحث الشهريّ في تيليغرام وتصف نفسها بالرسميّة')
        else:
            continue
        sent.append({'id': x['id'], 'name': x.get('name', ''), 'proof': proof, 'via': via, 'url': f'https://t.me/{x["id"]}'})
    R['tg'] = sent
    st['tg_known'] = sorted(known | {x['id'].lower() for x in sent})      # المعروض وحده: الصامتة والصغيرة تُعرض يوم تنشط
    log(f'tg: {len(chans)} channels seen, {len(sent)} sent to the radar')


def fb_stopped(out, before, rc=0):
    """سببُ توقّفٍ قاله هذا الاستدعاء نفسه: before عدد ملاحظات الملفّ قبله، فلا يُحسب عليه توقّفٌ قديم."""
    if rc == 2:
        return 'مراقب الصفحات ظلّ يعمل ساعات'
    bad = [n for n in load(out, {}).get('notes', [])[before:]
           if n in ('logged out', 'another account or unknown') or n.startswith('stopped') or n.startswith('STOPPED')]
    return bad[-1] if bad else None


def notes_n(out):
    return len(load(out, {}).get('notes', []))


def stage_search(R, d, st):
    out = d / 'search.json'
    if not R.get('queries'):
        R['queries'], R['next_offset'] = queries(R.get('offset', 0))
    chunks = [R['queries'][i:i + CHUNK] for i in range(0, len(R['queries']), CHUNK)]
    first = True
    for k, ch in enumerate(chunks):
        done = load(out, {}).get('search', {})
        if all(q in done for q in ch):
            continue
        if not first:
            gap()
        first = False
        qf = d / f'q_{k}.json'
        save(qf, ch)
        for attempt in range(4):                   # الشبكة تنقطع أحيانًا: يُكمل من حيث وقف
            n0 = notes_n(out)
            rc, txt = fb(['fb_search.py', 'deep', out, qf])
            bad = fb_stopped(out, n0, rc)
            if bad:
                R['notes'].append(f'فيسبوك: توقّف البحث ({bad})')
                log(f'fb search stopped at chunk {k}: {bad} {txt[-300:]}')
                return False
            if all(q in load(out, {}).get('search', {}) for q in ch):
                break
            if attempt == 3 or (rc != 0 and BROKEN.search(txt)):      # لم تتمّ بعد أربع محاولات، أو خطأٌ في الأداة نفسها لا تصلحه الإعادة
                fb_failed(R, 'تعطّل البحث', 'fb_search.py', rc, txt)
                return False
            log(f'fb search chunk {k + 1} incomplete (rc {rc}), retrying: {txt[-200:]}')
            time.sleep(120)
        log(f'fb search chunk {k + 1}/{len(chunks)} done')
    return True


CORE_DROP = re.compile(r'في الجمهوري[ةه] العربي[ةه] السوري[ةه]|الجمهوري[ةه] العربي[ةه] السوري[ةه]|العربي[ةه]? السوري[ةه]?|السوري[ةه]?|سوري[ةه]|سوريا|'
                       r'الصفح[ةه] الرسمي[ةه]|القنا[ةه] الرسمي[ةه]|الرسمي[ةه]|[-–|].*$|\(.*?\)|[^\w ]')


def core(name):
    return re.sub(r'\s+', ' ', CORE_DROP.sub(' ', fb_rank.norm(name))).strip()


def on_telegram():
    """أسماء الجهات التي يقرأ البوت قناتها على تيليغرام: صفحتها الوطنيّة على فيسبوك تكرارٌ في تبويب «سوريا»."""
    return {c for c in (core(s['name']) for s in load(SOURCES, {}).get('telegram', [])) if len(c) >= 8}


def refresh_sources(d):
    """sources.json الحاليّ قبل أيّ قراءة: الرادار يضيف إليه على GitHub كلّ يوم، فالنسخة المحلّيّة تتقادم.
    يسحب المستودع (ff-only فلا يمسّ عملًا محلّيًّا)، وإن تعذّر أخذ الملفّ من GitHub مباشرةً إلى مجلّد الجولة."""
    global SOURCES
    rc, out = run([GIT, '-C', REPO, 'pull', '-q', '--ff-only'], timeout=300, cwd=REPO)
    if rc == 0:
        SOURCES = REPO / 'sources.json'
        log('repo pulled')
    else:
        log(f'git pull failed rc={rc}: {out.strip()[-200:]}; fetching sources.json from GitHub')
        try:
            raw = urllib.request.urlopen(f'https://raw.githubusercontent.com/{GH_REPO}/main/sources.json', timeout=60).read()
            json.loads(raw.decode('utf-8'))
            (d / 'sources.json').write_bytes(raw)
            SOURCES = d / 'sources.json'
        except Exception as ex:
            log(f'raw sources.json failed: {type(ex).__name__}; using the local copy')
            SOURCES = REPO / 'sources.json'
    os.environ['SYRIA_SOURCES'] = str(SOURCES)       # tg_discover.py يقرؤه من هنا
    return SOURCES


def followed_before():
    """ما عولج من قبل في سجلّ متابعة SocialWatch (follow-done.json). وما انتهى بخطأ (صفحةٌ لم تُفتح) ليس منه: يعود مرشّحًا،
    كما يعيده SocialWatch نفسه في متابعته."""
    return {k.lower() for k, v in load(SW / 'follow-done.json', {}).items() if not str(v).startswith('error')}


def stage_pages(R, d, st):
    if 'fb_visited' not in st:                    # بذرة: ما زارته جولات 2026-11-23/24
        st['fb_visited'] = {u: '2026-11-23' for f in ('fb4_pages.json', 'fb7_pages.json', 'fb10_pages.json') for u in load(HERE / f, {}).get('pages', {})}
    cut = f'{datetime.now() - timedelta(days=60):%Y-%m-%d}'
    recent = {u for u, day in st['fb_visited'].items() if day > cut}
    if 'cands' not in R:
        never = set()
        for f in (HERE / 'fb12_unfollow.json', NEVER):
            for s in load(f, []):
                never |= slug_keys(s)
        done = followed_before()
        cands, tg_names = [], on_telegram()
        for e in fb_rank.rank([str(d / 'search.json')], 500, national=True):
            slug = e['href'].replace('https://www.facebook.com/', '').strip('/')
            if not slug or slug_keys(slug) & (never | done) or radar.scope(e['name']) or radar.FOREIGN.search(e['name']) or e['href'] in recent:
                continue
            c0 = core(e['name'])
            if e.get('national') and (e['fol'] < 10000 or any(c0 in t or t in c0 for t in tg_names if c0)):
                continue                              # فرعٌ محلّيّ صغير، أو جهةٌ نقرؤها على تيليغرام
            cands.append({'slug': slug, 'url': e['href'], 'name': e['name'], 'score': e['score'], 'cat': e['cat'], 'fol': e['fol'],
                          'national': e.get('national', False),
                          'strong': bool(fb_rank.GOVCAT.search(e['cat']) and fb_rank.BODY.search(fb_rank.norm(e['name'])) and not PRIVATE_FB.search(fb_rank.norm(e['name'])))})
        R['fb_seen'] = len({c['href'] for v in load(d / 'search.json', {}).get('search', {}).values() for c in v})
        R['cands'] = cands[:PAGES_MAX]
        log(f'fb: {R["fb_seen"]} pages seen, {len(cands)} candidates, visiting {len(R["cands"])}')
    urls = [c['url'] for c in R['cands']]
    out = d / 'pages.json'
    first = True
    for k in range(0, len(urls), PAGE_CHUNK):
        part = [u for u in urls[k:k + PAGE_CHUNK] if u not in load(out, {}).get('pages', {})]
        if not part:
            continue
        if not first:
            gap()
        first = False
        uf = d / f'urls_{k // PAGE_CHUNK}.json'
        save(uf, part)
        for attempt in range(4):                   # الشبكة تنقطع أحيانًا: يُكمل من حيث وقف
            n0 = notes_n(out)
            rc, txt = fb(['fb_search.py', 'pages', out, uf])
            bad = fb_stopped(out, n0, rc)
            if bad:
                R['notes'].append(f'فيسبوك: توقّف فحص الصفحات ({bad})')
                log(f'fb pages stopped: {bad}')
                return False
            if all(u in load(out, {}).get('pages', {}) for u in part):
                break
            if attempt == 3 or (rc != 0 and BROKEN.search(txt)):
                fb_failed(R, 'تعطّل فحص الصفحات', 'fb_search.py', rc, txt)
                for u in load(out, {}).get('pages', {}):          # ما زِير قبل التعطّل لا يُزار ثانيةً
                    st['fb_visited'][u] = R['id'][:10]
                return False
            log(f'fb pages chunk {k // PAGE_CHUNK + 1} incomplete (rc {rc}), retrying: {txt[-200:]}')
            time.sleep(120)
    for u in load(out, {}).get('pages', {}):
        st['fb_visited'][u] = R['id'][:10]
    return True


UNOPENED = 'لم تُفتح للمتابعة (انقطاع)، تُعاد في الجولة القادمة'


def unopened(row):
    """صفحةٌ كتبت لها fb_follow.py خطأً (لم تُفتح أو انقطع الخطّ عندها)، لا حكمًا من فيسبوك."""
    return str((row or {}).get('status', '')).startswith('error')


def stage_follow(R, d, st):
    if 'to_follow' not in R:
        rows = {r['url']: r for r in fb_pages_report.report(d / 'pages.json', 45)} if (d / 'pages.json').exists() else {}
        pick, weak = [], 0
        for c in R['cands']:
            r = rows.get(c['url'])
            if not r or not r['active']:
                continue
            if c['strong']:
                pick.append({'slug': c['slug'], 'url': c['url'], 'name': r['name'] or c['name']})
            else:
                weak += 1
        R['to_follow'] = pick[:FOLLOW_MAX]
        if weak:
            R['notes'].append(f'{weak} صفحة نشطة اسمها اسم جهة ولم يصنّفها فيسبوك جهةً حكوميّة، فلم تُتابع')
        log(f'fb: {len(rows)} visited, {len(pick)} clear and active, following {len(R["to_follow"])}, {weak} doubtful left')
    out = d / 'follow.json'
    slugs = [c['slug'] for c in R['to_follow']]
    first = True
    for k in range(0, len(slugs), FOLLOW_CHUNK):
        part = [s for s in slugs[k:k + FOLLOW_CHUNK] if load(out, {}).get('pages', {}).get(s, {}).get('status') not in ('followed', 'already')]
        if not part:
            continue
        if not first:
            gap()
        first = False
        sf = d / f'slugs_{k // FOLLOW_CHUNK}.json'
        todo = part
        for attempt in range(3):                   # الخطّ ينقطع أحيانًا: ما لم تُفتح صفحته يُعاد وحده، مرّتين
            save(sf, todo)
            n0 = notes_n(out)
            rc, txt = fb(['fb_follow.py', out, sf], timeout=3600)
            stop = fb_stopped(out, n0, rc)
            todo = [s for s in todo if unopened(load(out, {}).get('pages', {}).get(s))]
            if stop or rc != 0 or not todo or attempt == 2:
                break
            log(f'fb follow: {len(todo)} pages did not open, trying them again')
            time.sleep(120)
        if stop:
            R['notes'].append('فيسبوك: توقّفت المتابعة (' + stop.replace('STOPPED: ', '') + ')')
            log('fb follow stopped: ' + stop)
            break
        if rc != 0 or not all(s in load(out, {}).get('pages', {}) for s in part):      # الأداة لم تكتب نتيجة ما طُلب منها
            fb_failed(R, 'تعطّلت متابعة الصفحات', 'fb_follow.py', rc, txt)
            break
    res = load(out, {}).get('pages', {})
    R['fb'] = [{'name': (res[c['slug']].get('name') or c['name']).strip(), 'url': c['url']}
               for c in R['to_follow'] if res.get(c['slug'], {}).get('status') in ('followed', 'already')]
    lost = [c for c in R['to_follow'] if unopened(res.get(c['slug']))]
    R['notes'] = [n for n in R['notes'] if not n.endswith(UNOPENED)]
    if lost:
        for c in lost:                                # ليست «مزارة»: تعود مرشّحةً في الجولة القادمة
            st.get('fb_visited', {}).pop(c['url'], None)
        R['notes'].append(f'{len(lost)} صفحة رسميّة {UNOPENED}')
    log(f'fb: {len(R["fb"])} followed' + (f', {len(lost)} did not open' if lost else ''))
    return True


def stage_topic(R, d, st):
    names = [x['name'] for x in R.get('fb', []) if x['name']]
    if not names:
        return True
    cfg = SW / 'config.json'
    shutil.copy(cfg, SW / f'config.json.{datetime.now():%Y%m%d}-before-monthly.bak')
    nf = d / 'names.json'
    save(nf, names)
    rc, out = run([PY, HERE / 'sw_add_names.py', nf], timeout=120)
    log(f'topic names: rc={rc} {out.strip()[-200:]}')
    if rc != 0:
        R['notes'].append('لم تُضف أسماء الصفحات إلى تبويب «سوريا» في SocialWatch')
    return True


def gh(args, data=None, timeout=120):
    try:
        r = subprocess.run([GH] + args, input=data, capture_output=True, timeout=timeout, creationflags=NO_WINDOW)
        return r.returncode, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')
    except (OSError, subprocess.TimeoutExpired) as ex:
        return -1, '', str(ex)


def stage_inbox(R, d, st):
    """يكتب الجولة في radar_inbox.json على GitHub مباشرةً (واجهة المحتوى)، فلا يمسّ النسخة المحلّيّة ولا ما فيها من عمل."""
    api = f'repos/{GH_REPO}/contents/{radar.INBOX}'
    for attempt in range(4):
        rc, out, err = gh(['api', api + '?ref=main'])
        if rc == 0:
            j = json.loads(out)
            sha, box = j['sha'], json.loads(base64.b64decode(j['content']).decode('utf-8'))
        elif 'Not Found' in out + err or '404' in err:
            sha, box = None, {'note': 'يكتبه البحث الشهريّ على الحاسوب (tools/discovery/monthly.py)، ويقرؤه رادار المصادر مرّةً لكلّ جولة.', 'runs': []}
        else:
            log(f'inbox read failed: {(out + err)[-300:]}')
            time.sleep(60)
            continue
        box['runs'] = [r for r in box.get('runs', []) if r.get('id') != R['id']][-5:] + [{
            'id': R['id'], 'at': f'{datetime.now():%Y-%m-%d %H:%M}', 'tg_seen': R.get('tg_seen', 0), 'tg': R.get('tg', []),
            'fb_seen': R.get('fb_seen', 0), 'fb': R.get('fb', []), 'note': '؛ '.join(R['notes'])}]
        text = json.dumps(box, ensure_ascii=False, indent=1) + '\n'
        save(d / 'inbox.json', box)
        body = {'message': f'radar inbox: monthly search {R["id"]}', 'branch': 'main', 'content': base64.b64encode(text.encode('utf-8')).decode()}
        if sha:
            body['sha'] = sha
        rc, out, err = gh(['api', '-X', 'PUT', api, '--input', '-'], data=json.dumps(body).encode('utf-8'))
        if rc == 0:
            log('inbox written to GitHub')
            return True
        log(f'inbox write failed (attempt {attempt + 1}): {(out + err)[-300:]}')
        time.sleep(60)
    return False


STAGES = [('tg', stage_tg), ('search', stage_search), ('pages', stage_pages), ('follow', stage_follow), ('topic', stage_topic), ('inbox', stage_inbox)]
FB_STAGES = {'search', 'pages', 'follow', 'topic'}


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    st = load(STATE, {})
    if '--status' in sys.argv:
        print(json.dumps({k: v for k, v in st.items() if k != 'run'}, ensure_ascii=False), '| run:',
              json.dumps({k: v for k, v in (st.get('run') or {}).items() if k in ('id', 'stage', 'notes')}, ensure_ascii=False))
        return
    due = not st.get('last_done') or datetime.strptime(st['last_done'], '%Y-%m-%d') + timedelta(days=EVERY_DAYS) <= datetime.now()
    if not st.get('run') and not due and '--now' not in sys.argv:
        return
    if not take_lock():
        return
    try:
        R = st.get('run')
        if not R:
            R = st['run'] = {'id': f'{datetime.now():%Y-%m-%d-%H%M}', 'stage': 'tg', 'notes': [], 'offset': st.get('offset', 0)}
            save(STATE, st)
            log(f'monthly search {R["id"]} started')
        d = HERE / 'monthly' / R['id']
        d.mkdir(parents=True, exist_ok=True)
        refresh_sources(d)
        names = [n for n, _ in STAGES]
        skip_fb = False
        for name, fn in STAGES[names.index(R['stage']):]:
            R['stage'] = name
            save(STATE, st)
            if name in FB_STAGES and skip_fb:
                continue
            ok = fn(R, d, st)
            save(STATE, st)
            if ok is False:
                if name in FB_STAGES:
                    skip_fb = True                    # فيسبوك متوقّف: تُرفع نتائج تيليغرام وحدها، ويُذكر السبب يوم الجمعة
                    continue
                return                                # الرفع لم يتمّ: يُعاد غدًا من هذه المرحلة
        st['offset'] = R.get('next_offset', st.get('offset', 0))
        st['last_done'] = R['id'][:10]                # اليوم وحده؛ والمعرّف فيه الساعة، فجولتان في يومٍ لا تختلطان
        st['last'] = {k: R.get(k) for k in ('id', 'tg_seen', 'fb_seen', 'notes')} | {'tg': len(R.get('tg', [])), 'fb': len(R.get('fb', []))}
        st['run'] = None
        save(STATE, st)
        log(f'monthly search {R["id"]} finished: {st["last"]}')
    except Exception as ex:
        log(f'error: {type(ex).__name__}: {ex}')
        raise
    finally:
        LOCKF.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
