// Mọi chữ từ ngoài (tiêu đề video, lời dịch) chỉ vào trang qua textContent/value, không dùng innerHTML.
const $ = s => document.querySelector(s);
function h(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k in e) e[k] = v; else e.setAttribute(k, v);
  }
  e.append(...kids.flat().filter(x => x !== null && x !== undefined && x !== false));
  return e;
}
// Icon là hằng số trong file này nên innerHTML ở đây an toàn
const ICONS = {
  bolt: '<path d="M13 2 4 14h7l-1 8 9-12h-7z"/>', tv: '<circle cx="12" cy="12" r="9"/><path d="m10 8.5 5.5 3.5-5.5 3.5z"/>',
  folder: '<path d="M3 18V6a1 1 0 0 1 1-1h5l2 3h9a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z"/>',
  film: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M8 4v16M16 4v16M3 9h5M3 15h5M16 9h5M16 15h5"/>',
  clap: '<rect x="3" y="9" width="18" height="11" rx="2"/><path d="M3 9V5h18v4M8 5l2 4M14 5l2 4"/>',
  text: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 11h4M14 11h3M7 15h7"/>', clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c5 5 5 13 0 18-5-5-5-13 0-18"/>',
  bell: '<path d="M6 10a6 6 0 0 1 12 0c0 5 2 6 2 7H4c0-1 2-2 2-7M10 20.5h4"/>', warn: '<path d="M12 4 2.5 20h19zM12 10v4M12 17v.1"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>', down: '<path d="M12 4v11M7 10.5l5 5 5-5M4 20h16"/>', right: '<path d="m9 6 6 6-6 6"/>',
  cut: '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M8.5 8 20 18M8.5 16 20 6"/>', play: '<path d="M7 4.5v15l12-7.5z"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="m4 18 5-5 4 4 3-3 4 4"/>',
  gear: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  wave: '<path d="M4 10v4M8 6v12M12 3v18M16 7v10M20 10v4"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M5 7l1 12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>',
};
const icon = name => { const e = h('span', { className: 'ic', 'aria-hidden': 'true' }); e.innerHTML = `<svg viewBox="0 0 24 24">${ICONS[name]}</svg>`; return e; };
const pageHead = (ic, title, sub) => h('div', { className: 'head' }, h('h2', {}, icon(ic), title), sub ? h('p', {}, sub) : null);
const h3 = (ic, t) => h('h3', {}, icon(ic), t);
const empty = msg => h('div', { className: 'empty' }, icon('film'), h('p', {}, msg));
// Hộp thoại thay confirm/prompt. Không có value: trả true/false. Có value: trả chữ đã nhập, hoặc null nếu bỏ.
function ask(msg, { value, ok = 'Đồng ý', danger } = {}) {
  return new Promise(done => {
    const d = $('#ask'), isText = value !== undefined, input = isText ? h('input', { value, 'aria-label': msg }) : null;
    d.returnValue = '';
    d.replaceChildren(h('form', { onsubmit: e => { e.preventDefault(); d.close('ok'); } }, h('p', {}, msg), input,
      h('div', { className: 'row' }, h('button', { type: 'button', className: 'ghost', onclick: () => d.close('') }, 'Bỏ qua'), h('button', { className: danger ? 'danger' : 'primary' }, ok))));
    d.addEventListener('close', () => { const yes = d.returnValue === 'ok'; done(isText ? (yes ? input.value.trim() : null) : yes); }, { once: true });
    d.showModal(); input?.select();
  });
}
let toastTimer;
function toast(msg, err) {
  const t = $('#toast'); t.textContent = msg; t.className = 'on' + (err ? ' err' : '');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.className = '', err ? 8000 : 3500);
}
async function req(method, url, body, raw) {
  const r = await fetch(url, { method, body: raw ? body : body && JSON.stringify(body), headers: body && !raw ? { 'content-type': 'application/json' } : {} });
  if (!r.ok) {
    const d = (await r.json().catch(() => ({}))).detail;
    throw Error(Array.isArray(d) ? d.map(x => `${x.loc.at(-1)}: ${x.msg}`).join('; ') : d || `Lỗi ${r.status}`);
  }
  return (r.headers.get('content-type') || '').includes('json') ? r.json() : r;
}
// Nút chạy việc bất đồng bộ: khoá khi đang chạy, lỗi hiện toast
function btn(label, fn, cls = '') {
  return h('button', { className: cls, textContent: label, async onclick(ev) {
    const b = ev.currentTarget; b.disabled = true;
    try { await fn(); } catch (e) { toast(e.message, true); } finally { b.disabled = false; }
  } });
}
const clock = s => s ? `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}` : '';
const option = (v, t, cur) => h('option', { value: v, textContent: t, selected: v === cur });

const meta = await req('GET', '/api/meta');
let settings = { ...meta.defaults };
try {
  const old = JSON.parse(localStorage.settings || '{}');
  for (const k in settings) if (typeof old[k] === typeof settings[k]) settings[k] = old[k];
} catch { /* cấu hình cũ hỏng: dùng mặc định */ }
// Một lần duy nhất: chuyển người đang dùng sang giọng mặc định mới
if (!localStorage.vieneu) { if (settings.target_lang === 'vi') settings.voice = meta.defaults.voice; localStorage.vieneu = 1; }
if (!localStorage.rate0) { settings.voice_rate = meta.defaults.voice_rate; localStorage.rate0 = 1; }
const keep = () => { localStorage.settings = JSON.stringify(settings); drawLang(); };
let selected = new Set(), editing = null, current = '';
let jobs = [], jobsSig = '', library = [], onJobs = null; // poll() cập nhật
const main = $('#main');

function play(id) {
  const d = $('#player'), v = d.querySelector('video');
  v.src = `/api/videos/${id}/file`; d.showModal(); v.play().catch(() => {});
}
$('#player').addEventListener('close', () => { const v = $('#player video'); v.pause(); v.removeAttribute('src'); v.load(); });
function pick(accept, multiple, fn) {
  h('input', { type: 'file', accept, multiple, async onchange(e) { try { await fn([...e.target.files]); } catch (x) { toast(x.message, true); } } }).click();
}
const upload = (kind, f) => req('POST', `/api/upload?kind=${kind}&name=${encodeURIComponent(f.name)}`, f, true);
function voiceSelect(lang, cur, on) {
  const list = meta.voices.filter(v => v.id.startsWith(meta.langs[lang].voice));
  if (list.length && !list.some(v => v.id === cur)) { cur = list[0].id; on(cur); }
  return h('select', { onchange: e => on(e.target.value) }, list.map(v => option(v.id, `${v.name || v.id.split('-').slice(2).join('-').replace('Neural', '') + (v.id.includes('offline') ? '' : ' online')} (${v.gender})`, cur)));
}

// ---------- Tải ----------
const PLATFORMS = [['YouTube', /(^|\.)(youtube\.com|youtu\.be)$/], ['TikTok', /(^|\.)tiktok\.com$/], ['Douyin', /(^|\.)(douyin|iesdouyin)\.com$/],
  ['Bilibili', /(^|\.)(bilibili\.com|b23\.tv)$/], ['Xiaohongshu', /(^|\.)(xiaohongshu\.com|xhslink\.com)$/], ['Facebook', /(^|\.)(facebook\.com|fb\.watch)$/], ['Instagram', /(^|\.)instagram\.com$/]];
const platform = u => { try { const host = new URL(u).hostname; return PLATFORMS.find(([, re]) => re.test(host))?.[0] || host.replace(/^www\./, ''); } catch { return ''; } };
// Cách tải: [nhãn, icon, gợi ý ô nhập, nhãn số lượng]
const MODES = {
  keyword: ['Theo từ khóa', '🔍', 'Nhập từ khóa tìm trên YouTube, mỗi dòng một từ khóa', 'Số lượng mỗi từ khóa'],
  link: ['Theo link', '🔗', 'Dán link video, mỗi dòng một link', 'Số lượng (không áp dụng — theo số link đã dán)'],
  channel: ['Theo kênh', '👤', 'Dán link kênh, mỗi dòng một kênh', 'Số video mới nhất mỗi kênh'],
  series: ['Theo bộ', '📦', 'Dán link playlist hoặc bộ phim, mỗi dòng một link', 'Số tập tối đa mỗi bộ'],
};
const BROWSERS = [['', 'Không dùng (mặc định)'], ['firefox', 'Firefox'], ['chrome', 'Chrome'], ['edge', 'Edge'], ['brave', 'Brave'], ['opera', 'Opera'], ['vivaldi', 'Vivaldi'], ['chromium', 'Chromium']];
const JOB_TAG = { queued: ['Chờ', ''], running: ['Đang', 'run'], done: ['Xong', 'ok'], error: ['Lỗi', 'bad'], cancelled: ['Huỷ', 'off'] };
// Nền tảng: [tên, chữ trên huy hiệu, màu, có trong ô đăng nhập, tìm được theo từ khóa]. yt-dlp chưa tải được: ns
const PLATS = {
  douyin: ['Douyin', '抖', '#111'], bilibili: ['Bilibili', 'bili', '#0b7fb0', 0, 1], kuaishou: ['Kuaishou', '快', '#ff5a1f', 'ns'], honggo: ['Honggo', '红果', '#e8452c', 'ns'],
  xiaohongshu: ['Xiaohongshu', '小红', '#e5243f'], rednote: ['RedNote', 'RED', '#c81e3a', 'ns'], youtube: ['YouTube', '▶', '#e0272f', 0, 1], shorts: ['YouTube Shorts', 'S', '#e0272f', 'hide', 1],
  tiktok: ['TikTok', '♪', '#111'], facebook: ['Facebook', 'f', '#1666d8'], instagram: ['Instagram', 'IG', 'linear-gradient(45deg,#e07a1f,#dc2743,#bc1888)'],
};
// Link → nền tảng, để tự chọn ô nền tảng khi dán link
const HOSTS = [['douyin', /(^|\.)(douyin|iesdouyin)\.com$/], ['bilibili', /(^|\.)(bilibili\.com|b23\.tv)$/], ['kuaishou', /(^|\.)(kuaishou\.com|gifshow\.com)$/],
  ['xiaohongshu', /(^|\.)(xiaohongshu\.com|xhslink\.com)$/], ['rednote', /(^|\.)rednote\.com$/], ['youtube', /(^|\.)(youtube\.com|youtu\.be)$/],
  ['tiktok', /(^|\.)tiktok\.com$/], ['facebook', /(^|\.)(facebook\.com|fb\.watch)$/], ['instagram', /(^|\.)instagram\.com$/]];
function platformOf(text) {
  for (const line of text.split('\n')) {
    let u; try { u = new URL(line.trim()); } catch { continue; }
    const k = HOSTS.find(([, re]) => re.test(u.hostname))?.[0];
    if (k) return k === 'youtube' && u.pathname.startsWith('/shorts/') ? 'shorts' : k;
  }
  return '';
}
const LOGIN_ST = { ok: ['✓', 'Đã đăng nhập'], no: ['✕', 'Chưa đăng nhập'], open: ['!', 'Đang mở cửa sổ đăng nhập'], unknown: ['!', 'Chưa rõ'], free: ['–', 'Không cần đăng nhập'], ns: ['', 'Chưa hỗ trợ tải'] };
const badge = key => h('i', { className: 'pmark', style: 'background:' + PLATS[key][2], 'aria-hidden': 'true' }, PLATS[key][1]);
const RANGES = [['today', 'Hôm nay'], ['7', '7 ngày'], ['30', '30 ngày'], ['all', 'Tất cả']];
const HELP = 'Cách dùng tab Tải ngay:\n1. Đăng nhập nền tảng cần thiết (chỉ lần đầu). Cửa sổ đăng nhập là trình duyệt riêng của app: đăng nhập xong thì đóng nó, cookie tự lưu.\n2. Chọn nền tảng và cách tải. Tìm theo từ khóa có ở YouTube, YouTube Shorts và Bilibili; nền tảng khác thì dán link.\n3. Bấm Xem trước & chọn để chọn video, hoặc Tải hết để tải luôn. Theo dõi ở thẻ Tiến trình và Hàng đợi tải.';
let found = [], viewTimer = 0;
const dl = (() => { try { return { mode: 'link', limit: 100, browser: '', file: '', quality: '1080', auto: false, platform: 'youtube', range: 'all', ...JSON.parse(localStorage.dl || '{}') }; } catch { return { mode: 'link', limit: 100, browser: '', file: '', quality: '1080', auto: false, platform: 'youtube', range: 'all' }; } })();
const keepDl = () => localStorage.dl = JSON.stringify(dl);

