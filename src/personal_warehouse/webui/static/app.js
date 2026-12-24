/* Personal Warehouse - web interface.  Plain JavaScript, no build step, no external requests.
   All data and rules come from the Python side through `api.*` (see webui/api.py). */
(() => {
'use strict';

/* ------------------------------------------------------------------ helpers */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const icon = (id, cls = '') => `<svg class="${cls}" aria-hidden="true"><use href="#i-${id}"/></svg>`;
const debounce = (fn, ms) => { let h; return (...a) => { clearTimeout(h); h = setTimeout(() => fn(...a), ms); }; };
const replenishmentHtml = notice => notice ? `<div class="restock-notice ${notice.state === 'out' ? 'stock-out' : 'stock-warning'}">
  <b><span aria-hidden="true">${notice.state === 'out' ? '⊗' : '▲'}</span> ${esc(notice.message)}</b>
  ${notice.supplier ? `<div>${esc(t('f_supplier'))}: <strong>${esc(notice.supplier)}</strong></div>` : ''}
  <div>${esc(notice.suggestion)}</div></div>` : '';

let B = null;                                   // bootstrap data: language, texts, option lists
const t = (key, ...args) => String((B && B.strings[key]) ?? key).replace(/\{(\d+)\}/g, (_, i) => args[+i] ?? '');

/* ------------------------------------------------------------------ api (pywebview or HTTP) */
const HTTP = document.documentElement.dataset.http === '1';
const TOKEN = document.documentElement.dataset.token || '';   // browser mode: proves the call comes from our own page
async function callApi(name, args) {
  try {
    if (!HTTP) return await window.pywebview.api[name](...args);
    const r = await fetch('/api/' + name, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Warehouse-Token': TOKEN}, body: JSON.stringify(args)});
    return await r.json();
  } catch (e) {
    return {ok: false, error: String(e && e.message || e)};
  }
}
const api = new Proxy({}, {get: (_, name) => (...args) => callApi(name, args)});
const whenReady = () => new Promise(res => {
  if (HTTP || (window.pywebview && window.pywebview.api)) return res();
  window.addEventListener('pywebviewready', () => res(), {once: true});
});

/* ------------------------------------------------------------------ state */
const newSlip = () => ({type: 'Stock In', date: '', partner: '', note: '', lines: []});
const S = {
  slip: newSlip(),
  page: 'dashboard', token: 0, compactManual: null,
  inv: {search: '', location: '', condition: '', low_only: false, archived: false, sort: 'location', desc: false},
  invRows: [], invLimit: 300, selected: null, checked: new Set(),
  item: {id: null, photoNew: null, photoRemove: false, photoCurrent: null, code: ''},
  mv: {item: null, onlyItem: false},
  scan: {itemId: null},
};
const PAGES = [
  ['dashboard', 'grid', 'nav_dashboard'], ['inventory', 'box', 'nav_inventory'], ['item', 'tag', 'nav_item'],
  ['movement', 'mv', 'nav_move'], ['scan', 'scan', 'nav_scan'], ['locations', 'map', 'nav_map'], ['count', 'check', 'nav_count'], ['report', 'trend', 'nav_report'], ['history', 'clock', 'nav_history'], ['about', 'heart', 'nav_about'], ['settings', 'cog', 'nav_settings'],
];

/* ------------------------------------------------------------------ toasts and dialogs */
function toast(msg, kind = '', ms = 6000, action = null) {      // action: {label, fn}
  if (!msg) return;
  const el = document.createElement('div');
  el.className = 'toast ' + kind;
  el.textContent = msg;
  if (action) {
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'btn small'; b.textContent = action.label; b.style.marginInlineStart = '8px'; b.style.whiteSpace = 'nowrap';
    b.onclick = () => { el.remove(); action.fn(); };
    el.appendChild(b);
  }
  $('#toasts').appendChild(el);
  while ($('#toasts').children.length > 4) $('#toasts').firstChild.remove();
  setTimeout(() => el.remove(), ms);
}

function dialog({title, body = '', html = '', buttons, wide = false, onOpen}) {   // onOpen(overlay, close)
  return new Promise(resolve => {
    const ov = $('#overlay');
    const prevFocus = document.activeElement;
    ov.hidden = false;
    ov.innerHTML = `<div class="dialog" role="dialog" aria-modal="true" ${wide ? 'style="width:min(620px,100%)"' : ''}>
      <h2>${esc(title)}</h2>${html || `<div class="body">${esc(body)}</div>`}
      <div class="foot">${buttons.map((b, i) => `<button type="button" class="btn ${b.kind || ''}" data-i="${i}">${esc(b.label)}</button>`).join('')}</div></div>`;
    const close = value => {
      ov.hidden = true; ov.innerHTML = '';
      document.removeEventListener('keydown', onKey, true);
      if (prevFocus && prevFocus.focus) prevFocus.focus();
      resolve(value);
    };
    const collect = () => $$('[name]', ov).reduce((o, el) => (o[el.name] = el.type === 'checkbox' ? el.checked : el.value, o), {});
    const onKey = e => {
      if (e.key === 'Escape') { e.stopPropagation(); close(buttons.find(b => b.cancel)?.value ?? null); }
    };
    document.addEventListener('keydown', onKey, true);
    ov.onclick = e => {
      const btn = e.target.closest('button[data-i]');
      if (btn) { const b = buttons[+btn.dataset.i]; close(b.collect ? {value: b.value, form: collect()} : b.value); }
      else if (e.target === ov) close(buttons.find(b => b.cancel)?.value ?? null);
    };
    if (onOpen) onOpen(ov, close);
    (ov.querySelector('[autofocus]') || ov.querySelector('.btn.primary,.btn.success,.btn.danger') || ov.querySelector('.btn')).focus();
  });
}
const alertBox = (title, body) => dialog({title, body, buttons: [{label: t('ui_ok'), value: true, kind: 'primary', cancel: true}]});
const confirmBox = (title, body, kind = 'primary', okLabel = t('ui_confirm')) => dialog({
  title, body, buttons: [{label: t('btn_cancel'), value: false, cancel: true}, {label: okLabel, value: true, kind}]});

/** Show an API failure in a dialog. Returns true when the call succeeded. */
async function ok(res) {
  if (res && res.ok !== false) return true;
  await alertBox((res && res.title) || t('ui_error'), (res && res.error) || t('ui_error'));
  return false;
}

/* ------------------------------------------------------------------ shell (sidebar, top bar) */
function applyShell() {
  const root = document.documentElement;
  root.lang = B.lang; root.dir = B.rtl ? 'rtl' : 'ltr'; root.dataset.theme = B.theme;
  document.title = t('app_name');
  $('#app').classList.toggle('recovering', !!B.recovery);
  $('#brandName').textContent = t('app_name');
  if (!window.__brandIcon) {                                   // use the real app icon when static/icon.png exists
    window.__brandIcon = true;
    const im = new Image();
    im.onload = () => { const m = $('.logo-mark'); if (m) { m.innerHTML = '<img alt="" src="icon.png">'; m.style.background = 'transparent'; } };
    im.src = 'icon.png';
  }
  $('#brandSub').textContent = t('brand_sub');
  $('#sideFoot').textContent = t('nav_hint');
  $('#searchInput').placeholder = t('top_search');
  $('#burger').title = t('ui_menu');
  $('#themeBtn').title = t('ui_theme');
  $('#themeBtn').innerHTML = icon(B.theme === 'dark' ? 'sun' : 'moon');
  $('#langSeg').innerHTML = Object.keys(B.langs).map(c =>
    `<button type="button" data-lang="${c}" class="${c === B.lang ? 'on' : ''}" title="${esc(B.langs[c])}">${c === 'ar' ? 'ع' : c.toUpperCase()}</button>`).join('');
  $('#nav').innerHTML = PAGES.map(([id, ic, key]) =>
    `<button type="button" class="nav-item ${id === S.page ? 'active' : ''}" data-page="${id}" title="${esc(t(key))}">
       <span class="tile">${icon(ic)}</span><span class="nav-label">${esc(t(key))}</span></button>`).join('');
}

function setCompact() {
  const flag = S.compactManual ?? window.innerWidth < 1040;
  $('#app').classList.toggle('compact', flag);
}

/* ------------------------------------------------------------------ navigation */
const RENDER = {};
async function go(page, opts = {}) {
  if (B.recovery) page = 'recovery';                           // no page can work before a copy is restored
  S.page = page;
  const token = ++S.token;
  $$('.nav-item').forEach(n => n.classList.toggle('active', n.dataset.page === page));
  $('#content').innerHTML = `<div class="loading">…</div>`;
  await RENDER[page](opts, () => token === S.token);
  if (token === S.token) { window.scrollTo(0, 0); $('#content').focus({preventScroll: true}); }
}
const head = (title, sub = '', actions = '') =>
  `<div class="page-head"><div><h1>${esc(title)}</h1>${sub ? `<p>${esc(sub)}</p>` : ''}</div><div class="head-actions">${actions}</div></div>`;
const btnHtml = (label, act, kind = '', ic = '', extra = '') =>
  `<button type="button" class="btn ${kind}" data-act="${act}" ${extra}>${ic ? icon(ic) : ''}${esc(label)}</button>`;

/* ------------------------------------------------------------------ dashboard */
function niceTop(maxv) {
  let top = Math.max(maxv, 1), step = 1;
  while (top / step > 5) step = '15'.includes(String(step)[0]) ? step * 2 : Math.floor(step * 5 / 2);
  return step * Math.ceil(top / step);
}
const fmtTick = v => String(Number(v.toFixed(2))).replace('.', B.point);

RENDER.dashboard = async (_, live) => {
  const d = await api.dashboard();
  if (!live()) return;
  if (!(await ok(d))) return;
  const kdef = [['items', 'box', 'teal', 'm_items'], ['units', 'grid', 'yellow', 'm_units'],
                ['value', 'dollar', 'lilac', 'm_value'], ['alerts', 'alert', 'red', 'm_alerts']];
  const kpis = kdef.map(([k, ic, tone, label]) => {
    const o = d.kpis[k];
    const badge = o.badge ? `<span class="chip ${o.badge.kind === 'bad' && k === 'units' ? 'warn' : o.badge.kind}">${esc(o.badge.text)}</span>` : '';
    return `<div class="card kpi"><div class="top"><div class="glyph tone-${tone}">${icon(ic)}</div>${badge}</div>
      <div class="label">${esc(t(label))}</div><div class="value v-${tone} ${String(o.value).length > 9 ? 'long' : ''}">${esc(o.value)}</div><div class="sub">${esc(o.sub)}</div></div>`;
  }).join('');

  // stock health donut
  const R = 54, C = 2 * Math.PI * R, h = d.health;
  const segs = [['var(--teal-fill)', h.ok], ['var(--yellow)', h.low], ['var(--red)', h.out]];
  let off = 0;
  const arcs = h.total ? segs.map(([col, p]) => {
    const len = C * p / 100, el = `<circle class="arc" cx="68" cy="68" r="${R}" fill="none" stroke="${col}" stroke-width="15"
      data-len="${len}" stroke-dasharray="0 ${C}" stroke-dashoffset="${-off}" style="transition:stroke-dasharray .8s cubic-bezier(.2,.8,.2,1)"/>`;
    off += len; return p ? el : '';
  }).join('') : '';
  const donut = `<div class="donut"><svg viewBox="0 0 136 136"><circle cx="68" cy="68" r="${R}" fill="none" stroke="var(--cream)" stroke-width="15"/>${arcs}</svg>
    <div class="center"><div><b>${h.total ? h.ok + '%' : '—'}</b><small>${esc(t('health_center'))}</small></div></div></div>`;
  const legend = [['health_ok', 'var(--teal-fill)', h.ok], ['health_low', 'var(--yellow)', h.low], ['health_out', 'var(--red)', h.out]]
    .map(([k, c, v]) => `<div class="row"><span class="sw" style="background:${c}"></span>${esc(t(k))}<b>${v}%</b></div>`).join('');

  // 14-day trend
  const top = niceTop(Math.max(...d.trend.flatMap(x => [x.in, x.out])));
  const any = d.trend.some(x => x.in || x.out);
  const ticks = [0, 1, 2, 3, 4].map(i => fmtTick(top * i / 4));
  const every = d.trend.length > 10 ? 2 : 1;
  const trend = any ? `<div class="trend"><div class="yaxis">${ticks.map(v => `<span>${v}</span>`).join('')}</div>
    <div class="plot"><div class="grid-lines">${ticks.map(() => '<i></i>').join('')}</div>
    <div class="cols">${d.trend.map(x => `<div class="col">
      <span class="tip">${esc(x.label)} · ${esc(t('legend_in'))} ${x.in} · ${esc(t('legend_out'))} ${x.out}</span>
      <div class="bar b-in" style="height:${x.in / top * 100}%"></div><div class="bar b-out" style="height:${x.out / top * 100}%"></div></div>`).join('')}</div>
    <div class="xlabels">${d.trend.map((x, i) => `<span>${i % every === 0 || i === d.trend.length - 1 ? esc(x.label) : ''}</span>`).join('')}</div></div></div>`
    : `<div class="trend"><div class="empty-note">${esc(t('trend_empty'))}</div></div>`;

  const insTone = {out: ['red', 'alert'], low: ['yellow', 'trend'], top: ['teal', 'trend'], idle: ['lilac', 'clock'], ok: ['teal', 'check']};
  const insights = d.insights.map(i => `<div class="ins"><div class="g tone-${insTone[i.kind][0]}">${icon(insTone[i.kind][1])}</div><div class="t">${esc(i.text)}</div></div>`).join('');

  const alerts = d.alerts.length ? `<div class="table-wrap" style="max-height:320px"><table><thead><tr><th>${esc(t('col_item'))}</th><th>${esc(t('col_loc'))}</th>
    <th class="num">${esc(t('col_qty'))}</th><th class="num">${esc(t('col_min'))}</th><th></th></tr></thead><tbody>${d.alerts.map(a =>
    `<tr data-act="edit" data-id="${a.id}" style="cursor:pointer"><td><b>${esc(a.name)}</b>${replenishmentHtml(a.replenishment)}</td><td>${esc(a.loc)}</td>
     <td class="num ${a.state === 'out' ? 'qty-out' : 'qty-low'}">${esc(a.qty)} ${esc(a.unit)}</td><td class="num">${esc(a.min)}</td>
     <td class="num"><button type="button" class="btn small" data-act="move" data-id="${a.id}" style="color:var(--red-ink);border-color:var(--red)">${esc(t('mv_in'))}</button></td></tr>`).join('')}
    </tbody></table></div>` : `<div class="muted">${esc(t('ins_ok'))}</div>`;

  const maxu = Math.max(1, ...d.sections.map(s => s.u));
  const sections = d.sections.map(s => `<div class="sect"><b>${esc(s.s)}</b><div class="track"><div class="fill" style="width:${s.u ? Math.max(3, s.u / maxu * 100) : 0}%"></div></div>
    <span class="meta">${s.n} • ${esc(s.u_text)}</span></div>`).join('');

  const recent = d.recent.length ? `<div class="table-wrap" style="max-height:320px"><table><thead><tr><th>${esc(t('col_time'))}</th><th>${esc(t('col_item'))}</th>
    <th>${esc(t('col_type'))}</th><th class="num">${esc(t('col_qty'))}</th></tr></thead><tbody>${d.recent.map(m =>
    `<tr><td class="muted" style="white-space:nowrap">${esc(m.time)}</td><td>${esc(m.name)}</td><td class="${m.kind ? 'kind-' + m.kind : ''}">${esc(m.type)}</td><td class="num">${esc(m.qty)}</td></tr>`).join('')}
    </tbody></table></div>` : `<div class="muted">${esc(t('ui_nodata'))}</div>`;

  const remind = d.remind
    ? `<section class="status"><div class="glyph tone-red">${icon('alert')}</div><div class="msg"><b>${esc(t('dash_remind', d.remind.count))}</b>
        <small>${esc(t('dash_remind_sub', d.remind.names))}</small></div>${btnHtml(t('dash_view_low'), 'low-stock', 'primary')}</section>`
    : `<section class="status"><div class="glyph tone-teal">${icon('check')}</div><div class="msg"><b>${esc(t('dash_all_ok'))}</b><small>${esc(t('dash_all_ok_sub'))}</small></div></section>`;

  const menu = `<div class="menu"><button type="button" class="btn" data-act="menu" aria-haspopup="true">${icon('more')}</button>
    <div class="pop" hidden><button type="button" data-act="labels-all">${icon('print')}${esc(t('qa_labels'))}</button>
    <button type="button" data-act="export">${icon('down')}${esc(t('qa_export'))}</button><button type="button" data-act="backup">${icon('archive')}${esc(t('qa_backup'))}</button></div></div>`;

  const backup = d.backup_problem ? `<section class="status bad" role="alert"><div class="glyph tone-red">${icon('alert')}</div>
    <div class="msg"><b>${esc(t('backup_problem_title'))}</b><small>${esc(d.backup_problem)}</small></div>${btnHtml(t('backup_retry'), 'backup-retry', 'primary')}</section>` : '';

  $('#content').innerHTML = head(t('dash_title'), t('dash_sub'),
    btnHtml(t('qa_scan'), 'go-scan', '', 'scan') + btnHtml(t('qa_move'), 'go-movement', '', 'mv') +
    btnHtml(t('btn_add_item').replace(/^＋\s*/, ''), 'new-item', 'primary', 'plus') + menu) +
    `${backup}<section class="grid kpis">${kpis}</section>
    <section class="grid g-mid">
      <div class="card"><div class="card-head"><div><h3>${esc(t('dash_health'))}</h3><p class="sub">${esc(t('dash_health_sub'))}</p></div></div>
        <div class="donut-wrap">${donut}<div class="legend">${legend}</div></div></div>
      <div class="card"><div class="card-head"><div><h3>${esc(t('card_trend'))}</h3></div>
        <div class="legend-inline"><span><i class="sw" style="background:var(--teal-fill)"></i>${esc(t('legend_in'))}</span><span><i class="sw" style="background:var(--red)"></i>${esc(t('legend_out'))}</span></div></div>${trend}</div>
    </section>
    <section class="grid g-two">
      <div class="card"><div class="card-head"><div><h3>${esc(t('card_insights'))}</h3><p class="sub">${esc(t('ins_sub'))}</p></div></div>${insights}</div>
      <div class="card"><div class="card-head"><h3>${esc(t('card_alerts'))}</h3><button type="button" class="link" data-act="low-stock">${esc(t('dash_view_all'))} ${B.rtl ? '‹' : '›'}</button></div>${alerts}</div>
    </section>
    <section class="grid g-eq">
      <div class="card"><div class="card-head"><h3>${esc(t('card_sections'))}</h3></div>${sections}</div>
      <div class="card"><div class="card-head"><h3>${esc(t('card_recent'))}</h3><button type="button" class="link" data-act="go-movement">${esc(t('dash_view_all'))} ${B.rtl ? '‹' : '›'}</button></div>${recent}</div>
    </section>${remind}`;
  requestAnimationFrame(() => requestAnimationFrame(() => $$('.arc').forEach(a => a.setAttribute('stroke-dasharray', `${a.dataset.len} ${C}`))));
};

/* ------------------------------------------------------------------ inventory */
const INV_COLS = [['code', 'h_code'], ['name', 'h_name'], ['category', 'h_category'], ['engine', 'h_engine'], ['location', 'h_location'],
                  ['condition', 'h_condition'], ['qty', 'h_qty'], ['buy', 'h_buy'], ['sell', 'h_sell']];

RENDER.inventory = async (opts, live) => {
  if (opts.location !== undefined) Object.assign(S.inv, {search: '', location: opts.location, condition: '', low_only: false});
  if (opts.low) Object.assign(S.inv, {search: '', location: '', condition: '', low_only: true});
  if (opts.search !== undefined) Object.assign(S.inv, {search: opts.search, location: '', condition: '', low_only: false});
  const f = S.inv;
  const opt = (list, cur) => list.map(o => `<option value="${esc(o.value)}" ${o.value === cur ? 'selected' : ''}>${esc(o.label)}</option>`).join('');
  $('#content').innerHTML = head(t('inv_title'), '',
    btnHtml(t('btn_add_item').replace(/^＋\s*/, ''), 'new-item', 'primary', 'plus') + btnHtml(t('btn_labels'), 'labels', '', 'print') + btnHtml(t('btn_export'), 'export', '', 'down') + btnHtml(t('im_btn'), 'import-page', '', 'plus')) + `
    <div class="card"><div class="filters">
      <label class="fld">${esc(t('lbl_search').replace(/:$/, ''))}<div class="row-inline"><input class="in" id="fSearch" type="search" autocomplete="off" value="${esc(f.search)}">
        <button type="button" class="btn" data-act="clear-search" title="${esc(t('ui_clear'))}">${icon('x')}</button></div></label>
      <label class="fld">${esc(t('h_location'))}<select class="in" id="fLoc">${opt(B.locations, f.location)}</select></label>
      <label class="fld">${esc(t('h_condition'))}<select class="in" id="fCond">${opt([{value: '', label: t('all_conditions')}, ...B.conditions], f.condition)}</select></label>
    </div><div class="checks"><label class="check"><input class="cb" type="checkbox" id="fLow" ${f.low_only ? 'checked' : ''}>${esc(t('low_only'))}</label>
      <label class="check"><input class="cb" type="checkbox" id="fArch" ${f.archived ? 'checked' : ''}>${esc(t('show_archived'))}</label></div></div>
    <div class="card" style="padding:8px"><div class="table-wrap" id="invWrap" style="max-height:calc(100vh - 360px);min-height:260px"></div></div>
    <div><p class="sub" id="invSummary" style="margin:0 0 10px"></p><div class="actions">
      ${btnHtml(t('btn_edit'), 'edit-sel', 'primary', 'edit')}${btnHtml(t('btn_move'), 'move-sel', '', 'mv')}${btnHtml(t('btn_archive'), 'archive-sel', '', 'archive')}${btnHtml(t('btn_delete'), 'delete-sel', 'danger', 'trash')}</div></div>`;
  await loadInventory(live);
};

async function loadInventory(live = () => true) {
  const r = await api.inventory(S.inv);
  if (!live() || S.page !== 'inventory') return;
  if (!(await ok(r))) return;
  S.invRows = r.rows;
  const ids = new Set(r.rows.map(x => String(x.id)));
  S.checked = new Set([...S.checked].filter(i => ids.has(String(i))));
  if (!ids.has(String(S.selected))) S.selected = null;
  $('#invSummary').textContent = r.summary;
  drawInventory();
}

function drawInventory() {
  const wrap = $('#invWrap');
  if (!wrap) return;
  const f = S.inv, rows = S.invRows, shown = rows.slice(0, S.invLimit);
  const arrow = c => f.sort === c ? `<span class="arrow ${f.desc ? 'desc' : ''}">${icon('sort')}</span>` : '';
  const numCols = ['qty', 'buy', 'sell'];
  const allChecked = shown.length && shown.every(r => S.checked.has(r.id));
  wrap.innerHTML = rows.length ? `<table><thead><tr><th style="width:36px"><input type="checkbox" class="cb" data-act="check-all" ${allChecked ? 'checked' : ''}></th>
    ${INV_COLS.map(([c, k]) => `<th class="sortable ${numCols.includes(c) ? 'num' : ''}" data-sort="${c}">${esc(t(k))} ${arrow(c)}</th>`).join('')}</tr></thead><tbody>
    ${shown.map(r => `<tr data-id="${r.id}" class="${r.state} ${S.selected === r.id ? 'sel' : ''}"><td><input type="checkbox" class="cb" data-check="${r.id}" ${S.checked.has(r.id) ? 'checked' : ''}></td>
      <td>${esc(r.code)}</td><td class="clip"><b>${esc(r.name)}</b></td><td class="clip">${esc(r.category)}</td><td class="clip">${esc(r.engine)}</td><td>${esc(r.location)}</td>
      <td>${esc(r.condition)}</td><td class="num ${r.state === 'out' ? 'qty-out' : r.state === 'low' ? 'qty-low' : ''}">${esc(r.qty)}</td><td class="num">${esc(r.buy)}</td><td class="num">${esc(r.sell)}</td></tr>`).join('')}
    </tbody></table>${rows.length > shown.length ? `<div style="text-align:center;padding:12px">${btnHtml(t('ui_show_more', rows.length - shown.length), 'more-rows')}</div>` : ''}`
    : `<div class="empty-note" style="padding:50px">${esc(t('ui_no_match'))}</div>`;
}

const selectedId = async () => {
  if (S.selected) return S.selected;
  await alertBox(t('sel_title'), t('sel_msg'));
  return null;
};

async function archiveItem(id) {
  let r = await api.toggle_archive(id, false);
  if (r.needs_confirm) {
    if (!(await confirmBox(r.title, r.message))) return;
    r = await api.toggle_archive(id, true);
  }
  if (!(await ok(r))) return;
  toast(r.message, 'ok');
  loadInventory();
}

/** Permanently delete items (ticked rows, else the clicked row). `after` runs once they are gone. */
async function deleteItems(ids, after) {
  if (!ids.length) { await alertBox(t('del_title'), t('del_pick')); return; }
  let r = await api.delete_items(ids, false);
  if (r.needs_confirm) {
    if (!(await confirmBox(r.title, r.message, 'danger', t('btn_delete')))) return;
    r = await api.delete_items(ids, true);
  }
  if (!(await ok(r))) return;
  S.checked.clear(); S.selected = null;
  toast(r.message, 'ok', 20000, {label: t('btn_undo'), fn: async () => {
    let last = null;
    for (const id of r.undo_ids.slice().reverse()) {
      last = await api.history_undo(id, true);
      if (!(await ok(last))) return;
    }
    toast(last.message, 'ok');
    go(S.page === 'item' ? 'inventory' : S.page);
  }});
  after();
}

async function printLabels(ids) {
  if (!ids.length) { await alertBox(t('lbl_nothing_t'), t('lbl_nothing')); return; }
  const sel = (name, list) => `<select class="in" name="${name}">${list.map(o => `<option value="${esc(o.value ?? o)}">${esc(o.label ?? o)}</option>`).join('')}</select>`;
  const res = await dialog({
    title: t('lbl_title_msg') + ' — ' + t('lbl_dialog', ids.length), wide: true,
    html: `<div class="stack" style="margin-top:6px"><label class="fld">${esc(t('lbl_layout'))}${sel('layout', B.layouts)}</label>
      <label class="fld">${esc(t('lbl_size'))}<select class="in" name="size">${B.label_sizes.map(s => `<option ${s.startsWith('Medium') ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select></label>
      <label class="fld">${esc(t('lbl_kind'))}${sel('kind', B.label_kinds)}</label>
      <label class="fld">${esc(t('lbl_copies'))}<input class="in" name="copies" type="number" min="1" max="50" value="1"></label>
      <label class="check"><input class="cb" type="checkbox" name="full">${esc(t('lbl_full'))}</label>
      <label class="check"><input class="cb" type="checkbox" name="prices">${esc(t('lbl_prices'))}</label>
      <p class="sub">${esc(t('lbl_hint'))}</p></div>`,
    buttons: [{label: t('btn_cancel'), value: null, cancel: true}, {label: t('lbl_open'), value: 'go', kind: 'primary', collect: true}]});
  if (!res || res.value !== 'go') return;
  let r = await api.print_labels(ids, res.form);
  if (r.needs_confirm) {
    if (!(await confirmBox(r.title, r.message))) return;
    r = await api.print_labels(ids, {...res.form, confirmed: true});
  }
  if (await ok(r)) toast(r.message, 'ok');
}

async function printFromInventory() {
  let ids = [...S.checked];
  if (!ids.length) {
    ids = S.invRows.map(r => r.id);
    if (!ids.length) { await alertBox(t('lbl_nothing_t'), t('lbl_nothing')); return; }
    if (!(await confirmBox(t('lbl_title_msg'), t('lbl_sel_none', ids.length)))) return;
  }
  printLabels(ids);
}

/* ------------------------------------------------------------------ item form */
/* Number boxes: 15.000 can be read two ways, so the box always says how the value will be saved. The rule itself is in
   Python (core/formatting.py num), asked through api.read_number, so the hint and the saved value cannot differ. */
const numInput = (id, label, price = false, value = '') => `<input class="in" id="${id}" inputmode="decimal" autocomplete="off" value="${esc(value)}"
  data-num="${label}" data-price="${price ? 1 : ''}" aria-describedby="${id}_hint"><small class="num-hint" id="${id}_hint" aria-live="polite" hidden></small>`;
let numSeq = 0;
async function numHint(el) {
  const hint = el && document.getElementById(el.id + '_hint');
  if (!hint) return;
  const text = el.value.trim(), mine = String(++numSeq);
  hint.dataset.seq = mine;
  if (/^\d{0,3}$/.test(text)) { hint.hidden = true; hint.textContent = ''; return; }      // nothing to misread
  const r = await api.read_number(text, el.dataset.num, !!el.dataset.price);
  if (hint.dataset.seq !== mine) return;                                                  // an older answer
  hint.textContent = r.ok === false ? r.error : r.text;
  hint.classList.toggle('bad', r.ok === false);
  hint.hidden = false;
}
const FIELDS = [['name', 'f_name', 'text'], ['name_ar', 'f_name_ar', 'tr'], ['category', 'f_category', 'text'], ['description', 'f_description', 'text'],
  ['engine_application', 'f_engine', 'text'], ['barcode', 'f_barcode', 'text'], ['section', 'f_section', 'section'], ['part', 'f_part', 'part'],
  ['condition', 'f_condition', 'condition'], ['unit', 'f_unit', 'unit'], ['quantity', 'f_qty', 'num'], ['min_stock', 'f_min', 'num'],
  ['purchase_price', 'f_buy', 'num'], ['selling_price', 'f_sell', 'num'], ['supplier', 'f_supplier', 'text'], ['notes', 'f_notes', 'text']];
const DEFAULTS = {section: 'A', part: '1', condition: 'New', unit: 'pcs', quantity: '0', min_stock: '0'};

RENDER.item = async (opts, live) => {
  let item = null, photo = '', svg = '';
  if (opts.id) {
    const r = await api.get_item(opts.id);
    if (!live()) return;
    if (!(await ok(r))) return go('inventory');
    item = r.item; photo = r.photo; svg = r.barcode_svg;
  }
  if (opts.id) S.carry = null;
  S.item = {id: item ? item.id : null, photoNew: null, photoRemove: false, photoCurrent: item ? item.photo_path : null, code: item ? item.item_code : ''};
  const sel = (key, list) => `<select class="in" id="f_${key}" data-loc>${list.map(o => {
    const v = o.value ?? o, l = o.label ?? o; return `<option value="${esc(v)}">${esc(l)}</option>`; }).join('')}</select>`;
  const cell = ([key, label, kind]) => {
    let ctl;
    if (kind === 'section') ctl = sel(key, B.sections);
    else if (kind === 'part') ctl = sel(key, []);
    else if (kind === 'condition') ctl = sel(key, B.conditions);
    else if (kind === 'unit') ctl = sel(key, B.units);
    else if (kind === 'tr') ctl = `<div class="row-inline"><input class="in" id="f_${key}" ${B.lang === 'ar' ? 'dir="rtl"' : ''}><button type="button" class="btn small" data-act="translate">${icon('globe')}${esc(t('btn_translate'))}</button></div>`;
    else if (kind === 'num') ctl = numInput(`f_${key}`, label, key.endsWith('_price'));
    else ctl = `<input class="in" id="f_${key}" autocomplete="off" ${['name', 'category', 'engine_application', 'supplier'].includes(key) ? `list="dl_${key}"` : ''}>`;
    return `<label class="fld">${esc(t(label))}${ctl}</label>`;
  };
  const sg = (await api.suggestions()).lists || {};
  if (!live()) return;
  const dl = ['name', 'category', 'engine_application', 'supplier'].map(k =>
    `<datalist id="dl_${k}">${(sg[k] || []).map(v => `<option value="${esc(v)}">`).join('')}</datalist>`).join('');
  $('#content').innerHTML = head(item ? t('form_edit', item.item_code) : t('form_new'), '') + dl +
    `<p class="sub" id="locPrev" style="margin-top:-8px"></p>
    <p class="sub" style="margin:-6px 0 10px;opacity:.8">${esc(t('entry_hint'))}</p>
    <div class="form-layout"><div class="card"><div class="fields">${FIELDS.map(cell).join('')}</div></div>
      <div class="card"><p class="side-title">${esc(t('photo_title'))}</p><div class="photo" id="photoBox"></div>
        <div class="stack">${btnHtml(t('choose_photo'), 'choose-photo', 'block', 'img')}${btnHtml(t('remove_photo'), 'remove-photo', 'block')}</div>
        <p class="side-title" style="margin:16px 0 8px">${esc(t('bc_preview'))}</p><div class="bcprev" id="bcBox"></div></div></div>
    <div class="actions">${btnHtml(t('btn_save'), 'save-item', 'success', 'check')}${item ? '' : btnHtml(t('btn_save_next'), 'save-item-next', 'primary', 'check')}${btnHtml(t('btn_clear'), 'clear-item')}
      ${btnHtml(t('btn_print_one'), 'print-one', '', 'print')}${item ? btnHtml(t('btn_delete'), 'delete-one', 'danger', 'trash') : ''}${btnHtml(t('btn_back'), 'go-inventory', 'ghost')}</div>`;
  for (const [key, , kind] of FIELDS) {
    const el = $('#f_' + key);
    let v = item ? item[key] : (S.carry?.[key] ?? DEFAULTS[key] ?? '');
    if (key === 'section') { if (!item && !B.layout[v]) v = B.sections[0]; fillParts(v); }
    if (key === 'part' && !item && !B.layout[$('#f_section').value]?.includes(v)) v = el.value;
    el.value = v ?? '';
    if (el.tagName === 'SELECT' && v && el.value !== String(v)) {       // value no longer in the list (old location)
      el.insertAdjacentHTML('afterbegin', `<option value="${esc(v)}">${esc(v)}</option>`);
      el.value = v;
    }
  }
  $$('[data-num]').forEach(numHint);
  if (item) $('#f_quantity').disabled = true;
  const home = item && {section: item.section, part: item.part};
  $('#f_section').addEventListener('change', e => {            // every section has its own parts
    const part = $('#f_part').value;
    fillParts(e.target.value, home && home.section === e.target.value ? home.part : '');
    if ([...$('#f_part').options].some(o => o.value === part)) $('#f_part').value = part;
  });
  $$('[data-loc]').forEach(el => el.addEventListener('change', updateLoc));
  setPhoto(photo);
  setBarcode(svg);
  updateLoc();
  if (!item) $('#f_name').focus();
};

function fillParts(section, extra = '') {
  const parts = B.layout[section] || [];
  $('#f_part').innerHTML = [...(extra && !parts.includes(extra) ? [extra] : []), ...parts].map(p => `<option value="${esc(p)}">${esc(p)}</option>`).join('');
}
// same rule as make_location in core/places.py
const placeCode = (s, p) => /^\p{L}$/u.test(s) && /^\d/.test(p) ? s + p : `${s}-${p}`;
function updateLoc() {
  const loc = placeCode($('#f_section')?.value || '', $('#f_part')?.value || '');
  const el = $('#locPrev');
  if (el) el.textContent = t('loc_preview', loc) + (S.item.id ? t('loc_preview_edit') : '');
}
const setPhoto = uri => { const b = $('#photoBox'); if (b) b.innerHTML = uri ? `<img alt="" src="${uri}">` : esc(t('no_photo')); };
const setBarcode = svg => { const b = $('#bcBox'); if (b) b.innerHTML = svg ? `${svg}<small>${esc(S.item.code)}</small>` : esc(t('bc_none')); };

const CARRY_KEYS = ['section', 'part', 'category', 'condition', 'unit', 'supplier', 'engine_application', 'min_stock'];
async function saveItem(addAnother = false) {
  const v = {id: S.item.id, photo_path: S.item.photoNew, photo_remove: S.item.photoRemove, current_photo: S.item.photoCurrent, confirmed: []};
  FIELDS.forEach(([k]) => { v[k] = $('#f_' + k).value; });
  if (S.item.id) v.quantity = '0';
  $$('.in.bad').forEach(e => e.classList.remove('bad'));
  for (;;) {
    const r = await api.save_item(v);
    if (r.needs_confirm) {
      if (!(await confirmBox(r.title, r.message))) return;
      v.confirmed.push(r.needs_confirm);
      continue;
    }
    if (r.ok === false) {
      if (r.field && $('#f_' + r.field)) $('#f_' + r.field).classList.add('bad');
      await alertBox(r.title || t('ui_error'), r.error);
      if (r.field && $('#f_' + r.field)) $('#f_' + r.field).focus();
      return;
    }
    toast(r.message, 'ok');
    if (addAnother === true && !S.item.id) {               // keep what usually repeats, clear the rest, stay in the form
      S.carry = {};
      CARRY_KEYS.forEach(k => { S.carry[k] = v[k]; });
      return go('item');
    }
    S.carry = null;
    return go('inventory');
  }
}

/* ------------------------------------------------------------------ stock in / out */
const MOVES = () => B.move_types;
RENDER.movement = async (opts, live) => {
  S.mv.item = null;
  if (opts.id) {
    const r = await api.item_info(opts.id, 'Stock In');
    if (!live()) return;
    if (r.ok !== false) S.mv.item = {id: opts.id, label: r.label};
  }
  const seg = `<div class="seg" role="group">${[['one', 'sl_one'], ['many', 'sl_many']].map(([v, k]) =>
    `<button type="button" data-act="mv-mode" data-v="${v}" class="${(S.mv.slip ? 'many' : 'one') === v ? 'on' : ''}" aria-pressed="${(S.mv.slip ? 'many' : 'one') === v}">${esc(t(k))}</button>`).join('')}</div>`;
  $('#content').innerHTML = head(t('mv_title'), t(S.mv.slip ? 'sl_sub' : 'mv_sub'), seg) + (S.mv.slip ? slipForm() : `
    <div class="card"><div class="mv-form">
      <label class="fld">${esc(t('mv_item'))}<div class="combo"><input class="in" id="mvItem" autocomplete="off" role="combobox" aria-expanded="false"><div class="list" id="mvList" hidden></div></div></label>
      <label class="fld">${esc(t('mv_type'))}<select class="in" id="mvType">${MOVES().map(m => `<option value="${m.value}">${esc(m.label)}</option>`).join('')}</select></label>
      <label class="fld"><span id="mvQtyLbl">${esc(t('mv_qty'))}</span>${numInput('mvQty', 'mv_qty')}</label>
      <label class="fld">${esc(t('mv_price'))}${numInput('mvPrice', 'mv_price', true)}</label>
      ${dayInput(S.mv.date)}
      <label class="fld wide">${esc(t('mv_reason'))}<input class="in" id="mvReason" autocomplete="off"></label>
    </div><div class="info-line" id="mvInfo">${esc(t('mv_pick'))}</div><p class="sub" style="margin:8px 0 0;opacity:.8">${esc(t('mv_hint'))} ${esc(t('mv_date_hint'))}</p>
    <div class="actions" style="margin-top:14px">${btnHtml(t('mv_save'), 'save-move', 'primary', 'check')}</div></div>`) + `
    <div class="card"><div class="card-head"><h3>${esc(t('mv_history'))}</h3>
      <label class="check"><input class="cb" type="checkbox" id="mvOnly" ${S.mv.onlyItem ? 'checked' : ''}>${esc(t('mv_only'))}</label></div>
      <div class="table-wrap" id="mvHist" style="max-height:480px"></div></div>`;
  if (S.mv.item) $('#mvItem').value = S.mv.item.label;
  if (S.mv.slip) drawSlip();
  await refreshMoveInfo();
  if (!live()) return;
  await loadHistory(live);
  if (!live()) return;
  if (S.mv.item) $('#mvQty').focus(); else $('#mvItem').focus();
};

async function refreshMoveInfo() {
  const token = S.token, itemId = S.mv.item?.id;
  const type = $('#mvType').value;
  $('#mvQtyLbl').textContent = type === 'Adjustment' ? t('mv_counted') : t('mv_qty');
  $('#mvDate').disabled = type === 'Adjustment';                // a count is always of this moment
  const box = $('#mvInfo');
  if (!S.mv.item) { box.textContent = t('mv_pick'); box.className = 'info-line'; return; }
  const r = await api.item_info(S.mv.item.id, type);
  if (token !== S.token || itemId !== S.mv.item?.id || $('#mvInfo') !== box || $('#mvType')?.value !== type) return;
  if (!(await ok(r))) return;
  box.textContent = r.info;
  box.insertAdjacentHTML('beforeend', replenishmentHtml(r.replenishment));
  box.className = 'info-line ' + (r.state === 'out' ? 'out' : r.state === 'low' ? 'low' : '');
  $('#mvPrice').value = r.price;
  numHint($('#mvPrice'));
}

async function loadHistory(live = () => true) {
  const token = S.token;
  const r = await api.movements(S.mv.onlyItem && S.mv.item ? S.mv.item.id : null);
  if (!live() || token !== S.token || !$('#mvHist')) return;
  if (!(await ok(r))) return;
  $('#mvHist').innerHTML = r.rows.length ? `<table><thead><tr><th>${esc(t('h_date'))}</th><th>${esc(t('h_code'))}</th><th>${esc(t('col_item'))}</th><th>${esc(t('h_move'))}</th>
    <th class="num">${esc(t('h_qty'))}</th><th>${esc(t('h_change'))}</th><th class="num">${esc(t('h_price'))}</th><th>${esc(t('h_reason'))}</th></tr></thead><tbody>
    ${r.rows.map(m => `<tr><td class="muted" style="white-space:nowrap">${esc(m.date)}</td><td>${esc(m.code)}</td><td class="clip">${esc(m.name)}</td>
    <td class="${m.kind ? 'kind-' + m.kind : ''}">${esc(m.type)}</td><td class="num">${esc(m.qty)}</td><td style="white-space:nowrap">${esc(m.change)}</td>
    <td class="num">${esc(m.price)}</td><td class="clip">${m.slip ? `<button type="button" class="link" data-act="slip-open" data-id="${m.slip}">${esc(t('sl_n', m.slip))}</button> ` : ''}${esc(m.reason)}</td></tr>`).join('')}</tbody></table>`
    : `<div class="empty-note" style="padding:40px">${esc(t('ui_nodata'))}</div>`;
}

/* The day of a movement. The box starts on today; an untouched box means "now", also when the app stays open past midnight. */
const isoDay = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const dayInput = chosen => `<label class="fld">${esc(t('mv_date'))}<input class="in" type="date" id="mvDate" min="2000-01-01" max="${isoDay()}" value="${chosen || isoDay()}" data-today="${isoDay()}"><small class="num-hint" id="mvDay" aria-live="polite" ${chosen ? '' : 'hidden'}>${chosen ? esc(longDay(chosen)) : ''}</small></label>`;
const longDay = iso => /^\d{4}-\d\d-\d\d$/.test(iso) ? new Date(iso + 'T12:00').toLocaleDateString({vi: 'vi-VN', ar: 'ar-EG-u-ca-gregory-nu-latn'}[B.lang] || 'en-GB', {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'}) : '';
const showDay = () => { const h = $('#mvDay'), d = pickedDay(); if (h) { h.textContent = longDay(d); h.hidden = !longDay(d); } };   // 05/06 can be read two ways
const pickedDay = () => { const el = $('#mvDate'); return !el || el.value === el.dataset.today ? '' : el.value || 'x'; };

/* A slip with several items. The lines stay in S.slip while the user looks at other pages; nothing is written before Save. */
const slipForm = () => `
    <div class="card"><div class="fields four">
      <label class="fld">${esc(t('mv_type'))}<select class="in" id="mvType">${MOVES().filter(m => m.value !== 'Adjustment').map(m =>
        `<option value="${m.value}" ${m.value === S.slip.type ? 'selected' : ''}>${esc(m.label)}</option>`).join('')}</select></label>
      ${dayInput(S.slip.date)}
      <label class="fld">${esc(t('sl_partner'))}<input class="in" id="slPartner" maxlength="200" autocomplete="off" value="${esc(S.slip.partner)}"></label>
      <label class="fld">${esc(t('sl_note'))}<input class="in" id="slNote" maxlength="500" autocomplete="off" value="${esc(S.slip.note)}"></label></div>
      <p class="sub" style="margin:8px 0 0">${esc(t('mv_date_hint'))} <span id="slLocked">${esc(t('sl_type_locked'))}</span></p></div>
    <div class="card"><div class="mv-form slip">
      <label class="fld">${esc(t('mv_item'))}<div class="combo"><input class="in" id="mvItem" autocomplete="off" role="combobox" aria-expanded="false"><div class="list" id="mvList" hidden></div></div></label>
      <label class="fld"><span id="mvQtyLbl">${esc(t('mv_qty'))}</span>${numInput('mvQty', 'mv_qty')}</label>
      <label class="fld">${esc(t('mv_price'))}${numInput('mvPrice', 'mv_price', true)}</label>
      <div class="fld end">${btnHtml(t('sl_add'), 'slip-add', '', 'plus')}</div></div>
      <div class="info-line" id="mvInfo">${esc(t('mv_pick'))}</div><div id="slLines" style="margin-top:14px"></div></div>`;
async function drawSlip() {
  const box = $('#slLines'), s = S.slip;
  if (!box) return;
  $('#mvType').disabled = s.lines.length > 0;
  $('#slLocked').hidden = !s.lines.length;
  const need = {};
  s.lines.forEach(x => { need[x.item_id] = (need[x.item_id] || 0) + Number(x.qty); });
  const short = x => s.type === 'Stock Out' && !s.date && need[x.item_id] > x.stock + 1e-9;
  box.innerHTML = !s.lines.length ? `<p class="empty-note" style="padding:18px">${esc(t('sl_none'))}</p>` : `<div class="table-wrap"><table><thead><tr><th>#</th><th>${esc(t('col_item'))}</th>
    <th class="num">${esc(t('h_qty'))}</th><th class="num">${esc(t('h_price'))}</th><th class="num">${esc(t('sl_sum'))}</th><th></th></tr></thead><tbody>${s.lines.map((x, i) => `<tr><td class="muted">${i + 1}</td>
    <td><div class="clip">${esc(x.name)}</div><small class="muted">${esc(x.code)} · ${esc(x.place)}</small></td><td class="num">${esc(x.qty_text)} ${esc(x.unit)}${short(x) ? `<br><span class="chip bad">${esc(t('sl_short', x.stock_text))}</span>` : ''}</td>
    <td class="num">${esc(x.price_text)}</td><td class="num">${esc(x.sum_text)}</td><td style="text-align:end;white-space:nowrap">
    <button type="button" class="btn icon-only" data-act="slip-edit" data-i="${i}" title="${esc(t('sl_edit'))}" aria-label="${esc(t('sl_edit'))}">${icon('edit')}</button>
    <button type="button" class="btn icon-only" data-act="slip-del" data-i="${i}" title="${esc(t('sl_remove'))}" aria-label="${esc(t('sl_remove'))}">${icon('x')}</button></td></tr>`).join('')}</tbody></table></div>
    <div class="actions" style="margin-top:14px;align-items:center">${btnHtml(t('sl_save', s.lines.length), 'slip-save', 'primary', 'check')}${btnHtml(t('sl_clear'), 'slip-clear', '', 'trash')}
    <b style="margin-inline-start:auto">${esc(t('sl_total'))}: <span id="slTotal"></span></b></div>`;
  if (!s.lines.length) return;
  const r = await api.money_text(s.lines.reduce((a, x) => a + x.sum, 0));
  if (r.ok !== false && $('#slTotal')) $('#slTotal').textContent = r.text;
}
async function slipAdd() {
  const r = await api.slip_line({item_id: S.mv.item?.id, qty: $('#mvQty').value, price: $('#mvPrice').value});
  if (!(await ok(r)) || !$('#slLines')) return;
  S.slip.lines.push(r.line);
  S.mv.item = null;
  ['mvItem', 'mvQty', 'mvPrice'].forEach(id => { $('#' + id).value = ''; });
  numHint($('#mvQty')); numHint($('#mvPrice')); refreshMoveInfo();
  drawSlip(); S.mv.quiet = true; $('#mvItem').focus();              // the list opens when the user types, not over the lines
}
async function slipEdit(i) {                                    // the line goes back into the boxes
  const x = S.slip.lines.splice(i, 1)[0];
  drawSlip();
  await pickMoveItem(x.item_id, `${x.code} — ${x.name}`);
  if (!$('#mvQty')) return;
  $('#mvQty').value = x.qty; $('#mvPrice').value = x.price;
  numHint($('#mvQty')); numHint($('#mvPrice'));
}
async function slipSave(btn) {
  btn.disabled = true;                                         // one click, one slip
  const s = S.slip, r = await api.save_slip({type: s.type, date: pickedDay(), partner: s.partner, note: s.note, lines: s.lines});
  if (!(await ok(r))) { btn.disabled = false; return; }
  S.slip = {...newSlip(), type: s.type};
  toast(r.message, r.warn ? 'bad' : 'ok', 8000);
  if (S.page === 'movement') go('movement');
}
async function slipOpen(id) {
  const r = await api.slip_info(id);
  if (!(await ok(r))) return;
  dialog({title: r.title, wide: true, buttons: [{label: t('ui_ok'), value: true, kind: 'primary', cancel: true}], html: `
    ${r.undone ? `<p><span class="chip flat">${esc(t('sl_undone'))}</span></p>` : ''}<p>${esc([r.date, r.partner, r.note].filter(Boolean).join(' · '))}</p>
    <div class="table-wrap" style="max-height:50vh"><table><thead><tr><th>${esc(t('h_code'))}</th><th>${esc(t('col_item'))}</th><th class="num">${esc(t('h_qty'))}</th><th class="num">${esc(t('h_price'))}</th><th class="num">${esc(t('sl_sum'))}</th></tr></thead>
    <tbody>${r.lines.map(x => `<tr><td>${esc(x.code)}</td><td>${esc(x.name)}</td><td class="num">${esc(x.qty)} ${esc(x.unit)}</td><td class="num">${esc(x.price)}</td><td class="num">${esc(x.sum)}</td></tr>`).join('')}</tbody></table></div>
    <p><b>${esc(t('sl_total'))}: ${esc(r.total)}</b></p>`});
}

let searchSeq = 0;
const searchItems = debounce(async () => {
  const input = $('#mvItem'), list = $('#mvList');
  if (!input) return;
  const mine = ++searchSeq;
  const r = await api.movement_items(S.mv.item && input.value === S.mv.item.label ? '' : input.value);
  if (r.ok === false || mine !== searchSeq || document.activeElement !== input) return;
  list.innerHTML = r.items.length ? r.items.map(i => `<div class="opt" role="option" data-id="${i.id}" data-label="${esc(i.label)}">${esc(i.label)}</div>`).join('')
    : `<div class="none">${esc(t('ui_no_match'))}</div>`;
  list.hidden = false; input.setAttribute('aria-expanded', 'true');
}, 120);

function closeCombo() { const l = $('#mvList'); if (l) l.hidden = true; $('#mvItem')?.setAttribute('aria-expanded', 'false'); }

async function pickMoveItem(id, label) {
  const token = S.token;
  S.mv.item = {id: +id, label};
  $('#mvItem').value = label;
  searchSeq++; closeCombo();
  await refreshMoveInfo();
  if (token !== S.token) return;
  if (S.mv.onlyItem) loadHistory();
  $('#mvQty').focus();
}

async function saveMove() {
  const token = S.token;
  const r = await api.save_movement({item_id: S.mv.item?.id, type: $('#mvType').value, qty: $('#mvQty').value, price: $('#mvPrice').value, reason: $('#mvReason').value, date: $('#mvType').value === 'Adjustment' ? '' : pickedDay()});
  if (!(await ok(r))) return;
  if (token !== S.token) return;
  $('#mvQty').value = ''; $('#mvReason').value = '';
  numHint($('#mvQty'));
  toast(r.message, r.warn ? 'bad' : 'ok', 8000);
  await refreshMoveInfo();
  if (token !== S.token) return;
  loadHistory();
  $('#mvQty').focus();
}

/* ------------------------------------------------------------------ scan */
RENDER.scan = async () => {
  S.scan.itemId = null;
  $('#content').innerHTML = head(t('scan_title'), t('scan_sub')) + `
    <div class="card"><form id="scanForm" class="stack"><div class="row-inline" style="flex-wrap:wrap">
      <input class="in scan-input" id="scanText" autocomplete="off" style="flex:1;min-width:220px">
      <button class="btn primary" type="submit">${icon('search')}${esc(t('scan_lookup_btn'))}</button>
      ${btnHtml(t('scan_camera').replace(/^\S*\s/, ''), 'scan-camera', '', 'cam')}${btnHtml(t('scan_image').replace('…', ''), 'scan-image', '', 'img')}</div>
      <div class="row-inline" style="align-items:center;flex-wrap:wrap;gap:12px"><span class="muted">${esc(t('scan_mode'))}</span>
        <select class="in" id="scanMode" style="max-width:220px"><option value="lookup">${esc(t('scan_lookup'))}</option>
        ${MOVES().filter(m => m.value !== 'Adjustment').map(m => `<option value="${m.value}">${esc(m.label)}</option>`).join('')}</select>
        <span class="muted">${esc(t('scan_qtyper'))}</span><span style="max-width:220px">${numInput('scanQty', 'scan_qtyper', false, '1')}</span></div>
      <p class="sub" style="margin:0">${esc(t('scan_mode_hint'))}</p></form></div>
    <div class="form-layout"><div class="card" id="scanMain"></div>
      <div class="card"><div class="photo" id="scanPhoto">${esc(t('no_photo'))}</div><div class="stack">
        ${btnHtml(t('btn_move'), 'scan-move', 'primary block', 'mv', 'disabled')}${btnHtml(t('btn_edit'), 'scan-edit', 'block', 'edit', 'disabled')}${btnHtml(t('btn_print_one'), 'scan-print', 'block', 'print', 'disabled')}</div></div></div>`;
  showScan(null);
  $('#scanText').focus();
};

function showScan(res) {
  const main = $('#scanMain');
  if (!main) return;
  const set = (sel, dis) => $$('[data-act^="scan-"]').forEach(b => { if (['scan-move', 'scan-edit', 'scan-print'].includes(b.dataset.act)) b.disabled = dis(b.dataset.act); });
  if (!res) {
    main.innerHTML = `<h2 class="scan-head muted">${esc(t('scan_wait'))}</h2>`;
    set(null, () => true);
    return;
  }
  S.scan.itemId = res.item_id;
  main.innerHTML = `<h2 class="scan-head">${esc(res.head)}</h2>${res.flash ? `<div class="flash ${res.flash_ok ? 'ok' : 'bad'}">${esc(res.flash)}</div>` : ''}
    <dl class="scan-grid">${res.rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('')}</dl>`;
  const ph = $('#scanPhoto');
  ph.innerHTML = res.photo ? `<img alt="" src="${res.photo}">` : esc(t('no_photo'));
  set(null, act => !res.found || (act === 'scan-move' && !res.can_move));
  if (res.found) toast(res.message, res.flash && !res.flash_ok ? 'bad' : 'ok', 3500);
}
window.onCameraScan = res => { if (res.count) { if (S.page === 'count') countNow(res); } else if (S.page === 'scan') showScan(res); };

async function doScan(text) {
  text = (text || '').trim();
  const input = $('#scanText');
  if (input) input.value = '';
  if (text) {
    const r = await api.scan(text, $('#scanMode').value, $('#scanQty').value);
    if (await ok(r)) showScan(r);
  }
  input?.focus();
}

/* ------------------------------------------------------------------ storage map */
/* The sections and parts chosen by the user. Two views of the same data: a floor plan and a 3D scene (CSS transforms, drag to rotate). Clicking a cell shows its items underneath. */
const MAP_ROT = {rx: 56, rz: -22};
const MAP = {view: 'flat', sel: '', data: null, reqSel: 0, query: '', filter: 'all', matches: null, searchRequest: 0, ...MAP_ROT};
const lvlOf = (n, max) => n <= 0 ? 0 : Math.min(4, 1 + Math.floor((n - 1) / Math.max(1, Math.ceil(max / 4))));
const cellTip = c => [c.code, `${c.n} ${t('ui_items_unit')} · ${c.units} ${t('ui_units_unit')}`, ...c.names].join('\n');
const mapMatches = c => (!MAP.matches || MAP.matches.has(c.code)) && ({all: true, low: c.low > 0, warning: c.warning > 0, out: c.out > 0, empty: c.n === 0}[MAP.filter]);
const mapStockBadges = c => `${c.warning ? `<span class="map-status stock-warning"><span aria-hidden="true">▲</span> ${esc(t('map_warning_count', c.warning))}</span>` : ''}${c.out ? `<span class="map-status stock-out"><span aria-hidden="true">⊗</span> ${esc(t('map_out_count', c.out))}</span>` : ''}`;
const mapCell = (c, max) => `<button type="button" class="mcell lv${lvlOf(c.n, max)} ${MAP.sel === c.code ? 'on' : ''} ${mapMatches(c) ? 'match' : 'dimmed'}" data-act="map-pick" data-code="${esc(c.code)}" aria-pressed="${MAP.sel === c.code}" aria-label="${esc(cellTip(c))}" title="${esc(cellTip(c))}">
  <b>${esc(c.code)}</b>
  <span class="big">${c.n}</span><span class="small">${esc(t('ui_items_unit'))}</span>
  <span class="map-preview">${esc(c.names[0] || t('map_empty_cell'))}</span>
  <span class="map-statuses">${mapStockBadges(c)}</span></button>`;

function mapApplyFilters() {
  if (!MAP.data || S.page !== 'locations') return;
  const cells = [...MAP.data.sections.flatMap(zone => zone.cells), ...MAP.data.legacy];
  const visible = cells.filter(mapMatches);
  const codes = new Set(visible.map(cell => cell.code));
  $$('[data-act="map-pick"]').forEach(element => element.classList.toggle('dimmed', !codes.has(element.dataset.code)));
  const status = $('#mapSearchStatus');
  if (status) status.textContent = t('map_match_count', visible.length);
}

async function mapSearch() {
  const request = ++MAP.searchRequest, query = MAP.query.trim();
  if (!query) { MAP.matches = null; mapApplyFilters(); return; }
  const result = await api.inventory({search: query});
  if (request !== MAP.searchRequest || S.page !== 'locations') return;
  if (!result.ok) { await ok(result); return; }
  MAP.matches = new Set(result.rows.map(row => row.location));
  const direct = [...MAP.data.sections.flatMap(zone => zone.cells), ...MAP.data.legacy]
    .filter(cell => cell.code.toLowerCase() === query.toLowerCase());
  direct.forEach(cell => MAP.matches.add(cell.code));
  mapApplyFilters();
}

function mapFlat(d, max) {
  return `<div class="mzones">${d.sections.map(z => `<div class="mzone card">
    <div class="mz-head"><h3>${esc(t('section_big', z.section))}</h3>
      <span class="chip ${z.used ? 'ok' : ''}">${esc(t('map_zone_stat', z.used, z.cells.length))}</span>
      <small>${z.n} ${esc(t('ui_items_unit'))} · ${esc(z.units)} ${esc(t('ui_units_unit'))}</small></div>
    <div class="mcells">${z.cells.map(c => mapCell(c, max)).join('')}</div></div>`).join('')}</div>`;
}

function map3d(d, max) {
  const CW = 78, GAP = 10, WRAP = Math.max(8, Math.ceil(Math.sqrt(d.total.slots * 2)));      // long sections go on in a second row
  const cols = Math.min(WRAP, Math.max(...d.sections.map(z => z.cells.length))), first = [];
  let rows = 0;
  for (const z of d.sections) { first.push(rows); rows += Math.ceil(z.cells.length / WRAP); }
  const W = cols * CW + (cols - 1) * GAP, H = rows * CW + (rows - 1) * GAP;
  const boxes = d.sections.map((z, r) => z.cells.map((c, k) => {
    const h = c.n ? 18 + Math.round(c.n / Math.max(1, max) * 86) : 3;
    return `<div class="bx lv${lvlOf(c.n, max)} ${MAP.sel === c.code ? 'on' : ''} ${c.low ? 'low' : ''}" data-act="map-pick" data-code="${esc(c.code)}"
      style="--x:${k % WRAP * (CW + GAP)}px;--y:${(first[r] + Math.floor(k / WRAP)) * (CW + GAP)}px;--h:${h}px;--w:${CW}px" title="${esc(cellTip(c))}">
      <i class="f t"><b>${esc(c.code.length > 6 ? c.part : c.code)}</b><em>${c.n}</em><span class="map-statuses">${mapStockBadges(c)}</span></i><i class="f s1"></i><i class="f s2"></i><i class="f s3"></i><i class="f s4"></i></div>`;
  }).join('')).join('');
  const rowLabels = d.sections.map((z, r) => `<span class="rl" style="--y:${first[r] * (CW + GAP) + CW / 2}px">${esc(z.section)}</span>`).join('');
  return `<div class="m3d card" dir="ltr"><div class="m3-bar"><small>${esc(t('map_3d_hint'))}</small>
      <span><button type="button" class="btn small" data-act="map-angle" data-v="iso">${esc(t('map_3d_reset'))}</button>
      <button type="button" class="btn small" data-act="map-angle" data-v="top">${esc(t('map_3d_top'))}</button></span></div>
    <div class="m3-view" id="m3View"><div class="m3-scene" id="m3Scene" style="--W:${W}px;--H:${H}px">
      <div class="m3-floor"></div>${rowLabels}${boxes}</div></div></div>`;
}

function mapFit(rx = MAP.rx, rz = MAP.rz) {                 // scale the fixed-size scene to fit the view at the given angle
  const v = $('#m3View'), sc = $('#m3Scene');
  if (!v || !sc) return;
  const W = parseFloat(sc.style.getPropertyValue('--W')), H = parseFloat(sc.style.getPropertyValue('--H'));
  const r = Math.PI / 180, cz = Math.abs(Math.cos(rz * r)), sz = Math.abs(Math.sin(rz * r));
  const names = 2 * Math.max(0, Math.max(0, ...$$('.rl', sc).map(x => x.offsetWidth)) - 24);      // long section names stand out on the left
  const pw = (W + 56 + names) * cz + (H + 32) * sz;                   // projected width / height of the floor plate (+ column height)
  const ph = ((W + 56) * sz + (H + 32) * cz) * Math.cos(rx * r) + 110 * Math.sin(rx * r);
  v.style.setProperty('--k', Math.max(0.12, Math.min(1.8, Math.min(v.clientWidth / (pw + 40), v.clientHeight / (ph + 30)))));
}
function mapApplyAngle() {
  const sc = $('#m3Scene');
  if (sc) sc.style.transform = `translate(-50%,-50%) scale(var(--k,1)) rotateX(${MAP.rx}deg) rotateZ(${MAP.rz}deg)`;
}

async function mapDetail() {
  const box = $('#mapDetail');
  if (!box) return;
  if (!MAP.sel) { box.innerHTML = `<p class="muted pad">${esc(t('map_pick'))}</p>`; return; }
  const code = MAP.sel, my = ++MAP.reqSel;
  const c = [...MAP.data.sections.flatMap(z => z.cells), ...MAP.data.legacy].find(x => x.code === code);
  const r = await api.inventory({location: 'loc:' + code});
  if (my !== MAP.reqSel || S.page !== 'locations' || MAP.sel !== code || !$('#mapDetail')) return;
  if (!r.ok) { box.textContent = r.error || t('map_load_error'); return; }
  const rows = r.rows;
  const body = rows.length ? `<div class="map-item-list">${rows.slice(0, 8).map(x =>
    `<article class="map-item"><button type="button" class="map-item-name" data-act="edit" data-id="${x.id}"><b>${esc(x.name)}</b><small>${esc(x.code)}</small></button>
     <strong>${esc(x.qty)}</strong>${x.state === 'out' || x.state === 'low' ? `<span class="chip ${x.state === 'out' ? 'stock-out' : 'stock-warning'}"><span aria-hidden="true">${x.state === 'out' ? '⊗' : '▲'}</span> ${esc(t(x.state === 'out' ? 'health_out' : 'health_low'))}</span>` : ''}
     ${replenishmentHtml(x.replenishment)}
     <button type="button" class="btn small" data-act="map-move" data-id="${x.id}">${esc(t('nav_move'))}</button></article>`).join('')}</div>
    ${rows.length > 8 ? `<p class="muted pad">${esc(t('map_more', rows.length - 8))}</p>` : ''}`
    : `<p class="muted pad">${esc(t('map_empty_cell'))}</p>`;
  box.innerHTML = `<div class="card-head"><h3>${esc(code)} <small class="muted">· ${c ? c.n : 0} ${esc(t('ui_items_unit'))}</small></h3></div>
    <div class="map-detail-actions">${btnHtml(t('map_open'), 'open-loc', 'primary', 'box', `data-code="${esc(code)}"`)}
    ${c && B.layout[c.section]?.includes(c.part) ? btnHtml(t('map_add_here'), 'map-add', '', 'plus', `data-code="${esc(code)}"`) : ''}</div>${body}`;
}

function mapRender() {
  const d = MAP.data, max = d.total.max_n, tt = d.total;
  const statusCells = d.sections.flatMap(zone => zone.cells);
  const warningCount = statusCells.reduce((total, cell) => total + cell.warning, 0);
  const outCount = statusCells.reduce((total, cell) => total + cell.out, 0);
  const stat = (ic, tone, label, v, sub = '') => `<div class="card kpi"><div class="top"><div class="glyph tone-${tone}">${icon(ic)}</div></div>
    <div class="label">${esc(label)}</div><div class="value">${v}</div>${sub ? `<div class="sub">${sub}</div>` : ''}</div>`;
  const pills = [['flat', t('map_view_flat')], ['3d', t('map_view_3d')]].map(([v, l]) =>
    `<button type="button" class="pill ${MAP.view === v ? 'on' : ''}" data-act="map-view" data-v="${v}">${esc(l)}</button>`).join('');
  const legend = `<div class="mlegend"><span>${esc(t('map_legend_empty'))}</span>${[0, 1, 2, 3, 4].map(i => `<i class="sw lv${i}"></i>`).join('')}<span>${esc(t('map_legend_more'))}</span>
    <span class="map-status stock-warning"><span aria-hidden="true">▲</span> ${esc(t('health_low'))}</span>
    <span class="map-status stock-out"><span aria-hidden="true">⊗</span> ${esc(t('health_out'))}</span></div>`;
  $('#content').innerHTML = head(t('map_title'), t('map_sub'), `<div class="switch-row">${pills}</div>${btnHtml(t('pl_edit'), 'map-edit', '', 'edit')}`) +
    `<section class="grid kpis mstats">${stat('map', 'teal', t('map_stat_used'), `${tt.used}<small>/${tt.slots}</small>`)}
      ${stat('grid', 'yellow', t('map_stat_free'), tt.slots - tt.used)}
      ${stat('box', 'lilac', t('map_stat_items'), tt.items)}
      ${stat('alert', 'yellow', '▲ ' + t('health_low'), warningCount)}
      ${stat('x', 'red', '⊗ ' + t('health_out'), outCount)}</section>` +
    `<div class="card map-tools"><label class="fld">${esc(t('map_search'))}<input type="search" class="in" id="mapSearch" value="${esc(MAP.query)}" placeholder="${esc(t('map_search_hint'))}"></label>
    <label class="fld">${esc(t('map_filter'))}<select class="in" id="mapFilter">${['all', 'low', 'warning', 'out', 'empty'].map(filter => `<option value="${filter}" ${MAP.filter === filter ? 'selected' : ''}>${esc(t('map_filter_' + filter))}</option>`).join('')}</select></label>
    <span id="mapSearchStatus" role="status" aria-live="polite"></span>${btnHtml(t('map_refresh'), 'map-refresh', '', 'clock')}</div>
    <div class="map-workspace"><div>${MAP.view === '3d' ? map3d(MAP.data, max) : mapFlat(MAP.data, max)}${legend}</div>
    <aside class="card" id="mapDetail" aria-label="${esc(t('map_details'))}" aria-live="polite"></aside></div>` +
    (MAP.data.legacy.length ? `<div class="card"><p class="sec-title">${esc(t('loc_legacy'))}</p>
      <p class="sub" style="margin:-4px 0 10px">${esc(t('loc_legacy_hint'))}</p><div class="mcells">${MAP.data.legacy.map(c => mapCell(c, max)).join('')}</div></div>` : '');
  if (MAP.view === '3d') { MAP.rx = MAP_ROT.rx; MAP.rz = MAP_ROT.rz; mapFit(); mapApplyAngle(); }
  $('#mapSearch').addEventListener('input', event => { MAP.query = event.target.value; mapSearch(); });
  $('#mapFilter').addEventListener('change', event => { MAP.filter = event.target.value; mapApplyFilters(); });
  mapApplyFilters();
  mapDetail();
}

function drawLayout() {
  $('#content').innerHTML = head(t('pl_title'), t('pl_sub'), btnHtml(t('btn_cancel'), 'layout-back') + btnHtml(t('pl_save'), 'layout-save', 'primary', 'check')) + `
    <div class="card"><p class="sub" style="margin:0 0 12px">${esc(t('pl_how'))}</p>
    <div class="lay-rows">${MAP.rows.map((r, i) => `<div class="lay-row"><label class="fld">${esc(t('pl_name'))}<input class="in lay-name" dir="auto" maxlength="20" autocomplete="off" value="${esc(r.name)}"><small class="num-hint">${esc(r.items)}</small></label>
      <label class="fld lay-wide">${esc(t('pl_parts'))}<input class="in lay-parts" dir="auto" autocomplete="off" value="${esc(r.parts)}"><small class="num-hint">${esc(t('pl_parts_hint'))}</small></label>
      <span class="lay-btns"><button type="button" class="btn small" data-act="layout-up" data-i="${i}" ${i ? '' : 'disabled'} aria-label="${esc(t('pl_up', r.name))}" title="${esc(t('pl_up', r.name))}">↑</button>
      <button type="button" class="btn small icon-only" data-act="layout-del" data-i="${i}" aria-label="${esc(t('pl_remove', r.name))}" title="${esc(t('pl_remove', r.name))}">${icon('trash')}</button></span></div>`).join('')}</div>
    ${btnHtml(t('pl_add'), 'layout-add', '', 'plus')}</div>`;
}
function layoutRead() { $$('.lay-row').forEach((el, i) => { MAP.rows[i].name = $('.lay-name', el).value; MAP.rows[i].parts = $('.lay-parts', el).value; }); }
async function layoutSave() {
  layoutRead();
  let r = await api.layout_save(MAP.rows, false);
  if (r.same) { toast(r.error, 'ok'); MAP.edit = false; return go('locations'); }
  if (r.needs_confirm) {
    if (!(await confirmBox(r.title, r.message, r.danger ? 'danger' : 'primary', t('pl_save')))) return;
    r = await api.layout_save(MAP.rows, true);
  }
  if (!(await ok(r))) return;
  B = r.bootstrap; MAP.edit = false; S.carry = null; MAP.sel = '';
  toast(r.message, 'ok');
  go('locations');
}

RENDER.locations = async (_, live) => {
  if (MAP.edit) {                                            // what was typed stays when the page is drawn again
    if (!MAP.rows) { const l = await api.layout_rows(); if (!live()) return; if (!(await ok(l))) return; MAP.rows = l.rows; }
    return drawLayout();
  }
  const r = await api.locations();
  if (!live()) return;
  if (!(await ok(r))) return;
  MAP.data = r;
  MAP.searchRequest++;
  MAP.matches = null;
  if (MAP.sel && !r.sections.some(z => z.cells.some(c => c.code === MAP.sel)) && !r.legacy.some(c => c.code === MAP.sel)) MAP.sel = '';
  mapRender();
  if (MAP.query.trim()) mapSearch();
};

(() => {                                                    // drag-to-rotate and resize for the 3D scene
  let drag = null;
  document.addEventListener('pointerdown', e => {
    const v = e.target.closest('#m3View');
    if (v) drag = {x: e.clientX, y: e.clientY, rx: MAP.rx, rz: MAP.rz, moved: false, id: e.pointerId};
  });
  document.addEventListener('pointermove', e => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (!drag.moved && Math.abs(dx) + Math.abs(dy) < 5) return;
    drag.moved = true;
    MAP.rz = drag.rz + dx * 0.4;
    MAP.rx = Math.max(0, Math.min(80, drag.rx - dy * 0.3));
    mapApplyAngle();
  });
  const end = () => { if (drag && drag.moved) window.__mapDragged = Date.now(); drag = null; };
  document.addEventListener('pointerup', end); document.addEventListener('pointercancel', end);
  window.addEventListener('resize', () => { if (S.page === 'locations') { mapFit(MAP_ROT.rx, MAP_ROT.rz); if (MAP.rx === MAP_ROT.rx && MAP.rz === MAP_ROT.rz) return; mapFit(); } });
})();

/* ------------------------------------------------------------------ about / feedback / support */
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); }
  catch (_) {                                              // file:// pages may not be allowed to use the clipboard API
    const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } finally { ta.remove(); }
  }
  toast(t('fb_copied'), 'ok', 2500);
}
function openUrl(r) { if (r.open_in_js && r.url) window.open(r.url, '_blank'); }
RENDER.about = async (_, live) => {
  const a = await api.about_info();
  if (!live()) return;
  if (!(await ok(a))) return;
  const row = (k, v) => `<tr><td style="white-space:nowrap;font-weight:600;padding-inline-end:16px">${esc(k)}</td><td>${v}</td></tr>`;
  const donate = (a.donate || []).map(d => `<tr><td style="white-space:nowrap;font-weight:600;padding-inline-end:16px">${esc(d.label)}</td>
    <td class="clip" style="user-select:all">${esc(d.value)}</td><td style="text-align:end">${btnHtml(t('dn_copy'), 'copy-text', '', '', `data-text="${esc(d.value)}"`)}</td></tr>`).join('');
  $('#content').innerHTML = head(t('nav_about'), t('ab_sub')) + `
    <div class="card"><h3>${esc(t('ab_about'))}</h3>
      <p class="sub" style="margin-bottom:10px">${esc(t('ab_desc'))}</p>
      <table><tbody>${row(t('ab_version'), esc(a.version))}${a.author ? row(t('ab_author'), esc(a.author)) : ''}
        ${row(t('ab_contact'), `<a href="mailto:${esc(a.email)}">${esc(a.email)}</a>`)}</tbody></table>
      <div class="actions" style="margin-top:12px">${btnHtml(t('ab_github'), 'open-link', '', '', 'data-key="github"')}${btnHtml(t('ab_issues'), 'open-link', '', '', 'data-key="issues"')}</div>
      <p class="sub" style="margin-top:12px;opacity:.8">${esc(t('ab_privacy'))}</p></div>
    <div class="card"><h3>${esc(t('fb_title'))}</h3><p class="sub" style="margin-bottom:10px">${esc(t('fb_hint', a.email))}</p>
      <div class="stack" style="gap:10px">
        <label class="fld">${esc(t('fb_kind'))}<select class="in" id="fbKind">${a.kinds.map(k => `<option value="${k.value}">${esc(k.label)}</option>`).join('')}</select></label>
        <label class="fld">${esc(t('fb_msg'))}<textarea class="in" id="fbMsg" maxlength="1200" ${B.lang === 'ar' ? 'dir="rtl"' : ''}></textarea></label>
        <label class="fld">${esc(t('fb_contact'))}<input class="in" id="fbContact" autocomplete="off"></label>
        <label class="check"><input class="cb" type="checkbox" id="fbInfo" checked>${esc(t('fb_info'))}</label></div>
      <div class="actions" style="margin-top:12px">${btnHtml(t('fb_send_mail'), 'fb-send', 'primary', 'mail', 'data-via="mail"')}${btnHtml(t('fb_send_gmail'), 'fb-send', '', 'mail', 'data-via="gmail"')}${btnHtml(t('fb_copy'), 'fb-copy')}</div></div>
    <div class="card"><h3>${esc(t('dn_title'))}</h3><p class="sub" style="margin-bottom:10px">${esc(t('dn_text'))}</p>
      <div id="qrBox"></div>
      ${donate ? `<table><tbody>${donate}</tbody></table>` : `<p class="sub" id="dnNone">${esc(t('dn_none'))}</p>`}</div>`;
  const im = new Image();                                  // optional QR picture: static/donate_qr.png
  im.onload = () => { $('#qrBox').innerHTML = `<img class="qr" alt="QR" src="donate_qr.png">`; $('#dnNone')?.remove(); };
  im.src = 'donate_qr.png';
};
async function sendFeedback(via) {
  const r = await api.feedback_send($('#fbKind').value, $('#fbMsg').value, $('#fbContact').value, $('#fbInfo').checked, via);
  if (r.ok === false && r.copy) { await copyText(r.copy); }
  if (!(await ok(r))) return;
  openUrl(r);
  if (r.message) toast(r.message, 'ok', 12000);
}
async function copyFeedback() {
  const msg = $('#fbMsg').value.trim();
  if (!msg) { await alertBox(t('fb_title'), t('fb_empty')); return; }
  const c = $('#fbContact').value.trim();
  await copyText(`[Personal Warehouse ${B.version}] ${$('#fbKind').selectedOptions[0].textContent}\n\n${msg}${c ? `\n\nContact: ${c}` : ''}`);
}

/* ------------------------------------------------------------------ change history (undo) */
RENDER.history = async (_, live) => {
  const r = await api.history_list();
  if (!live()) return;
  if (!(await ok(r))) return;
  const actName = a => t('hx_act_' + a);
  $('#content').innerHTML = head(t('nav_history'), t('hx_sub')) + `<p class="sub">${esc(t('hx_order_hint'))}</p><div class="card" style="padding:0"><div class="table-wrap" style="max-height:none">` +
    (r.rows.length ? `<table><thead><tr><th>${esc(t('hx_col_when'))}</th><th>${esc(t('hx_col_what'))}</th><th>${esc(t('hx_col_item'))}</th>
    <th>${esc(t('hx_col_detail'))}</th><th></th></tr></thead><tbody>${r.rows.map(h => `<tr>
    <td class="muted" style="white-space:nowrap">#${h.id}<br>${esc(h.ts)}</td><td>${h.operation !== 'change' ? `<b>${esc(t(h.operation === 'undo' ? 'hx_btn' : 'hx_redo'))}</b><br>` : ''}${esc(actName(h.action))}${h.source_id ? `<small> · #${h.source_id}</small>` : ''}</td><td class="clip">${esc(h.label)}</td>
    <td style="min-width:220px;white-space:normal;overflow-wrap:anywhere">${esc(h.detail)}</td><td style="text-align:end">${h.undone ? `<span class="muted">${esc(t('hx_reversed'))}</span>`
      : btnHtml(h.reverse_label, 'undo', '', '', `data-id="${h.id}"`)}</td></tr>`).join('')}</tbody></table>`
      : `<div class="empty-note" style="padding:40px">${esc(t('ui_nodata'))}</div>`) + `</div></div>`;
};
async function undoEntry(id) {
  let r = await api.history_undo(id, false);
  if (r.needs_confirm) {
    if (!(await confirmBox(r.title, r.message))) return;
    r = await api.history_undo(id, true);
  }
  if (!(await ok(r))) return;
  if (r.bootstrap) { B = r.bootstrap; S.carry = null; }
  toast(r.message, 'ok');
  go('history');
}

/* ------------------------------------------------------------------ import from Excel / CSV */
const IM = {file: null, mapping: null, choices: {}};
RENDER.import = async (_, live) => {                            // after a language change the open file stays open
  if (IM.file) { const r = await api.import_preview(IM.file.token, IM.mapping, IM.choices); if (!live()) return; IM.file = r.ok ? r : null; }
  drawImport();
};
function pickFile(accept) {                                    // browser mode: the page's own file picker
  return new Promise(res => {
    const el = document.createElement('input');
    el.type = 'file'; el.accept = accept;
    el.onchange = () => res(el.files[0] || null);
    el.oncancel = () => res(null);
    el.click();
  });
}
const toBase64 = file => new Promise((res, rej) => {
  const fr = new FileReader();
  fr.onload = () => res(String(fr.result).split(',')[1] || '');
  fr.onerror = () => rej(fr.error);
  fr.readAsDataURL(file);
});
async function importChoose() {
  let r = await api.import_open();
  if (r.pick) {
    const file = await pickFile('.xlsx,.xlsm,.csv,.txt,.tsv');
    if (!file) return;
    toast(t('im_reading'), '', 2000);
    r = await api.import_open(file.name, await toBase64(file));
  }
  if (r.cancelled || !(await ok(r))) return;
  IM.mapping = r.mapping; IM.choices = {};
  IM.file = r; drawImport();
}
async function importRefresh() {
  IM.mapping = {};
  $$('[data-im-field]').forEach(el => { if (el.value !== '') IM.mapping[el.dataset.imField] = +el.value; });
  IM.choices = {place: $('#imPlace')?.value || '', strange_place: $('#imStrange')?.checked ? 'default' : 'error',
    duplicates: $('#imDup')?.checked ? 'create' : 'skip', quantity_style: $('#imStyle')?.value || ''};
  const r = await api.import_preview(IM.file.token, IM.mapping, IM.choices);
  if (S.page !== 'import' || !(await ok(r))) return;
  IM.file = r; drawImport();
}
async function importApply() {
  const btn = $('[data-act="import-apply"]');
  if (btn) btn.disabled = true;                                // one click, one import
  const r = await api.import_apply(IM.file.token, IM.mapping, IM.choices);
  if (!(await ok(r))) { if (btn) btn.disabled = false; return; }
  toast(`${r.message} ${t('im_undo_hint')}`, 'ok', 9000);
  go('inventory');
}
function drawImport() {
  const f = IM.file;
  if (!f) {
    $('#content').innerHTML = head(t('im_title'), t('im_sub')) + `<div class="card"><p class="pre" style="margin-bottom:14px">${esc(t('im_intro'))}</p>
      <div class="actions">${btnHtml(t('im_choose'), 'import-choose', 'primary', 'down')}${btnHtml(t('im_sample'), 'import-sample', '', 'archive')}</div></div>`;
    return;
  }
  const c = f.counts, ch = IM.choices, open = !!$('#imCols')?.open || f.need_name;
  const col = fld => `<option value="">${esc(t('im_none'))}</option>` + f.titles.map((x, i) =>
    `<option value="${i}" ${f.mapping[fld] === i ? 'selected' : ''}>${esc(x || '#' + (i + 1))}</option>`).join('');
  const chip = x => x.status === 'error' ? ['bad', t('im_error')] : x.status === 'duplicate' ? ['flat', t('im_duplicate')]
    : x.message ? ['warn', t('im_notes')] : ['ok', t('im_new')];
  $('#content').innerHTML = head(t('im_title'), t('im_file', f.name, f.total), btnHtml(t('im_other_file'), 'import-choose', '', 'down')) + `
    <div class="card"><div class="actions" style="margin-bottom:14px"><span class="chip ok">${esc(t('im_new'))}: ${c.new}</span>
      <span class="chip flat">${esc(t('im_duplicate'))}: ${c.duplicate}</span><span class="chip ${c.error ? 'bad' : 'flat'}">${esc(t('im_error'))}: ${c.error}</span></div>
      <div class="fields"><label class="fld">${esc(t('im_opt_place'))}<select class="in" id="imPlace" data-im>${f.places.map(p => `<option ${p === ch.place ? 'selected' : ''}>${esc(p)}</option>`).join('')}</select></label>
      ${f.unclear || ch.quantity_style ? `<label class="fld">${esc(t('im_opt_style'))}<select class="in" id="imStyle" data-im>${[['', 'ask'], ['group', 'group'], ['decimal', 'decimal']].map(([v, k]) =>
        `<option value="${v}" ${v === (ch.quantity_style || '') ? 'selected' : ''}>${esc(t('im_style_' + k))}</option>`).join('')}</select></label>` : ''}</div>
      <div class="checks"><label class="check"><input class="cb" type="checkbox" id="imStrange" data-im ${ch.strange_place === 'default' ? 'checked' : ''}>${esc(t('im_opt_strange'))}</label>
        <label class="check"><input class="cb" type="checkbox" id="imDup" data-im ${ch.duplicates === 'create' ? 'checked' : ''}>${esc(t('im_opt_dup'))}</label></div>
      <details id="imCols" ${open ? 'open' : ''} style="margin-top:14px"><summary style="cursor:pointer;font-weight:700">${esc(t('im_columns'))}</summary>
        <p class="sub" style="margin:6px 0 10px">${esc(t('im_columns_hint'))}</p><div class="fields">${f.fields.map(x =>
          `<label class="fld">${esc(x.label)}<select class="in" data-im data-im-field="${x.value}">${col(x.value)}</select></label>`).join('')}</div></details></div>
    ${f.need_name ? `<div class="card"><p class="empty-note">${esc(t('im_need_name'))}</p></div>` : `
    <div class="card" style="padding:8px"><div class="table-wrap" style="max-height:calc(100vh - 420px);min-height:240px"><table><thead><tr>
      ${['im_col_line', 'im_col_result', 'h_name', 'h_location', 'h_qty', 'h_buy', 'h_sell'].map(k => `<th>${esc(t(k))}</th>`).join('')}</tr></thead>
      <tbody>${f.rows.map(x => { const [k, l] = chip(x); return `<tr><td>${x.line}</td><td style="white-space:normal;min-width:190px"><span class="chip ${k}">${esc(l)}</span>${x.message ? `<div style="margin-top:4px">${esc(x.message)}</div>` : ''}</td>
        <td><div class="clip">${esc(x.name)}</div>${x.code ? `<small class="muted">${esc(x.code)}</small>` : ''}</td><td>${esc(x.place)}</td><td>${esc(x.qty)}</td><td>${esc(x.buy)}</td><td>${esc(x.sell)}</td></tr>`; }).join('')}</tbody></table></div></div>
    <p class="sub">${esc(t('im_shown', f.rows.length))}</p>
    <div class="actions">${btnHtml(t('im_apply', c.new), 'import-apply', 'primary', 'check', c.new ? '' : 'disabled')}</div>`}`;
}

/* ------------------------------------------------------------------ stocktake */
const CT = {mode: 'type', which: 'todo', query: '', scope: '', note: '', open: null, line: null, seq: 0};
RENDER.count = async (_, live) => {
  const r = await api.count_state();
  if (!live()) return;
  if (!(await ok(r))) return;
  CT.open = r.open; CT.line = null;
  if (!r.open) {
    $('#content').innerHTML = head(t('ct_title'), t('ct_sub')) + `
      <div class="card"><h3>${esc(t('ct_new'))}</h3><form id="ctStart" class="report-bar" style="margin-top:12px">
        <label class="fld">${esc(t('ct_scope'))}<select class="in" id="ctScope">${r.scopes.map(s => `<option value="${esc(s.value)}" ${s.value === CT.scope ? 'selected' : ''}>${esc(s.label)}</option>`).join('')}</select></label>
        <label class="fld" style="flex:1 1 240px">${esc(t('ct_note'))}<input class="in" id="ctNote" maxlength="200" value="${esc(CT.note)}"></label>
        <button class="btn primary" type="submit" style="margin-top:22px">${icon('check')}${esc(t('ct_start'))}</button></form>
        <p class="sub" style="margin:12px 0 0">${esc(t('ct_how'))}</p></div>
      <div class="card" style="margin-top:14px"><h3>${esc(t('ct_past'))}</h3>${r.past.length ? `<div class="table-wrap" style="margin-top:10px"><table><thead><tr><th>${esc(t('ct_title'))}</th><th>${esc(t('h_date'))}</th><th>${esc(t('ct_scope'))}</th><th class="num">${esc(t('ct_items'))}</th><th class="num">${esc(t('ct_diffs'))}</th><th></th></tr></thead>
        <tbody>${r.past.map(p => `<tr><td><button type="button" class="link" data-act="count-open" data-id="${p.id}">${esc(p.title)}</button>${p.note ? `<br><small class="muted">${esc(p.note)}</small>` : ''}</td><td>${esc(p.date)}</td><td>${esc(p.scope)}</td><td class="num">${p.n}</td><td class="num">${p.diff}</td><td><span class="chip ${p.kind}">${esc(p.status)}</span></td></tr>`).join('')}</tbody></table></div>` : `<p class="empty-note">${esc(t('ct_past_none'))}</p>`}</div>`;
    return;
  }
  const o = r.open, seg = (act, cur, list) => `<div class="seg" role="group">${list.map(([v, l]) => `<button type="button" data-act="${act}" data-v="${v}" class="${cur === v ? 'on' : ''}" aria-pressed="${cur === v}">${esc(l)}</button>`).join('')}</div>`;
  $('#content').innerHTML = head(o.title, [o.scope, o.started, o.note].filter(Boolean).join(' · '),
      btnHtml(t('ct_cancel'), 'count-cancel', '', 'x') + btnHtml(t('ct_finish'), 'count-finish', 'primary', 'check')) + `
    <div class="card"><div class="ct-top"><b id="ctProgress">${esc(o.progress)}</b><div class="bar ct-bar"><i id="ctBar"></i></div></div>
      <form id="ctScan" class="row-inline" style="flex-wrap:wrap;margin-top:12px"><input class="in scan-input" id="ctText" autocomplete="off" aria-label="${esc(t('ct_scan'))}" placeholder="${esc(t('ct_scan'))}" style="flex:1;min-width:220px">
        <button class="btn primary" type="submit">${icon('search')}${esc(t('scan_lookup_btn'))}</button>${btnHtml(t('scan_camera').replace(/^\S*\s/, ''), 'count-camera', '', 'cam')}${btnHtml(t('scan_image').replace('…', ''), 'count-image', '', 'img')}</form>
      <div class="row-inline" style="align-items:center;gap:12px;margin-top:10px;flex-wrap:wrap"><span class="muted">${esc(t('ct_mode'))}</span>${seg('count-mode', CT.mode, [['type', t('ct_mode_type')], ['add', t('ct_mode_add')]])}</div>
      <div id="ctNow" aria-live="polite"></div></div>
    <div class="card" style="margin-top:14px;padding:8px"><div class="row-inline" style="flex-wrap:wrap;gap:12px;padding:8px;align-items:center">${seg('count-which', CT.which, ['todo', 'done', 'diff', 'all'].map(k => [k, t('ct_f_' + k)]))}
      <input class="in" id="ctQuery" style="flex:1 1 200px;max-width:340px" aria-label="${esc(t('ct_filter'))}" placeholder="${esc(t('ct_filter'))}" value="${esc(CT.query)}"></div>
      <p class="sub" style="margin:0;padding:0 8px 8px">${esc(t('ct_list_hint'))}</p><div id="ctRows"></div></div>`;
  await countRows();
  $('#ctText')?.focus();
};
function countTotals(r) {
  Object.assign(CT.open, {done: r.done, todo: r.todo, diff: r.diff, total: r.total, finish: r.finish});
  $('#ctProgress').textContent = r.progress;
  $('#ctBar').style.width = (r.total ? 100 * r.done / r.total : 0) + '%';
}
const countBadge = x => x.done ? `<span class="chip ${x.sign > 0 ? 'warn' : x.sign < 0 ? 'bad' : 'ok'}">${esc(x.diff)}</span>` : '';
async function countRows() {
  const mine = ++CT.seq, r = await api.count_rows(CT.which, CT.query), box = $('#ctRows');
  if (mine !== CT.seq || !box || r.ok === false) return;
  countTotals(r);
  box.innerHTML = r.rows.length ? `<div class="table-wrap" style="max-height:520px"><table><thead><tr><th>${esc(t('h_location'))}</th><th>${esc(t('col_item'))}</th><th class="num">${esc(t('ct_expected'))}</th><th class="num">${esc(t('ct_counted'))}</th><th class="num">${esc(t('ct_diff'))}</th></tr></thead>
    <tbody>${r.rows.map(x => `<tr><td>${esc(x.place)}</td><td><div class="clip">${esc(x.name)}</div><small class="muted">${esc(x.code)}${x.note ? ` · ${esc(x.note)}` : ''}</small></td><td class="num">${esc(x.expected)} ${esc(x.unit)}</td>
      <td class="num"><input class="in ct-in" inputmode="decimal" autocomplete="off" data-count="${x.id}" data-was="${esc(x.counted)}" value="${esc(x.counted)}" aria-label="${esc(t('ct_qty_of', x.name))}"></td><td class="num">${countBadge(x)}</td></tr>`).join('')}</tbody></table></div>
    ${r.count > r.rows.length ? `<p class="sub" style="padding:8px">${esc(t('ct_shown', r.rows.length, r.count))}</p>` : ''}` : `<p class="empty-note" style="padding:30px">${esc(t('ct_none'))}</p>`;
}
function countNow(res) {                                     // the item that was scanned last
  const box = $('#ctNow');
  if (!box) return;
  CT.line = res.found ? res.line : null;
  if (!res.found) { box.innerHTML = `<div class="flash bad">${esc(res.head)}</div>`; $('#ctText').focus(); return; }
  const x = res.line;
  box.innerHTML = `<div class="ct-now"><div><b>${esc(x.name)}</b><br><small class="muted">${esc(x.code)} · ${esc(x.place)} · ${esc(t('ct_expected'))}: ${esc(x.expected)} ${esc(x.unit)}</small>${x.note ? `<br><small class="num-hint warn">${esc(x.note)}</small>` : ''}</div>
    ${res.changed ? `<div class="ct-big">${esc(x.counted)} ${countBadge(x)}</div>` : `<form id="ctNumber" class="row-inline"><label class="fld">${esc(t('ct_counted'))} (${esc(x.unit)})<input class="in" id="ctQty" inputmode="decimal" autocomplete="off" value="${esc(x.counted)}">${x.was ? `<small class="num-hint">${esc(x.was)}</small>` : ''}</label><button class="btn primary" type="submit" style="margin-top:20px">${esc(t('ct_save'))}</button></form>`}</div>`;
  if (res.changed) { $('#ctText').focus(); countRows(); } else { $('#ctQty').focus(); $('#ctQty').select(); }
}
async function countScan() {
  const box = $('#ctText'), text = box.value.trim();
  box.value = '';
  if (!text) return;
  const r = await api.scan(text, 'count:' + CT.mode);
  if (await ok(r)) countNow(r);
}
async function countSave(id, value) {                        // true when saved
  const r = await api.count_set(id, value);
  if (!(await ok(r))) return false;
  toast(r.message, 'ok', 2500);
  await countRows();
  return true;
}
async function countFinish() {
  const o = CT.open;
  if (!o.done) return alertBox(t('ct_finish_title'), t('ct_err_nothing'));
  const r = await dialog({title: t('ct_finish_title'), html: `<div class="body">${esc(o.finish)}\n\n${o.todo ? esc(t('ct_finish_missing', o.todo)) + '\n' : ''}${esc(t('ct_undo_hint'))}</div>
    ${o.todo ? `<label class="check" style="margin-top:12px"><input class="cb" type="checkbox" name="zero">${esc(t('ct_zero', o.todo))}</label>` : ''}`,
    buttons: [{label: t('btn_cancel'), value: null, cancel: true}, {label: t('ct_finish'), value: 'go', kind: 'primary', collect: true}]});
  if (!r) return;
  const done = await api.count_finish(!!r.form.zero);
  if (await ok(done)) { toast(done.message, 'ok', 5000); CT.note = ''; go('count'); }
}
async function countOpen(id) {
  const r = await api.count_info(id);
  if (!(await ok(r))) return;
  dialog({title: r.title, wide: true, buttons: [{label: t('ui_ok'), value: true, kind: 'primary', cancel: true}], html: `
    <p><span class="chip flat">${esc(r.status)}</span> ${esc(r.info)}</p><p>${esc(t('ct_items'))}: ${r.n} · ${esc(t('ct_diffs'))}: ${r.lines.length}</p>
    ${r.lines.length ? `<div class="table-wrap" style="max-height:50vh"><table><thead><tr><th>${esc(t('h_location'))}</th><th>${esc(t('col_item'))}</th><th class="num">${esc(t('ct_expected'))}</th><th class="num">${esc(t('ct_counted'))}</th><th class="num">${esc(t('ct_diff'))}</th></tr></thead>
    <tbody>${r.lines.map(x => `<tr><td>${esc(x.place)}</td><td>${esc(x.name)}</td><td class="num">${esc(x.expected)} ${esc(x.unit)}</td><td class="num">${esc(x.counted)}</td><td class="num">${countBadge(x)}</td></tr>`).join('')}</tbody></table></div>` : `<p>${esc(t('ct_same'))}</p>`}`});
}

/* ------------------------------------------------------------------ report between two days */
const RP = {key: 'month', from: '', to: '', all: false};
const RP_KEYS = ['today', 'week', 'month', 'last_month', 'year'];
function reportRange(key) {
  const n = new Date(), y = n.getFullYear(), m = n.getMonth();
  const [a, b] = {today: [n, n], week: [new Date(y, m, n.getDate() - 6), n], month: [new Date(y, m, 1), n],
    last_month: [new Date(y, m - 1, 1), new Date(y, m, 0)], year: [new Date(y, 0, 1), n]}[key];
  return [isoDay(a), isoDay(b)];
}
RENDER.report = async (_, live) => {
  if (RP.key) [RP.from, RP.to] = reportRange(RP.key);          // "this month" stays this month
  $('#content').innerHTML = head(t('rep_title'), t('rep_sub'), btnHtml(t('rep_export'), 'report-export', '', 'down')) + `
    <div class="card"><div class="report-bar"><div class="seg" role="group" aria-label="${esc(t('rep_range'))}">${RP_KEYS.map(k =>
      `<button type="button" data-act="report-key" data-v="${k}" class="${RP.key === k ? 'on' : ''}" aria-pressed="${RP.key === k}">${esc(t('rep_' + k))}</button>`).join('')}</div>
      <label class="fld">${esc(t('rep_from'))}<input class="in" type="date" id="rpFrom" value="${RP.from}"><small class="num-hint">${esc(longDay(RP.from))}</small></label>
      <label class="fld">${esc(t('rep_to'))}<input class="in" type="date" id="rpTo" value="${RP.to}"><small class="num-hint">${esc(longDay(RP.to))}</small></label></div></div>
    <div id="rpBody"></div>`;
  await drawReport(live);
};
async function drawReport(live = () => true) {
  const r = await api.report(RP.from, RP.to, RP.all), box = $('#rpBody');
  if (!live() || !box) return;
  if (r.ok === false) { box.innerHTML = `<div class="card"><p class="empty-note">${esc(r.error)}</p></div>`; return; }
  const Q = ['open_qty', 'in_qty', 'out_qty', 'other_qty', 'close_qty'], M = ['in_value', 'revenue', 'cost', 'profit', 'close_value'];
  const cells = x => [...Q, ...M].map(k => `<td class="num ${k === 'profit' && x.loss ? 'kind-out' : ''}">${esc(x[k])}</td>`).join('');
  box.innerHTML = `<div class="grid kpis">${r.kpis.map(k => `<div class="card kpi"><div class="label">${esc(k.label)}</div>
      <div class="value long ${k.bad ? 'kind-out' : ''}">${esc(k.value)}</div><div class="sub">${esc(k.sub)}</div></div>`).join('')}</div>
    <div class="card" style="padding:8px;margin-top:14px"><div style="padding:8px 8px 10px"><label class="check"><input class="cb" type="checkbox" id="rpAll" ${RP.all ? 'checked' : ''}>${esc(t('rep_all'))}</label></div>
    ${r.rows.length ? `<div class="table-wrap tight" style="max-height:560px"><table><thead><tr><th>${esc(t('col_item'))}</th>${['open', 'in', 'out', 'other', 'close', 'in_value', 'revenue', 'cost', 'profit', 'close_value'].map(k => `<th class="num">${esc(t('rep_' + k))}</th>`).join('')}</tr></thead>
      <tbody><tr class="total"><td>${esc(t('rep_total'))}</td>${cells(r.total)}</tr>${r.rows.map(x => `<tr><td><div class="clip">${esc(x.name)}</div><small class="muted">${esc(x.code)} · ${esc(x.unit)}</small></td>${cells(x)}</tr>`).join('')}</tbody></table></div>
      ${r.count > r.rows.length ? `<p class="sub" style="padding:8px">${esc(t('rep_shown', r.rows.length, r.count))}</p>` : ''}` : `<p class="empty-note" style="padding:40px">${esc(t('rep_none'))}</p>`}</div>
    <div class="card" style="margin-top:14px"><h3>${esc(t('rep_notes'))}</h3><ul class="notes">${r.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul></div>`;
}

/* ------------------------------------------------------------------ settings */
RENDER.settings = async (_, live) => {
  const rp = await api.restore_points();
  if (!live()) return;
  const stt = rp.status || {};
  const offLine = stt.offsite ? (stt.offsite_ok ? t('rp_status_off_ok', stt.offsite) : t('rp_status_off_warn', stt.offsite_days))
    : t('rp_status_off_never');
  const loc = await api.data_locations();
  if (!live()) return;
  const locHtml = `<div class="card"><h3>${esc(t('loc_title'))}</h3><p class="sub" style="margin-bottom:10px">${esc(t('loc_intro'))}</p>
    ${loc.cloud_warning ? `<p class="pre" style="margin:0 0 10px;color:var(--red,#c0392b);font-weight:600">${esc(loc.cloud_warning)}</p>` : ''}
    <div class="table-wrap" style="max-height:none"><table><tbody>${(loc.rows || []).map(x => `<tr>
      <td style="white-space:nowrap;font-weight:600">${esc(x.label)}</td>
      <td><div class="clip" style="user-select:all">${esc(x.path)}</div><div class="muted" style="font-size:12px">${esc(x.hint)}${x.key !== 'root' && x.exists ? ' — ' + esc(t('loc_files', x.files, x.size)) : ''}</div></td>
      <td style="text-align:end">${btnHtml(t('loc_open'), 'open-folder', '', 'map', `data-key="${x.key}"`)}</td></tr>`).join('')}</tbody></table></div>
    <div class="actions" style="margin-top:12px">${btnHtml(t('loc_move'), 'move-data', '')}</div></div>`;
  const rpHtml = `<div class="card"><h3>${esc(t('rp_title'))}</h3><p class="sub" style="margin-bottom:10px">${esc(t('rp_hint'))}</p>
    <p class="pre" style="margin:0 0 4px;color:var(--muted)">${esc(t('rp_status_local', stt.local || '-'))}</p>
    <p class="pre" style="margin:0 0 12px;${stt.offsite_ok ? 'color:var(--muted)' : 'color:var(--red,#c0392b);font-weight:600'}">${esc(offLine)}</p>
    <div class="table-wrap" style="max-height:260px"><table><tbody>${(rp.rows || []).slice(0, 15).map(x => `<tr>
      <td class="muted" style="white-space:nowrap">${esc(x.when)}</td><td>${esc(x.kind_label)}</td>
      <td>${x.items == null ? '' : esc(t('rp_items', x.items))}</td><td class="clip">${esc(x.name)}</td>
      <td style="text-align:end">${btnHtml(t('rp_btn'), 'rp-restore', '', '', `data-name="${esc(x.name)}"`)}</td></tr>`).join('')}</tbody></table></div></div>`;
  const pills = (list, cur, act) => `<div class="switch-row">${list.map(([v, l]) => `<button type="button" class="pill ${v === cur ? 'on' : ''}" data-act="${act}" data-v="${v}">${esc(l)}</button>`).join('')}</div>`;
  $('#content').innerHTML = head(t('set_title'), t('set_sub')) + `
    <div class="card"><h3>${esc(t('backup_local_first'))}</h3><p class="sub">${esc(t('backup_workflow'))}</p>
    <div class="actions">${btnHtml(t('tx_btn_export'), 'tx-export', 'primary', 'archive')}${btnHtml(t('tx_btn_restore'), 'tx-restore', '', 'down')}</div></div>
    <div class="card"><div class="set-row"><b>${esc(t('set_lang'))}</b>${pills(Object.entries(B.langs), B.lang, 'set-lang')}</div>
      <div class="set-row"><b>${esc(t('set_theme'))}</b>${pills([['light', t('theme_light')], ['dark', t('theme_dark')]], B.theme, 'set-theme')}</div>
      <p class="sub">${esc(t('set_rtl'))}</p>
      <div class="set-row"><b>${esc(t('cur_title'))}</b><select id="curSel" style="max-width:320px">${B.currencies.map(c => `<option value="${c.value}" ${c.value === B.currency ? 'selected' : ''}>${esc(c.label)}</option>`).join('')}</select></div>
      <p class="sub">${esc(t('cur_hint'))}</p></div>
    <div class="card"><h3>${esc(t('nt_card'))}</h3>
      <label class="check"><input class="cb" type="checkbox" id="ntOpen" ${B.notify.on ? 'checked' : ''} ${B.notify.can ? '' : 'disabled'}>${esc(t('nt_open'))}</label>
      <p class="sub" style="margin:4px 0 10px">${esc(B.notify.can ? t('nt_open_hint') : t('nt_no_here'))}</p>
      <label class="check"><input class="cb" type="checkbox" id="ntClosed" ${B.notify.closed && !B.notify.closed_why ? 'checked' : ''} ${B.notify.closed_why ? 'disabled' : ''}>${esc(t('nt_closed'))}</label>
      <p class="sub" style="margin:4px 0 12px">${esc(B.notify.closed_why || t('nt_closed_hint'))}</p>
      ${B.notify.can || !B.notify.closed_why ? `<div class="actions">${B.notify.can ? btnHtml(t('nt_btn_open'), 'notify-test') : ''}${B.notify.closed_why ? '' : btnHtml(t('nt_btn_closed'), 'notify-closed-test')}</div>
      <p class="sub" style="margin-top:10px">${esc(t('nt_not_seen'))}</p>` : ''}</div>
    <div class="card"><h3>${esc(t('set_translate'))}</h3><p class="sub" style="margin-bottom:12px">${esc(t('set_translate_hint'))}</p>${btnHtml(t('btn_translate'), 'bulk-translate', 'primary', 'globe')}</div>
    ${locHtml}
    <div class="card"><div class="actions">${btnHtml(t('qa_export'), 'export', '', 'down')}</div></div>
    <div class="card"><h3>${esc(t('tx_card'))}</h3><p class="sub" style="margin-bottom:12px">${esc(t('tx_card_hint'))}</p>
      <div class="actions">${btnHtml(t('tx_btn_export'), 'tx-export', 'primary', 'archive')}${btnHtml(t('tx_btn_restore'), 'tx-restore', '', 'down')}</div>
      <h3 style="margin-top:20px">${esc(t('tx_sync_title'))}</h3><p class="sub" style="margin-bottom:10px">${esc(t('tx_sync_hint'))} ${esc(t('tx_sync_plain'))}</p>
      <p class="pre" style="margin:0 0 12px;color:var(--muted)">${esc(B.sync_dir ? t('tx_sync_on', B.sync_dir, B.last_sync || '-') : t('tx_sync_none'))}</p>
      ${B.sync_problem ? `<p class="sync-problem">${esc(B.sync_problem)}</p>` : ''}
      <div class="actions">${btnHtml(t('tx_btn_sync_pick'), 'sync-pick')}${B.sync_dir ? btnHtml(t('tx_btn_sync_now'), 'sync-now') + btnHtml(t('tx_btn_sync_off'), 'sync-off') : ''}</div></div>
    ${rpHtml}
    <div class="card"><h3>${esc(t('upd_title'))}</h3><p class="sub" style="margin-bottom:10px">${esc(t('upd_version', B.version))}</p>
      <label class="check" style="margin-bottom:12px"><input class="cb" type="checkbox" id="autoUpd" ${B.auto_update ? 'checked' : ''}>${esc(t('upd_auto'))}</label>
      <div>${btnHtml(t('upd_check'), 'check-updates')}</div></div>`;
};

async function setNotifyClosed(box) {
  const want = box.checked;
  box.disabled = true;                                         // Windows takes a moment
  const r = await api.set_notify_closed(want);
  box.disabled = false;
  if (!r || r.ok === false) box.checked = !want;
  if (!(await ok(r))) return;
  B.notify.closed = want;
  if (r.message) toast(r.message, 'ok');
}
/** A notification was clicked: show the list, unless that would throw away something being typed. */
window.onNotice = page => {
  if (page === 'low' && $('#overlay').hidden && !['item', 'movement', 'count'].includes(S.page)) go('inventory', {low: true});
  else if (!page && $('#overlay').hidden && !['item', 'movement', 'count'].includes(S.page)) go('dashboard');
};

async function checkUpdates(manual) {
  const r = await api.check_updates(manual);
  if (r.ok === false) { if (manual) await ok(r); return; }
  if (r.status === 'new') {
    toast(r.toast, '', 8000);
    const go = await dialog({title: r.title, body: r.message, buttons: [
      {label: t('upd_btn_later'), value: false, cancel: true},
      {label: r.can_install ? t('upd_btn_now') : t('upd_btn_page'), value: true, kind: 'primary'}]});
    if (!go) return;
    if (r.can_install) await runUpdate(r); else api.open_url(r.url);
  } else if (manual && r.message) await alertBox(r.title, r.message);
}

/** Download the new installer with a progress bar, then let the app close and the installer take over. */
async function runUpdate(r) {
  if (!(await ok(await api.update_start()))) { api.open_url(r.url); return; }
  let timer;
  const result = await dialog({
    title: t('upd_dl_title'),
    html: `<div class="body"><div id="updMsg">${esc(t('upd_dl_wait'))}</div><div class="progress"><i id="updBar"></i></div></div>`,
    buttons: [{label: t('btn_cancel'), value: 'cancel', cancel: true}],
    onOpen: (ov, close) => {
      timer = setInterval(async () => {
        const st = await api.update_status();
        const bar = $('#updBar'), msg = $('#updMsg');
        if (bar) bar.style.width = (st.percent || 0) + '%';
        if (msg && st.message) msg.textContent = st.message;
        if (st.finished) { clearInterval(timer); close(st.cancelled ? 'cancel' : st.error ? {error: st.error} : 'done'); }
      }, 400);
    }});
  clearInterval(timer);
  if (result === 'cancel') { await api.update_cancel(); return; }
  if (result && result.error) {
    if (await confirmBox(t('upd_title'), result.error, 'primary', t('upd_btn_page'))) api.open_url(r.url);
    return;
  }
  const inst = await api.update_install();
  if (!(await ok(inst))) return;
  toast(inst.message, 'ok', 30000);
}

async function bulkTranslate() {
  const p = await api.bulk_translate_prepare();
  if (!(await ok(p))) return;
  if (!p.count) { await alertBox(t('tr_title'), p.message); return; }
  if (!(await confirmBox(p.title, p.message))) return;
  await api.bulk_translate_start();
  const timer = setInterval(async () => {
    const s = await api.bulk_translate_status();
    if (s.message && !s.finished) toast(s.message, '', 1500);
    if (s.finished) {
      clearInterval(timer);
      if (s.error) await alertBox(s.title, s.error); else await alertBox(s.title, s.message);
    }
  }, 600);
}

async function exportExcel() {
  const r = await api.export_excel();
  if (r.cancelled) return;
  if (await ok(r)) toast(r.message, 'ok');
}
async function backupAll() {
  const r = await api.backup_all();
  if (r.cancelled) return;
  if (await ok(r)) { toast(r.message, 'ok'); await alertBox(r.title, r.detail); }
}

/* ------------------------------------------------------------------ move data / online sync */
async function askPassword(title, body, repeat) {
  const r = await dialog({title, html: `<div class="body"><p class="sub" style="margin:0 0 10px">${esc(body)}</p>
    <label class="fld">${esc(t('tx_pw_f1'))}<input class="in" type="password" name="p1" autocomplete="new-password" autofocus></label>
    ${repeat ? `<label class="fld" style="margin-top:8px">${esc(t('tx_pw_f2'))}<input class="in" type="password" name="p2" autocomplete="new-password"></label>` : ''}</div>`,
    buttons: [{label: t('btn_cancel'), value: false, cancel: true}, {label: t('ui_ok'), value: true, kind: 'primary', collect: true}]});
  if (!r || !r.value) return null;
  if (repeat && r.form.p1 !== r.form.p2) { await alertBox(title, t('tx_pw_mismatch')); return askPassword(title, body, repeat); }
  return r.form.p1;
}
async function txExport() {
  const pw = await askPassword(t('tx_pw_title'), t('tx_pw_hint'), true);
  if (pw === null) return;                       // cancelled; an empty password means "no encryption"
  const r = await api.transfer_export(pw);
  if (r.cancelled) return;
  if (await ok(r)) await alertBox(r.title, r.message);
}
async function txRestore() {
  let r = await api.restore_inspect();
  if (r.cancelled) return;
  let pw = null;
  const path = r.path;
  while (r.needs_password) {
    pw = await askPassword(r.title, r.message, false);
    if (!pw) return;
    r = await api.restore_inspect(path, pw);
    if (r.ok === false) {                        // wrong password: say so and ask again
      await ok(r);
      r = {needs_password: true, title: t('tx_restore_title'), message: t('tx_pw_ask')};
    }
  }
  if (!(await ok(r))) return;
  if (!(await confirmBox(r.title, r.message, 'danger', t('tx_btn_restore')))) return;
  const d = await api.restore_apply(r.path, pw);
  if (!(await ok(d))) return;
  B = d.bootstrap; applyShell(); go('dashboard');
  await alertBox(d.title, d.message);
}
async function restorePoint(name) {
  let r = await api.restore_point_apply(name, false);
  if (r.needs_confirm) {
    if (!(await confirmBox(r.title, r.message, 'danger', t('rp_btn')))) return;
    r = await api.restore_point_apply(name, true);
  }
  if (!(await ok(r))) return;
  B = r.bootstrap; applyShell(); go('dashboard');
  await alertBox(r.title, r.message);
}
async function backupRetry() {
  if (await ok(await api.backup_retry())) { toast(t('backup_retry_ok'), 'ok', 5000); go('dashboard'); }
}

/* ------------------------------------------------------------------ recovery screen (the database cannot be opened) */
RENDER.recovery = async (_, live) => {
  const r = await api.recovery_points();
  if (!live() || !(await ok(r))) return;
  const rows = r.rows.map((x, i) => `<tr><td style="white-space:nowrap"><b>${esc(x.when)}</b></td><td>${esc(x.kind_label)}</td>
    <td>${esc(t('rp_items', x.items))}</td><td><div class="clip" title="${esc(x.name)}">${esc(x.name)}</div></td>
    <td style="text-align:end">${btnHtml(t('rp_btn'), 'rec-restore', i ? '' : 'primary', '', `data-id="${esc(x.id)}"`)}</td></tr>`).join('');
  $('#content').innerHTML = head(t('rec_title'), t(B.recovery === 'missing' ? 'rec_missing' : 'rec_damaged')) + `
    <section class="status bad"><div class="glyph tone-red">${icon('info')}</div><div class="msg"><b>${esc(t('rec_calm'))}</b><small>${esc(t('rec_calm_sub'))}</small></div></section>
    <div class="card"><h3>${esc(t('rec_points'))}</h3><p class="sub" style="margin-bottom:10px">${esc(t(rows ? 'rec_points_sub' : 'rec_points_none'))}</p>
      ${rows ? `<div class="table-wrap" style="max-height:340px"><table><tbody>${rows}</tbody></table></div>` : ''}</div>
    <div class="card"><h3>${esc(t('rec_other'))}</h3><p class="sub" style="margin-bottom:10px">${esc(t('rec_other_sub'))}</p>
      <div class="actions">${btnHtml(t('rec_file'), 'tx-restore', '', 'down')}${btnHtml(t('rec_folder'), 'open-folder', '', 'map', 'data-key="root"')}${btnHtml(t('rec_empty'), 'rec-empty')}</div></div>`;
};
async function recover(fn, ...args) {
  let r = await api[fn](...args, false);
  if (r.needs_confirm) {
    if (!(await confirmBox(r.title, r.message, 'danger', t(fn === 'recovery_empty' ? 'rec_empty' : 'rp_btn')))) return;
    r = await api[fn](...args, true);
  }
  if (!(await ok(r))) return;
  B = r.bootstrap; applyShell(); go('dashboard');
  await alertBox(r.title, r.message);
}
async function openFolder(key) {
  const r = await api.open_folder(key);
  if (!(await ok(r))) return;
  if (r.message) toast(r.message, 'ok', 8000);
}
async function moveData() {
  const r = await api.data_move();
  if (r.cancelled) return;
  if (!(await ok(r))) return;
  await alertBox(r.title, r.message);
  api.quit();
}
async function txSync(fn) {
  let r = await api[fn]();
  if (r.cancelled) return;
  if (r.needs_confirm) {                                       // far fewer items than in the last copy: ask first
    B = r.bootstrap;
    if (!(await confirmBox(r.title, r.message, 'primary', t('sync_drop_ok')))) { if (S.page === 'settings') go('settings'); return; }
    r = await api.sync_now(true);
  }
  if (!(await ok(r))) return;
  if (r.bootstrap) { B = r.bootstrap; if (S.page === 'settings') go('settings'); }
  if (r.message) toast(r.message, 'ok', 5000);
}

/* ------------------------------------------------------------------ language / theme */
async function setLanguage(code) {
  if (code === B.lang) return;
  const b = await api.set_language(code);
  if (b.ok === false) return ok(b);
  B = b; applyShell(); go(S.page, S.page === 'item' && S.item.id ? {id: S.item.id} : {});
}
async function setCurrency(code) {
  let b = await api.set_currency(code);
  if (b.needs_confirm) {
    if (!(await confirmBox(b.title, b.message))) { go('settings'); return; }
    b = await api.set_currency(code, true);
  }
  if (!(await ok(b))) { go('settings'); return; }
  B = b; applyShell(); go('settings');
  toast(t('cur_set', code), 'ok');
}
async function setTheme(name) {
  B.theme = name;
  document.documentElement.dataset.theme = name;
  $('#themeBtn').innerHTML = icon(name === 'dark' ? 'sun' : 'moon');
  api.set_theme(name);
  if (S.page === 'settings') go('settings');
}

/* ------------------------------------------------------------------ click actions */
const ACT = {
  'new-item': () => go('item'),
  'go-inventory': () => go('inventory'),
  'go-scan': () => go('scan'),
  'go-movement': () => go('movement'),
  'notify-test': async () => { const r = await api.notify_test(); if (await ok(r)) toast(r.message, 'ok'); },
  'notify-closed-test': async () => { const r = await api.notify_closed_test(); if (await ok(r)) toast(r.message, 'ok'); },
  'low-stock': () => go('inventory', {low: true}),
  'edit': el => go('item', {id: +el.dataset.id}),
  'move': el => go('movement', {id: +el.dataset.id}),
  'menu': el => { const p = el.parentElement.querySelector('.pop'); p.hidden = !p.hidden; },
  'labels-all': async () => { await go('inventory'); printFromInventory(); },
  'labels': printFromInventory,
  'import-page': () => { IM.file = null; go('import'); }, 'import-choose': importChoose, 'import-apply': importApply,
  'import-sample': async () => { const r = await api.import_sample(); if (!r.cancelled && await ok(r)) toast(r.message, 'ok'); },
  'export': exportExcel, 'backup': () => txExport(),
  'tx-export': txExport, 'tx-restore': txRestore,
  'fb-send': el => sendFeedback(el.dataset.via), 'fb-copy': copyFeedback,
  'copy-text': el => copyText(el.dataset.text), 'open-link': async el => { const r = await api.open_link(el.dataset.key); if (await ok(r)) openUrl(r); },
  'open-folder': el => openFolder(el.dataset.key), 'move-data': moveData,
  'undo': el => undoEntry(+el.dataset.id), 'rp-restore': el => restorePoint(el.dataset.name),
  'backup-retry': backupRetry, 'rec-restore': el => recover('recovery_restore', el.dataset.id), 'rec-empty': () => recover('recovery_empty'),
  'sync-pick': () => txSync('sync_choose_folder'), 'sync-now': () => txSync('sync_now'), 'sync-off': () => txSync('sync_off'),
  'clear-search': () => { S.inv.search = ''; $('#fSearch').value = ''; loadInventory(); $('#fSearch').focus(); },
  'more-rows': () => { S.invLimit += 300; drawInventory(); },
  'edit-sel': async () => { const id = await selectedId(); if (id) go('item', {id}); },
  'move-sel': async () => { const id = await selectedId(); if (id) go('movement', {id}); },
  'archive-sel': async () => { const id = await selectedId(); if (id) archiveItem(id); },
  'delete-sel': () => deleteItems(S.checked.size ? [...S.checked] : S.selected ? [S.selected] : [], () => loadInventory()),
  'delete-one': () => deleteItems([S.item.id], () => go('inventory')),
  'check-all': el => { const shown = S.invRows.slice(0, S.invLimit); shown.forEach(r => el.checked ? S.checked.add(r.id) : S.checked.delete(r.id)); drawInventory(); },
  'translate': async () => {
    const r = await api.translate_name($('#f_name').value);
    if (await ok(r)) $('#f_name_ar').value = r.text;
  },
  'choose-photo': async () => {
    if (!B.desktop) return toast(t('ui_dev_only'));
    const r = await api.choose_photo();
    if (!(await ok(r)) || !r.path) return;
    S.item.photoNew = r.path; S.item.photoRemove = false; setPhoto(r.photo);
  },
  'remove-photo': () => { S.item.photoNew = null; S.item.photoRemove = true; setPhoto(''); },
  'save-item': () => saveItem(false), 'save-item-next': () => saveItem(true),
  'clear-item': () => go('item'),
  'print-one': async () => { if (!S.item.id) return alertBox(t('lbl_title_msg'), t('lbl_save_first')); printLabels([S.item.id]); },
  'count-open': el => countOpen(+el.dataset.id), 'count-finish': countFinish,
  'count-cancel': async () => { if (await confirmBox(t('ct_cancel'), t('ct_cancel_ask', CT.open.done), 'danger') && await ok(await api.count_cancel())) go('count'); },
  'count-mode': el => { CT.mode = el.dataset.v; go('count'); }, 'count-which': el => { CT.which = el.dataset.v; go('count'); },
  'count-camera': async () => { const r = await api.camera_scan('count:' + CT.mode); if (r.ok === false) await ok(r); },
  'count-image': async () => {
    if (!B.desktop) return toast(t('ui_dev_only'));
    const r = await api.scan_image('count:' + CT.mode);
    if (!r.cancelled && await ok(r)) countNow(r);
  },
  'report-key': el => { RP.key = el.dataset.v; go('report'); },
  'report-export': async () => { const r = await api.report_export(RP.from, RP.to); if (!r.cancelled && await ok(r)) toast(r.message, 'ok'); },
  'save-move': saveMove,
  'mv-mode': el => { S.mv.slip = el.dataset.v === 'many'; go('movement', S.mv.item ? {id: S.mv.item.id} : {}); },
  'slip-add': slipAdd, 'slip-edit': el => slipEdit(+el.dataset.i), 'slip-save': slipSave, 'slip-open': el => slipOpen(+el.dataset.id),
  'slip-del': el => { S.slip.lines.splice(+el.dataset.i, 1); drawSlip(); },
  'slip-clear': async () => { if (await confirmBox(t('sl_clear'), t('sl_clear_ask', S.slip.lines.length))) { S.slip.lines = []; drawSlip(); } },
  'scan-camera': async () => { const r = await api.camera_scan($('#scanMode').value, $('#scanQty').value); if (r.ok === false) await ok(r); $('#scanText')?.focus(); },
  'scan-image': async () => {
    if (!B.desktop) return toast(t('ui_dev_only'));
    const r = await api.scan_image($('#scanMode').value, $('#scanQty').value);
    if (!r.cancelled && await ok(r)) showScan(r);
  },
  'scan-move': () => S.scan.itemId && go('movement', {id: S.scan.itemId}),
  'scan-edit': () => S.scan.itemId && go('item', {id: S.scan.itemId}),
  'scan-print': () => S.scan.itemId && printLabels([S.scan.itemId]),
  'open-loc': el => go('inventory', {location: 'loc:' + el.dataset.code}),
  'map-pick': el => {
    if (Date.now() - (window.__mapDragged || 0) < 250) return;           // a drag in the 3D view is not a click
    MAP.sel = MAP.sel === el.dataset.code ? '' : el.dataset.code;
    MAP.reqSel++;
    $$('[data-act="map-pick"]').forEach(x => { x.classList.toggle('on', x.dataset.code === MAP.sel); x.setAttribute('aria-pressed', String(x.dataset.code === MAP.sel)); });
    mapDetail();
  },
  'map-refresh': () => go('locations'),
  'map-move': el => go('movement', {id: Number(el.dataset.id)}),
  'map-add': el => {
    const c = MAP.data.sections.flatMap(z => z.cells).find(x => x.code === el.dataset.code);
    if (c) { S.carry = {section: c.section, part: c.part}; go('item'); }
  },
  'map-edit': () => { MAP.edit = true; MAP.rows = null; go('locations'); }, 'layout-back': () => { MAP.edit = false; go('locations'); }, 'layout-save': layoutSave,
  'layout-add': () => { layoutRead(); MAP.rows.push({old: '', name: '', parts: '1-8', n: 0, items: ''}); drawLayout(); $$('.lay-name').at(-1).focus(); },
  'layout-del': el => { layoutRead(); MAP.rows.splice(+el.dataset.i, 1); drawLayout(); },
  'layout-up': el => { layoutRead(); const i = +el.dataset.i; MAP.rows.splice(i - 1, 0, ...MAP.rows.splice(i, 1)); drawLayout(); $$('.lay-name')[i - 1].focus(); },
  'map-view': el => { MAP.view = el.dataset.v; mapRender(); },
  'map-angle': el => { Object.assign(MAP, el.dataset.v === 'top' ? {rx: 0, rz: 0} : MAP_ROT); mapFit(); mapApplyAngle(); },
  'set-lang': el => setLanguage(el.dataset.v),
  'set-theme': el => setTheme(el.dataset.v),
  'bulk-translate': bulkTranslate,
  'check-updates': () => checkUpdates(true),
};

document.addEventListener('click', e => {
  if (!e.target.closest('.menu')) $$('.menu .pop').forEach(p => p.hidden = true);
  if (!e.target.closest('.combo')) closeCombo();
  const nav = e.target.closest('[data-page]');
  if (nav) return go(nav.dataset.page);
  const lang = e.target.closest('[data-lang]');
  if (lang) return setLanguage(lang.dataset.lang);
  const opt = e.target.closest('.combo .opt');
  if (opt) return pickMoveItem(opt.dataset.id, opt.dataset.label);
  const sortTh = e.target.closest('th[data-sort]');
  if (sortTh) { const c = sortTh.dataset.sort; S.inv.desc = S.inv.sort === c ? !S.inv.desc : false; S.inv.sort = c; return loadInventory(); }
  const chk = e.target.closest('[data-check]');
  if (chk) { const id = +chk.dataset.check; chk.checked ? S.checked.add(id) : S.checked.delete(id); return; }
  const act = e.target.closest('[data-act]');
  if (act && ACT[act.dataset.act]) {
    if (act.dataset.act === 'check-all') return ACT['check-all'](act);
    e.stopPropagation();
    return ACT[act.dataset.act](act);
  }
  const row = e.target.closest('#invWrap tbody tr');
  if (row) {
    S.selected = +row.dataset.id;
    $$('#invWrap tbody tr').forEach(r => r.classList.toggle('sel', +r.dataset.id === S.selected));
  }
});
document.addEventListener('dblclick', e => {
  const row = e.target.closest('#invWrap tbody tr');
  if (row && !e.target.closest('input')) go('item', {id: +row.dataset.id});
});

document.addEventListener('input', e => {
  const id = e.target.id;
  if (e.target.dataset.num) numHint(e.target);
  if (e.target.matches('.lay-row input')) layoutRead();
  else if (id === 'ctQuery') { CT.query = e.target.value; countRows(); }
  else if (id === 'fSearch') { S.inv.search = e.target.value; reloadInv(); }
  else if (id === 'mvItem') { if (S.mv.item && e.target.value !== S.mv.item.label) { S.mv.item = null; } searchItems(); }
});
document.addEventListener('change', e => {
  const id = e.target.id;
  if (e.target.dataset.im !== undefined) { importRefresh(); return; }
  if (id === 'fLoc') { S.inv.location = e.target.value; loadInventory(); }
  else if (id === 'fCond') { S.inv.condition = e.target.value; loadInventory(); }
  else if (id === 'fLow') { S.inv.low_only = e.target.checked; loadInventory(); }
  else if (id === 'fArch') { S.inv.archived = e.target.checked; loadInventory(); }
  else if (id === 'mvType') { if (S.mv.slip) S.slip.type = e.target.value; refreshMoveInfo(); }
  else if (id === 'mvDate') { (S.mv.slip ? S.slip : S.mv).date = pickedDay(); showDay(); if (S.mv.slip) drawSlip(); }
  else if (id === 'rpFrom' || id === 'rpTo') { RP.key = ''; RP[id === 'rpFrom' ? 'from' : 'to'] = e.target.value; go('report'); }
  else if (id === 'ctScope') CT.scope = e.target.value;
  else if (id === 'ctNote') CT.note = e.target.value;
  else if (e.target.dataset?.count) {
    const el = e.target, next = CT.next;
    CT.next = '';
    if (el.value === el.dataset.was) return;
    countSave(+el.dataset.count, el.value).then(saved => { if (!saved) { const box = $(`[data-count="${el.dataset.count}"]`); box?.focus(); box?.select(); } else if (next) $(`[data-count="${next}"]`)?.focus(); });
  }
  else if (id === 'rpAll') { RP.all = e.target.checked; drawReport(); }
  else if (id === 'slPartner') S.slip.partner = e.target.value;
  else if (id === 'slNote') S.slip.note = e.target.value;
  else if (id === 'mvOnly') { S.mv.onlyItem = e.target.checked; loadHistory(); }
  else if (id === 'curSel') setCurrency(e.target.value);
  else if (id === 'ntOpen') { B.notify.on = e.target.checked; api.set_notify(e.target.checked); }
  else if (id === 'ntClosed') setNotifyClosed(e.target);
  else if (id === 'autoUpd') { B.auto_update = e.target.checked; api.set_auto_update(e.target.checked); }
});
const reloadInv = debounce(() => loadInventory(), 200);

document.addEventListener('focusin', e => { if (e.target.id === 'mvItem') { if (S.mv.quiet) S.mv.quiet = false; else searchItems(); } else closeCombo(); });
document.addEventListener('focusin', e => {                  // numbers: typing replaces the default 0
  const el = e.target;
  if (el.tagName === 'INPUT' && el.closest('#content') && (el.inputMode === 'decimal' || el.id === 'mvQty')) el.select();
});
document.addEventListener('keydown', e => {
  const el = e.target;
  if (e.key === 'Enter' && !e.shiftKey && !e.altKey && S.page === 'item' && el.closest?.('.fields') && el.tagName !== 'BUTTON') {
    e.preventDefault();
    if (e.ctrlKey || e.metaKey) return saveItem(!S.item.id);
    const fields = $$('.fields input, .fields select').filter(x => !x.disabled && x.offsetParent !== null);
    const i = fields.indexOf(el);
    if (i >= 0 && i < fields.length - 1) { fields[i + 1].focus(); }
    else saveItem(!S.item.id);                                // Enter on the last field saves (and adds another when new)
    return;
  }
  if (e.key === 'Enter' && el.dataset?.count) {                // saved by its change event; go on with the next box
    e.preventDefault();
    const boxes = $$('[data-count]'), next = boxes[boxes.indexOf(el) + 1]?.dataset.count;
    CT.next = next || '';
    if (el.value === el.dataset.was) { if (next) $(`[data-count="${next}"]`).focus(); } else el.blur();
    return;
  }
  if (e.key === 'Enter' && S.page === 'movement' && ['mvQty', 'mvPrice', 'mvReason', 'mvType'].includes(el.id)) {
    e.preventDefault();
    return el.id === 'mvType' ? $('#mvQty').focus() : S.mv.slip ? slipAdd() : saveMove();
  }
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && S.page === 'item') { e.preventDefault(); return saveItem(!S.item.id); }
  if (e.target.id === 'mvItem') {
    const list = $('#mvList');
    if (e.key === 'Enter') {
      e.preventDefault();
      const first = $('.opt.hl', list) || $('.opt', list);
      if (first && !list.hidden) pickMoveItem(first.dataset.id, first.dataset.label);
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      const opts = $$('.opt', list); if (!opts.length) return;
      let i = opts.findIndex(o => o.classList.contains('hl'));
      opts.forEach(o => o.classList.remove('hl'));
      i = e.key === 'ArrowDown' ? (i + 1) % opts.length : (i - 1 + opts.length) % opts.length;
      opts[i].classList.add('hl'); opts[i].scrollIntoView({block: 'nearest'});
    } else if (e.key === 'Escape') closeCombo();
  }
  if (e.ctrlKey || e.metaKey) {
    const k = e.key.toLowerCase();
    if (k === 'n') { e.preventDefault(); go('item'); }
    else if (k === 'k') { e.preventDefault(); $('#searchInput').focus(); $('#searchInput').select(); }
    else if (k === 'f') { e.preventDefault(); go('inventory').then(() => $('#fSearch')?.focus()); }
    else if (k === 's' && S.page === 'item') { e.preventDefault(); saveItem(false); }
  }
});
document.addEventListener('submit', e => {
  if (e.target.id === 'scanForm') { e.preventDefault(); doScan($('#scanText').value); }
  else if (e.target.id === 'ctStart') { e.preventDefault(); api.count_start(CT.scope, CT.note).then(async r => { if (await ok(r)) go('count'); }); }
  else if (e.target.id === 'ctScan') { e.preventDefault(); countScan(); }
  else if (e.target.id === 'ctNumber') {
    e.preventDefault();
    countSave(CT.line.id, $('#ctQty').value).then(saved => { if (saved) { $('#ctNow').innerHTML = ''; $('#ctText').focus(); } else $('#ctQty')?.select(); });
  }
});

$('#searchForm').addEventListener('submit', e => {
  e.preventDefault();
  go('inventory', {search: $('#searchInput').value.trim()});
});
$('#burger').addEventListener('click', () => { S.compactManual = !$('#app').classList.contains('compact'); setCompact(); });
$('#themeBtn').addEventListener('click', () => setTheme(B.theme === 'dark' ? 'light' : 'dark'));
window.addEventListener('resize', debounce(setCompact, 90));

/* ------------------------------------------------------------------ start */
(async function start() {
  await whenReady();
  const b = await api.bootstrap();
  if (b.ok === false) { document.body.innerHTML = `<pre style="padding:20px">${esc(b.error)}</pre>`; return; }
  B = b;
  applyShell(); setCompact();
  await (B.start === 'low' ? go('inventory', {low: true}) : go('dashboard'));
  if (B.sync_problem) toast(B.sync_problem, 'bad', 15000, {label: t('tx_btn_sync_now'), fn: () => txSync('sync_now')});
  setTimeout(() => checkUpdates(false), 3000);
})();
})();
