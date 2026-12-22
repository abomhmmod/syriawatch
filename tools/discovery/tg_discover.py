# -*- coding: utf-8 -*-
"""يبحث في تيليغرام عن القنوات الرسميّة للمؤسّسات السوريّة ولمحافظة حماة خاصّة، ويحكم على رسميّتها بدليل لا بالاسم وحده.

ثلاثة مصادر للمرشّحين:
  1. بحث تيليغرام العامّ (بجلسةٍ في الذاكرة منسوخة من جلسة MsgKeeper، قراءة فقط) بعشرات العبارات.
  2. ما تعيد نشره القنوات الرسميّة المعروفة أو تشير إليه (من صفحات المعاينة العامّة t.me/s، بلا حساب).
  3. ثمّ صفحة المعاينة لكلّ مرشّح: العنوان، الوصف، عدد المشتركين، تاريخ آخر منشور.

الحكم:
  «مؤكَّد»  أعادت نشره أو أشارت إليه قناةٌ رسميّة معروفة، أو موثَّق من تيليغرام، أو في وصفه موقع gov.sy.
  «مرجَّح»  اسمه اسم جهةٍ عامّة ويصف نفسه بالرسميّ، ولا دليل من خارجه.
  «اسم فقط» اسم جهةٍ عامّة بلا أيّ دليل: لا يُضاف، يُعرض للمراجعة.

  python tg_discover.py            (بمفسّر بيئة MsgKeeper)  يكتب tg_candidates.json ويطبع الخلاصة
"""
import asyncio, html, json, os, re, shutil, sys, tempfile, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
MK = Path(r'D:\Work\Bots\MsgKeeper\data')
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36', 'Accept-Language': 'ar'}
HAMA = re.compile(r'حما[ةه]|مصياف|سلمي[ةه]|محرد[ةه]|السقيلبي[ةه]|صوران|الغاب|كفرزيتا|طيب[ةه] الامام|مورك|hama', re.I)
BODY = re.compile(r'^(?:ال)?(?:قناة |الصفحة |صفحة )?(?:الرسمي[ةه] (?:ل|ل\S+ )?)?(?:وزار[ةه]|مديري[ةه]|محافظ[ةه]|مجلس (?:مدين[ةه]|محافظ[ةه]|بلد[ةه]|الشعب|الوزراء)|بلدي[ةه]|الهيئ[ةه]|هيئ[ةه]|المؤسس[ةه]|مؤسس[ةه]|'
                  r'الشرك[ةه] (?:العام[ةه]|السوري[ةه])|شرك[ةه] (?:كهرباء|مياه|الكهرباء|المياه)|فرع|جامع[ةه]|كلي[ةه]|المعهد|معهد|المشفى|مشفى|مستشفى|الهلال الاحمر|الدفاع المدني|قياد[ةه]|الامن الداخلي|'
                  r'مصرف|المصرف|نقاب[ةه]|غرف[ةه]|اتحاد|الاتحاد|المكتب|مكتب|ادار[ةه]|الادار[ةه]|دائر[ةه]|منطق[ةه]|ناحي[ةه]|المحكم[ةه]|القصر العدلي|السجل المدني|الشؤون المدني[ةه]|فرع المرور|الجمارك|'
                  r'مركز (?:خدم[ةه]|صحي|البحوث)|المركز|السوري[ةه] ل|الامان[ةه]|رئاس[ةه]|الرئاس[ةه]|الجمهوري[ةه]|الحكوم[ةه])')