async function viewDownload() {
  const cookies = () => ({ browser: dl.browser, file: dl.file.trim() });
  // ----- cột trái: cách tải, cookie, nhật ký -----
  const url = h('textarea', { rows: 3, 'aria-label': 'Nội dung cần tải' });
  const limit = h('input', { type: 'number', min: 1, max: 200, value: dl.limit, onchange: () => { dl.limit = Math.min(200, Math.max(1, +limit.value || 1)); limit.value = dl.limit; keepDl(); } });
  const limitLabel = h('label', { className: 'flabel' });
  const modeBox = h('div', { className: 'seg', role: 'tablist', 'aria-label': 'Cách tải' });
  const drawMode = () => {
    const [, , hint, lab] = MODES[dl.mode];
    modeBox.replaceChildren(...Object.entries(MODES).map(([k, [t, ic]]) => h('button', { role: 'tab', className: k === dl.mode ? 'on' : '', 'aria-selected': String(k === dl.mode), onclick: () => { dl.mode = k; keepDl(); drawMode(); } }, h('span', { 'aria-hidden': 'true' }, ic), ' ', t)));
    url.placeholder = dl.mode === 'keyword' ? `Nhập từ khóa tìm trên ${PLATS[dl.platform][0]}, mỗi dòng một từ khóa` : hint; limitLabel.textContent = lab; limit.disabled = dl.mode === 'link';
  };
  drawMode();
  const browser = h('select', { 'aria-label': 'Cookie trình duyệt', onchange: () => { dl.browser = browser.value; keepDl(); } }, BROWSERS.map(([v, t]) => option(v, t, dl.browser)));
  const file = h('input', { value: dl.file, placeholder: 'Đường dẫn cookies.txt…', 'aria-label': 'File cookie', onchange: () => { dl.file = file.value.trim(); keepDl(); } });
  const logBox = h('div', { className: 'dlog', tabIndex: 0, 'aria-label': 'Nhật ký hoạt động' });
  const leftCol = h('div', { className: 'panel' },
    h('div', { className: 'flabel' }, 'Cách tải'), modeBox, url,
    limitLabel, h('div', { className: 'lim' }, limit),
    h('div', { className: 'cookies' },
      h('div', {}, h('p', { className: 'clabel' }, '🍪 ', h('b', {}, 'Cookie trình duyệt'), ' (chống YouTube chặn bot / video giới hạn tuổi):'), browser,
        h('p', { className: 'cwarn' }, '⚠ Chrome/Edge bản mới thường KHÔNG cho đọc cookie ("Failed to decrypt with DPAPI") — giới hạn bảo mật Windows của chính trình duyệt, không phải lỗi của app. Gặp lỗi này ',
          h('b', {}, 'app tự tải tiếp không dùng cookie'), ' nên video công khai không ảnh hưởng — bạn không phải làm gì. Chỉ video giới hạn tuổi / riêng tư là cần cookie thật: khi đó chọn Firefox, hoặc dùng ô "File cookie" bên cạnh.')),
      h('div', {}, h('p', { className: 'clabel' }, '📄 ', h('b', {}, 'File cookie'), ' (thay thế, đáng tin hơn — xuất bằng extension "Get cookies.txt LOCALLY"):'), file,
        h('div', { className: 'row', style: 'margin:10px 0 0' }, btn('🍪 Lấy cookie từ đăng nhập', async () => {
          if (!dl.browser) throw Error('Chọn trình duyệt đang đăng nhập ở ô "Cookie trình duyệt" trước');
          const r = await req('POST', '/api/cookies/export', { browser: dl.browser });
          dl.file = file.value = r.file; keepDl();
          toast(`Đã lấy ${r.count} cookie vào ${r.file}`);
        }, 'sm'))),
    ),
    h('div', { className: 'lhead' }, h('b', {}, 'Nhật ký hoạt động'), h('button', { className: 'sm', onclick: () => { localStorage.dlLogFrom = Date.now() / 1000; drawLog2(); } }, '🗑 Xóa log')), logBox);

  // ----- lấy danh sách video theo cách tải -----
  const lines = () => { const l = url.value.split('\n').map(x => x.trim()).filter(Boolean); if (!l.length) throw Error(dl.mode === 'keyword' ? 'Chưa nhập từ khóa' : 'Chưa dán link'); return l; };
  const resolve = async () => {
    const all = [];
    for (const u of lines()) {
      const r = await req('POST', '/api/preview', { url: u, limit: dl.mode === 'link' ? 1 : dl.limit, search: dl.mode === 'keyword' ? dl.platform : '', cookies: cookies() });
      all.push(...r.items);
    }
    if (!all.length) throw Error('Không thấy video nào');
    return all;
  };
  const send = async items => {
    if (!items.length) throw Error('Chưa chọn video nào');
    await req('POST', '/api/download', { items, quality: +dl.quality, settings: dl.auto ? settings : null, cookies: cookies() });
    toast(`Đã xếp ${items.length} video vào hàng đợi`);
  };
  // Theo link thì tải thẳng, khỏi hỏi trước
  const all = async () => send(dl.mode === 'link' ? lines().map(url => ({ url })) : (await resolve()).map(({ url, title }) => ({ url, title })));
  const list = h('div');
  const show = () => {
    const checks = new Map();
    list.replaceChildren(...(found.length ? [h('div', { className: 'panel' },
      h('div', { className: 'row' }, h('b', { className: 'grow' }, `${found.length} video`), btn('Tải video đã chọn', () => send(found.filter(x => checks.get(x).checked).map(({ url, title }) => ({ url, title }))), 'primary'),
        btn('Chọn / bỏ tất cả', () => { const on = [...checks.values()].every(c => c.checked); checks.forEach(c => c.checked = !on); })),
      h('div', { className: 'grid' }, found.map(x => {
        const c = h('input', { type: 'checkbox', checked: true }); checks.set(x, c);
        return h('label', { className: 'card' }, x.thumb.startsWith('http') ? h('img', { src: x.thumb, alt: '', loading: 'lazy', referrerPolicy: 'no-referrer' }) : null,
          h('div', { className: 'b' }, h('div', { className: 't', textContent: x.title }), h('div', { className: 'dim' }, c, ` ${clock(x.duration)} ${x.views ? x.views.toLocaleString('vi') + ' lượt xem' : ''}`)));
      })))] : []));
  };

  // ----- cột phải: nút, tiến trình, hàng đợi tải -----
  const big = (cls, title, sub, fn) => { const b = btn('', fn, 'act ' + cls); b.replaceChildren(h('b', {}, title), h('span', {}, sub)); return b; };
  const autoBtn = big('', '⚡ Tải xong render luôn', 'Video tải xong tự vào hàng đợi render (cấu hình tab Render)', async () => { dl.auto = !dl.auto; keepDl(); drawAuto(); });
  const drawAuto = () => { autoBtn.classList.toggle('on', dl.auto); autoBtn.ariaPressed = String(dl.auto); };
  drawAuto();
  const quality = h('select', { 'aria-label': 'Chất lượng', onchange: () => { dl.quality = quality.value; keepDl(); } }, ['720', '1080', '1440', '2160'].map(q => option(q, q + 'p', dl.quality)));
  const conf = h('details', { className: 'conf' }, h('summary', {}, '⚙ Cấu hình hiện tại (tab Render)'),
    h('div', {}, h('label', { className: 'row', style: 'margin:0 0 8px' }, 'Chất lượng tải', quality),
      h('div', { className: 'dim' }, `Dịch sang ${meta.langs[settings.target_lang]?.name || settings.target_lang} · giọng ${settings.voice}`),
      h('button', { className: 'link', onclick: () => go('render') }, 'Sửa ở tab Render →')));
  const dlJobs = () => jobs.filter(j => j.type === 'download');
  const actions = h('div', { className: 'panel acts' },
    big('hero', '👁 Xem trước & chọn', 'Xem danh sách video trước khi render', async () => { found = await resolve(); show(); list.scrollIntoView({ behavior: 'smooth' }); }),
    big('', '🚀 Tải hết (không xem)', 'Tải hết theo từ khóa/kênh, không xem trước', all),
    big('', '📋 Thêm vào hàng đợi', 'Xếp nhiều job tải, chạy lần lượt tự động', async () => { await all(); url.value = ''; url.focus(); }),
    big('', '■ Dừng tất cả', 'Dừng tải đang chạy', async () => {
      const live = dlJobs().filter(j => ['queued', 'running'].includes(j.status));
      if (!live.length) throw Error('Không có việc tải nào đang chạy');
      await Promise.all(live.map(j => req('POST', `/api/jobs/${j.id}/cancel`))); await poll();
    }),
    autoBtn, conf);
  const pTitle = h('span'), pBar = h('div', { className: 'bar' }, h('i')), pPct = h('b', { className: 'pct' }), pStat = h('div', { className: 'dim t2' }), pSpeed = h('span'), pEta = h('span');
  const prog = h('div', { className: 'panel pcard' }, h('div', { className: 'row' }, h('b', { className: 'grow' }, 'Tiến trình'), pTitle), pBar, pPct, pStat, h('div', { className: 'dim prow' }, pSpeed, pEta));
  const qSum = h('span', { className: 'dim' }), qList = h('div', { className: 'qlist' });
  const queue = h('div', { className: 'panel qcard' }, h('div', { className: 'row' }, h('b', { className: 'grow' }, '📋 Hàng đợi tải'), qSum), qList,
    h('div', { className: 'qbtns' },
      btn('⏸ Dừng sau task này', async () => { const q = dlJobs().filter(j => j.status === 'queued'); await Promise.all(q.map(j => req('POST', `/api/jobs/${j.id}/cancel`))); toast(q.length ? `Đã bỏ ${q.length} việc đang chờ` : 'Không có việc nào đang chờ'); await poll(); }, 'sm'),
      btn('↻ Thử lại tất cả lỗi', async () => { const e = dlJobs().filter(j => j.status === 'error'); if (!e.length) throw Error('Không có việc lỗi'); await Promise.all(e.map(j => req('POST', `/api/jobs/${j.id}/retry`))); await poll(); }, 'sm'),
      btn('🧹 Xoá xong/lỗi', async () => { await req('POST', '/api/jobs/clear?type=download'); await poll(); }, 'sm')));

  // ----- phần trên: thống kê, đăng nhập nền tảng, chọn nền tảng -----
  const stats = h('div', { className: 'stats five' });
  const range = h('select', { 'aria-label': 'Khoảng ngày', onchange: () => { dl.range = range.value; keepDl(); drawStats(); } }, RANGES.map(([v, t]) => option(v, t, dl.range)));
  function drawStats() {
    const day = new Date(); day.setHours(0, 0, 0, 0);
    const t0 = day / 1000, y0 = t0 - 86400, since = dl.range === 'all' ? 0 : dl.range === 'today' ? t0 : Date.now() / 1000 - 86400 * +dl.range;
    const raw = library.filter(v => v.kind === 'raw'), today = raw.filter(v => v.created >= t0).length, diff = today - raw.filter(v => v.created >= y0 && v.created < t0).length;
    const inRange = jobs.filter(j => j.created >= since), n = st => inRange.filter(j => j.status === st).length;
    const dlLive = jobs.filter(j => j.type === 'download' && ['queued', 'running'].includes(j.status)).length, busy = jobs.filter(j => j.status === 'running').length;
    const up = Math.max(0, Date.now() / 1000 - meta.started), upText = up < 3600 ? `${Math.floor(up / 60)}m` : `${Math.floor(up / 3600)}h ${Math.floor(up % 3600 / 60)}m`;
    const stat = (ic, c, label, num, note, cls = '') => h('div', { className: 'stat', style: '--c:' + c }, icon(ic), h('div', {}, label), h('b', {}, String(num)), h('span', { className: cls }, note));
    stats.replaceChildren(stat('film', '#ff6f91', 'Video hôm nay', today, `${diff >= 0 ? '↑ +' : '↓ '}${diff} so với hôm qua`, diff > 0 ? 'ok' : diff < 0 ? 'ok' : ''),
      stat('down', '#45c4e8', 'Đang tải', dlLive, 'trong hàng đợi'), stat('check', '#36d17c', 'Đã hoàn thành', n('done'), 'đã xử lý xong'),
      stat('warn', '#f5b544', 'Lỗi', n('error'), 'trong hàng đợi', n('error') ? 'bad' : ''), stat('clock', '#a58bff', 'Thời gian chạy', upText, busy ? `● Đang chạy ${busy} việc` : '● Sẵn sàng', 'ok'));
  }
  const loginGrid = h('div', { className: 'lgrid' });
  let plat = { open: false, items: {} };
  const platCall = async (path, msg) => { plat = await req('POST', `/api/platforms${path}`); drawLogin(); if (msg) toast(msg); };
  function drawLogin() {
    loginGrid.replaceChildren(...Object.entries(PLATS).filter(([, x]) => x[3] !== 'hide').map(([k, [name]]) => {
      const st = PLATS[k][3] === 'ns' ? 'ns' : plat.items[k]?.status || 'no', [mark, text] = LOGIN_ST[st];
      return h('div', { className: 'lcard ' + st }, h('div', { className: 'lt' }, badge(k), h('div', { className: 'grow' }, h('b', {}, name), h('span', { className: 'dim' }, text)), mark ? h('span', { className: 'lmark', title: text }, mark) : null),
        st === 'ns' ? null : st === 'ok' ? btn('▮ Đăng xuất', () => platCall(`/${k}/logout`, `Đã đăng xuất ${name}`), 'lbtn out')
          : btn('🔑 Đăng nhập', () => platCall(`/${k}/login`, 'Đăng nhập trong cửa sổ vừa mở, xong thì đóng nó lại'), 'lbtn'));
    }));
  }
  const loginPanel = h('div', { className: 'panel' },
    h('div', { className: 'row' }, h('span', { className: 'grow' }, '🔑 ', h('b', {}, 'Đăng nhập nền tảng'), h('span', { className: 'dim' }, ' (chỉ lần đầu — bấm Đăng nhập để mở web đăng nhập, xong đóng cửa sổ là lưu)')),
      btn('↻ Kiểm tra lại', () => platCall('/refresh', 'Đã kiểm tra lại'), 'sm')),
    loginGrid,
    h('p', { className: 'legend' }, h('span', { className: 'ok' }, '● Xanh ✓ = đã đăng nhập'), ' · ', h('span', { className: 'bad' }, '● Đỏ ✕ = chưa đăng nhập'), ' · ', h('span', { className: 'warnc' }, '● Vàng ! = đang mở / chưa rõ'), ' · ', h('span', { className: 'ok' }, '● Xanh – = không cần đăng nhập (yt-dlp)'), ' · ', h('span', { className: 'dim' }, 'Xám = yt-dlp chưa tải được nền tảng này')),
    h('p', { className: 'legend' }, '💡 Đỏ không có nghĩa là không tải được: video công khai thường vẫn tải được ở chế độ ', h('b', {}, '"Theo link"'), ' khi chưa đăng nhập. Video giới hạn tuổi, riêng tư, hoặc khi nền tảng chặn bot thì mới cần đăng nhập.'));
  const platRow = h('div', { className: 'prow2', role: 'radiogroup', 'aria-label': 'Chọn nền tảng' });
  function drawPlats() {
    platRow.replaceChildren(...Object.entries(PLATS).map(([k, [name, , , ns]]) => h('button', { role: 'radio', 'aria-checked': String(k === dl.platform), className: 'pchip' + (k === dl.platform ? ' on' : '') + (ns === 'ns' ? ' ns' : ''), title: ns === 'ns' ? 'yt-dlp chưa tải được nền tảng này' : name,
      onclick: () => { dl.platform = k; keepDl(); drawPlats(); drawMode(); if (ns === 'ns') toast(`${name}: yt-dlp chưa tải được nền tảng này`, true); } }, badge(k), h('span', {}, name))));
  }
  drawPlats(); drawStats();
  // Dán link (mọi cách trừ từ khóa) thì tự chọn nền tảng theo link đầu tiên nhận ra
  url.addEventListener('input', () => {
    const k = dl.mode !== 'keyword' && platformOf(url.value);
    if (k && k !== dl.platform) { dl.platform = k; keepDl(); drawPlats(); drawMode(); }
  });

  let info = { eta: {}, log: [] }, logKey = '';
  function drawLog2() {
    const from = +localStorage.dlLogFrom || 0, log = info.log.filter(x => x[0] > from), key = `${from}|${log.length}|${log.at(-1)?.[0]}`;
    if (key === logKey) return;
    logKey = key;
    const stick = logBox.scrollHeight - logBox.scrollTop - logBox.clientHeight < 30;
    logBox.replaceChildren(...(log.length ? log.map(([t, kind, text]) => h('div', { className: kind === 'error' ? 'bad' : kind === 'done' ? 'ok' : kind === 'start' ? 'go' : '' },
      `[${new Date(t * 1000).toLocaleTimeString('en', { hour: 'numeric', minute: '2-digit' }).replace(' ', '')}] ${LOG_ICON[kind] || '•'} ${text}`)) : [h('div', { className: 'dim' }, 'Chưa có hoạt động.')]));
    if (stick) logBox.scrollTop = logBox.scrollHeight;
  }
  function drawSide() {
    const js = dlJobs(), n = st => js.filter(j => j.status === st).length;
    // Đợt hiện tại: từ việc còn sống cũ nhất trở về sau
    const live = js.filter(j => ['queued', 'running'].includes(j.status)), from = Math.min(...live.map(j => j.created));
    const batch = live.length ? js.filter(j => j.created >= from && j.status !== 'cancelled') : [];
    const run = js.find(j => j.status === 'running'), over = batch.filter(j => ['done', 'error'].includes(j.status)).length;
    const p = batch.length ? Math.floor((over + (run?.progress || 0)) / batch.length * 100) : 0, e = run && info.eta[run.id];
    pTitle.textContent = `${over}/${batch.length} video`; pBar.firstChild.style.width = p + '%'; pPct.textContent = p + '%';
    pStat.textContent = run ? `${run.step || 'Đang tải'} · ${run.title}` : live.length ? 'Đang chờ…' : 'Sẵn sàng';
    pSpeed.textContent = `Tốc độ: ${e?.speed ? speed(e.speed) : '—'}`; pEta.textContent = `Ước tính còn: ${e ? left(e.left) : '—'}`;
    qSum.textContent = `${n('running')} đang · ${n('queued')} chờ · ${n('done')} xong · ${n('error')} lỗi`;
    qList.replaceChildren(...(js.length ? js.slice(0, 50).map(j => {
      const [tag, cls] = JOB_TAG[j.status], pf = platform(j.title);
      return h('div', { className: 'qi', title: j.message || j.title }, h('span', { className: 'tag ' + cls }, j.status === 'done' ? '✔ ' : '', tag),
        h('span', { className: 'wrap qt' }, pf && pf !== j.title ? `${pf} · ${j.title}` : j.title),
        h('span', { className: 'dim' }, j.status === 'running' ? `${Math.round(j.progress * 100)}%` : j.status === 'done' ? 'Hoàn tất' : j.status === 'error' ? 'Lỗi' : STATUS[j.status]),
        btn('✕', async () => { await req(['queued', 'running'].includes(j.status) ? 'POST' : 'DELETE', `/api/jobs/${j.id}${['queued', 'running'].includes(j.status) ? '/cancel' : ''}`); await poll(); }, 'x'));
    }) : [h('div', { className: 'dim', style: 'padding:8px 0' }, 'Chưa có việc tải nào.')]));
  }
  let tick = 0;
  const refresh = async () => {
    try { info = await req('GET', '/api/progress'); if (tick++ % 2 === 0) { plat = await req('GET', '/api/platforms'); drawLogin(); } } catch { /* mất kết nối: loop() báo */ }
    drawSide(); drawLog2(); drawStats();
  };
  drawLogin();
  const head = pageHead('bolt', 'Tải ngay', 'Chọn nền tảng và thiết lập thông tin để bắt đầu tải video.');
  head.firstChild.append(h('button', { className: 'help', title: 'Hướng dẫn', 'aria-label': 'Hướng dẫn', onclick: () => ask(HELP, { ok: 'Đã hiểu' }) }, '?'));
  main.replaceChildren(h('div', { className: 'dltop' }, head, h('label', { className: 'range' }, '📅 Ngày', range)), stats, loginPanel,
    h('div', { className: 'flabel' }, 'Chọn nền tảng'), platRow,
    h('div', { className: 'dlgrid' }, h('div', { className: 'dlmain' }, leftCol, list), h('div', { className: 'dlside' }, actions, prog, queue)));
  show();
  onJobs = () => { drawSide(); drawStats(); };
  await refresh();
  viewTimer = setInterval(refresh, 1500);
}

