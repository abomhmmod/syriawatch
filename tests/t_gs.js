// تجربة مستقبِل السؤال والجواب (apps-script/Code.gs) على الحاسوب، ببدائل لخدمات Apps Script.
//   node tests/t_gs.js                 فحوص بلا نموذج ولا شبكة، على عيّنة tests/sample (تصنعها make_sample.py)
//   node tests/t_gs.js --net           الفحوص نفسها على بيانات البوت الحيّة من GitHub
//   node tests/t_gs.js --live "سؤال"   يجيب عن السؤال فعلًا (يحتاج GEMINI_API_KEY في البيئة؛ وDIR_LOCAL=directory لأدلّةٍ لم تُرفع)
const fs = require('fs'), path = require('path'), vm = require('vm'), cp = require('child_process');

const NETWORK = process.argv.slice(2).some(a => ['--net', '--live', '--quick', '--plan'].includes(a));
const PYTHON = process.env.PYTHON ? [process.env.PYTHON] : process.platform === 'win32' ? ['py', '-3'] : ['python3'];
const SAMPLE = path.join(__dirname, 'sample'), asked = [];
const damDay = ts => new Date(ts * 1000 + 3 * 3600e3).toISOString().slice(0, 10);
let sampleNews = null;
/** المستودع من العيّنة: أخبارها تُزاح ليكون أحدثها قبل ساعة. */
function sample(url) {
  asked.push(url);
  const rel = (url.split('/syriawatch/main/')[1] || '');
  const yes = text => ({getResponseCode: () => 200, getContentText: () => text});
  const file = rel === 'state.json' ? 'state.json' : rel.replace(/^directory\//, 'dir-');
  if (rel.startsWith('news/')) {
    if (!sampleNews) {
      sampleNews = fs.readFileSync(path.join(SAMPLE, 'news.jsonl'), 'utf8').split('\n').filter(Boolean).map(l => JSON.parse(l));
      const shift = Math.floor(Date.now() / 1000) - 3600 - Math.max(...sampleNews.map(r => r.ts));
      sampleNews.forEach(r => { r.ts += shift; });
    }
    const rows = sampleNews.filter(r => 'news/' + damDay(r.ts) + '.jsonl' === rel);
    if (rows.length) return yes(rows.map(r => JSON.stringify(r)).join('\n'));
  } else if (rel && !rel.startsWith('emb/') && fs.existsSync(path.join(SAMPLE, file))) return yes(fs.readFileSync(path.join(SAMPLE, file), 'utf8'));
  if (!rel) throw new Error('a check asked for the network: ' + url);
  return {getResponseCode: () => 404, getContentText: () => 'Not Found'};
}

function fetch(url, o) {
  o = o || {};
  if (!NETWORK) return sample(url);
  const own = process.env.DIR_LOCAL && /\/directory\/([a-z]+\.jsonl)$/.exec(url);      // أدلّةٌ بُنيت على الحاسوب ولم تُرفع بعد
  if (own && fs.existsSync(path.join(process.env.DIR_LOCAL, own[1]))) return {getResponseCode: () => 200, getContentText: () => fs.readFileSync(path.join(process.env.DIR_LOCAL, own[1]), 'utf8')};
  const headers = Object.assign({}, o.headers || {});
  if (o.contentType) headers['Content-Type'] = o.contentType;
  const r = cp.spawnSync(PYTHON[0], [...PYTHON.slice(1), '-I', path.join(__dirname, '_fetch.py')],
    {input: JSON.stringify({url, method: o.method || 'get', headers, payload: o.payload == null ? null : o.payload}), encoding: 'utf8', maxBuffer: 1 << 28});
  let out = {code: 0, text: ''};
  try { out = JSON.parse(r.stdout); } catch (e) {}
  return {getResponseCode: () => out.code, getContentText: () => out.text};
}
let locks = 0;             // القفل الممسوك الآن
const store = {GEMINI_API_KEY: process.env.GEMINI_API_KEY || '', CHAT_ID: '1', TELEGRAM_TOKEN: ''};
// البيانات الخاصّة: بدل Drive مجلّدٌ على الحاسوب (PRIV_DIR)، فيه hay.jsonl وملفّات social-YYYY-MM-DD.jsonl.
let PRIV_DIR = process.env.PRIV_DIR || '';
const privFiles = () => (PRIV_DIR && fs.existsSync(PRIV_DIR) ? fs.readdirSync(PRIV_DIR).filter(n => /\.jsonl$/.test(n)) : []);
const setPriv = dir => { PRIV_DIR = dir; store.PRIV_FILES = JSON.stringify(Object.fromEntries(privFiles().map(n => [n, 'id-' + n]))); };
const ctx = {
  UrlFetchApp: {fetch, fetchAll: reqs => reqs.map(q => fetch(q.url, q))},
  PropertiesService: {getScriptProperties: () => ({getProperty: k => store[k] || null, setProperty: (k, v) => { store[k] = v; }})},
  Utilities: {computeDigest: (alg, str) => [...require('crypto').createHash('sha256').update(str, 'utf8').digest()].map(x => (x > 127 ? x - 256 : x)),
    DigestAlgorithm: {SHA_256: 1}, Charset: {UTF_8: 1},
    newBlob: t => (typeof t === 'string' ? {getBytes: () => [...Buffer.from(t, 'utf8')].map(x => (x > 127 ? x - 256 : x))}
      : {getBytes: () => t, getDataAsString: () => Buffer.from(t.map(x => x & 255)).toString('utf8')}),
    computeHmacSha256Signature: (data, key) => [...require('crypto').createHmac('sha256', Buffer.from(key.map(x => x & 255))).update(Buffer.from(data.map(x => x & 255))).digest()].map(x => (x > 127 ? x - 256 : x)),
    base64Encode: a => Buffer.from(a.map(x => x & 255)).toString('base64'),
    base64Decode: s => [...Buffer.from(s, 'base64')].map(x => (x > 127 ? x - 256 : x)),
    getUuid: () => require('crypto').randomUUID(), MacAlgorithm: {HMAC_SHA_512: 512},
    computeHmacSignature: (alg, data, key) => [...require('crypto').createHmac('sha512', Buffer.from(key.map(x => x & 255))).update(Buffer.from(data.map(x => x & 255))).digest()].map(x => (x > 127 ? x - 256 : x)), sleep: ms => Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, NETWORK ? ms : 1), formatDate: (d, tz, f) => { const s = new Date(d.getTime() + 3 * 3600e3).toISOString(); return f.length > 10 ? s.slice(0, 16).replace('T', ' ') : s.slice(0, 10); }},
  LockService: {getScriptLock: () => ({tryLock: () => (locks++, true), releaseLock: () => { locks--; }})},
  ContentService: {createTextOutput: t => ({setMimeType: () => t}), MimeType: {JSON: 1}},
  ScriptApp: {getOAuthToken: () => 'x', getProjectTriggers: () => [], newTrigger: () => ({timeBased: () => ({everyMinutes: () => ({create: () => {}})})})},
  Logger: {log: console.log}, console, Date, JSON, Math, Number, String, Object, Array, RegExp, Error,
};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'apps-script', 'Code.gs'), 'utf8'), ctx);
const run = code => vm.runInContext(code, ctx);
ctx.HOST_READ = names => Object.fromEntries(names.filter(n => fs.existsSync(path.join(PRIV_DIR, n))).map(n => [n, fs.readFileSync(path.join(PRIV_DIR, n), 'utf8')]));
run('privRead_ = function (names, idx) { return HOST_READ(names.filter(function (n) { return idx[n]; })); }');
setPriv(PRIV_DIR);
// بصمات الأخبار من مجلّدٍ على الحاسوب (EMB_DIR، مثل emb/ قبل رفعه) بدل المستودع
if (process.env.EMB_DIR) {
  ctx.HOST_EMB = days => { const o = {}; for (let i = 0; i < days; i++) { const f = path.join(process.env.EMB_DIR, new Date(Date.now() + 3 * 3600e3 - i * 864e5).toISOString().slice(0, 10) + '.jsonl'); if (fs.existsSync(f)) fs.readFileSync(f, 'utf8').split('\n').forEach(l => { if (l) { const e = JSON.parse(l); o[e.id] = e.v; } }); } return o; };
  run('loadEmb_ = function (days) { return HOST_EMB(days); }');
}

if (process.argv[2] === '--quick') {          // يطبع جواب كلّ زرٍّ من أزرار البيانات كما سيُرسل (PRIV_DIR لأرقام الحيّ)
  for (const label of run('KEYS').flat()) {
    ctx.Q = label;
    const a = run('quick_(Q)');
    console.log('\n===== ' + label + (a ? ' · ' + a.length + ' حرفًا' : ' · يمرّ بالنموذج: ' + run('ASK[Q]')) + '\n' + (a || ''));
  }
  process.exit(0);
}
if (process.argv[2] === '--plan') {           // كيف يقسّم النموذج الحقيقيّ سؤالًا يجمع الخاصّ والعامّ (يُرسل نصّ السؤال وحده، والقسم الخاصّ هنا فارغ)
  ctx.LOG = o => console.log(JSON.stringify(o, null, 1));
  store.VAULT_ID = 'x';
  run('var _g = gemini_; gemini_ = function (p, s) { var o = _g(p, s); LOG(o); return o; }; vaultOpen_ = function () { return {index: [], vals: {}}; }');
  for (const q of process.argv.slice(3)) { ctx.Q = q; console.log('\n❓ ' + q); console.log('→ يبقى للجواب العاديّ: ' + run('vaultAsk_("t", "1", Q)')); }
  process.exit(0);
}
if (process.argv[2] === '--live') {
  let qs = process.argv.slice(3);
  if (process.env.DEBUG) {                     // يطبع لكلّ استدعاء: عدد المنشورات وما طلبه النموذج وأسطره
    ctx.DBG = (p, o) => { const sec = p.slice(p.indexOf('=== المنشورات')); const hits = (sec.match(/العصائب|تل ?حدي/g) || []).length;
      console.log('  · prompt ' + p.length + ' chars, posts ' + (sec.match(/\n\[\d+\] /g) || []).length + ', mentions of details: ' + hits + ' → ' + JSON.stringify(o && {found: o.found, more: o.more, query: o.query, lines: (o.lines || []).map(l => l.ref + ': ' + l.text.slice(0, 70))})); };
    run('var _gd = gemini_; gemini_ = function (p, s) { var o = _gd(p, s); DBG(p, o); return o; }');
  }
  if (qs[0] === '--models') { ctx.MODELS = qs[1].split(','); run('MODELS = this.MODELS'); qs = qs.slice(2); }
  for (const q of qs) {
    ctx.Q = q;
    const t = Date.now();
    run('ANS_QUERY = ""');
    ctx.OPTS = {prev: run('lastTurn_()')};
    if (!run('isFollow_(Q, OPTS.prev)')) ctx.OPTS = {};          // كما في handle_: تتمّةٌ لما قبلها في نصف ساعة
    const a = run('answer_(Q, OPTS)');
    ctx.A = a;
    run('saveTurn_(ANS_QUERY || Q, A)');
    console.log('\n❓ ' + q + (ctx.OPTS.prev ? ' (تتمّة)' : '') + '\n' + a + '\n   [' + ((Date.now() - t) / 1000).toFixed(0) + ' ث · ' + (store.AI_LAST || '—') + ']');
  }
  process.exit(0);
}