OFFICIAL = re.compile(r'الرسمي|رسمي[ةه]|official', re.I)
GOV = re.compile(r'[\w.-]+\.gov\.sy|[\w.-]+\.edu\.sy', re.I)
NEWSY = re.compile(r'اخبار|أخبار|شبك[ةه]|عاجل|مراسل|نبض|عين |صدى|اعلام |الاعلامي[ةه]? ?$|ميديا|news|tv|فضائي|اذاع[ةه]|صحيف[ةه]|جريد[ةه]|موقع|مرصد|ناشط|تنسيقي[ةه]|للبيع|اعلانات|سوق|عقارات|وظائف|فرص', re.I)
Q_HAMA = ['حماة', 'حماه', 'محافظة حماة', 'مديرية حماة', 'مجلس مدينة حماة', 'مجلس محافظة حماة', 'جامعة حماة', 'صحة حماة', 'تربية حماة', 'كهرباء حماة', 'مياه حماة', 'زراعة حماة', 'شرطة حماة',
          'الأمن الداخلي حماة', 'أوقاف حماة', 'نقل حماة', 'اتصالات حماة', 'تموين حماة', 'التجارة الداخلية حماة', 'صناعة حماة', 'سياحة حماة', 'ثقافة حماة', 'رياضة حماة', 'شباب حماة', 'مشفى حماة',
          'المشفى الوطني حماة', 'الدفاع المدني حماة', 'الطوارئ حماة', 'إطفاء حماة', 'نظافة حماة', 'خدمات حماة', 'فرع حماة', 'ريف حماة', 'السلمية', 'مصياف', 'محردة', 'السقيلبية', 'صوران', 'الغاب',
          'الشؤون المدنية حماة', 'السجل المدني حماة', 'مرور حماة', 'الهجرة والجوازات حماة', 'المصرف حماة', 'غرفة تجارة حماة', 'غرفة صناعة حماة', 'نقابة حماة', 'الهلال الأحمر حماة', 'مالية حماة',
          'عدلية حماة', 'المخابز حماة', 'محروقات حماة', 'سادكوب حماة', 'السورية للتجارة حماة', 'بريد حماة', 'الشؤون الاجتماعية حماة', 'البيئة حماة', 'الموارد المائية حماة', 'الري حماة', 'الآثار حماة',
          'المعلوماتية حماة', 'كلية حماة', 'تعليم حماة', 'امتحانات حماة', 'حماة الرسمية', 'Hama']
Q_SYRIA = ['الجمهورية العربية السورية', 'سوريا الرسمية', 'سورية الرسمية', 'رئاسة الجمهورية', 'رئاسة مجلس الوزراء', 'مجلس الشعب السوري', 'وزارة الداخلية السورية', 'وزارة الدفاع السورية', 'وزارة الخارجية السورية',
           'وزارة الصحة السورية', 'وزارة التربية السورية', 'وزارة التعليم العالي', 'وزارة الطاقة', 'وزارة الكهرباء', 'وزارة النفط', 'وزارة الاقتصاد', 'وزارة المالية السورية', 'وزارة العدل السورية',
           'وزارة الأوقاف السورية', 'وزارة النقل السورية', 'وزارة الاتصالات', 'وزارة الزراعة السورية', 'وزارة الإدارة المحلية', 'وزارة الأشغال العامة', 'وزارة السياحة السورية', 'وزارة الثقافة السورية',
           'وزارة الإعلام السورية', 'وزارة الشؤون الاجتماعية والعمل', 'وزارة الطوارئ', 'وزارة الرياضة والشباب', 'وزارة التنمية الإدارية', 'الهيئة العامة', 'المؤسسة العامة', 'الشركة العامة', 'الشركة السورية',
           'مصرف سورية', 'المصرف التجاري السوري', 'المصرف العقاري', 'السورية للاتصالات', 'السورية للتجارة', 'السورية للمخابز', 'محروقات', 'الجمارك السورية', 'الهجرة والجوازات', 'الأمن الداخلي',
           'الدفاع المدني السوري', 'الهلال الأحمر العربي السوري', 'هيئة الاستثمار السورية', 'هيئة المنافذ', 'الطيران المدني السوري', 'السكك الحديدية', 'المديرية العامة', 'محافظة دمشق', 'محافظة ريف دمشق',
           'محافظة حلب', 'محافظة حمص', 'محافظة اللاذقية', 'محافظة طرطوس', 'محافظة إدلب', 'محافظة درعا', 'محافظة السويداء', 'محافظة القنيطرة', 'محافظة دير الزور', 'محافظة الرقة', 'محافظة الحسكة',
           'جامعة دمشق', 'جامعة حلب', 'الجامعة الافتراضية السورية', 'التعليم العالي سوريا', 'امتحانات سوريا', 'سانا', 'الإخبارية السورية', 'التلفزيون السوري', 'القناة الرسمية سوريا']