// ---------- Thư viện ----------
const KIND = { raw: 'Video gốc', clip: 'Clip đã cắt', output: 'Đã render' };
// out: trang Đã render; không thì trang File đã tải
async function viewLibrary(out = false) {
  library = await req('GET', '/api/videos');
  const all = library.filter(v => (v.kind === 'output') === out);
  selected = new Set([...selected].filter(id => library.some(v => v.id === id)));
  const kind = h('select', { onchange: draw, 'aria-label': 'Loại' }, option('', 'Tất cả'), Object.entries(KIND).filter(([k]) => k !== 'output').map(([k, t]) => option(k, t)));
  const q = h('input', { placeholder: 'Tìm theo tên', oninput: draw, className: 'grow' });
  const grid = h('div', { className: 'grid' }), count = h('span', { className: 'dim' });
  const picked = () => { count.textContent = `Đã chọn ${selected.size}`; drawSteps(); };
  function draw() {
    picked();
    const vs = all.filter(v => (!kind.value || v.kind === kind.value) && v.title.toLowerCase().includes(q.value.toLowerCase()));
    grid.replaceChildren(...vs.map(v => {
      const card = h('div', { className: 'card' + (selected.has(v.id) ? ' on' : '') },
        h('button', { className: 'thumb', 'aria-label': 'Phát ' + v.title, onclick: () => play(v.id) }, h('img', { src: `/api/videos/${v.id}/frame`, alt: '', loading: 'lazy' }), icon('play')),
        h('div', { className: 'b' }, h('div', { className: 't', textContent: v.title, title: v.title }),
          h('div', { className: 'dim' }, `${KIND[v.kind]} · ${clock(v.duration)} · ${v.width}×${v.height}`),
          h('div', { className: 'row', style: 'margin:0;gap:5px' },
            h('label', {}, h('input', { type: 'checkbox', checked: selected.has(v.id), onchange: e => { e.target.checked ? selected.add(v.id) : selected.delete(v.id); card.classList.toggle('on', e.target.checked); picked(); } }), ' Chọn'),
            btn('Cắt', async () => {
              const s = await ask('Cắt thành các clip dài bao nhiêu giây?', { value: '60', ok: 'Cắt' }); if (!s) return;
              await req('POST', '/api/split', { video: v.id, seconds: parseInt(s) || 0 }); toast('Đã xếp vào hàng đợi');
            }, 'ghost'),
            btn('Xoá', async () => {
              if (!await ask(`Xoá hẳn file này khỏi máy?\n${v.title}`, { ok: 'Xoá', danger: true })) return;
              const done = await req('DELETE', `/api/videos/${v.id}`); if (!done.deleted) toast('Đã bỏ khỏi thư viện. File nằm ngoài thư mục app nên vẫn còn trên máy.'); selected.delete(v.id); await viewLibrary(out);
            }, 'ghost'))));
      return card;
    }));
    if (!vs.length) grid.replaceChildren(empty(all.length ? 'Không có video nào khớp.' : out ? 'Chưa có video nào được render.' : 'Chưa có video. Tải từ link hoặc thêm từ máy.'));
  }
  main.replaceChildren(out ? pageHead('clap', 'Đã render', 'Video thành phẩm, sẵn sàng để đăng.') : pageHead('folder', 'File đã tải', 'Chọn video rồi chuyển sang Render.'), h('div', { className: 'row' },
    !out && btn('Thêm video từ máy', () => pick('video/*,.mkv', true, async fs => {
      for (const f of fs) { toast(`Đang chép ${f.name}...`); await upload('video', f); }
      toast('Đã thêm'); if (current === 'library') await viewLibrary();
    })), !out && kind, q, count, btn('Render các video đã chọn', () => go('render'), 'primary')), grid);
  draw();
}

