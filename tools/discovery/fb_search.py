"""بحث في فيسبوك عن صفحات المصادر بحساب البوت (ملفّ متصفّح SocialWatch)، ببطء، وتحت قفل التشغيل نفسه. قراءة فقط."""
import json, random, re, sys, time
from pathlib import Path
from urllib.parse import quote, urlparse, parse_qs

sys.path.insert(0, r"D:\Work\Bots\SocialWatch")
from sw import api as sw

MODE, OUT = sys.argv[1], Path(sys.argv[2])
QUERIES = ["الشركة العامة لكهرباء حماة", "كهرباء حماة", "مديرية التجارة الداخلية وحماية المستهلك حماة", "حماية المستهلك حماة", "نشرة أسعار حماة",
           "سوق الهال حماة", "مؤسسة مياه حماة", "محروقات حماة", "مخابز حماة", "مديرية نقل حماة", "اتصالات حماة", "السورية للتجارة حماة",
           "مجلس مدينة حماة", "أخبار حماة", "حماة الآن", "جمعية الصاغة حماة", "سعر الدولار حماة", "مديرية زراعة حماة", "الدفاع المدني حماة",
           "الشركة السورية للكهرباء", "وزارة التجارة الداخلية وحماية المستهلك", "جمعية الصاغة دمشق", "الشركة السورية للبترول", "الأرصاد الجوية السورية",
           "أسعار الخضار والفواكه سوريا"]
DEEP = MODE == "deep"                                    # بحثٌ أعمق: تمريرٌ أكثر وحتّى 40 نتيجة للعبارة
if MODE in ("search", "deep") and len(sys.argv) > 3:               # قائمة عبارات أخرى من ملفّ
    QUERIES = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
CARDS = """() => {
  const seen = new Set(), out = [];
  for (const c of document.querySelectorAll('div[role="feed"] div[role="article"], div[role="feed"] > div')) {
    const a = [...c.querySelectorAll('a[href]')].find(a => /facebook\\.com\\/(?!search|hashtag|groups\\/|watch|events|marketplace|help|policies|privacy)/.test(a.href) && (a.innerText || '').trim());
    if (!a) continue;
    const u = a.href;
    if (seen.has(u.split('?')[0] + (u.match(/[?&]id=\\d+/) || ['']))) continue;
    seen.add(u.split('?')[0] + (u.match(/[?&]id=\\d+/) || ['']));
    out.push({href: u, name: a.innerText.trim().slice(0, 90), text: c.innerText.replace(/\\s*\\n\\s*/g, ' | ').slice(0, 700)});
  }
  return out;
}"""


def clean(u):
    q = urlparse(u)
    if q.path.rstrip("/").endswith("profile.php"):
        return "https://www.facebook.com/profile.php?id=" + (parse_qs(q.query).get("id") or [""])[0]
    return "https://www.facebook.com" + q.path.rstrip("/")


def stopped(page):
    return "/checkpoint" in page.url or "/login" in page.url


res = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"search": {}, "pages": {}, "notes": []}
if not sw.take_lock(wait=900):
    sys.exit(2)                                          # القفل مشغول: يقوله رمز الخروج وحده، فلا تبقى في الملفّ ملاحظةٌ تُقرأ بعد أن تنجح الإعادة
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = sw.browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            if not sw.has_cookie(page, "https://www.facebook.com", "c_user"):
                res["notes"].append("logged out"); raise SystemExit
            page.goto("https://www.facebook.com/me", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(4000)
            account = sw.load(sw.CONFIG, {}).get("facebook", {}).get("account", "")
            res["notes"].append("account ok" if account and account in page.url else "another account or unknown")
            if stopped(page) or (account and account not in page.url):
                raise SystemExit
            if MODE in ("search", "deep"):
                for q in QUERIES:
                    if q in res["search"]:
                        continue
                    page.goto("https://www.facebook.com/search/pages/?q=" + quote(q), wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(random.randint(5000, 7000))
                    if stopped(page):
                        res["notes"].append("stopped at search: " + page.url.split("?")[0][-40:]); break
                    for _ in range(4 if DEEP else 1):
                        page.mouse.wheel(0, 2500); page.wait_for_timeout(2500 if not DEEP else random.randint(1800, 2600))
                    cards = page.evaluate(CARDS)
                    for c in cards:
                        c["href"] = clean(c["href"])
                    res["search"][q] = cards[:40 if DEEP else 12]
                    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
                    page.wait_for_timeout(random.randint(4000, 8000))
            else:
                todo = [u for u in json.loads(Path(sys.argv[3]).read_text(encoding="utf-8")) if u not in res["pages"]]
                for u in todo:
                    times = []

                    def grab(r):
                        try:
                            if "graphql" in r.url or r.request.resource_type == "document":
                                times.extend(int(x) for x in re.findall(r'"creation_time":(\d{10})', r.text()))
                        except Exception:
                            pass
                    page.on("response", grab)
                    page.goto(u, wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(random.randint(5000, 6500))
                    if stopped(page):
                        res["notes"].append("stopped at page: " + page.url.split("?")[0][-40:]); break
                    page.mouse.wheel(0, 3000); page.wait_for_timeout(3000)
                    page.remove_listener("response", grab)
                    page.mouse.wheel(0, 3000); page.wait_for_timeout(2500)
                    full = page.inner_text("body")
                    body = full[:6000]
                    now = time.time()
                    ts = sorted(set(t for t in times if 1_500_000_000 < t <= now + 86400))
                    fol = re.search(r"([\d.,٫]+\s*(?:ألف|مليون|K|M)?)\s*(?:متابع|follower)", body)
                    likes = re.search(r"([\d.,٫]+\s*(?:ألف|مليون|K|M)?)\s*(?:تسجيل إعجاب|إعجاب|like)", body)
                    title = page.title()
                    res["pages"][u] = {"title": title[:90], "followers": fol.group(1).strip() if fol else "", "likes": likes.group(1).strip() if likes else "",
                                       "posts_seen": len(ts), "last_days": round((now - ts[-1]) / 86400, 1) if ts else None,
                                       "in7": sum(1 for t in ts if now - t < 7 * 86400), "in30": sum(1 for t in ts if now - t < 30 * 86400),
                                       "intro": re.sub(r"\s*\n\s*", " | ", body[:500]),
                                       "sample": re.sub(r"\s*\n\s*", " | ", full[500:5500])}
                    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
                    page.wait_for_timeout(random.randint(4000, 8000))
        finally:
            ctx.close()
finally:
    sw.drop_lock()
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