let fails = 0;
const check = (name, ok, extra) => { console.log((ok ? 'ok   ' : 'FAIL ') + name + (ok ? '' : ' ' + (extra || ''))); if (!ok) fails++; };
check('norm: letters unified, marks dropped', run('norm_("وِزَارَةُ الصِّحَّة — إدارةٌ")') === 'وزاره الصحه اداره');
check('tokens: stop words and prefixes removed', JSON.stringify(run('tokens_("ما آخر أخبار وزارة الصحة اليوم؟")')) === JSON.stringify(['وزاره', 'صحه']), JSON.stringify(run('tokens_("ما آخر أخبار وزارة الصحة اليوم؟")')));
check('line: leading bullet and reference numbers dropped, phone tokens kept', run('line_("• العميد السعود [4] من حماة [1, 9] ورقمه [هاتف-2].")') === 'العميد السعود من حماة ورقمه [هاتف-2].', run('line_("• العميد السعود [4] من حماة [1, 9] ورقمه [هاتف-2].")'));
check('num: thousands and decimals', run('num_(15700)') === '15,700' && run('num_(151.5)') === '151.50' && run('num_(2500.4, 0)') === '2,500');
check('esc and tidy', run('esc_("a<b>&")') === 'a&lt;b&gt;&amp;' && run('tidy_("**عنوان**\\n\\n\\n\\nسطر")') === 'عنوان\n\nسطر');
ctx.P = [
  {name: 'وزارة الصحة', title: 'افتتاح مركز صحي في حمص', text: 'افتتحت وزارة الصحة مركزًا', ts: Date.now() / 1000 - 3600, tier: 1, url: 'u1'},
  {name: 'وزارة التربية والتعليم', title: 'نتائج مسابقة', text: 'اعتمدت الوزارة النتائج', ts: Date.now() / 1000 - 1800, tier: 1, url: 'u2'},
  {name: 'سانا', title: 'وزير الصحة يبحث التعاون', text: 'بحث وزير الصحة مع نظيره', ts: Date.now() / 1000 - 7200, tier: 2, url: 'u3'},
  {name: 'محافظة حماة', title: 'تعبيد طريق', text: 'أنهت المحافظة تعبيد الطريق', ts: Date.now() / 1000 - 600, tier: 1, url: 'u4'}];
const r1 = run('rank_("ما آخر أخبار وزارة الصحة؟", P.slice(), 10)').map(p => p.url);
check('rank: the ministry itself first among matches, unrelated posts left out', r1.includes('u1') && r1.includes('u3') && !r1.includes('u4'), r1.join());
check('rank: source-name match outweighs a common word', run('rank_("وزارة الصحة", P.slice(), 1)')[0].url === 'u1');
check('rank: a question with no keywords gets the newest posts', run('rank_("ما هو الجديد اليوم؟", P.slice(), 3)').map(p => p.url).join() === 'u4,u2,u1');

const state = run('getJson_(RAW + "state.json")');
ctx.S = state;
const facts = run('facts_(S)');
check('facts sheet: market, official, gold, fuel, weather, prayer, basket', ['سعر السوق', 'الدولار الأمريكيّ USD', 'السعر الرسميّ', 'الذهب، ', 'بنزين 95', 'ربطة الخبز', 'طقس حماة', 'المغرب', 'مسجدك', 'سلّة حماة'].every(x => facts.includes(x))
  && /سلّة حماة[^\n]*\n- [^\n]+ \[[^\]\n]+\]: [\d,.]+/.test(facts), facts.slice(0, 300));   // مادّةٌ مسعَّرة واحدة على الأقلّ: ما يرصده البرنامج يتبدّل من شهرٍ إلى شهر
const approx = JSON.parse(JSON.stringify(state));
approx.cache.prayer.data.approx = true;
ctx.S2 = approx;
check('prayer: approximate times are called approximate, by the button and in the facts sheet; official ones are not', /≈ تقريبيّة/.test(run('qPrayer_(S2)')) && !/بحساب تطبيق «مسجدك»/.test(run('qPrayer_(S2)'))
  && /مواقيت الصلاة[^\n]*تقريبيّة/.test(run('facts_(S2)')) && !/تقريبيّة/.test(run('qPrayer_(S)')) && !/مواقيت الصلاة[^\n]*تقريبيّة/.test(facts));
const dd = k => damDay(Date.now() / 1000 + k * 86400);
approx.cache.weather.data.days = [-1, 0, 1].map(k => Object.assign({}, state.cache.weather.data.days[0], {date: dd(k)}));
const wl = run('facts_(S2)').split('\n').find(l => l.startsWith('طقس حماة'));
check('weather: yesterday is not called today', wl.includes('يوم ' + dd(-1)) && !wl.includes('اليوم ' + dd(-1)) && wl.includes('اليوم ' + dd(0)) && wl.includes('غدًا ' + dd(1)), wl);
check('facts sheet is compact', facts.length < 9000, facts.length);
const news = run('loadNews_(3)');
check('news archive loads from the repository', news.length > 100 && news[0].name && news[0].ts, news.length);
ctx.N = news;
const r2 = run('rank_("ماذا نشرت محافظة حماة؟", N, 28)');
check('rank on the real archive: Hama governorate posts found', r2.length > 0 && r2.some(p => /حماة|حماه/.test(p.name)), r2.slice(0, 5).map(p => p.name).join(' | '));
// ---------- البيانات الخاصّة: مجلّدٌ تجريبيّ بأسماء وأرقام مصطنعة
const os = require('os'), tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'priv-'));
process.on('exit', () => fs.rmSync(tmp, {recursive: true, force: true}));       // ولو توقّف الملفّ في وسطه
const today = new Date(Date.now() + 3 * 3600e3).toISOString().slice(0, 10), nowTs = Math.floor(Date.now() / 1000);
fs.writeFileSync(path.join(tmp, 'hay.jsonl'), [
  {id: 'hay:1', kind: 'hay', source: 'دليل الحيّ (تجربة)', title: 'أرقام ضروريّة › مراكز الغاز', text: 'المركز: مركز غاز الزيتونة · المكان: شارع الورد · الرقم: 0999123456 · أين ورد: 2026-11-08 إلى 2026-11-23', url: ''},
  {id: 'hay:2', kind: 'hay', source: 'دليل الحيّ (تجربة)', title: 'أرقام ضروريّة › حِرفيّون', text: 'الخدمة: معلّم صحّيّة · الرقم: ٠٩٤٤ ٥٥٥ ٦٦٦ · واتساب wa.me/963955000111 · سجّل 1025 اسمًا بسعر 115 ليرة', url: ''},
].map(x => JSON.stringify(x)).join('\n') + '\n');
fs.writeFileSync(path.join(tmp, 'social-' + today + '.jsonl'), [
  {id: 'fb:1', n: 'أخبار حيّ الزيتونة', k: 'فيسبوك', t: 'انقطاع المياه عن حيّ الزيتونة حتّى المساء بسبب إصلاح الخطّ الرئيس', u: 'https://facebook.com/1', ts: nowTs - 600},
  {id: 'x:2', n: 'مراسل تجريبيّ', k: 'X', t: 'افتتاح سوق جديد في المدينة', u: 'https://x.com/2', ts: nowTs - 900},
].map(x => JSON.stringify(x)).join('\n') + '\n');
setPriv(tmp);
const pv = run('loadPrivate_(3)');
check('private: guide entries and followed pages load from the private folder', pv.hay.length === 2 && pv.social.length === 2 && pv.hay[0].hay && pv.social[0].tier === 3 && /غير رسميّ/.test(pv.social[0].name), JSON.stringify(pv).slice(0, 200));
let seen = '';
ctx.FAKE = p => {
  seen = p;
  const n = (p.match(/\[(\d+)\] دليل الحيّ \(تجربة\)\n[^\n]*مركز غاز الزيتونة/) || [])[1], m = (p.match(/\[(\d+)\] أخبار حيّ الزيتونة/) || [])[1];
  return {found: true, lines: [{text: 'مركز غاز الزيتونة في شارع الورد، رقمه [هاتف-1] (من مجموعات الحيّ)', ref: Number(n)},
    {text: 'معلّم الصحّيّة: هاتف-٢ وواتساب [ هاتف-3 ]', ref: Number(n)}, {text: 'بحسب صفحة أخبار حيّ الزيتونة: انقطاع المياه حتّى المساء', ref: Number(m)}]};
};
run('qvec_ = function () { return null; }');        // الفحوص بلا نموذج: بلا بصمة سؤال، فالبحث بالكلمات وحده
ctx.realGemini = run('gemini_');
run('gemini_ = function (p, s) { return FAKE(p); }');
ctx.Q = 'ما رقم مركز الغاز ومعلّم الصحّيّة؟ وهل انقطعت المياه في حيّ الزيتونة؟';
const ans = run('answer_(Q)');
check('private: no phone number of the guide reaches the model', !/0999123456|٠٩٤٤|963955000111/.test(seen) && /\[هاتف-1\]/.test(seen) && /\[هاتف-3\]/.test(seen), (seen.match(/مركز غاز الزيتونة[^\n]*/) || [''])[0]);
check('private: dates and short amounts in the guide are not masked', /2026-11-08 إلى 2026-11-23/.test(seen) && /1025 اسمًا بسعر 115/.test(seen));
check('private: the numbers come back in the answer, in every form of the token', ans.includes('رقمه 0999123456') && ans.includes('٠٩٤٤ ٥٥٥ ٦٦٦') && ans.includes('963955000111') && !/هاتف-/.test(ans), ans);
check('private: guide line has a plain source label, page line has its link', ans.includes('<i>↗ دليل الحيّ</i>') && ans.includes('<a href="https://facebook.com/1">↗ أخبار حيّ الزيتونة</a>'), ans);
check('private: the followed page is marked unofficial in the prompt', /أخبار حيّ الزيتونة \(فيسبوك، غير رسميّ\)/.test(seen));
setPriv('');
run('answer_(Q)');
check('private: without private files the answer still works from public data', !/مركز غاز الزيتونة/.test(seen) && seen.includes('=== البيانات ==='));
run('gemini_ = realGemini');
// ---------- البحث بالمعنى، وتذكّر المحادثة، والجولة الثانية، والنت (2026-12-04)
const b64 = v => Buffer.from(v.map(x => x & 255)).toString('base64');
const unit = v => { const n = Math.hypot(...v); return v.map(x => x / n); };
ctx.SP = [
  {id: 'a', name: 'سانا', title: '', text: 'استشهاد عدد من ضباط الجيش في السعودية', ts: 100, tier: 2, ev: b64([127, 0, 0, 0])},
  {id: 'b', name: 'نبض حماة', title: '', text: 'ارتقاء العميد محمد السعود القيادي السابق في العصائب الحمراء', ts: 200, tier: 3, ev: b64([110, 60, 0, 0])},
  {id: 'c', name: 'الليرة اليوم', title: '', text: 'سعر الدولار في السوق', ts: 300, tier: 3, ev: b64([0, 0, 127, 0])},
  {id: 'd', name: 'صفحة بلا بصمة', title: '', text: 'منشور قديم', ts: 50, tier: 3}];