// ---------- Render ----------
const FONTS = ['Arial', 'Tahoma', 'Segoe UI', 'Verdana', 'Times New Roman', 'Impact'].map(x => [x, x]);
const STYLES = {
  'Review phim': 'Giọng kể review phim: lôi cuốn, câu ngắn, gọi nhân vật bằng biệt danh dễ nhớ',
  'Cổ trang, kiếm hiệp': 'Cổ trang: xưng hô ta - ngươi, huynh - muội, tại hạ; từ Hán Việt vừa phải',
  'Hài hước': 'Hài hước, đời thường, dùng khẩu ngữ của giới trẻ Việt',
  'Phim tình cảm': 'Tình cảm, nhẹ nhàng; xưng anh - em đúng quan hệ nhân vật',
  'Quảng cáo, bán hàng': 'Quảng cáo: hào hứng, nhấn vào lợi ích, xưng mình - bạn',
  'Tài liệu, kiến thức': 'Thuyết minh tài liệu: rõ ràng, chính xác, trung tính',
};
const RTABS = { voice: ['Phụ đề & giọng', 'mic'], media: ['Hình & âm thanh', 'film'], brand: ['Thương hiệu', 'image'], more: ['Nâng cao', 'gear'] };
let rtab = 'voice', extra = [];
try { extra = JSON.parse(localStorage.extraLangs || '[]').filter(x => meta.langs[x.lang] && typeof x.voice === 'string'); } catch { /* hỏng thì bỏ */ }
const keepExtra = () => localStorage.extraLangs = JSON.stringify(extra);
// Ngôn ngữ chính (theo cấu hình) rồi tới các ngôn ngữ thêm
const allLangs = () => [{ lang: settings.target_lang, voice: settings.voice }, ...extra.filter(x => x.lang !== settings.target_lang)];

function pickVideos(videos, done) {
  const rows = videos.filter(v => v.kind !== 'output');
  const d = h('dialog', { className: 'picker', onclose: () => { d.remove(); done(); } }, h3('film', 'Chọn video để render'),
    h('div', { className: 'plist' }, rows.length ? rows.map(v => h('label', { className: 'vrow' },
      h('input', { type: 'checkbox', checked: selected.has(v.id), onchange: e => e.target.checked ? selected.add(v.id) : selected.delete(v.id) }),
      h('img', { src: `/api/videos/${v.id}/frame`, alt: '', loading: 'lazy' }), h('div', {}, h('div', { className: 't2' }, v.title), h('span', { className: 'dim' }, `${KIND[v.kind]} · ${clock(v.duration)}`)))) : empty('Chưa có video. Tải ở tab Tải ngay trước đã.')),
    h('div', { className: 'row', style: 'justify-content:flex-end;margin:14px 0 0' }, h('button', { className: 'primary', onclick: () => d.close() }, 'Xong')));
  document.body.append(d); d.showModal();
}

// Kéo thả trên khung xem trước: move nhận độ dời theo % khung
function dragging(el, box, begin, move, end) {
  el.addEventListener('pointerdown', e => {
    e.preventDefault(); e.stopPropagation(); el.setPointerCapture(e.pointerId);
    const r = box().getBoundingClientRect(), x = e.clientX, y = e.clientY, from = begin();
    const on = m => move(from, (m.clientX - x) / r.width * 100, (m.clientY - y) / r.height * 100);
    const off = () => { el.removeEventListener('pointermove', on); el.removeEventListener('pointerup', off); el.removeEventListener('pointercancel', off); end(); };
    el.addEventListener('pointermove', on); el.addEventListener('pointerup', off); el.addEventListener('pointercancel', off);
  });
}