def norm(s):
    s = re.sub('[ً-ْٰـ]', '', s or '')
    return re.sub(r'\s+', ' ', re.sub('[إأآٱ]', 'ا', s)).strip()


def get(url, timeout=30):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            return r.read().decode('utf-8', 'replace')
    except Exception:
        return ''


def page_info(user):
    """من صفحة المعاينة العامّة: العنوان، الوصف، المشتركون، آخر منشور؛ وما أُعيد نشره أو أُشير إليه من قنواتٍ أخرى."""
    h = get(f'https://t.me/s/{user}')
    if 'tgme_channel_info' not in h:
        return None
    pick = lambda pat: html.unescape(re.sub(r'<[^>]+>', ' ', (re.search(pat, h, re.S) or [0, ''])[1])).strip()
    title = pick(r'tgme_channel_info_header_title[^>]*>(.*?)</div>')
    desc = pick(r'tgme_channel_info_description[^>]*>(.*?)</div>')
    subs = pick(r'<span class="counter_value">([^<]+)</span>\s*<span class="counter_type">(?:subscribers?|members?)')
    mult = 1000 if subs.upper().endswith('K') else 1000000 if subs.upper().endswith('M') else 1
    try:
        subs_n = int(float(re.sub(r'[^\d.]', '', subs) or 0) * mult)
    except ValueError:
        subs_n = 0
    dates = re.findall(r'<time datetime="([^"]+)"', h)
    last = max(dates)[:10] if dates else ''
    refs = set(m.lower() for m in re.findall(r'tgme_widget_message_forwarded_from_name"\s+href="https://t\.me/([A-Za-z0-9_]{4,})', h))
    refs |= set(m.lower() for m in re.findall(r'href="https://t\.me/([A-Za-z0-9_]{5,})["/?]', h))
    refs.discard(user.lower())
    return {'title': title, 'desc': desc[:400], 'subs': subs_n, 'last': last, 'refs': sorted(refs - {'s', 'joinchat', 'share', 'addstickers', 'proxy', 'iv'})}