ctx.QV = unit([1, 0.3, 0, 0]);
const sm = run('sem_(QV, SP, 5)').map(p => p.id).join();
check('meaning: nearest by meaning first, unrelated and unembedded posts left out', sm === 'b,a' || sm === 'a,b', sm);
check('meaning: no question vector (embedding failed) gives nothing, keyword search stays', run('sem_(null, SP, 5)').length === 0);
const pk = run('pick_("سعر الدولار", QV, SP, 3, 3)').map(p => p.id);
check('meaning + words: union without duplicates, newest first', pk.join() === 'c,b,a', pk.join());
ctx.PH = [{id: 'p1', name: 'محمد 🇸🇾', text: 'رحم الله الشهداء', ts: 1}, {id: 'p2', name: 'نبض حماة', text: 'ارتقاء اللواء محمد السعود القيادي السابق في العصائب الحمراء', ts: 2},
  {id: 'p3', name: 'ص', text: 'محمد السعودي يكتب', ts: 3}];
check('phrase: a full name is found in the text, not in a page called «محمد», titles ignored, whole words only', run('phrase_("العميد محمد السعود", PH, 5)').map(p => p.id).join() === 'p2');
// تذكّر المحادثة
ctx.PREV = {at: Date.now(), q: 'من الشهداء الذين ارتقوا في السعودية؟', a: 'العميد محمد السعود'};
check('follow-up: «طيب ابحث في النت أو فيسبوك» and «وما مدنهم؟» follow the last question', run('isFollow_("طيب ابحث في النت أو فيسبوك", PREV)') && run('isFollow_("وما مدنهم؟", PREV)') && run('isFollow_("ابحث أكثر", PREV)'));
check('follow-up: a new full question does not, nor anything without a last question', !run('isFollow_("كم سعر الذهب اليوم في حماة؟", PREV)') && !run('isFollow_("وما مدنهم؟", null)'));
run('saveTurn_("سؤال", "• <b>العميد</b> محمد السعود <a href=\\"https://x\\">↗ سانا</a>\\n\\n• سطر")');
check('follow-up: the last turn is kept as plain text without links', run('lastTurn_()').a === '• العميد محمد السعود • سطر' && run('lastTurn_()').q === 'سؤال', JSON.stringify(run('lastTurn_()')));
run('saveTurn_("ما رقم مركز الغاز؟", "مركز الزيتونة: 0999123456 و٠٩٤٤ ٥٥٥ ٦٦٦ منذ 2026-11-08")');
check('follow-up: numbers hidden from the model are not kept in the last turn', run('lastTurn_()').a === 'مركز الزيتونة: [رقم] و[رقم] منذ 2026-11-08', run('lastTurn_()').a);
store.LAST = JSON.stringify({at: Date.now() - 31 * 60000, q: 'x', a: 'y'});
check('follow-up: after half an hour it is forgotten', run('lastTurn_()') === null);
// الجولة الثانية: النموذج يطلب البحث باسمٍ لم يرد في السؤال، فيصل المنشور الذي فيه التفاصيل
ctx.SRC = {news: [ctx.SP[0], ctx.SP[2]], social: [ctx.SP[1]], hay: [], dir: []};
run('var _ls = loadSources_, _qv = qvec_; loadSources_ = function () { return SRC; }; qvec_ = function () { return null; }');
const prompts = [], schemas = [];
ctx.FAKE2 = (p, s) => {
  prompts.push(p); schemas.push(s);
  if (prompts.length === 1) return {found: true, lines: [{text: 'من الشهداء العميد محمد السعود', ref: 1}], more: ['محمد السعود'], query: 'أسماء الضباط السوريين الذين استشهدوا في السعودية'};
  const n = (p.match(/\[(\d+)\] نبض حماة/) || [])[1];
  return {found: true, lines: [{text: 'العميد محمد السعود قياديٌّ سابق في العصائب الحمراء (غير مؤكَّد رسميًّا)', ref: Number(n)}], query: 'q'};
};
run('gemini_ = function (p, s) { return FAKE2(p, s); }');
ctx.Q = 'من الشهداء الذين ارتقوا في السعودية؟ وماذا كانوا يعملون في الثورة؟';
let a2 = run('answer_(Q)');
check('round two: the name the model asked for finds the post with the details', prompts.length === 2 && !/العصائب/.test(prompts[0]) && /العصائب الحمراء/.test(prompts[1]) && /جولة بحثٍ ثانية/.test(prompts[1]), prompts.length + ' ' + (prompts[1] || '').slice(-400));
check('round two: the first answer is shown to the model, the answer links its page', /جوابك في الجولة الأولى/.test(prompts[1]) && a2.includes('العصائب الحمراء') && a2.includes('↗ نبض حماة'), a2);
ctx.FAKE2 = (p, s) => ({found: true, lines: [{text: 'العميد محمد السعود', ref: 1}, {text: 'لم تذكر المصادر مدنهم', ref: 1}]});
const a3 = run('answer_("من هم؟")');
check('answer: a «not in the sources» line carries no link', /لم تذكر المصادر مدنهم$/.test(a3) && (a3.match(/<a |<i>↗/g) || []).length === 1, a3);
check('round two: only the first call may ask for more (schema)', 'more' in schemas[0].properties && !('more' in schemas[1].properties) && /- more:/.test(prompts[0]) && !/- more:/.test(prompts[1]));
prompts.length = 0;
ctx.FAKE2 = (p, s) => { prompts.push(p); return {found: true, lines: [{text: 'سطر', ref: 1}], more: []}; };
run('answer_("كم سعر الدولار؟")');
check('round two: a complete answer costs one call only', prompts.length === 1, prompts.length);
prompts.length = 0;
ctx.OPT = {prev: {q: 'من الشهداء الذين ارتقوا في السعودية؟', a: 'العميد محمد السعود'}};
run('answer_("طيب ابحث في فيسبوك", OPT)');
check('follow-up: the last question and answer go to the model, and «ابحث» asks for the wider round', /المحادثة السابقة/.test(prompts[0]) && prompts[0].includes('العميد محمد السعود') && prompts.length === 2, prompts.length);
check('follow-up: «ابحث في فيسبوك» searches the followed pages only', !/\] سانا ·/.test(prompts[0]) && /\] نبض حماة/.test(prompts[0]), prompts[0].slice(prompts[0].indexOf('=== المنشورات'), prompts[0].indexOf('=== المنشورات') + 300));
// المقال الكامل الذي يربط إليه منشور
const realFetchAll = ctx.UrlFetchApp.fetchAll;
ctx.UrlFetchApp.fetchAll = reqs => reqs.map(q => ({getResponseCode: () => 200, getContentText: () => '<html><nav><p>قائمة</p></nav><article><h1>عنوان</h1><p>' + 'استشهد العميد محمد السعود ابن مدينة حماة، وكان قائدًا في الثورة. '.repeat(5) + '</p><p>نصٌّ ثانٍ طويلٌ بما يكفي ليُحسب فقرةً من المقال.</p></article></html>'}));
ctx.AP = [{name: 'صحيفة الفداء', text: 'خبر قصير', url: 'https://t.me/fedaa/1', links: ['https://t.me/x', 'https://fedaa.alwehda.gov.sy/?p=132653'], ts: 5, tier: 1}];
const arts = run('articles_(AP)');
check('articles: the linked article (not Telegram) is read, paragraphs only, labelled', arts.length === 1 && arts[0].url === 'https://fedaa.alwehda.gov.sy/?p=132653' && /ابن مدينة حماة/.test(arts[0].text) && !/قائمة/.test(arts[0].text) && /نصّ المقال · fedaa/.test(arts[0].name), JSON.stringify(arts).slice(0, 300));
// عنوانٌ واحد لا يُجيب لا يُضيع غيره ولا الجواب
const page1 = ctx.UrlFetchApp.fetchAll([{}])[0], fetch0 = ctx.UrlFetchApp.fetch;
ctx.UrlFetchApp.fetchAll = () => { throw new Error('Address unavailable'); };
ctx.UrlFetchApp.fetch = url => { if (/dead/.test(url)) throw new Error('DNS error'); return /syriawatch/.test(url) ? fetch0(url) : page1; };
ctx.AP2 = [{name: 'أ', text: 'قصير', url: 'https://dead.example/1', links: [], ts: 5, tier: 1}, ctx.AP[0]];
const arts2 = run('articles_(AP2)');
check('articles: a dead link does not lose the others', arts2.length === 1 && /ابن مدينة حماة/.test(arts2[0].text), JSON.stringify(arts2).slice(0, 200));
run('var _ar = articles_; articles_ = function () { throw new Error("boom"); }');
ctx.FAKE2 = (p, s) => ({found: true, lines: [{text: 'جواب الجولة الأولى', ref: 1}], more: s.properties.more ? ['محمد السعود'] : []});
check('round two: when it breaks, the first answer still comes', run('answer_("من الشهداء؟")').includes('جواب الجولة الأولى'));
run('articles_ = _ar');
ctx.UrlFetchApp.fetchAll = realFetchAll;
let tries = 0;
ctx.UrlFetchApp.fetchAll = reqs => reqs.map(q => (/news/.test(q.url) ? (tries++, {getResponseCode: () => 503, getContentText: () => ''}) : {getResponseCode: () => 404, getContentText: () => ''}));
run('READ_MISS = 0');
check('repository: a part that cannot be read is tried twice and counted, a missing file is not', run('loadNews_(1)').length === 0 && tries === 2 && run('READ_MISS') === 1 && run('loadDir_()').length === 0 && run('READ_MISS') === 1);
run('READ_MISS = 0');
ctx.UrlFetchApp.fetch = fetch0;
ctx.UrlFetchApp.fetchAll = realFetchAll;
// النت: بلا مفتاح يقال ذلك بلا طلب؛ وبمفتاح Tavily يجيب من نتائجه مع روابطها
delete store.TAVILY_KEY; delete store.WEB_DAY;
check('web: without a Tavily key it says so and calls nothing', /ليس في مصادري/.test(run('web_("q", "q", true)')) && /لا مفتاح بحثٍ/.test(run('web_("q", "q", false)')) && !store.WEB_DAY);
store.TAVILY_KEY = 'tvly-test';
const realFetch1 = ctx.UrlFetchApp.fetch, sentTav = [];
let tavCode = 200;
ctx.UrlFetchApp.fetch = (url, o) => {
  if (/tavily/.test(url)) { sentTav.push([url, o]); return {getResponseCode: () => tavCode, getContentText: () => tavCode === 200 ? JSON.stringify({results: [{title: 'خبر', url: 'https://www.enabbaladi.net/1', content: 'العميد محمد السعود من مدينة حماة', score: 0.9}]}) : '{"detail":{"error":"limit"}}'}; }
  return realFetch1(url, o);
};
ctx.FAKE2 = (p, s) => ({found: true, lines: [{text: 'العميد محمد السعود من مدينة حماة', ref: 1}]});
const w1 = run('web_("أسماء الضباط", "ابحث في النت", true)');
check('web: Tavily is asked with the key as a bearer header, basic depth', sentTav.length === 1 && sentTav[0][1].headers.Authorization === 'Bearer tvly-test' && JSON.parse(sentTav[0][1].payload).search_depth === 'basic' && JSON.parse(sentTav[0][1].payload).query === 'أسماء الضباط');
check('web: the answer is labelled unverified and links its site', /ليس في مصادري/.test(w1) && w1.includes('من النت، غير موثَّق') && w1.includes('<a href="https://www.enabbaladi.net/1">↗ enabbaladi.net</a>'), w1);
tavCode = 432;
check('web: the monthly limit is told plainly', /حدّه الشهريّ/.test(run('web_("q", "q", true)')));
ctx.UrlFetchApp.fetch = url => { if (/tavily/.test(url)) throw new Error('Address unavailable'); return realFetch1(url); };
check('web: no connection to the search site is told, and thrown at nobody', /لم يُجب موقع البحث/.test(run('web_("q", "q", false)')) && /لم يُجب موقع البحث/.test(run('web_("q", "q", true)')));
ctx.UrlFetchApp.fetch = realFetch1; delete store.TAVILY_KEY; delete store.WEB_DAY;
run('loadSources_ = _ls; qvec_ = _qv; gemini_ = realGemini');
// مجلّد Drive وملفّاته: خطأٌ عابر لا ينشئ ثانيًا
let driveScript = [];
const driveLog = [];
ctx.HOST_DRIVE = (method, url) => { driveLog.push(method); const [c, t] = driveScript.shift() || [500, '{}']; return {getResponseCode: () => c, getContentText: () => t}; };
run('var _dr = drive_; drive_ = function (method, url) { return HOST_DRIVE(method, url); }');
const tryRun = code => { try { return run(code); } catch (e) { return 'threw ' + e.message; } };
store.PRIV_FOLDER = 'old'; driveScript = [[503, 'busy']];
check('drive: a passing error never makes a second folder', /^threw Drive لا يُجيب/.test(tryRun('folder_()')) && store.PRIV_FOLDER === 'old' && driveLog.join() === 'get');
driveScript = [[200, '{"trashed":true}'], [200, '{"id":"new"}']];
check('drive: a trashed folder is made again', tryRun('folder_()') === 'new' && store.PRIV_FOLDER === 'new');
driveLog.length = 0; driveScript = [[503, ''], [200, '']];
check('drive: a write that fails once is tried again on the same file', tryRun('privPut_("vault.json", "x", {"vault.json": "v1"})') === 'v1' && driveLog.join() === 'patch,patch');
driveLog.length = 0; driveScript = [];
check('drive: a file that cannot be written is not duplicated', /^threw/.test(tryRun('privPut_("vault.json", "x", {"vault.json": "v1"})')) && driveLog.join() === 'patch,patch,patch', driveLog.join());
run('drive_ = _dr'); delete store.PRIV_FOLDER;
// الاستقبال: المفتاح يُسجَّل عند أوّل رفع ثمّ لا يُقبل غيره، والأسماء الغريبة تُهمل
const puts = [];
ctx.HOST_PUT = (name, text) => { puts.push(name); return 'id-' + name; };
run('privPut_ = function (name, text, idx) { return HOST_PUT(name, text); }; drive_ = function () { return {getResponseCode: function () { return 200; }, getContentText: function () { return "{}"; }}; }');
ctx.B = {key: 'k'.repeat(40), files: [{name: 'hay.jsonl', text: 'x'}, {name: '../evil.txt', text: 'x'}, {name: 'social-2026-11-23.jsonl', text: 'y'}], keep: ['hay.jsonl', 'social-2026-11-23.jsonl']};
const u1 = run('receive_(B)');
check('upload: first upload registers the key and saves only well-named files', u1.ok && u1.saved.join() === 'hay.jsonl,social-2026-11-23.jsonl' && store.PUSH_KEY_SHA.length === 64 && puts.length === 2, JSON.stringify(u1));
ctx.B2 = {key: 'z'.repeat(40), files: [{name: 'hay.jsonl', text: 'bad'}]};
check('upload: another key is refused, a short key too', run('receive_(B2)').ok === false && run('receive_({key: "short"})').ok === false && puts.length === 2);
ctx.B3 = {key: 'k'.repeat(40), files: [], keep: ['hay.jsonl']};
const u3 = run('receive_(B3)');
check('upload: files no longer kept on the PC are removed from the index', u3.ok && u3.files === 1 && !JSON.parse(store.PRIV_FILES)['social-2026-11-23.jsonl']);
// ---------- لوحة الأزرار: أجوبة البيانات بلا نموذج، والتوجيه، وإرسال اللوحة مرّةً واحدة
const kb = run('keyboard_()');
check('buttons: three rows of three, persistent', kb.keyboard.length === 3 && kb.keyboard.every(r => r.length === 3 && r.every(b => b.text)) && kb.is_persistent && kb.resize_keyboard);
const quick = label => { ctx.Q = label; return run('quick_(Q)'); };
const marks = {'💱 العملات': ['الدولار', 'بقيّة العملات', 'الرسميّ', 'الفجوة'], '🥇 الذهب': ['نشرة ال', 'عيار 21', 'عيار 24'], '⛽ المحروقات': ['بنزين 95', 'ربطة الخبز', 'منذ'],
  '🕌 المواقيت': ['الفجر', 'المغرب', 'مسجدك'], '🌤 الطقس': ['طقس حماة', 'العظمى'], '🧺 السلّة': ['سلّة حماة', 'الأسعار كلّها', 'blockquote expandable']};