async function viewRender() {
  const [videos, presets, assets] = await Promise.all([req('GET', '/api/videos'), req('GET', '/api/presets'), req('GET', '/api/assets')]);
  if (current !== 'render') return;
  library = videos;
  selected = new Set([...selected].filter(id => videos.some(v => v.id === id)));
  for (const [k, kind] of [['music', 'music'], ['logo', 'logo'], ['intro', 'clip'], ['outro', 'clip']]) if (settings[k] && !assets[kind].includes(settings[k])) settings[k] = '';
  const chosen = () => videos.filter(v => selected.has(v.id));
  const pct = x => Math.round(x * 100) + '%', p0 = x => Math.round(x * 10) / 10 + '%';

  // ----- ô nhập -----
  const set = (k, v, redraw) => { settings[k] = v; keep(); paint(); if (redraw) drawBody(); };
  const field = (label, el, out) => h('div', { className: 'field' }, h('label', {}, label), el, out);
  const sw = (k, label, redraw) => h('input', { type: 'checkbox', className: 'sw', checked: settings[k], 'aria-label': label, onchange: e => set(k, e.target.checked, redraw) });
  const line = (k, label, note, redraw) => h('label', { className: 'line' }, h('span', {}, h('b', {}, label), note ? h('span', { className: 'dim' }, note) : null), sw(k, label, redraw));
  const slider = (k, label, min, max, step, show) => {
    const out = h('span', { className: 'dim' }, show(settings[k]));
    return field(label, h('input', { type: 'range', min, max, step, value: settings[k], 'aria-label': label, oninput: e => { set(k, +e.target.value); out.textContent = show(+e.target.value); } }), out);
  };
  const list = (k, label, opts, redraw) => h('select', { 'aria-label': label, onchange: e => set(k, e.target.value, redraw) }, opts.map(([v, t]) => option(v, t, settings[k])));
  const choose = (k, label, opts, redraw) => field(label, list(k, label, opts, redraw));
  const color = (k, label) => field(label, h('input', { type: 'color', value: settings[k], 'aria-label': label, oninput: e => set(k, e.target.value) }));
  const number = (k, label) => field(label, h('input', { type: 'number', min: 0, step: .5, value: settings[k], 'aria-label': label, onchange: e => { const v = Math.max(0, +e.target.value || 0); e.target.value = v; set(k, v); } }), h('span', { className: 'dim' }, 'giây'));
  const tile = (ic, title, note, ...kids) => h('section', { className: 'tile' }, h('div', { className: 'th' }, icon(ic), h('div', {}, h('b', {}, title), note ? h('div', { className: 'dim' }, note) : null)), ...kids);
  // Chọn file đã tải lên, tải thêm, hoặc xoá
  const assetBox = (k, kind, none, accept, ...more) => h('div', {},
    h('select', { 'aria-label': none, style: 'width:100%', onchange: e => { set(k, e.target.value, true); if (k === 'logo') drawStage(); } }, option('', none, settings[k]), assets[kind].map(n => option(n, n, settings[k]))),
    h('div', { className: 'row', style: 'margin:9px 0 0' },
      btn('Tải lên', () => pick(accept, false, async ([f]) => { const { name } = await upload(kind, f); set(k, name); await viewRender(); })), ...more,
      settings[k] ? btn('Xoá file', async () => {
        if (!await ask(`Xoá hẳn file này khỏi app?\n${settings[k]}`, { ok: 'Xoá', danger: true })) return;
        await req('DELETE', `/api/assets/${encodeURIComponent(settings[k])}`); set(k, ''); await viewRender();
      }, 'ghost') : null));

  // ----- xem trước -----
  const stageBox = h('div');
  let st = null;
  function drawStage() {
    const v = chosen()[0];
    st = null;
    if (!v) return stageBox.replaceChildren();
    const url = `/api/videos/${v.id}/frame`;
    st = { v, bg: h('img', { className: 'sbg', src: url, alt: '' }), img: h('img', { src: url, alt: 'Khung hình mẫu', draggable: false }), band: h('div', { className: 'band', title: 'Kéo để dời vùng che' }), grip: h('i', { className: 'grip' }),
      sub: h('div', { className: 'ssub', title: 'Kéo để dời phụ đề' }, h('span', {}, 'Phụ đề mẫu sẽ nằm ở đây')), logo: h('div', { className: 'slogo', title: 'Kéo để dời, kéo góc để đổi cỡ' }), lgrip: h('i', { className: 'grip' }), text: h('div', { className: 'stext' }) };
    st.band.append(st.grip);
    st.inner = h('div', { className: 'sinner' }, st.img, st.band); st.fg = h('div', { className: 'sfg' }, st.inner);
    if (settings.logo) st.logo.append(h('img', { src: `/api/assets/${encodeURIComponent(settings.logo)}`, alt: 'Logo', draggable: false }), st.lgrip);
    st.stage = h('div', { className: 'stage' }, st.bg, st.fg, st.sub, st.logo, st.text);
    const lim = (x, a, b) => Math.round(Math.min(b, Math.max(a, x)) * 10) / 10, all = keys => () => Object.fromEntries(keys.map(k => [k, settings[k]])), S = () => st.stage;
    const put = o => { Object.assign(settings, o); paint(); }, end = () => { keep(); drawBody(); };
    dragging(st.sub, S, all(['sub_y']), (f, x, y) => put({ sub_y: Math.round(lim(f.sub_y + y, 10, 100)) }), end);
    dragging(st.logo, S, all(['logo_x', 'logo_y', 'logo_w']), (f, x, y) => put({ logo_x: lim(f.logo_x + x, 0, 100 - f.logo_w), logo_y: lim(f.logo_y + y, 0, 95) }), end);
    dragging(st.lgrip, S, all(['logo_w']), (f, x) => put({ logo_w: lim(f.logo_w + x, 2, 100 - settings.logo_x) }), end);
    dragging(st.band, () => st.inner, all(['cover_top']), (f, x, y) => put({ cover_top: Math.round(lim(f.cover_top + y, 0, Math.min(98, 100 - settings.cover_height))) }), end);
    dragging(st.grip, () => st.inner, all(['cover_height']), (f, x, y) => put({ cover_height: Math.round(lim(f.cover_height + y, 2, Math.min(60, 100 - settings.cover_top))) }), end);
    stageBox.replaceChildren(h('div', { className: 'panel' }, h3('play', 'Xem trước'), st.stage, h('p', { className: 'dim', style: 'margin:10px 0 0' }, 'Kéo phụ đề, logo hoặc vùng che để đổi vị trí. Đây là hình minh hoạ, bản render có thể lệch chút.')));
    paint();
  }
  function paint() {
    if (!st) return;
    const s = settings, [W, H] = { '9:16': [9, 16], '16:9': [16, 9], '1:1': [1, 1] }[s.aspect] || [st.v.width, st.v.height], R = W / H, r = st.v.width / st.v.height, unit = Math.min(1, H / W);
    Object.assign(st.stage.style, { aspectRatio: `${W}/${H}`, width: `min(100%,${Math.round(320 * R)}px)` });
    st.bg.hidden = s.aspect === 'original';
    Object.assign(st.fg.style, { width: (r > R ? 100 : r / R * 100) + '%', height: (r > R ? R / r * 100 : 100) + '%' });
    st.inner.style.transform = `scale(${s.zoom})`;
    Object.assign(st.img.style, { transform: s.mirror ? 'scaleX(-1)' : '', filter: s.vivid ? 'saturate(1.1)' : '' });
    const follow = s.cover === 'box' && s.subtitles;
    Object.assign(st.band.style, { display: s.cover === 'none' || follow ? 'none' : '', top: s.cover_top + '%', height: Math.min(s.cover_height, 100 - s.cover_top) + '%', background: s.cover === 'box' ? '#000' : '', backdropFilter: s.cover === 'blur' ? 'blur(6px)' : '' });
    Object.assign(st.sub.style, { display: s.subtitles && !s.audio_only ? '' : 'none', bottom: 100 - s.sub_y + '%', fontSize: unit * s.sub_size * .9 + 'cqw', color: s.sub_color, fontFamily: s.sub_font });
    st.sub.firstChild.className = follow ? 'box solid' : s.sub_box ? 'box' : '';
    st.sub.firstChild.style.padding = follow ? `${unit * s.cover_pad_y}cqw ${unit * s.cover_pad_x}cqw` : '';
    Object.assign(st.logo.style, { display: s.logo ? '' : 'none', left: s.logo_x + '%', top: s.logo_y + '%', width: s.logo_w + '%' });
    st.text.textContent = s.brand_text; st.text.className = `stext ${s.brand_pos}${s.brand_run ? ' run' : ''}`;
    Object.assign(st.text.style, { fontSize: unit * s.brand_size * .9 + 'cqw', color: s.brand_color, opacity: s.brand_opacity, fontFamily: s.brand_font });
  }

  // ----- cột trái -----
  const srcBox = h('div', { className: 'panel' }), queueBox = h('div', { className: 'panel' });
  const refresh = () => { drawSource(); drawStage(); drawBar(); drawSteps(); };
  function drawSource() {
    const vs = chosen();
    const dir = h('input', { value: settings.out_dir, placeholder: meta.outputs, 'aria-label': 'Thư mục lưu', className: 'grow', style: 'min-width:0', onchange: e => set('out_dir', e.target.value.trim()) });
    srcBox.replaceChildren(h('div', { className: 'phead' }, h3('film', 'Video nguồn'), btn('+ Chọn video', () => pickVideos(videos, refresh), 'dash')),
      vs.length ? h('div', { className: 'plist short' }, vs.map(v => h('div', { className: 'vrow' }, h('img', { src: `/api/videos/${v.id}/frame`, alt: '', loading: 'lazy' }), h('div', {}, h('div', { className: 't2', title: v.title }, v.title), h('span', { className: 'dim' }, `${clock(v.duration)} · ${v.width}×${v.height}`)),
        h('button', { className: 'ghost x', 'aria-label': 'Bỏ ' + v.title, onclick: () => { selected.delete(v.id); refresh(); } }, '×')))) : h('p', { className: 'dim' }, 'Chưa chọn video.'),
      h('div', { className: 'phead foot' }, h('span', { className: 'dim' }, vs.length ? `Đã chọn ${vs.length} video` : ''), vs.length ? h('button', { className: 'link', onclick: () => { selected.clear(); refresh(); } }, 'Bỏ chọn tất cả') : null),
      h('label', { className: 'dim' }, 'Thư mục lưu'),
      h('div', { className: 'row', style: 'margin:5px 0 0;flex-wrap:nowrap' }, dir, btn('Chọn', async () => { const r = await req('POST', '/api/pick-folder'); if (r.dir) { set('out_dir', r.dir); drawSource(); } }),
        settings.out_dir ? h('button', { className: 'ghost x', 'aria-label': 'Về thư mục mặc định', title: 'Về thư mục mặc định', onclick: () => { set('out_dir', ''); drawSource(); } }, '×') : null));
  }
  onJobs = () => {
    const js = jobs.filter(j => ['render', 'analyze'].includes(j.type)), live = js.filter(j => ['queued', 'running'].includes(j.status));
    const act = (j, name) => async () => { await req('POST', `/api/jobs/${j.id}/${name}`); await poll(); };
    queueBox.replaceChildren(h('div', { className: 'phead' }, h3('clock', 'Danh sách render'), live.length ? h('span', { className: 'badge' }, String(live.length)) : null),
      ...(js.length ? js.slice(0, 8).map(j => h('div', { className: `qrow ${j.status}` }, h('div', {}, h('div', { className: 't2', title: j.title }, j.title),
        h('span', { className: STATUS_CLS[j.status] ? 'small ' + STATUS_CLS[j.status] : 'dim', title: j.message }, j.status === 'running' ? `${j.step || STATUS.running} · ${Math.round(j.progress * 100)}%` : `${TYPE[j.type]} · ${STATUS[j.status]}`)),
      h('span', { className: 'qacts' }, ['queued', 'running'].includes(j.status) ? btn('Huỷ', act(j, 'cancel'), 'danger') : j.status === 'done' ? (j.type === 'analyze' ? btn('Duyệt', () => go('cues')) : null) : btn('Chạy lại', act(j, 'retry')),
        // Chỉ bỏ dòng khỏi danh sách, video và file đã render vẫn giữ nguyên. Đang chạy thì phải Huỷ trước.
        j.status === 'running' ? null : (() => { const b = btn('', async () => { if (j.status === 'queued') await req('POST', `/api/jobs/${j.id}/cancel`); await req('DELETE', `/api/jobs/${j.id}`); await poll(); }, 'ghost trash');
          b.title = b.ariaLabel = 'Xoá dòng này (không xoá video)'; b.append(icon('trash')); return b; })()),
      j.status === 'running' ? h('progress', { max: 1, value: j.progress }) : null)) : [h('p', { className: 'dim', style: 'margin:0' }, 'Chưa có video nào đang render.')]),
      js.length > 8 ? h('button', { className: 'link', onclick: () => go('jobs') }, `Xem tất cả ${js.length} việc`) : '');
  };

  // ----- các tab -----
  const langOpts = Object.entries(meta.langs).map(([k, l]) => [k, l.name]);
  function langCard({ lang, voice }, i) {
    const put = v => { if (i) { extra.find(x => x.lang === lang).voice = v; keepExtra(); } else { settings.voice = v; keep(); } };
    let cur = voice;
    return h('div', { className: 'tile' }, h('div', { className: 'phead' }, h('b', {}, meta.langs[lang].name), i ? h('button', { className: 'ghost x', 'aria-label': `Bỏ ${meta.langs[lang].name}`, onclick: () => { extra = extra.filter(x => x.lang !== lang); keepExtra(); drawBody(); drawBar(); } }, '×') : h('span', { className: 'dim' }, 'Chính')),
      settings.dub ? h('div', { className: 'row', style: 'margin:0;flex-wrap:nowrap' }, Object.assign(voiceSelect(lang, voice, v => { cur = v; put(v); }), { className: 'grow', style: 'min-width:0', ariaLabel: `Giọng ${meta.langs[lang].name}` }), btn('Nghe', async () => {
        const r = await req('POST', '/api/tts', { text: { vi: 'Xin chào, đây là giọng đọc thử.', en: 'Hello, this is a voice sample.' }[lang] || meta.langs[lang].name, voice: cur, rate: settings.voice_rate });
        await new Audio(URL.createObjectURL(await r.blob())).play();
      })) : h('span', { className: 'dim' }, 'Chỉ dịch phụ đề'));
  }
  const bodies = {
    voice() {
      const left = langOpts.filter(([k]) => !allLangs().some(x => x.lang === k)), claude = settings.translator.startsWith('claude');
      const dub = h('input', { type: 'checkbox', className: 'sw', checked: settings.dub, 'aria-label': 'Lồng tiếng', onchange: e => { settings.original_volume = e.target.checked ? meta.defaults.original_volume : 1; set('dub', e.target.checked, true); } });
      const style = h('textarea', { rows: 2, maxLength: 500, value: settings.style, placeholder: 'vd: hài hước, xưng tôi - bạn', 'aria-label': 'Văn phong', disabled: !claude, oninput: e => set('style', e.target.value) });
      return [h('div', { className: 'phead' }, h('div', { className: 'th' }, icon('mic'), h('div', {}, h('b', {}, 'Lồng tiếng'), h('div', { className: 'dim' }, 'Mỗi ngôn ngữ ra một video riêng'))), dub),
        h('div', { className: 'tiles' }, allLangs().map(langCard), left.length ? h('div', { className: 'tile add' }, h('select', { 'aria-label': 'Thêm ngôn ngữ', onchange: e => {
          const lang = e.target.value; extra.push({ lang, voice: meta.voices.find(v => v.id.startsWith(meta.langs[lang].voice))?.id || '' }); keepExtra(); drawBody(); drawBar();
        } }, option('', '+ Thêm ngôn ngữ', ''), left.map(([k, t]) => option(k, t)))) : null),
        settings.dub ? slider('voice_rate', 'Tốc độ đọc', -30, 60, 5, x => (x > 0 ? '+' : '') + x + '%') : null,
        settings.dub ? slider('voice_volume', 'Âm lượng giọng', 0.5, 2.5, 0.1, x => Math.round(x * 100) + '%') : null,
        h('hr'), line('subtitles', 'Tạo phụ đề', 'in lên video', true),
        settings.subtitles ? h('div', { className: 'two' }, choose('sub_font', 'Phông', FONTS), slider('sub_size', 'Cỡ chữ', 2, 12, .5, p0), slider('sub_y', 'Vị trí', 10, 100, 1, p0), color('sub_color', 'Màu chữ'), line('sub_box', 'Nền mờ sau chữ')) : null,
        h('div', { className: 'two', style: 'margin-top:10px' }, choose('cover', 'Che chữ gốc', [['none', 'Không che'], ['blur', 'Làm mờ'], ['box', 'Dải đen']], true), ...(settings.cover === 'none' ? [] : settings.cover === 'box' && settings.subtitles
          ? [slider('cover_pad_x', 'Đệm ngang', 0, 10, .1, p0), slider('cover_pad_y', 'Đệm dọc', 0, 10, .1, p0), h('p', { className: 'dim', style: 'grid-column:1/-1;margin:0' }, 'Dải đen ôm theo phụ đề, chỉ hiện khi có chữ. Kéo phụ đề đè lên chữ gốc.')]
          : [slider('cover_top', 'Mép trên', 0, 98, 1, p0), slider('cover_height', 'Chiều cao', 2, 60, 1, p0)])),
        h('hr'), h('div', { className: 'two' }, choose('source_lang', 'Tiếng gốc', [['auto', 'Tự nhận'], ...langOpts]),
          // Bán tự động không dịch: người dùng tự dịch SRT gốc ở ngoài app
          semi() ? h('div', { className: 'dim', style: 'align-self:end' }, 'Bán tự động không chạy bộ dịch: chỉ nghe lấy SRT gốc, bạn tự dịch ở ngoài app rồi nhập lại.')
            : choose('translator', 'Bộ dịch', [['offline', 'Ngoại tuyến (miễn phí)'], ['google', 'Google (miễn phí, hay bị giới hạn)'], ['claude_code', 'Claude Code (hay nhất, trừ hạn mức)'], ['claude', 'Claude API (tính phí)']], true)),
        semi() ? null : h('div', { className: 'tile mark' }, h('div', { className: 'phead' }, h('div', {}, h('b', {}, 'Văn phong và thể loại'), h('div', { className: 'dim' }, claude ? 'Chọn đúng loại video để lời dịch hợp giọng.' : 'Chỉ dùng được khi bộ dịch là Claude Code hoặc Claude API.')),
          h('select', { 'aria-label': 'Thể loại', disabled: !claude, onchange: e => set('style', STYLES[e.target.value] || '', true) }, option('', 'Chung', ''), Object.keys(STYLES).map(n => option(n, n, Object.keys(STYLES).find(k => STYLES[k] === settings.style))))), style),
        h('label', { className: 'line' }, semi() ? h('span', {}, h('b', {}, 'Nghe lại từ đầu'), h('span', { className: 'dim' }, 'bỏ SRT gốc đã nghe, nghe lại video'))
          : h('span', {}, h('b', {}, 'Dịch lại từ đầu'), h('span', { className: 'dim' }, 'bỏ bản dịch cũ và phụ đề đã sửa tay')), fresh)];
    },
    media() {
      return [h('div', { className: 'th' }, icon('film'), h('div', {}, h('b', {}, 'Chỉnh video'), h('div', { className: 'dim' }, 'Hình ảnh và thời lượng'))),
        h('div', { className: 'tiles' }, tile('bolt', 'Tốc độ', '', slider('speed', 'Nhanh chậm', .5, 2, .05, x => x + '×')),
          tile('image', 'Tỉ lệ khung hình', '', list('aspect', 'Tỉ lệ khung hình', [['original', 'Giữ nguyên'], ['9:16', 'Dọc 9:16'], ['16:9', 'Ngang 16:9'], ['1:1', 'Vuông 1:1']])),
          tile('play', 'Phóng to', 'cắt bớt rìa hình', slider('zoom', 'Mức', 1, 2, .05, pct)),
          tile('cut', 'Cắt đầu / cuối', 'áp dụng cho mọi video', number('trim_start', 'Đầu'), number('trim_end', 'Cuối')),
          tile('film', 'Hiệu ứng', '', line('mirror', 'Lật gương', 'tắt nếu trong hình có chữ'), line('vivid', 'Màu tươi hơn', '+10% bão hoà'))),
        h('hr'), h('div', { className: 'th' }, icon('wave'), h('div', {}, h('b', {}, 'Âm thanh'))),
        h('div', { className: 'tiles' }, tile('mic', 'Tiếng gốc', 'kéo về 0% để tắt hẳn', line('keep_music', 'Giữ nhạc, bỏ giọng gốc', 'AI tách giọng người ra; mỗi video chỉ tách một lần', true), settings.keep_music ? slider('background_volume', 'Nhạc gốc', 0, 1, .05, pct) : slider('original_volume', 'Âm lượng', 0, 1, .02, pct)),
          tile('wave', 'Nhạc nền', 'tự lặp cho đủ video', assetBox('music', 'music', 'Không thêm nhạc', 'audio/*', btn('Lấy từ video', async () => {
            const v = chosen()[0]; if (!v) throw Error('Chọn một video nguồn trước');
            if (!await ask(`Lấy toàn bộ tiếng của video này làm nhạc nền?\n${v.title}`, { ok: 'Lấy' })) return;
            set('music', (await req('POST', '/api/assets/from-video', { video: v.id })).name); await viewRender();
          })), settings.music ? slider('music_volume', 'Âm lượng', 0, 1, .05, pct) : null)),
        h('hr'), h('div', { className: 'th' }, icon('clap'), h('div', {}, h('b', {}, 'Intro / Outro'), h('div', { className: 'dim' }, 'Ghép clip vào đầu hoặc cuối video'))),
        h('div', { className: 'tiles' }, tile('play', 'Intro', 'clip mở đầu', assetBox('intro', 'clip', 'Không ghép intro', 'video/*,.mkv')), tile('check', 'Outro', 'clip kết thúc', assetBox('outro', 'clip', 'Không ghép outro', 'video/*,.mkv')))];
    },
    brand() {
      return [h('div', { className: 'tiles wide' },
        tile('image', 'Logo', 'kéo trên khung xem trước để đặt vị trí', assetBox('logo', 'logo', 'Không có logo', 'image/png,image/jpeg,image/webp'), ...(settings.logo ? [h('div', { style: 'height:10px' }), slider('logo_w', 'Kích thước', 2, 100, 1, p0), slider('logo_x', 'Ngang', 0, 98, 1, p0), slider('logo_y', 'Dọc', 0, 95, 1, p0)] : [])),
        tile('text', 'Watermark chữ', 'tên kênh in trên video', field('Chữ', h('input', { value: settings.brand_text, placeholder: '@kenh', maxLength: 80, 'aria-label': 'Chữ watermark', oninput: e => set('brand_text', e.target.value) })),
          choose('brand_pos', 'Vị trí', [['tl', 'Trái trên'], ['tr', 'Phải trên'], ['bl', 'Trái dưới'], ['br', 'Phải dưới'], ['c', 'Giữa']]), choose('brand_font', 'Phông', FONTS), slider('brand_size', 'Cỡ chữ', 1, 12, .5, p0), slider('brand_opacity', 'Độ rõ', .1, 1, .05, pct), color('brand_color', 'Màu'), line('brand_run', 'Chữ chạy ngang', '12 giây một lượt')))];
    },
    more() {
      const sel = h('select', { 'aria-label': 'Mẫu cấu hình', className: 'grow', onchange: e => { if (e.target.value) { settings = { ...meta.defaults, ...presets[e.target.value] }; keep(); viewRender().then(() => toast('Đã áp mẫu')); } } }, option('', 'Cấu hình hiện tại', ''), Object.keys(presets).map(n => option(n, n)));
      return [h('div', { className: 'row' }, h('span', {}, 'Mẫu cấu hình'), sel,
        btn('Lưu mẫu', async () => { const name = await ask('Tên mẫu (trùng tên sẽ ghi đè):', { value: '', ok: 'Lưu' }); if (!name) return; await req('POST', '/api/presets', { name, settings }); toast('Đã lưu mẫu'); await viewRender(); }),
        btn('Xoá mẫu', async () => { const name = await ask('Tên mẫu cần xoá:', { value: '', ok: 'Xoá', danger: true }); if (!name) return; if (!(name in presets)) throw Error('Không có mẫu này'); await req('POST', '/api/presets/delete', { name }); await viewRender(); }, 'ghost')),
        h('p', { className: 'dim' }, 'Mẫu nhớ cả thư mục lưu. Muốn mỗi kênh một mẫu và một thư mục riêng: lưu mẫu ở đây rồi gắn vào kênh trong tab Theo dõi kênh.'),
        h('hr'), h('div', { className: 'tiles' },
          tile('check', 'Sau khi xong', '', line('thumbnail', 'Tạo ảnh bìa', 'lưu .jpg cạnh video'), line('delete_source', 'Xoá video gốc', 'chỉ khi render thành công')),
          tile('clap', 'Chế độ xuất', '', line('audio_only', 'Chỉ xuất âm thanh', 'file mp3'), line('upscale', 'Nâng lên 1080p', 'cho video nhỏ hơn 1080p')),
          tile('folder', 'Dung lượng', '', field('Chất lượng', list('quality', 'Chất lượng video', [['high', 'Cao (file nặng)'], ['balanced', 'Cân bằng'], ['small', 'Nhẹ (file nhỏ)']]))))];
    },
  };
  const fresh = h('input', { type: 'checkbox', className: 'sw', 'aria-label': 'Dịch lại từ đầu' });
  const tabs = h('div', { className: 'rtabs' }), body = h('div', { className: 'panel rbody' }), bar = h('div', { className: 'panel rbar' }), mode = h('div', { className: 'panel rmode' });
  function drawBody() {
    tabs.replaceChildren(...Object.entries(RTABS).map(([k, [t, ic]]) => h('button', { className: k === rtab ? 'on' : '', 'aria-pressed': String(k === rtab), onclick: () => { rtab = k; drawBody(); } }, icon(ic), h('span', {}, t))));
    body.replaceChildren(...bodies[rtab]().filter(Boolean));
  }
  const semi = () => localStorage.mode === 'semi';
  function drawMode() {
    const b = (v, t) => h('button', { className: semi() === (v === 'semi') ? 'on' : '', 'aria-pressed': String(semi() === (v === 'semi')), onclick: () => { localStorage.mode = v; drawMode(); drawBar(); drawBody(); } }, t);
    mode.replaceChildren(h('b', {}, 'Chế độ render'), h('div', { className: 'seg' }, b('auto', 'Tự động'), b('semi', 'Bán tự động')),
      h('span', { className: 'dim' }, semi() ? 'Chỉ nghe lời thoại, lấy file SRT gốc. Sang tab Phụ đề tải SRT về, dịch bằng ChatGPT hay nơi khác, rồi Nhập SRT bản dịch. Xong chuyển về Tự động để render.' : 'Chạy một mạch: nghe, dịch, lồng tiếng, xuất. Không dừng lại hỏi.'));
  }
  async function run() {
    const vs = chosen(), langs = allLangs();
    if (!vs.length) throw Error('Chưa chọn video. Bấm “Chọn video” trước.');
    if (!semi() && !settings.dub && !(settings.keep_music ? settings.background_volume : settings.original_volume) && !settings.music && !await ask('Video xuất ra sẽ không có tiếng. Vẫn chạy?', { ok: 'Vẫn chạy' })) return;
    if (!semi() && settings.delete_source && !await ask(`Render xong sẽ xoá hẳn ${vs.length} video gốc khỏi máy. Tiếp tục?`, { ok: 'Tiếp tục', danger: true })) return;
    if (fresh.checked && !await ask('Dịch lại từ đầu sẽ đè lên phụ đề đã sửa tay. Tiếp tục?', { ok: 'Dịch lại', danger: true })) return;
    await req('POST', '/api/render', { videos: vs.map(v => v.id), settings, langs, analyze_only: semi(), fresh: fresh.checked });
    fresh.checked = false;
    toast(`Đã xếp ${vs.length * langs.length} việc vào hàng đợi`);
    await poll();
  }
  function drawBar() {
    const n = chosen().length, l = allLangs().length, cell = (ic, t, v) => h('div', { className: 'cell' }, icon(ic), h('div', {}, h('span', { className: 'dim' }, t), h('b', {}, v)));
    const b = btn(semi() ? 'Nghe lấy SRT' : 'Render ngay', run, 'primary big-btn');
    bar.replaceChildren(cell('folder', 'Đã chọn', `${n} video`), cell('globe', 'Ngôn ngữ', String(l)), cell('clap', 'Kết quả', semi() ? `${n} file SRT gốc` : `${n * l} file`), b);
  }
  main.replaceChildren(pageHead('film', 'Render', 'Dịch, lồng tiếng và in phụ đề cho video đã chọn.'), mode,
    h('div', { className: 'rgrid' }, h('div', {}, srcBox, stageBox, queueBox), h('div', { className: 'rright' }, tabs, body, bar)));
  drawMode(); drawSource(); drawStage(); drawBody(); drawBar(); onJobs();
}

