"""متابعة صفحات من حساب البوت على فيسبوك ببطء، بمنطق socialwatch.follow() نفسه وسجلّاته (follow-list.txt و follow-done.json)."""
import json, random, sys
from pathlib import Path

sys.path.insert(0, r"D:\Work\Bots\SocialWatch")
from sw import api as sw

OUT = Path(sys.argv[1])
SLUGS = ["profile.php?id=100069162221290", "hama.gov.sy", "HamaCityCouncil", "profile.php?id=61574527671962", "profile.php?id=61573391271016",
         "profile.php?id=61576469394649", "SecSyri", "hama.news.money", "Syriaweather12",
         "Alarabiya.syria", "AlekhbariahSY", "enab.baladi", "syrtelevision", "syria.breaking", "AlWatanNewspaper.sy", "presidencysyr"]
if len(sys.argv) > 2:                                    # قائمة صفحات أخرى من ملفّ
    SLUGS = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
res = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"pages": {}, "notes": []}
if not sw.take_lock(wait=900):
    sys.exit(2)                                          # القفل مشغول: يقوله رمز الخروج وحده
done = sw.load(sw.FOLLOW_DONE, {})                       # بعد القفل: قد يكتب SocialWatch في السجلّ ونحن ننتظره
stop = None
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
            for slug in SLUGS:
                if res["pages"].get(slug, {}).get("status") in ("followed", "already"):
                    continue
                name = ""
                try:
                    page.goto(f"https://www.facebook.com/{slug}", wait_until="domcontentloaded", timeout=60000)
                    page.wait_for_timeout(6000)
                    if "/checkpoint" in page.url or "/login" in page.url:
                        stop = "locked or logged out: " + page.url.split("?")[0][-40:]; break
                    try:
                        name = page.locator('div[role="main"] h1').first.inner_text(timeout=5000).strip()
                    except Exception:
                        name = ""
                    labels = dict(page.evaluate(sw.HEADER_JS))
                    if not labels:
                        status = "missing"
                    elif any(t in sw.FOLLOWING for t in labels.values()):
                        status = "already"
                    else:
                        i = next((i for i, t in labels.items() if t == "متابعة" or t == "Follow"), None)
                        if i is None:
                            i = next((i for i, t in labels.items() if t in sw.FOLLOW), None)
                        if i is None:
                            status = "no button"
                        else:
                            page.locator(f'[data-sw="{i}"]').first.click(timeout=10000)
                            page.wait_for_timeout(3500)
                            dialogs = " ".join(page.locator('div[role="dialog"], div[role="alertdialog"]').all_inner_texts())
                            if any(b.lower() in dialogs.lower() for b in sw.BLOCKED):
                                status = "blocked"; stop = "blocked by Facebook: " + dialogs[:160].replace("\n", " ")
                            else:
                                labels = dict(page.evaluate(sw.HEADER_JS))
                                status = "followed" if any(t in sw.FOLLOWING for t in labels.values()) else "unconfirmed"
                except Exception as ex:
                    status = "error: " + type(ex).__name__
                res["pages"][slug] = {"status": status, "name": name}
                done[slug] = status
                sw.save(sw.FOLLOW_DONE, done)
                OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
                sw.log(f"follow (syria pages) {slug}: {status}")
                if stop:
                    break
                page.wait_for_timeout(random.randint(15000, 28000))
        finally:
            ctx.close()
finally:
    sw.drop_lock()
    if stop:
        res["notes"].append("STOPPED: " + stop)
    res["notes"].append("finished")
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