for (const [label, need] of Object.entries(marks)) {
  const a = quick(label) || '';
  check('buttons: ' + label.replace(/^[^ء-ي]+/, '') + ' answered from the data, fits one message', need.every(x => a.includes(x)) && a.length < 4000 && !/undefined|NaN|null/.test(a), a.slice(0, 200));
}
check('buttons: a typed question is not a button', quick('كم سعر الدولار اليوم؟') === null && quick('📰 أخبار اليوم') === null);
setPriv(tmp);
const hayq = quick('☎️ أرقام الحيّ');
check('buttons: neighbourhood numbers come from the private guide, grouped and folded', hayq.includes('<b>مراكز الغاز</b>') && hayq.includes('<b>مركز غاز الزيتونة</b>') && hayq.includes('📞 0999123456') && hayq.includes('blockquote expandable') && !hayq.includes('أين ورد'), hayq);
setPriv('');
check('buttons: no guide file gives a plain note', /غير متاح/.test(quick('☎️ أرقام الحيّ')));
const calls = [], asked2 = [];
ctx.HOST_TG = (method, payload) => { calls.push([method, payload]); return method === 'getUpdates' ? {ok: true, result: []} : {ok: true, result: {message_id: 9}}; };
ctx.HOST_ASK = q => { asked2.push(q); return 'جواب'; };
run('tg_ = function (token, method, payload) { return HOST_TG(method, payload); }; answer_ = function (q) { return HOST_ASK(q); }');
ctx.M = t => ({text: t, message_id: 5, chat: {id: 1}});
run('handle_("t", "1", M("🕌 المواقيت"))');
check('buttons: a data button is answered at once, without the model or a typing notice', calls.length === 1 && calls[0][0] === 'sendMessage' && calls[0][1].text.includes('مواقيت حماة') && asked2.length === 0, JSON.stringify(calls.map(c => c[0])));
calls.length = 0; run('handle_("t", "1", M("📍 أخبار حماة"))');
run('handle_("t", "1", M("/help"))');
const helpTxt = calls.filter(c => c[0] === 'sendMessage').map(c => c[1].text).join('');
check('commands: /help is a short page with the buttons, the vault phrases and the radar replies, no model', helpTxt.includes('احفظ: الاسم = القيمة') && helpTxt.includes('أضف 2 و5') && helpTxt.includes('المواقيت') && helpTxt.length < 2500 && asked2.length === 1, helpTxt.slice(0, 120));
calls.length = 0;
run('handle_("t", "1", M("/status"))');
const stTxt = calls.filter(c => c[0] === 'sendMessage').map(c => c[1].text).join('');
check('commands: /status reads the board age, the last bulletin and the sources from state.json, no model', /اللوحة: آخر تحديث \d{4}-\d\d-\d\d/.test(stTxt) && /آخر نشرة صباح: \d{4}/.test(stTxt) && stTxt.includes('مصادر اللوحة') && stTxt.includes('لا مفتاح بحثٍ بعد') && asked2.length === 1, stTxt);
check('commands: the list for setMyCommands has start, help and status in Arabic', run('COMMANDS.map(function (c) { return c.command; }).join()') === 'start,help,status' && run('COMMANDS').every(c => /[ء-ي]/.test(c.description)));
calls.length = 0;
calls.length = 0; asked2.length = 0;
run('handle_("t", "1", M("📍 أخبار حماة"))');
check('buttons: a news button asks its ready question the normal way', asked2.length === 1 && /أخبار محافظة حماة/.test(asked2[0]) && calls.map(c => c[0]).join() === 'sendChatAction,sendMessage', asked2.join());
calls.length = 0; run('handle_("t", "1", M("ما آخر أخبار وزارة الصحّة؟"))');
check('buttons: a typed question goes through unchanged', asked2[1] === 'ما آخر أخبار وزارة الصحّة؟');
ctx.HOST_ASK = q => { asked2.push(q); return Array.from({length: 60}, (_, i) => '• <b>سطر ' + i + '</b> ' + 'كلمة '.repeat(20)).join('\n\n'); };
calls.length = 0; run('handle_("t", "1", M("سؤالٌ جوابه طويل"))');
const longA = calls.filter(c => c[0] === 'sendMessage');
check('answer: one longer than a Telegram message is cut at a whole line and says so', longA.length === 1 && longA[0][1].text.replace(/<[^>]+>/g, '').length <= 4096 && /قُصّ الباقي/.test(longA[0][1].text)
  && (longA[0][1].text.match(/<b>/g) || []).length === (longA[0][1].text.match(/<\/b>/g) || []).length, longA.map(c => c[1].text.length).join());