// ---------- Phụ đề ----------
let cueLang = '';
async function viewCues() {
  const videos = (await req('GET', '/api/videos')).filter(v => v.kind !== 'output');
  if (!videos.some(v => v.id === editing)) editing = videos.find(v => selected.has(v.id))?.id ?? videos[0]?.id ?? null;
  if (!editing) return main.replaceChildren(pageHead('text', 'Phụ đề'), empty('Chưa có video nào.'));
  // Mỗi ngôn ngữ ở tab Render (chính + thêm) có bản dịch riêng; SRT gốc thì chung
  const langs = allLangs();
  if (!langs.some(x => x.lang === cueLang)) cueLang = settings.target_lang;
  const id = editing, lang = cueLang;
  const all = Object.fromEntries(await Promise.all(langs.map(async x => [x.lang, await req('GET', `/api/videos/${id}/cues/${x.lang}`)])));
  const got = all[lang], ready = langs.filter(x => !all[x.lang].draft && all[x.lang].cues.length);
  let { cues } = got, dirty = false;
  const srcName = got.src_lang && meta.langs[got.src_lang]?.name || got.src_lang;
  const leave = async () => !dirty || await ask('Phụ đề có thay đổi chưa lưu. Rời đi sẽ mất.', { ok: 'Rời đi', danger: true });
  viewCues.leave = leave;
  const video = h('video', { controls: true, src: `/api/videos/${id}/file`, style: 'max-height:320px;max-width:100%;background:#000' });
  const body = h('tbody');
  const cps = c => c.text.length / Math.max(.1, c.end - c.start);
  const draw = () => body.replaceChildren(...cues.map((c, i) => {
    const tr = h('tr', { className: cps(c) > 22 ? 'hot' : '' });
    const num = k => h('input', { type: 'number', step: .1, min: 0, value: c[k].toFixed(2), 'aria-label': k, onchange: e => { c[k] = +e.target.value; dirty = true; tr.className = cps(c) > 22 ? 'hot' : ''; } });
    tr.append(h('td', {}, btn(String(i + 1), () => { video.currentTime = c.start; return video.play(); }, 'ghost')), h('td', {}, num('start')), h('td', {}, num('end')),
      h('td', { className: 'dim wrap', textContent: c.src }),
      h('td', {}, h('textarea', { rows: 2, value: c.text, 'aria-label': 'Lời dịch', oninput: e => { c.text = e.target.value; dirty = true; tr.className = cps(c) > 22 ? 'hot' : ''; } })),
      h('td', {}, btn('Xoá', () => { cues.splice(i, 1); dirty = true; draw(); }, 'ghost')));
    return tr;
  }));
  const sel = h('select', { className: 'grow', 'aria-label': 'Video', onchange: async e => { const el = e.target; if (await leave()) { editing = +el.value; viewCues(); } else el.value = id; } }, videos.map(v => option(String(v.id), v.title, String(id))));
  const save = async () => { await req('PUT', `/api/videos/${id}/cues/${lang}`, { cues }); dirty = false; };
  const langRow = langs.length > 1 ? h('div', { className: 'langtabs', role: 'tablist', 'aria-label': 'Ngôn ngữ bản dịch' }, langs.map(x => {
    const has = !all[x.lang].draft && all[x.lang].cues.length;
    return h('button', { role: 'tab', 'aria-selected': String(x.lang === lang), className: (x.lang === lang ? 'on ' : '') + (has ? 'has' : 'miss'),
      onclick: async () => { if (x.lang === lang || !await leave()) return; dirty = false; cueLang = x.lang; viewCues(); } },
      h('b', {}, meta.langs[x.lang].name), h('span', {}, has ? '✓ đã có bản dịch' : '– chưa có bản dịch'));
  })) : null;
  // Render ngay bằng bản dịch đang có: không chạy bộ dịch vì bản đã sửa/nhập luôn được dùng nguyên
  const renderNow = btn('▶ Render ngay', async () => {
    if (dirty) { await save(); all[lang] = { ...got, draft: false, cues }; }
    const ok = langs.filter(x => !all[x.lang].draft && all[x.lang].cues.length);
    if (!ok.length) throw Error('Chưa có bản dịch nào. Nhập SRT bản dịch trước.');
    const miss = langs.filter(x => !ok.includes(x)).map(x => meta.langs[x.lang].name);
    if (miss.length && !await ask(`Chưa có bản dịch: ${miss.join(', ')}. Chỉ render ${ok.map(x => meta.langs[x.lang].name).join(', ')}?`, { ok: `Render ${ok.length} ngôn ngữ` })) return;
    if (!settings.dub && !(settings.keep_music ? settings.background_volume : settings.original_volume) && !settings.music && !await ask('Video xuất ra sẽ không có tiếng. Vẫn chạy?', { ok: 'Vẫn chạy' })) return;
    if (settings.delete_source && !await ask('Render xong sẽ xoá hẳn video gốc khỏi máy. Tiếp tục?', { ok: 'Tiếp tục', danger: true })) return;
    await req('POST', '/api/render', { videos: [id], settings, langs: ok, analyze_only: false, fresh: false });
    localStorage.mode = 'auto'; selected = new Set([id]);
    toast(`Đã xếp ${ok.length} việc render dùng SRT đã nhập`);
    go('render');
  }, 'primary');
  main.replaceChildren(pageHead('text', `Phụ đề ${meta.langs[lang].name}`, langs.length > 1 ? 'Mỗi ngôn ngữ nhập một file SRT bản dịch. SRT gốc dùng chung.' : 'Duyệt và sửa lời dịch trước khi render.'), langRow || '', h('div', { className: 'row' }, sel,
    btn('Lưu', async () => { await save(); toast('Đã lưu. Render sẽ dùng bản này.'); }),
    got.src_count ? h('a', { href: `/api/videos/${id}/srt-src` }, h('button', { tabIndex: -1 }, `⬇ Tải SRT gốc (${srcName})`)) : null,
    btn(`⬆ Nhập SRT bản dịch ${meta.langs[lang].name}`, () => pick('.srt', false, async ([f]) => {
      if (!got.draft && cues.length && !await ask('Thay toàn bộ lời dịch hiện có?', { ok: 'Thay', danger: true })) return;
      const r = await req('PUT', `/api/videos/${id}/srt/${lang}`, await f.text(), true);
      dirty = false; await viewCues();
      toast(r.matched || !got.src_count ? `Đã nhập ${r.count} câu` : `Đã nhập ${r.count} câu. Số câu khác SRT gốc (${got.src_count}) nên cột Gốc lấy theo file nhập`, !r.matched && got.src_count);
    })),
    cues.length && !got.draft ? h('a', { href: `/api/videos/${id}/srt/${lang}` }, h('button', { tabIndex: -1 }, 'Tải SRT bản dịch')) : null,
    renderNow),
    h('div', { className: 'row' }, video),
    got.draft && got.src_count ? h('div', { className: 'panel steps3' }, h('b', {}, `Đã nghe xong ${got.src_count} câu ${srcName}. Chưa có bản ${meta.langs[lang].name}:`),
      h('ol', {}, h('li', {}, 'Bấm ', h('b', {}, 'Tải SRT gốc'), '.'),
        h('li', {}, 'Đem file đó dịch sang ', meta.langs[lang].name, ' bằng ChatGPT hay nơi khác. Dặn giữ nguyên số thứ tự và mốc giờ, chỉ dịch chữ.'),
        h('li', {}, 'Bấm ', h('b', {}, 'Nhập SRT bản dịch'), ' chọn file đã dịch. Hoặc gõ thẳng vào cột Lời dịch bên dưới rồi Lưu.'),
        h('li', {}, 'Bấm ', h('b', {}, '▶ Render ngay'), ': app render bằng đúng SRT đã nhập, không chạy bộ dịch.'))) : '',
    cues.length ? h('div', { className: 'panel' }, h('p', { className: 'dim' }, 'Dòng nền đỏ: lời dài so với thời gian, nên rút gọn. Bấm số để nghe câu đó.'),
      h('table', {}, h('thead', {}, h('tr', {}, ['#', 'Vào', 'Ra', 'Gốc', 'Lời dịch', ''].map((t, i) => h('th', { style: i === 4 ? 'width:45%' : '' }, t)))), body))
      : empty('Chưa có phụ đề. Vào tab Render, chọn “Bán tự động” rồi “Nghe lấy SRT”, hoặc nhập SRT bản dịch.'));
  draw();
}

