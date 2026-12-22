"""إلغاء متابعة صفحات من حساب البوت على فيسبوك ببطء (عكس fb_follow.py)، تحت قفل SocialWatch.
  python fb_unfollow.py OUT.json SLUGS.json [عدد أقصى]
يسجّل لكلّ صفحة ما رآه من أزرار ونوافذ، ليُعرف شكل الواجهة إن تغيّر."""
import json, random, re, sys
from pathlib import Path

sys.path.insert(0, r"D:\Work\Bots\SocialWatch")
from sw import api as sw

OUT = Path(sys.argv[1])
SLUGS = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
LIMIT = int(sys.argv[3]) if len(sys.argv) > 3 else 999
UNFOLLOW = re.compile(r"إلغاء المتابعة|Unfollow", re.I)
UNLIKE = re.compile(r"إلغاء الإعجاب|Unlike", re.I)
UPDATE = re.compile(r"^(تحديث|Update|حفظ|Save|تم|Done)$")
res = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"pages": {}, "notes": []}
if not sw.take_lock(wait=900):
    sys.exit(2)                                          # القفل مشغول: يقوله رمز الخروج وحده
done = sw.load(sw.FOLLOW_DONE, {})                       # بعد القفل: قد يكتب SocialWatch في السجلّ ونحن ننتظره
stop = None
MENU_JS = """() => [...document.querySelectorAll('div[role="dialog"] [role="radio"], div[role="dialog"] [role="button"], div[role="dialog"] [role="menuitem"], div[role="dialog"] [role="menuitemradio"], div[role="menu"] [role="menuitem"], div[role="menu"] [role="menuitemradio"], div[role="dialog"] [role="checkbox"], div[role="dialog"] [role="switch"]')]
  .map((b, i) => { b.setAttribute('data-un', i); return [i, b.getAttribute('role'), ((b.getAttribute('aria-label') || '') + ' ~ ' + (b.innerText || '')).trim().slice(0, 90), b.getAttribute('aria-checked')]; })"""


def click_item(page, pattern, exact=False):
    items = page.evaluate(MENU_JS)
    for i, role, text, checked in items:
        parts = [x.strip() for x in text.split("~")]
        if any((pattern.fullmatch(x) if exact else pattern.search(x)) for x in parts if x):
            page.locator(f'[data-un="{i}"]').first.click(timeout=10000)
            page.wait_for_timeout(2500)
            return True, items
    return False, items


try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        ctx = sw.browser(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            if not sw.has_cookie(page, "https://www.facebook.com", "c_user"):
                stop = "logged out"; raise SystemExit
            page.goto("https://www.facebook.com/me", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(4000)
            account = sw.load(sw.CONFIG, {}).get("facebook", {}).get("account", "")
            if not account or account not in page.url:
                stop = "another account"; raise SystemExit
            n = 0
            for slug in SLUGS:
                if res["pages"].get(slug, {}).get("status") in ("unfollowed", "not followed"):
                    continue
                if n >= LIMIT:
                    break
                n += 1
                seen = {}
                try:
                    page.goto(f"https://www.facebook.com/{slug}", wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(6000)
                    if "/checkpoint" in page.url or "/login" in page.url:
                        stop = "locked or logged out: " + page.url.split("?")[0][-40:]; break
                    labels = dict(page.evaluate(sw.HEADER_JS))
                    seen["header"] = [t[:30] for t in labels.values()][:14]
                    i = next((i for i, t in labels.items() if t in sw.FOLLOWING), None)
                    if not labels:
                        status = "missing"
                    elif i is None:
                        status = "not followed"
                    else:
                        page.locator(f'[data-sw="{i}"]').first.click(timeout=10000)
                        page.wait_for_timeout(3500)
                        dlg = page.locator('div[role="dialog"]').filter(has_text=re.compile("إعدادات المتابعة|Follow settings")).last
                        radios = dlg.locator('input[type="radio"]')
                        seen["radios"] = radios.count()
                        if radios.count() >= 3:                      # افتراضي · المفضلة · إلغاء المتابعة
                            dlg.get_by_text(re.compile(r"^(إلغاء المتابعة|Unfollow)$")).first.click(timeout=10000)
                            page.wait_for_timeout(1200)
                            if radios.nth(2).get_attribute("aria-checked") != "true":
                                radios.nth(2).click(force=True, timeout=10000)
                                page.wait_for_timeout(1200)
                            seen["checked"] = [radios.nth(k).get_attribute("aria-checked") for k in range(3)]
                            if seen["checked"][2] == "true":
                                dlg.locator('[role="button"][aria-label="تحديث"], [role="button"][aria-label="Update"]').first.click(timeout=10000)
                                page.wait_for_timeout(4000)
                        else:                                        # واجهةٌ أخرى: قائمة فيها «إلغاء المتابعة» أو «إلغاء الإعجاب»
                            ok, items = click_item(page, UNFOLLOW)
                            if not ok:
                                ok, items = click_item(page, UNLIKE)
                            seen["menu1"] = [f"{x[1]}|{x[2]}|{x[3]}" for x in items][-25:]
                            if ok:
                                click_item(page, UPDATE, exact=True)
                        page.keyboard.press("Escape")
                        page.wait_for_timeout(2500)
                        labels = dict(page.evaluate(sw.HEADER_JS))
                        seen["after"] = [t[:30] for t in labels.values()][:14]
                        if any(t in sw.FOLLOWING for t in labels.values()):
                            status = "still followed"
                        else:
                            status = "unfollowed"
                except Exception as ex:
                    status = "error: " + type(ex).__name__ + " " + str(ex)[:120]
                res["pages"][slug] = {"status": status, "seen": seen}
                if status in ("unfollowed", "not followed"):
                    done[slug] = "unfollowed"
                    sw.save(sw.FOLLOW_DONE, done)
                OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
                sw.log(f"unfollow (countryside pages) {slug}: {status}")
                if stop:
                    break
                page.wait_for_timeout(random.randint(9000, 16000))
        finally:
            ctx.close()
finally:
    sw.drop_lock()
    if stop:
        res["notes"].append("STOPPED: " + stop)
    res["notes"].append("finished")
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