check('answer: a cut inside a folded quote closes it', /<\/blockquote>\n\n<i>… قُصّ/.test(run('fit_("<b>س</b>\\n<blockquote expandable>" + Array(300).join("سطرٌ في القائمة\\n") + "</blockquote>")')));
ctx.HOST_ASK = q => { asked2.push(q); return 'جواب'; };
calls.length = 0; run('handle_("t", "1", M("/start"))');
check('buttons: /start brings the help with the keyboard', calls.length === 1 && calls[0][1].reply_markup && calls[0][1].reply_markup.keyboard.length === 3 && /الأزرار/.test(calls[0][1].text), JSON.stringify(calls[0][1]).slice(0, 200));
store.TELEGRAM_TOKEN = 't'; calls.length = 0; delete store.KB;
run('poll()'); run('poll()');
const hello = calls.filter(c => c[0] === 'sendMessage');
check('buttons: the keyboard is announced once, silently', hello.length === 1 && hello[0][1].reply_markup.keyboard.length === 3 && hello[0][1].disable_notification === true && store.KB === run('KB_VER'), JSON.stringify(calls.map(c => c[0])));
// ---------- القسم الخاصّ (بلا رمز): قيمٌ وهميّة، وملفّ Drive في الذاكرة
const FILES = {};
ctx.V_PUT = (name, text) => { FILES[name] = text; return 'id-' + name; };
ctx.V_READ = names => Object.fromEntries(names.filter(n => FILES[n]).map(n => [n, FILES[n]]));
run('privPut_ = function (name, text, idx) { return V_PUT(name, text); }; privRead_ = function (names, idx) { return V_READ(names.filter(function (n) { return idx[n]; })); }');
let mid = 100;
ctx.HOST_TG = (method, payload) => { calls.push([method, payload]); return method === 'getUpdates' ? {ok: true, result: []} : {ok: true, result: {message_id: ++mid}}; };
const send = t => { calls.length = 0; ctx.T = {text: t, message_id: 5, chat: {id: 1}}; run('handle_("t", "1", T)'); return calls.filter(c => c[0] === 'sendMessage').map(c => c[1].text).join('\n'); };
const deleted = () => calls.some(c => c[0] === 'deleteMessage' && c[1].message_id === 5);
const askedBefore = asked2.length;
delete store.VAULT_ID; delete store.VAULT_KEY; delete store.VAULT_DEL;
let out = send('خاصّ');
check('vault: the bare word on an empty vault shows how to use it, with no code anywhere', /القسم الخاصّ · 0 معلومة/.test(out) && /احفظ: بريد العمل/.test(out) && !/رمز/.test(out) && !store.VAULT_ID, out);
out = send('احفظ: بريد العمل = me@mail.example / السرّ: Ab=12==');
check('vault: saving needs no code, confirms by name only, and removes the message', /حُفظ: <b>بريد العمل<\/b>/.test(out) && !/me@mail/.test(out) && deleted() && store.VAULT_ID === 'id-vault.json' && store.VAULT_KEY.length > 40, out);
out = send('احفظ الرقم الوطنيّ لأحمد = 01234567890');
check('vault: the colon after the command is optional', /حُفظ/.test(out) && /2 في القسم/.test(out), out);
let vf = JSON.parse(FILES['vault.json']);
check('vault: the stored file has an encrypted index and one encrypted value per item, nothing readable', vf.v === 3 && vf.i.c.length > 40 && Object.keys(vf.vals).length === 2
  && !/me@mail|Ab=12|بريد|01234567890|الوطني/.test(FILES['vault.json']));
out = send('خاصّ بريد');
check('vault: asking returns the value whole, covered, and queues the reply for deletion; the question stays', out.includes('<tg-spoiler>me@mail.example / السرّ: Ab=12==</tg-spoiler>') && /بريد العمل/.test(out)
  && JSON.parse(store.VAULT_DEL).length === 1 && !deleted(), out);
check('vault: words must all match the name', /لا معلومة/.test(send('خاص بريد البيت')) && send('خاص وطني احمد').includes('01234567890'));
out = send('خاصّ');
check('vault: the bare word lists names without values', /2 معلومة/.test(out) && /• بريد العمل/.test(out) && !/me@mail[.]example|01234567890/.test(out), out);
check('vault: nothing of it went to the model', asked2.length === askedBefore);
out = send('احفظ: بريد العمل = new@mail.example');
check('vault: saving the same name updates it', /حُدّث/.test(out) && /2 في القسم/.test(out) && send('خاص بريد').includes('new@mail.example') && Object.keys(JSON.parse(FILES['vault.json']).vals).length === 2);
check('vault: a save without "=" is refused, and its message is still removed', /الصيغة/.test(send('احفظ: كلمة سرّ البنك 998877')) && deleted() && !send('خاص').includes('البنك'));
out = send('احذف: بريد العمل');
check('vault: deleting by exact name', /حُذف/.test(out) && /1 معلومة/.test(send('خاص')) && /لا معلومة بهذا الاسم/.test(send('احذف: شيء آخر')));
check('vault: ordinary words that begin alike are not commands', (send('خاصية جديدة في واتساب؟'), asked2.length === askedBefore + 1) && (send('ما الخاصّ بأسعار الذهب؟'), asked2.length === askedBefore + 2));
const key0 = store.VAULT_KEY;
store.VAULT_KEY = Buffer.from('x'.repeat(32)).toString('base64');
check('vault: the file does not open with another key', /لا يطابق مفتاحه/.test(send('خاص وطني')));
store.VAULT_KEY = key0;
// ملفٌّ بالصيغة القديمة (كتلة واحدة) يُقرأ ثمّ يُكتب بالجديدة عند أوّل حفظ
run('(function () { var K = Utilities.base64Decode(PropertiesService.getScriptProperties().getProperty("VAULT_KEY")), n = rand16_(), '
  + 'ct = xor_(K, n, bytes_(JSON.stringify({items: [{name: "معلومة قديمة", value: "قيمة من الصيغة القديمة", at: "2026-11-23"}]}))); '
  + 'V_PUT("vault.json", JSON.stringify({v: 2, nonce: Utilities.base64Encode(n), ct: Utilities.base64Encode(ct), mac: seal_(K, n, ct)})); })()');