// ---------- Hàng đợi ----------
const STATUS = { queued: 'Đang chờ', running: 'Đang chạy', done: 'Xong', error: 'Lỗi', cancelled: 'Đã huỷ' };
const TYPE = { download: 'Tải', render: 'Render', analyze: 'Nghe lấy SRT', split: 'Cắt' };
const JOB_ICON = { download: 'down', render: 'film', analyze: 'text', split: 'cut' }, STATUS_CLS = { done: 'ok', error: 'bad' };
async function viewJobs() {
  const box = h('div');
  const act = (j, name) => async () => { await req('POST', `/api/jobs/${j.id}/${name}`); await poll(); };
  onJobs = () => box.replaceChildren(...(jobs.length ? jobs.map(j => h('div', { className: 'panel job' }, icon(JOB_ICON[j.type]),
    h('div', { className: 'wrap' }, h('b', {}, j.title), h('div', { className: 'dim' }, `${TYPE[j.type]} · `, h('span', { className: STATUS_CLS[j.status] || '' }, STATUS[j.status]), j.step ? ` · ${j.step} ${Math.round(j.progress * 100)}%` : ''), j.message ? h('div', { className: j.status === 'error' ? 'bad' : 'dim' }, j.message) : null),
    ['queued', 'running'].includes(j.status) ? btn('Huỷ', act(j, 'cancel'), 'danger') : j.status === 'done' ? h('span') : btn('Chạy lại', act(j, 'retry')),
    j.status === 'running' ? h('progress', { max: 1, value: j.progress }) : null)) : [empty('Hàng đợi trống.')]));
  main.replaceChildren(pageHead('clock', 'Hàng đợi', 'Mọi việc đang chạy, đang chờ và đã kết thúc.'), h('div', { className: 'row' }, btn('Dọn việc đã kết thúc', async () => { await req('POST', '/api/jobs/clear'); await poll(); })), box);
  onJobs();
  await poll();
}

// ---------- Kênh ----------
async function viewChannels() {
  const [cs, presets] = await Promise.all([req('GET', '/api/channels'), req('GET', '/api/presets')]);
  const url = h('input', { className: 'grow', placeholder: 'Link kênh' });
  const presetSel = (cur, on) => h('select', { 'aria-label': 'Mẫu', onchange: on }, option('', 'Chưa chọn mẫu', cur), Object.keys(presets).map(n => option(n, n, cur)));
  main.replaceChildren(pageHead('tv', 'Theo dõi kênh', 'App kiểm tra 20 video mới nhất của mỗi kênh, 30 phút một lần khi đang mở. Bật tự động thì video mới được tải và render theo mẫu.'),
    h('div', { className: 'row' }, url, btn('Theo dõi', async () => { await req('POST', '/api/channels', { url: url.value }); await viewChannels(); }, 'primary')),
    ...cs.map(c => {
      const auto = h('input', { type: 'checkbox', className: 'sw', checked: !!c.auto }), sel = presetSel(c.preset, save);
      auto.addEventListener('change', save);
      async function save() { try { await req('PUT', `/api/channels/${c.id}`, { url: c.url, auto: auto.checked, preset: sel.value }); toast('Đã lưu'); } catch (e) { toast(e.message, true); viewChannels(); } }
      return h('div', { className: 'panel' }, h('b', {}, c.title), h('div', { className: 'dim wrap' }, c.url), c.error ? h('div', { className: 'bad wrap' }, c.error) : null,
        h('div', { className: 'row', style: 'margin:10px 0 0' }, h('span', { className: c.pending.length ? 'ok' : 'dim' }, `${c.pending.length} video mới`),
          c.pending.length ? btn('Tải video mới', async () => { await req('POST', `/api/channels/${c.id}/download`); toast('Đã xếp vào hàng đợi'); await viewChannels(); }) : null,
          btn('Kiểm tra ngay', async () => { await req('POST', `/api/channels/${c.id}/check`); await viewChannels(); }), h('label', {}, auto, ' Tự động tải và render'), sel,
          btn('Bỏ theo dõi', async () => { if (await ask('Bỏ theo dõi kênh này?', { ok: 'Bỏ theo dõi', danger: true })) { await req('DELETE', `/api/channels/${c.id}`); await viewChannels(); } }, 'ghost')));
    }));
}

// ---------- Voice ----------
async function viewVoice() {
  let lang = settings.target_lang, voice = settings.voice;
  const text = h('textarea', { rows: 8, maxLength: 20000, placeholder: 'Nhập chữ cần đọc' });
  const slot = h('span'), out = h('div');
  const draw = () => slot.replaceChildren(voiceSelect(lang, voice, v => voice = v));
  const rate = h('input', { type: 'number', value: 0, min: -50, max: 100, step: 5, style: 'width:80px' });
  draw();
  main.replaceChildren(pageHead('mic', 'Tạo voice', 'Nhập chữ, chọn giọng và tải file âm thanh về.'), h('div', { className: 'panel' }, text, h('div', { className: 'row', style: 'margin-top:12px' },
    h('select', { 'aria-label': 'Ngôn ngữ', onchange: e => { lang = e.target.value; draw(); } }, Object.entries(meta.langs).map(([k, l]) => option(k, l.name, lang))), slot, 'Tốc độ %', rate,
    btn('Tạo', async () => {
      const r = await req('POST', '/api/tts', { text: text.value, voice, rate: +rate.value });
      const u = URL.createObjectURL(await r.blob());
      out.replaceChildren(h('div', { className: 'row' }, h('audio', { controls: true, src: u }), h('a', { href: u, download: /offline|vieneu/.test(voice) ? 'voice.wav' : 'voice.mp3' }, 'Tải về')));
    }, 'primary')), out));
}

// ---------- Khung: thanh bên, thanh trên, khay tiến trình ----------
const TABS = { download: ['Tải ngay', viewDownload, 'bolt'], channels: ['Theo dõi kênh', viewChannels, 'tv'], library: ['File đã tải', () => viewLibrary(), 'folder'], cues: ['Phụ đề', viewCues, 'text'],
  render: ['Render', viewRender, 'film'], outputs: ['Đã render', () => viewLibrary(true), 'clap'], jobs: ['Hàng đợi', viewJobs, 'clock'], voice: ['Tạo voice', viewVoice, 'mic'] };
function drawTabs() {
  const n = jobs.filter(j => ['queued', 'running'].includes(j.status)).length;
  $('#tabs').replaceChildren(...Object.entries(TABS).map(([k, [t, , ic]]) => h('button', { className: k === current ? 'on' : '', title: t, 'aria-current': k === current ? 'page' : 'false', onclick: () => go(k) }, icon(ic), h('span', {}, t), k === 'jobs' && n ? h('span', { className: 'badge' }, String(n)) : null)));
}
function drawSteps() {
  const has = out => library.some(v => (v.kind === 'output') === out);
  const steps = [['download', 'Tải video', has(false)], ['library', 'Chọn video', selected.size > 0], ['render', 'Dịch & Render', has(true)], ['outputs', 'Thành phẩm', false]];
  $('#steps').replaceChildren(...steps.flatMap(([k, t, done], i) => [i ? h('hr') : null, h('button', { className: k === current ? 'on' : done ? 'done' : '', title: t, onclick: () => go(k) }, h('i', {}, String(i + 1)), h('span', {}, t))]).filter(Boolean));
}
const langSel = h('select', { 'aria-label': 'Dịch sang', async onchange() {
  const lang = langSel.value;
  if (viewCues.leave && !await viewCues.leave()) return drawLang();
  settings.target_lang = lang;
  const prefix = meta.langs[lang].voice;
  if (!settings.voice.startsWith(prefix)) settings.voice = (lang === meta.defaults.target_lang ? meta.defaults.voice : meta.voices.find(v => v.id.startsWith(prefix))?.id) || settings.voice;
  keep();
  if (['cues', 'render'].includes(current)) { viewCues.leave = null; TABS[current][1]().catch(e => toast(e.message, true)); }
} }, Object.entries(meta.langs).map(([k, l]) => option(k, l.name)));
function drawLang() { langSel.value = settings.target_lang; }
const bell = h('button', { className: 'pill bell', onclick: () => go('jobs') });
$('#logo').append(icon('wave').firstChild);
$('#tools').append(h('label', { className: 'pill', title: 'Ngôn ngữ đích khi dịch và lồng tiếng' }, icon('globe'), langSel), bell,
  h('button', { id: 'openOut', className: 'pill', title: 'Mở thư mục xuất', onclick: () => req('POST', '/api/open-outputs', { dir: settings.out_dir }).catch(e => toast(e.message, true)) }, icon('folder'), h('span', {}, 'Mở thư mục xuất')));
drawLang();