async def search(queries):
    from telethon import TelegramClient, functions
    from telethon.errors import FloodWaitError
    from telethon.sessions import SQLiteSession, StringSession
    cfg = json.loads((MK / 'config.json').read_text(encoding='utf-8'))
    tmp = Path(tempfile.mkdtemp())
    shutil.copy(MK / 'telegram.session', tmp / 'copy.session')
    s = SQLiteSession(str(tmp / 'copy.session'))
    string = StringSession.save(s)
    s.close()
    shutil.rmtree(tmp, ignore_errors=True)
    found, done = {}, 0
    async with TelegramClient(StringSession(string), int(cfg['api_id']), cfg['api_hash'], receive_updates=False) as client:
        for q in queries:
            r, flood = None, 0
            for _ in range(2):                                    # مهلةٌ قصيرة يطلبها تيليغرام: تُنتظر وتُعاد العبارة نفسها
                try:
                    r = await client(functions.contacts.SearchRequest(q=q, limit=100))
                    break
                except FloodWaitError as ex:
                    flood = ex.seconds
                    if flood > 90:
                        break
                    await asyncio.sleep(flood + 2)
                except Exception as ex:
                    print('search error', type(ex).__name__)
                    break
            if flood > 90 and r is None:
                print(f'flood wait {flood}s after {done} queries: stopping the search here')
                break
            if r is None:
                continue
            done += 1
            for ch in r.chats:
                u = getattr(ch, 'username', None)
                if not u or not getattr(ch, 'broadcast', False):
                    continue
                e = found.setdefault(u.lower(), {'user': u, 'title': ch.title or '', 'verified': bool(getattr(ch, 'verified', False)),
                                                'scam': bool(getattr(ch, 'scam', False) or getattr(ch, 'fake', False)), 'queries': []})
                e['queries'].append(q)
            await asyncio.sleep(1.3)
    print(f'search: {done} of {len(queries)} queries, {len(found)} channels')
    return found, done


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    # monthly.py يضع في SYRIA_SOURCES نسخةً محدَّثة من sources.json؛ وبدونها ملفّ المستودع (tools/discovery/ → الجذر)
    src = Path(os.environ.get('SYRIA_SOURCES') or HERE.parent.parent / 'sources.json')
    known = json.loads(src.read_text(encoding='utf-8'))['telegram']
    known_ids = {x['id'].lower() for x in known}
    official = {x['id'].lower(): x['name'] for x in known if x.get('tier') == 1}
    # 2. ما تعيد القنوات الرسميّة المعروفة نشره أو تشير إليه
    with ThreadPoolExecutor(6) as ex:
        pages = dict(zip(official, ex.map(page_info, official)))
    referred = {}
    for src, info in pages.items():
        for r in (info or {}).get('refs', []):
            referred.setdefault(r, []).append(official[src])
    print(f'known official channels read: {sum(1 for v in pages.values() if v)} of {len(official)}; they refer to {len(referred)} other channels')
    # 1. البحث العامّ
    queries = Q_HAMA + Q_SYRIA
    found, done = asyncio.run(search(queries))
    for u in referred:
        found.setdefault(u, {'user': u, 'title': '', 'verified': False, 'scam': False, 'queries': []})
    cands = {u: e for u, e in found.items() if u not in known_ids}
    # 3. صفحة كلّ مرشّح
    with ThreadPoolExecutor(6) as ex:
        infos = dict(zip(cands, ex.map(page_info, [e['user'] for e in cands.values()])))
    today = datetime.now(timezone.utc)
    out = []
    for u, e in cands.items():
        info = infos.get(u)
        if not info:
            continue
        title = info['title'] or e['title']
        nt, nd = norm(title), norm(info['desc'])
        age = (today - datetime.fromisoformat(info['last']).replace(tzinfo=timezone.utc)).days if info['last'] else 9999
        body = bool(BODY.search(nt)) and not NEWSY.search(nt)
        refs = referred.get(u, [])
        gov = bool(GOV.search(info['desc']))
        if e['scam'] or not body:
            level = ''
        elif refs or e['verified'] or gov:
            level = 'مؤكَّد'
        elif OFFICIAL.search(nt) or OFFICIAL.search(nd):
            level = 'مرجَّح'
        else:
            level = 'اسم فقط'
        out.append({'id': e['user'], 'name': title, 'desc': info['desc'], 'subs': info['subs'], 'last': info['last'], 'age_days': age, 'verified': e['verified'],
                    'referred_by': refs[:6], 'gov_link': gov, 'hama': bool(HAMA.search(nt) or HAMA.search(nd)), 'level': level, 'queries': e['queries'][:5]})
    out.sort(key=lambda x: (x['level'] != 'مؤكَّد', x['level'] != 'مرجَّح', not x['hama'], -x['subs']))
    (HERE / 'tg_candidates.json').write_text(json.dumps({'at': f'{today:%Y-%m-%d %H:%M}', 'channels': out}, ensure_ascii=False, indent=1), encoding='utf-8')
    live = [x for x in out if x['level'] and x['age_days'] <= 60 and x['subs'] >= 50]
    from collections import Counter
    print('candidates with a readable page:', len(out), '| levels:', dict(Counter(x['level'] or 'ليس جهة' for x in out)))
    print('active (posted within 60 days, 50+ subscribers):', dict(Counter(x['level'] for x in live)), '| of them about Hama:', sum(x['hama'] for x in live))
    for lvl in ('مؤكَّد', 'مرجَّح', 'اسم فقط'):
        rows = [x for x in live if x['level'] == lvl]
        print(f'\n== {lvl} ({len(rows)}) ==')
        for x in rows[:70]:
            print(f"  {'[حماة] ' if x['hama'] else ''}{x['name'][:55]} @{x['id']} · {x['subs']:,} · {x['last']}" + (f" · أشارت إليه: {'، '.join(x['referred_by'][:2])}" if x['referred_by'] else '') + (' · موثَّق' if x['verified'] else '') + (' · gov.sy' if x['gov_link'] else ''))

    return 0 if done * 2 >= len(queries) else 3           # أقلّ من نصف العبارات بُحث بها: النتائج مكتوبة، والجولة ناقصة


if __name__ == '__main__':
    sys.exit(main())