check('vault: a file in the old format is still read', send('خاص قديمة').includes('قيمة من الصيغة القديمة'));
send('احفظ: جديدة = 1');
check('vault: and it is rewritten in the new format with nothing lost', JSON.parse(FILES['vault.json']).v === 3 && send('خاص قديمة').includes('قيمة من الصيغة القديمة') && /2 معلومة/.test(send('خاص')));
// الاستيراد بالجملة من الحاسوب (doPost بمفتاح الرفع)
const bulk = [];
for (let k = 0; k < 600; k++) bulk.push({name: 'حساب site-' + k + '.example · user' + k, value: 'المستخدم: user' + k + '\nكلمة السرّ: p-' + k + '-x'});
bulk.push({name: '', value: 'x'}, {name: 'بلا قيمة', value: '  '}, {name: 'نوع خطأ', value: 5}, null);
ctx.B5 = {key: 'k'.repeat(40), files: [], vault: bulk};
const t0 = Date.now(), imp = run('receive_(B5)'), took = Date.now() - t0;
check('vault: bulk import adds the valid items and skips the bad ones', imp.ok && imp.vault.added === 600 && imp.vault.updated === 0 && imp.vault.total === 602 && locks === 0, JSON.stringify(imp.vault) + ' ' + took + 'ms');
check('vault: importing the same list again updates instead of duplicating', (r => r.vault.added === 0 && r.vault.updated === 600 && r.vault.total === 602)(run('receive_(B5)')));
ctx.B9 = {key: 'k'.repeat(40), files: [], vault: [{name: 'حساب site-3.example · user3', value: 'كلمةٌ أقدم'}, {name: 'حساب site-3.example · user3', value: 'كلمةٌ أقدم'},
  {name: 'حساب dots.example · a.b', value: 'واحد'}, {name: 'حساب dots.example · a_b', value: 'اثنان'}]};
const imp9 = run('receive_(B9)').vault, imp9b = run('receive_(B9)').vault;
check('vault: another value under a saved name never replaces it, both stay; names that differ by a dot stay two', imp9.added === 1 && imp9.copies === 2 && imp9.updated === 1 && imp9b.copies === 0 && imp9b.added === 0
  && send('خاص site-3.example user3').includes('p-3-x') && send('خاص site-3.example user3 نسخة').includes('كلمةٌ أقدم') && (o => o.includes('واحد') && o.includes('اثنان'))(send('خاص dots.example')), JSON.stringify([imp9, imp9b]));
['حساب site-3.example · user3 · نسخة 2', 'حساب dots.example · a.b', 'حساب dots.example · a_b · نسخة 2'].forEach(n => send('احذف: ' + n));
ctx.B6 = {key: 'z'.repeat(40), files: [], vault: [{name: 'دخيل', value: 'x'}]};
check('vault: an import with a wrong key is refused', run('receive_(B6)').ok === false && !send('خاص دخيل').includes('<tg-spoiler>'));
out = send('خاص site-77.example');
check('vault: among several matches the closest name comes first', out.indexOf('p-77-x') > 0 && out.indexOf('p-77-x') < out.indexOf('p-177-x') && !/أخرى تطابق/.test(out), out.slice(0, 300));
out = send('خاص site example');
check('vault: a broad search shows twelve and counts the rest', (out.match(/<tg-spoiler>/g) || []).length === 12 && /و588 أخرى تطابق/.test(out) && out.length < 4096, out.slice(-200));
check('vault: one exact item is found alone', (o => o.includes('p-599-x') && !/أخرى تطابق/.test(o))(send('خاص user599')));
out = send('خاصّ');
check('vault: a long list is shown as counts with a hint to search', /602 معلومة/.test(out) && /• حساب…: 600/.test(out) && !/site-77/.test(out) && out.length < 3500, out.slice(0, 300));
store.VAULT_DEL = JSON.stringify([[201, 1], [202, Math.floor(Date.now() / 1000) + 600]]);
calls.length = 0; run('poll()');
check('vault: due replies are deleted on the next minute, later ones wait', calls.some(c => c[0] === 'deleteMessage' && c[1].message_id === 201) && !calls.some(c => c[0] === 'deleteMessage' && c[1].message_id === 202)
  && JSON.parse(store.VAULT_DEL).length === 1);
// حذفٌ لم يتمّ يُعاد، وما يرفض تيليغرام حذفه نهائيًّا يُترك
const tgOk = ctx.HOST_TG;
let delAnswer = {ok: false, description: 'Too Many Requests: retry after 5'};
ctx.HOST_TG = (method, payload) => (method === 'deleteMessage' ? (calls.push([method, payload]), delAnswer) : tgOk(method, payload));
const nowS = Math.floor(Date.now() / 1000);
store.VAULT_DEL = JSON.stringify([[301, nowS - 60], [302, nowS - 48 * 3600]]);
run('poll()');
check('vault: a reply whose deletion failed is tried again the next minute, up to two days', store.VAULT_DEL === JSON.stringify([[301, nowS - 60]]), store.VAULT_DEL);
delAnswer = {ok: false, description: 'Bad Request: message to delete not found'};
run('poll()');
check('vault: a reply that is already gone is let go', store.VAULT_DEL === '[]', store.VAULT_DEL);
delAnswer = {ok: false, description: 'x'};
send('احفظ: حذفٌ متعثّر = 1');
check('vault: a saved message that could not be deleted is queued for the next minute', JSON.parse(store.VAULT_DEL).some(x => x[0] === 5), store.VAULT_DEL);
ctx.HOST_TG = tgOk; store.VAULT_DEL = '[]'; send('احذف: حذفٌ متعثّر');
// حفظٌ تعذّر: رسالته تبقى أمامه ويُقال له
const putOk = ctx.V_PUT;
ctx.V_PUT = () => { throw new Error('Drive: 503'); };
out = send('احفظ: مهمّ = لا يضيع');
check('vault: when saving fails his message is not deleted, and he is told it was not saved', !deleted() && /لم تُحفظ المعلومة، ورسالتك باقية/.test(out) && !out.includes('لا يضيع'), out);
ctx.V_PUT = putOk;
const lockOk = ctx.LockService;
ctx.LockService = {getScriptLock: () => ({tryLock: () => false, releaseLock: () => {}})};
ctx.B10 = {key: 'k'.repeat(40), files: [], vault: [{name: 'متزامن', value: '1'}]};
let busy = '';
try { run('receive_(B10)'); } catch (e) { busy = e.message; }
check('vault: an import while the minute timer writes waits, then says so and changes nothing', /مشغول/.test(busy) && FILES['vault.json'].length > 0);
ctx.LockService = lockOk;
check('vault: and it is not there', !send('خاص متزامن').includes('<tg-spoiler>'));
const driveCalls = [], vaultBefore = FILES['vault.json'];
ctx.HOST_DRIVE = (method, url) => { driveCalls.push(method + ' ' + url); return {getResponseCode: () => 200, getContentText: () => '{}'}; };
run('drive_ = function (method, url) { return HOST_DRIVE(method, url); }');
store.PRIV_FILES = JSON.stringify({'hay.jsonl': 'id-hay', 'social-2026-01-01.jsonl': 'id-old'});
ctx.B4 = {key: 'k'.repeat(40), files: [{name: 'vault.json', text: 'evil'}], keep: ['hay.jsonl']};
run('receive_(B4)');
check('vault: the PC upload and its pruning never touch the vault file', store.VAULT_ID === 'id-vault.json' && FILES['vault.json'] === vaultBefore
  && driveCalls.length === 1 && /^delete .*id-old$/.test(driveCalls[0]), driveCalls.join());
// ---------- سؤالٌ عاديّ يجمع الخاصّ والعامّ: النموذج يقسّم نصّ السؤال فقط، والكود يبحث في القسم الخاصّ.
// أرقام الناس ليست في القسم (2026-12-09): طلبها يذهب إلى الجواب العاديّ ومعه سطر «مراقب الهاتف»، ولو بقي في القسم مدخلٌ قديم «هاتف …».
ctx.B7 = {key: 'k'.repeat(40), files: [], vault: [{name: 'هاتف ابي', value: '0999000111'}, {name: 'هاتف سامر الأبيض', value: '0999000222'},
  {name: 'حساب facebook.com · me@x.example', value: 'المستخدم: me@x.example\nكلمة السرّ: Fb-Secret-9'}, {name: 'الرقم الوطنيّ لسلمى', value: '09876543210'},
  {name: 'رقم اشتراك الكهرباء لابي', value: 'EL-555-ابي'}, {name: 'رقم اشتراك الكهرباء لسامر الأبيض', value: 'EL-777-سامر'}]};
run('receive_(B7)');
const plans = [];
let nextPlan = null, vreads = 0;
ctx.FAKE2 = p => { plans.push(p); return nextPlan; };
run('gemini_ = function (p, s) { return FAKE2(p); }');
const vRead0 = ctx.V_READ;
ctx.V_READ = names => { vreads++; return vRead0(names); };
const nAsk = () => asked2.length, lastAsk = () => asked2[asked2.length - 1];
const nDel = () => JSON.parse(store.VAULT_DEL || '[]').length;
const NOTE = /أرقام جهات اتّصالك عند «مراقب الهاتف» ‎?@PhoneWatch1Bot/;
let before = nAsk(), del0 = nDel();
nextPlan = {parts: [{kind: 'phone', terms: [], text: 'رقم أبي'}, {kind: 'account', terms: ['facebook', 'فيسبوك'], text: 'حسابي في فيسبوك'},
  {kind: 'public', terms: [], text: 'توقّع الجوّ للغد'}]};
out = send('أعطني رقم أبي وحسابي في فيسبوك وتوقع الجو للغد');
const sends = calls.filter(c => c[0] === 'sendMessage');
check('ask: one ordinary question gets its account from the vault and the rest the normal way', sends.length === 2 && sends[0][1].text.includes('Fb-Secret-9') && /من القسم الخاصّ/.test(sends[0][1].text)
  && nAsk() === before + 1 && lastAsk() === 'رقم أبي، وتوقّع الجوّ للغد', JSON.stringify(sends.map(c => c[1].text.slice(0, 80))) + ' | ' + lastAsk());
check('ask: a person\'s number is never read from the vault, even while an old «هاتف …» item is still there', !/0999000111|0999000222|📞/.test(out), out.slice(0, 200));
check('ask: the normal answer then carries one line that contacts\' numbers are with the phone bot', sends.length === 2 && sends[1][1].text.indexOf('جواب') === 0 && NOTE.test(sends[1][1].text)
  && (sends[1][1].text.match(/مراقب الهاتف/g) || []).length === 1 && !NOTE.test(sends[0][1].text), sends.length === 2 ? sends[1][1].text : '');