// Khay dựng một lần rồi chỉ cập nhật tại chỗ: dựng lại mỗi giây thì animation bị ngắt
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const motion = (el, frames, opt) => { if (!calm.matches) el.animate(frames, { duration: 350, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'backwards', ...opt }); };
const dw = { shown: 0, goal: 0, raf: 0, top: null, info: { usage: [], eta: {}, batch: [], log: [] }, logKey: '' };
const USAGE = [['cpu', 'CPU'], ['gpu', 'GPU'], ['net', 'Mạng']];
const LOG_ICON = { wait: '⏳', start: '▶', done: '✅', error: '❌', cancelled: '⏹' };
const GPU_JOBS = ['render', 'analyze', 'split'];
const left = s => s < 90 ? `${Math.round(s)}s` : s < 5400 ? `${Math.round(s / 60)} phút` : `${(s / 3600).toFixed(1)} giờ`;
const speed = b => b >= 1e6 ? `${(b / 1e6).toFixed(1)} MB/s` : b >= 1e3 ? `${Math.round(b / 1e3)} KB/s` : '0';
function toggleDrawer() {
  localStorage.drawer = localStorage.drawer === '1' ? '0' : '1'; drawDrawer();
  if (localStorage.drawer !== '1') return;
  loadProgress().catch(() => {});
  const dx = document.body.classList.contains('dleft') ? -28 : 28;
  [dw.now, dw.queue, dw.usage, dw.log.parentNode].forEach((e, i) => motion(e, [{ opacity: 0, transform: `translateX(${dx}px)` }, { opacity: 1, transform: 'none' }], { delay: 90 + i * 45 }));
}
function buildDrawer() {
  const side = () => document.body.classList.toggle('dleft', localStorage.drawerSide === 'left');
  side();
  dw.ring = h('span', { className: 'ring' }); dw.pct = h('span'); dw.dot = h('span', { className: 'dot' });
  dw.step = h('div', { className: 'stepname' }); dw.eta = h('div', { className: 'dim' }); dw.title = h('div', { className: 'dim t2' });
  dw.bar = h('div', { className: 'bar', role: 'progressbar', 'aria-label': 'Tiến độ', 'aria-valuemin': '0', 'aria-valuemax': '100' }, h('i'));
  dw.now = h('div', { className: 'now' }, h('div', { className: 'big' }, dw.pct, h('small', {}, '%')), dw.step, dw.eta, dw.title, dw.bar);
  dw.qtext = h('span'); dw.qbar = h('div', { className: 'bar' }, h('i'));
  dw.queue = h('div', { className: 'queue' }, h('div', {}, h('span', {}, '📦 Cả hàng đợi'), dw.qtext), dw.qbar);
  dw.chart = h('div', { className: 'chart', 'aria-hidden': 'true' });
  dw.chart.innerHTML = `<svg viewBox="0 0 100 100" preserveAspectRatio="none"><path class="gridline" d="M0 25H100M0 50H100M0 75H100"/>${USAGE.map(([k]) => `<path class="fill ${k}"/><path class="${k}"/>`).join('')}</svg>`;
  dw.nums = USAGE.map(([k]) => h('b', { className: k }));
  dw.usage = h('div', { className: 'log usage' }, h('div', { className: 'lh' }, h('span', {}, '📈 Tài nguyên real-time'), dw.nums), dw.chart);
  dw.log = h('div', { className: 'lines', tabIndex: 0, 'aria-label': 'Nhật ký hoạt động' });
  dw.rail = h('button', { className: 'rail', onclick: toggleDrawer }, h('span', { className: 'dots', 'aria-hidden': 'true' }, '⋮'), dw.ring, h('em', {}, 'TIẾN TRÌNH'), icon('right'));
  $('#drawer').append(dw.rail, h('div', { className: 'dbody' }, h('div', { className: 'dinner' },
    h('div', { className: 'dhead' }, dw.dot, h('span', { className: 'grow' }, 'Tiến trình render'),
      h('button', { title: 'Chuyển khay sang bên kia', 'aria-label': 'Chuyển khay sang bên kia', onclick: () => { localStorage.drawerSide = localStorage.drawerSide === 'left' ? 'right' : 'left'; side(); } }, '⇄'),
      h('button', { className: 'fold', title: 'Thu gọn', 'aria-label': 'Thu gọn', onclick: () => { toggleDrawer(); dw.rail.focus(); } }, icon('right'))),
    h('div', { className: 'dmain' }, dw.now, dw.queue, dw.usage,
      h('div', { className: 'log' }, h('div', { className: 'lh' }, h('span', {}, '📋 Nhật ký hoạt động'), h('button', { className: 'link', onclick: () => go('jobs') }, 'Hàng đợi')), dw.log)))));
}
// Chỉ hỏi khi khay đang mở
async function loadProgress() {
  if (localStorage.drawer !== '1') return;
  dw.info = await req('GET', '/api/progress');
  drawDrawer();
}
function drawUsage() {
  const u = dw.info.usage, peak = Math.max(1e6, ...u.map(x => x[2] || 0)), last = u[u.length - 1];
  dw.usage.hidden = !last;
  if (!last) return;
  const paths = dw.chart.querySelectorAll('path:not(.gridline)');
  USAGE.forEach(([, name], i) => {
    const none = last[i] === null;
    dw.nums[i].hidden = none;
    dw.nums[i].textContent = `${name} ${i === 2 ? speed(last[i]) : last[i] + '%'}`;
    // Mẫu mới nhất nằm sát mép phải
    const pts = u.map((x, k) => x[i] === null ? null : [100 - (u.length - 1 - k) * 100 / 89, 96 - x[i] / (i === 2 ? peak : 100) * 92]).filter(Boolean);
    const line = pts.length ? 'M' + pts.map(q => q.map(n => n.toFixed(1)).join(' ')).join('L') : '';
    paths[i * 2].setAttribute('d', line && `${line}L${pts[pts.length - 1][0]} 100L${pts[0][0].toFixed(1)} 100Z`);
    paths[i * 2 + 1].setAttribute('d', line);
  });
}
function drawLog() {
  const log = dw.info.log, end = log[log.length - 1], key = end ? `${end[0]}|${log.length}` : 'none';
  if (key === dw.logKey) return;
  dw.logKey = key;
  // Đang kéo lên đọc dòng cũ thì đừng giật xuống cuối
  const stick = dw.log.scrollHeight - dw.log.scrollTop - dw.log.clientHeight < 30, at = dw.log.scrollTop;
  dw.log.replaceChildren(...(end ? log.map(([t, kind, text]) => h('div', { className: kind === 'error' ? 'bad' : kind === 'done' ? 'ok' : '' }, `[${new Date(t * 1000).toLocaleTimeString('vi', { hour: '2-digit', minute: '2-digit' })}] ${LOG_ICON[kind] || '•'} ${text}`)) : [h('div', { className: 'none' }, 'Chưa có log...')]));
  dw.log.scrollTop = stick ? dw.log.scrollHeight : at;
}
// Số phần trăm chạy dần tới đích
function countTo(goal) {
  if (goal === dw.goal && (dw.raf || dw.shown === goal)) return;
  cancelAnimationFrame(dw.raf); dw.raf = 0; dw.goal = goal;
  const show = v => { dw.shown = v; dw.pct.textContent = dw.ring.textContent = Math.round(v); };
  if (calm.matches || document.hidden) return show(goal);
  const from = dw.shown, t0 = performance.now();
  const tick = t => { const k = Math.min(1, Math.max(0, (t - t0) / 700)); show(from + (goal - from) * (1 - (1 - k) ** 3)); dw.raf = k < 1 ? requestAnimationFrame(tick) : 0; };
  dw.raf = requestAnimationFrame(tick);
}
function drawDrawer() {
  if (!dw.rail) { buildDrawer(); dw.pct.textContent = dw.ring.textContent = 0; }
  const running = jobs.filter(j => j.status === 'running'), top = running.find(j => j.type !== 'download') || running[0] || jobs[0];
  const p = top ? Math.round(top.progress * 100) : 0, open = localStorage.drawer === '1', live = running.length > 0;
  $('#drawer').className = (open ? 'open' : '') + (live ? ' live' : '');
  dw.rail.ariaExpanded = String(open); dw.rail.ariaLabel = `Tiến trình ${p}%`;
  dw.ring.style.setProperty('--p', p); dw.dot.className = 'dot ' + (live ? 'live' : top?.status || '');
  countTo(p);
  const eta = top?.status === 'running' && dw.info.eta[top.id];
  const name = !top ? 'Chưa có việc nào' : top.status === 'running' ? top.step || STATUS.running : TYPE[top.type];
  if (dw.step.textContent !== name) { dw.step.textContent = name; motion(dw.step, [{ opacity: 0, transform: 'translateY(7px)' }, { opacity: 1, transform: 'none' }]); }
  dw.eta.textContent = !top ? '' : top.status !== 'running' ? (top.status === 'done' ? '✓ ' : '') + STATUS[top.status] : eta ? `${eta.last ? 'Còn' : 'Bước này còn'} ~${left(eta.left)}` : 'Đang tính thời gian…';
  dw.eta.className = 'dim ' + (STATUS_CLS[top?.status] || '');
  dw.title.textContent = dw.title.title = top?.title || '';
  dw.bar.className = `bar ${top?.status || ''}`; dw.bar.firstChild.style.width = p + '%'; dw.bar.ariaValueNow = String(p);
  if (dw.top && top && dw.top.id !== top.id) motion(dw.now, [{ opacity: 0, transform: 'translateY(12px)' }, { opacity: 1, transform: 'none' }]);
  // Cả đợt đang chạy, chỉ hiện khi có từ hai việc
  const batch = jobs.filter(j => GPU_JOBS.includes(j.type) && j.status !== 'cancelled' && dw.info.batch.includes(j.id)), over = batch.filter(j => ['done', 'error'].includes(j.status)).length;
  const q = batch.length ? Math.floor(batch.reduce((n, j) => n + (['done', 'error'].includes(j.status) ? 1 : j.status === 'running' ? j.progress : 0), 0) / batch.length * 100) : 0;
  dw.queue.hidden = batch.length < 2;
  dw.qtext.textContent = `${over}/${batch.length} video · ${q}%`; dw.qbar.firstChild.style.width = q + '%';
  drawUsage(); drawLog();
  // Việc vừa xong: vòng tròn nảy và toả sáng; lỗi: lắc
  const was = dw.top && jobs.find(j => j.id === dw.top.id);
  if (dw.top?.status === 'running' && was?.status === 'done') motion(dw.ring, [{ transform: 'scale(1)', boxShadow: '0 0 0 0 #36d17ccc' }, { transform: 'scale(1.2)', offset: .3 }, { transform: 'scale(1)', boxShadow: '0 0 0 16px #36d17c00' }], { duration: 900, iterations: 2 });
  if (dw.top?.status === 'running' && was?.status === 'error') motion(dw.ring, [0, -5, 5, -4, 4, 0].map(x => ({ transform: `translateX(${x}px)` })), { duration: 450 });
  dw.top = top ? { id: top.id, status: top.status } : null;
}

// Thông báo lỗi đã bấm Ẩn thì không hiện lại
let offline = false;
function seenErr() { try { const a = JSON.parse(localStorage.seenErr || '[]'); return Array.isArray(a) ? a : []; } catch { return []; } }
function drawAlerts() {
  const errs = jobs.filter(j => j.status === 'error'), seen = seenErr(), fresh = errs.filter(j => !seen.includes(j.id)), b = $('#banner');
  bell.replaceChildren(icon('bell'), ...(errs.length ? [h('span', { className: 'badge red' }, String(errs.length))] : []));
  bell.title = bell.ariaLabel = errs.length ? `${errs.length} việc lỗi` : 'Không có việc lỗi';
  b.hidden = !offline && (!fresh.length || current === 'jobs');
  if (offline) b.replaceChildren(icon('warn'), h('span', {}, 'Mất kết nối với app, đang thử lại. Nếu mãi không được thì tắt đi mở lại.'));
  else b.replaceChildren(icon('warn'), h('span', {}, `${fresh.length} việc bị lỗi. Vào hàng đợi để xem lý do và chạy lại.`), h('button', { onclick: () => go('jobs') }, 'Xem'),
    h('button', { className: 'ghost', onclick: () => { localStorage.seenErr = JSON.stringify(errs.map(j => j.id)); drawAlerts(); } }, 'Ẩn'));
}

async function poll() {
  const js = await req('GET', '/api/jobs'), sig = JSON.stringify(js), back = offline;
  offline = false;
  if (sig === jobsSig && !back) return;
  const ended = list => list.filter(j => j.status === 'done').map(j => j.id).join();
  if (!jobsSig || ended(js) !== ended(jobs)) library = await req('GET', '/api/videos');
  // Việc lỗi chạy lại rồi lỗi nữa thì phải báo lại
  localStorage.seenErr = JSON.stringify(seenErr().filter(id => js.some(j => j.id === id && j.status === 'error')));
  jobs = js; jobsSig = sig;
  drawTabs(); drawSteps(); drawDrawer(); drawAlerts(); onJobs?.();
}
async function loop() {
  try { await poll(); await loadProgress(); } catch { if (!offline) { offline = true; drawAlerts(); } }
  setTimeout(loop, 1000);
}
async function go(name) {
  if (current === 'cues' && name !== 'cues' && viewCues.leave && !await viewCues.leave()) return;
  viewCues.leave = null; onJobs = null; clearInterval(viewTimer);
  current = name; location.hash = name;
  drawTabs(); drawSteps(); drawAlerts(); $('#scroll').scrollTop = 0;
  try { await TABS[name][1](); } catch (e) { toast(e.message, true); }
}
drawDrawer();
loop();
go(TABS[location.hash.slice(1)] ? location.hash.slice(1) : 'download');