check('ask: the model saw the question only, never a name or a value of the vault', plans.length === 1 && plans[0].includes('رقم أبي') && !/0999000111|Fb-Secret|me@x[.]example|سامر|سلمى|EL-555/.test(plans.join('\n')));
check('ask: only the private reply is queued for deletion', nDel() === del0 + 1);
before = nAsk();
nextPlan = {parts: [{kind: 'personal', terms: ['اشتراك أبي'], text: 'رقم اشتراك كهرباء أبي'}]};
out = send('ما رقم اشتراك كهرباء أبي؟');
check('ask: whole words only, so «أبي» does not bring «الأبيض»; a saved personal number is not a contact', out.includes('EL-555-ابي') && !out.includes('EL-777') && nAsk() === before && !NOTE.test(out), out.slice(0, 200));
before = nAsk(); plans.length = 0;
nextPlan = {parts: [{kind: 'public', terms: [], text: 'ما رقم الإسعاف في حماة؟'}]};
out = send('ما رقم الإسعاف في حماة؟');
check('ask: the number of a public body goes to the normal answer, with no extra line', nAsk() === before + 1 && lastAsk() === 'ما رقم الإسعاف في حماة؟' && calls.filter(c => c[0] === 'sendMessage').length === 1 && !NOTE.test(out), out);
before = nAsk(); vreads = 0;
nextPlan = {parts: [{kind: 'phone', terms: ['سامر'], text: 'ما رقم سامر؟'}]};
out = send('ما رقم سامر؟');
check('ask: a contact\'s number goes to the normal answer unchanged with the line, and the vault file is not even opened', nAsk() === before + 1 && lastAsk() === 'ما رقم سامر؟'
  && calls.filter(c => c[0] === 'sendMessage').length === 1 && NOTE.test(out) && !/0999000/.test(out) && vreads === 0, out + ' | reads ' + vreads);
before = nAsk();
nextPlan = {parts: [{kind: 'personal', terms: ['وطني سلمى', 'الرقم الوطني'], text: 'الرقم الوطنيّ لسلمى'}]};
out = send('ما الرقم الوطني لسلمى؟');
check('ask: a question that is all private gets one covered reply and no model answer', out.includes('<tg-spoiler>09876543210</tg-spoiler>') && nAsk() === before && calls.filter(c => c[0] === 'sendMessage').length === 1 && !NOTE.test(out), out);
before = nAsk(); nextPlan = null;
out = send('أعطني رقم أبي');
check('ask: if the split fails, the question goes on unchanged', nAsk() === before + 1 && lastAsk() === 'أعطني رقم أبي' && !NOTE.test(out));
plans.length = 0; before = nAsk();
out = send('كم سعر الدولار اليوم؟');
check('ask: a question with no private word never calls the splitter', plans.length === 0 && nAsk() === before + 1 && !NOTE.test(out));
// ---------- حساب غير محفوظ يُقال عنه ذلك ولا يُسأل عنه النموذج
before = nAsk();
nextPlan = {parts: [{kind: 'account', terms: ['claude', 'كلود'], text: 'حسابي في claude'}, {kind: 'phone', terms: [], text: 'رقم أبي'}, {kind: 'public', terms: [], text: 'موعد أذان الظهر'}]};
out = send('أعطني حسابي في claude ورقم أبي وموعد أذان الظهر');
check('ask: an account that is not saved is reported as missing, not sent to the model', /ليس في القسم الخاصّ: «حسابي في claude»/.test(out) && !/0999000111/.test(out) && nAsk() === before + 1
  && lastAsk() === 'رقم أبي، وموعد أذان الظهر' && NOTE.test(out), out.slice(0, 300));
ctx.V_READ = vRead0;
// ---------- إخراج أرقام الناس من القسم الخاصّ (vaultDropPhones، من المحرّر): نسخةٌ من الملفّ أوّلًا، ثمّ تُحذف مداخل «هاتف …» وحدها
ctx.B8 = {key: 'k'.repeat(40), files: [], vault: [{name: 'هَاتِف أمّي', value: '0999000333'}, {name: 'هاتف', value: '0999000444'},
  {name: 'هاتفي القديم في العمل', value: 'W-1-قديم'}, {name: 'رقم هاتف المصرف', value: 'B-2-مصرف'}]};
run('receive_(B8)');
const dump = () => JSON.parse(run('(function () { var v = vaultOpen_(); return JSON.stringify(v.index.map(function (x) { return [x[0], x[1], x[2], unbox_(v, v.vals[x[0]])]; })); })()'));
const isPhone = name => /^هاتف( |$)/.test(name.replace(/[ً-ْ]/g, ''));
const all0 = dump(), keep0 = all0.filter(x => !isPhone(x[1])), raw0 = FILES['vault.json'], boxes0 = JSON.parse(raw0).vals;
const logs = [], log0 = ctx.Logger.log;
ctx.Logger.log = s => { logs.push(String(s)); };
const backups = () => Object.keys(FILES).filter(n => /^vault-backup-\d{8}-\d{6}\.json$/.test(n));
check('drop phones: the vault holds four «هاتف» items among hundreds before the run', all0.length - keep0.length === 4 && keep0.length > 600 && backups().length === 0, all0.length + ' ' + keep0.length);
const d1 = run('vaultDropPhones()');
const bk = backups();
check('drop phones: a copy of the file as it was is written first, beside it', bk.length === 1 && FILES[bk[0]] === raw0 && d1.backup === bk[0], bk.join());
const all1 = dump(), f1 = JSON.parse(FILES['vault.json']);
check('drop phones: every item whose name starts with the word «هاتف» is removed, and only those', d1.before === all0.length && d1.removed === 4 && d1.after === keep0.length && all1.length === keep0.length
  && !all1.some(x => isPhone(x[1])) && all1.some(x => x[1] === 'هاتفي القديم في العمل') && all1.some(x => x[1] === 'رقم هاتف المصرف'), JSON.stringify(d1));
check('drop phones: the other items are identical after decryption (id, name, date, value, order)', JSON.stringify(all1) === JSON.stringify(keep0));
check('drop phones: their stored boxes are untouched, the index is sealed anew, nothing readable in the file', f1.v === 3 && Object.keys(f1.vals).length === keep0.length
  && keep0.every(x => JSON.stringify(f1.vals[x[0]]) === JSON.stringify(boxes0[x[0]])) && f1.i.n !== JSON.parse(raw0).i.n && !/0999000|هاتف|W-1/.test(FILES['vault.json']));
check('drop phones: the log gives counts and the backup name, never an item name or a value', logs.length === 1 && logs[0].includes('حُذف 4') && logs[0].includes('بقي ' + keep0.length) && logs[0].includes(bk[0])
  && !all0.some(x => (x[1].length > 5 && logs[0].includes(x[1])) || (x[3].length > 5 && logs[0].includes(x[3]))), logs.join(' | '));
const raw1 = FILES['vault.json'], nFiles = Object.keys(FILES).length;
const d2 = run('vaultDropPhones()');
check('drop phones: a second run changes nothing and writes no new backup', d2.removed === 0 && d2.before === d1.after && d2.after === d1.after && d2.backup === '' && FILES['vault.json'] === raw1
  && Object.keys(FILES).length === nFiles && /لم يتغيّر شيء/.test(logs[1] || ''), JSON.stringify(d2) + ' ' + logs[1]);
check('drop phones: afterwards the vault answers its other items as before', !/0999000/.test(send('خاص هاتف')) && send('خاص هاتف').includes('B-2-مصرف') && send('خاص وطني سلمى').includes('09876543210')
  && send('خاص facebook').includes('Fb-Secret-9'));
run('receive_({key: "k".repeat(40), files: [], vault: [{name: "هاتف تجربة", value: "0999000555"}]})');
const raw2 = FILES['vault.json'], put0 = ctx.V_PUT;
ctx.V_PUT = (name, text) => put0(name, /^vault-backup/.test(name) ? text.slice(0, -5) : text);         // نسخةٌ ناقصة
let threw = '';
try { run('vaultDropPhones()'); } catch (e) { threw = String(e && e.message || e); }
ctx.V_PUT = put0;
check('drop phones: if the backup does not read back as written, nothing is removed', /لم يُحذف شيء/.test(threw) && FILES['vault.json'] === raw2 && dump().some(x => x[1] === 'هاتف تجربة'), threw);
const lock0 = ctx.LockService;
ctx.LockService = {getScriptLock: () => ({tryLock: () => false, releaseLock: () => {}})};
check('drop phones: while the minute timer holds the lock it does nothing', run('vaultDropPhones()') === null && FILES['vault.json'] === raw2);
ctx.LockService = lock0;
ctx.Logger.log = log0;
check('drop phones: the PC upload cannot bring contacts back by itself (the importer has no phone source)', !/from_phone|--contacts|com\.android\.contacts/.test(fs.readFileSync(path.join(__dirname, '..', 'tools', 'vault_import.py'), 'utf8')));
// ---------- متانة الاتّصال بالنموذج: إعادة المحاولة، وعدم الرفض بلا محاولة، وسبب التعذّر
run('gemini_ = realGemini');
const realFetch = ctx.UrlFetchApp.fetch;
let script = [], fetched = [], slept = 0;
const okBody = JSON.stringify({candidates: [{content: {parts: [{text: '{"a":"نعم"}'}]}}]});
ctx.UrlFetchApp.fetch = (url, o) => {
  if (!/generativelanguage/.test(url)) return realFetch(url, o);
  const model = url.split('/models/')[1].split(':')[0], step = script.shift() || [503, 'overloaded'];
  fetched.push(model + ':' + step[0]);
  return {getResponseCode: () => step[0], getContentText: () => (step[0] === 200 ? okBody : step[1] || 'err')};
};
const realSleep = ctx.Utilities.sleep;
ctx.Utilities.sleep = ms => { slept += ms; };
const ask1 = () => run('gemini_("س", {type: "object", properties: {a: {type: "string"}}})');
store.AI_REST = '{}'; store.AI_DAY = ''; script = [[503], [200]]; fetched = []; slept = 0;
let g1 = ask1();
check('model: a passing overload is retried on the same model and answers', g1 && g1.a === 'نعم' && fetched.join() === 'gemini-3.6-flash:503,gemini-3.6-flash:200' && slept > 0 && store.AI_REST === '{}', fetched.join() + ' ' + store.AI_REST);
store.AI_REST = '{}'; script = [[429], [200]]; fetched = [];
g1 = ask1();
const rest1 = JSON.parse(store.AI_REST);
check('model: a quota refusal moves to the next model and rests the first five minutes', g1 && fetched.join() === 'gemini-3.6-flash:429,gemini-flash-lite-latest:200' && rest1['gemini-3.6-flash'] > Date.now() + 200000
  && rest1['gemini-3.6-flash'] < Date.now() + 400000 && !rest1['gemini-flash-lite-latest'], fetched.join());
const far = Date.now() + 500000;
store.AI_REST = JSON.stringify({'gemini-3.6-flash': far + 1000, 'gemini-flash-lite-latest': far, 'gemini-2.5-flash': far + 2000, 'gemini-3-flash-preview': far + 3000});
script = [[200]]; fetched = [];
g1 = ask1();
check('model: when every model is resting, the one due first is tried anyway', g1 && fetched.join() === 'gemini-flash-lite-latest:200', fetched.join());
store.AI_REST = '{}'; script = []; fetched = [];
g1 = ask1();
const rest2 = JSON.parse(store.AI_REST);
check('model: when all fail the reason is kept, and an overload rests each model only a minute and a half', g1 === null && fetched.length === 8 && /3\.6-flash 503/.test(run('AI_FAIL')) && /503/.test(store.AI_ERR)
  && Object.values(rest2).every(t => t < Date.now() + 100000), fetched.join() + ' | ' + store.AI_ERR);
// ---------- النموذج معطّل: الجواب من البيانات مباشرةً
ctx.DIRP = [{dir: true, name: 'دليل الهاتف · المساحة السوريّة', text: 'شرطة النجدة (طوارئ) — طوارئ · شرطة النجدة · الرقم: 112', url: 'https://syrian.zone/phonebook', ts: 1, tier: 2},
  {name: 'سانا', text: 'خبر لا علاقة له', url: 'u', ts: 2, tier: 2}];
const off = run('offline_("موعد أذان الظهر ورقم شرطة النجدة", S, DIRP)');
check('model down: prayer times and the nearest directory entries are given straight from the data, with the reason', /النموذج لا يردّ الآن/.test(off) && /503/.test(off) && /مواقيت حماة/.test(off) && /الرقم: 112/.test(off)
  && /↗ دليل الهاتف/.test(off) && !/خبر لا علاقة له/.test(off) && off.length < 4096, off.slice(0, 300));
check('model down: with nothing to show, a plain note with the reason', /تعذّر الوصول إلى النموذج الآن \(/.test(run('offline_("كيف حالك", S, [])')));
// ---------- النموذج البطيء: يستريح ربع ساعة، فلا ينتظره السؤال التالي
const realNow = Date.now; let clock = 0;
run('var _now0 = Date.now; Date.now = function () { return _now0() + CLOCK(); }'); ctx.CLOCK = () => clock;
const slowFetch = ctx.UrlFetchApp.fetch;
ctx.UrlFetchApp.fetch = (url, o) => {
  if (/generativelanguage/.test(url) && script.length && script[0][2]) clock += script[0][2];     // [رمز، نصّ، ما استغرقه الطلب]
  return slowFetch(url, o);
};
const vnow = () => realNow() + clock;
store.AI_REST = '{}'; script = [[200, '', 85000], [200, '', 2000]]; fetched = [];
g1 = ask1();
const rest3 = JSON.parse(store.AI_REST);
check('model: an answer that took 85 s still counts, and that model rests a quarter of an hour', g1 && g1.a === 'نعم' && fetched.join() === 'gemini-3.6-flash:200'
  && rest3['gemini-3.6-flash'] > vnow() + 800000 && rest3['gemini-3.6-flash'] < vnow() + 1000000, fetched.join() + ' ' + store.AI_REST);
g1 = ask1();
check('model: the next question goes straight to the next model, and a quick answer leaves no rest', g1 && fetched.join() === 'gemini-3.6-flash:200,gemini-flash-lite-latest:200'
  && !JSON.parse(store.AI_REST)['gemini-flash-lite-latest'], fetched.join() + ' ' + store.AI_REST);
store.AI_REST = '{}'; script = [[503, 'x', 90000], [200, '', 1500]]; fetched = []; slept = 0;
g1 = ask1();
const rest4 = JSON.parse(store.AI_REST);
check('model: one that hung and then failed is not tried a second time, and rests a quarter of an hour', g1 && fetched.join() === 'gemini-3.6-flash:503,gemini-flash-lite-latest:200' && slept === 0
  && rest4['gemini-3.6-flash'] > vnow() + 800000, fetched.join() + ' ' + store.AI_REST);
clock = 0; ctx.UrlFetchApp.fetch = slowFetch; run('Date.now = _now0');
ctx.UrlFetchApp.fetch = realFetch; ctx.Utilities.sleep = realSleep; store.AI_REST = '{}';
// ---------- رادار المصادر: «أضف/تجاهل» يُحفظ بالكود وحده، ويسحبه التشغيل الساعيّ ويؤكّده عبر doPost
delete store.RADAR_DEC;
const askedR = asked2.length;
out = send('أضف ٢ و5');
let dec = JSON.parse(store.RADAR_DEC || '[]');
check('radar: «أضف ٢ و5» saved with Arabic digits, confirmed, no model', /سُجّل: يُضاف 2 و5/.test(out) && dec.length === 1 && dec[0].op === 'add'
      && dec[0].n.join() === '2,5' && asked2.length === askedR, out);
out = send('تجاهل: 3');
dec = JSON.parse(store.RADAR_DEC);
check('radar: «تجاهل: 3» saved as a skip', /لن يُعرض ثانيةً 3/.test(out) && dec.length === 2 && dec[1].op === 'skip' && dec[1].n.join() === '3', out);
const pulled = run('receive_({key: "k".repeat(40), radar_pull: true})');
check('radar: the hourly run pulls both with the upload key', pulled.ok && pulled.radar.length === 2 && store.RADAR_DEC === JSON.stringify(dec), JSON.stringify(pulled));
ctx.ACK = [pulled.radar[0].id];
const after = run('receive_({key: "k".repeat(40), radar_pull: true, radar_ack: ACK})');
check('radar: what it applied is removed, the rest stays', after.ok && after.radar.length === 1 && after.radar[0].op === 'skip' && JSON.parse(store.RADAR_DEC).length === 1);
check('radar: another key gets nothing', run('receive_({key: "z".repeat(40), radar_pull: true})').ok === false);
check('radar: an ordinary sentence is not taken as a reply', run('norm_("أضف سعر الذهب").match(RADAR_RE)') === null && run('norm_("اضف 12و 3").match(RADAR_RE)') !== null);
ctx.DEC = [['2026', '13', 'الجنسيّة'], ['2025', '13', 'الكسب غير المشروع'], ['2025', '113', 'آخر']].map(x => ({dir: true, kind: 'decree', name: 'أرشيف المراسيم', title: `مرسوم رقم ${x[1]} لعام ${x[0]}: ${x[2]}`, text: x[2], ts: 0, tier: 2, url: x[0] + '-' + x[1]}));
const dn = q => { ctx.Q = q; return run('decreeNo_(Q, DEC)').map(p => p.url).join(); };
check('decrees: found by number, by year, in Arabic digits; none for a year alone or another subject', dn('ما المرسوم 13؟') === '2026-13,2025-13' && dn('نصّ المرسوم رقم ١٣ لعام ٢٠٢٥') === '2025-13'
  && dn('ما مراسيم عام 2025؟') === '' && dn('مرسوم عام 2026') === '' && dn('كم سعر 13 غرام ذهب؟') === '', [dn('ما المرسوم 13؟'), dn('نصّ المرسوم رقم ١٣ لعام ٢٠٢٥'), dn('مرسوم عام 2026')].join(' | '));
check('decrees: the latest are the newest by date; with a subject, those about it', dn('ما آخر المراسيم الصادرة؟') === '2026-13,2025-13,2025-113' && dn('ما آخر مرسوم عن الجنسيّة؟') === '2026-13', dn('ما آخر المراسيم الصادرة؟') + ' | ' + dn('ما آخر مرسوم عن الجنسيّة؟'));
ctx.CMP = [['شكاوى وزارة الصحة', 'المشافي'], ['شكاوى وزارة الطاقة', 'خدمات الطاقة ، الكهرباء']].map(x => ({dir: true, kind: 'complaint', name: 'دليل الشكاوى', title: x[0], text: x[0] + ' — ' + x[1], ts: 0, tier: 2, url: x[0]})).concat([{dir: true, kind: 'phone', name: 'هاتف', title: 'كهرباء حماة', text: 'طوارئ الكهرباء', ts: 0, tier: 2, url: 'ph'}]);
const cq = q => { ctx.Q = q; return run('complaints_(Q, CMP)').map(p => p.url).join(); };
check('complaints: the channel is found by its subject, only when the question is a complaint', cq('كيف أشتكي على الكهرباء في حماة؟') === 'شكاوى وزارة الطاقة' && cq('أريد تقديم شكوى على مشفى')  !== 'ph'
  && cq('ما رقم طوارئ الكهرباء؟') === '' && cq('ما إشكالات الكهرباء؟') === '', cq('كيف أشتكي على الكهرباء في حماة؟'));
check('jihat: the four directories are read and marked long', ['transaction', 'complaint', 'holiday', 'decree'].every(k => run('DIRS').includes(k) && run('loadDir_()').some(p => p.kind === k && p.long)));
check('radar: its directory is read for answers', run('DIRS').indexOf('radar') >= 0);

console.log('\nfacts sheet: ' + facts.length + ' chars · archive: ' + news.length + ' posts · top for Hama: ' + r2.slice(0, 4).map(p => p.name).join('، '));
console.log(fails ? '\nFAILED: ' + fails : '\nALL PASSED');
process.exit(fails ? 1 : 0);
