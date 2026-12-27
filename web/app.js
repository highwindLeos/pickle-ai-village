/* 피클 AI 마을 — 프런트엔드 (외부 라이브러리 없이 자체 렌더링)
 * - 따뜻한 도트 RPG 마을 배경(Canvas 픽셀아트) + 낮/밤 테마
 * - 캐릭터 스킨(agent-village 아트, MIT) + 자체 민트 도트 피클 촌장
 * - 이미지 로딩 실패 시 픽셀 도트 폴백으로 안전하게 그린다 */
(function () {
  'use strict';

  // ------------------------------------------------------------ 유틸
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }
  function clone(o) { return JSON.parse(JSON.stringify(o === undefined ? null : o)); }
  function normalizeColor(c) { return /^#[0-9a-fA-F]{6}$/.test(c || '') ? c : '#6ee7b7'; }
  function hexToRgb(hex) {
    var c = normalizeColor(hex);
    return [parseInt(c.slice(1, 3), 16), parseInt(c.slice(3, 5), 16), parseInt(c.slice(5, 7), 16)];
  }
  function rgba(hex, a) { var p = hexToRgb(hex); return 'rgba(' + p[0] + ',' + p[1] + ',' + p[2] + ',' + a + ')'; }
  function hashStr(s) {
    var h = 2166136261;
    s = String(s || '');
    for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
    return (h >>> 0);
  }
  function hash2(a, b) { return (Math.imul(a + 17, 73856093) ^ Math.imul(b + 31, 19349663)) >>> 0; }
  function fmtTime(iso) {
    if (!iso) return '';
    var d = new Date(iso);
    if (isNaN(d.getTime())) return '';
    var h = d.getHours(), m = d.getMinutes();
    return (h < 10 ? '0' : '') + h + ':' + (m < 10 ? '0' : '') + m;
  }
  function timeAgo(iso) {
    if (!iso) return '';
    var s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (isNaN(s)) return '';
    if (s < 45) return '방금';
    if (s < 3600) return Math.floor(s / 60) + '분 전';
    if (s < 86400) return Math.floor(s / 3600) + '시간 전';
    return Math.floor(s / 86400) + '일 전';
  }
  function fmtDateTime(iso) {
    if (!iso) return '';
    var d = new Date(iso);
    if (isNaN(d.getTime())) return '';
    return (d.getMonth() + 1) + '/' + d.getDate() + ' ' + fmtTime(iso);
  }
  function darken(hex, f) {
    var c = normalizeColor(hex);
    var r = parseInt(c.slice(1, 3), 16), g = parseInt(c.slice(3, 5), 16), b = parseInt(c.slice(5, 7), 16);
    r = Math.floor(r * f); g = Math.floor(g * f); b = Math.floor(b * f);
    return 'rgb(' + r + ',' + g + ',' + b + ')';
  }
  function lighten(hex, f) {
    var c = normalizeColor(hex);
    var r = parseInt(c.slice(1, 3), 16), g = parseInt(c.slice(3, 5), 16), b = parseInt(c.slice(5, 7), 16);
    r = Math.min(255, Math.floor(r + (255 - r) * f)); g = Math.min(255, Math.floor(g + (255 - g) * f)); b = Math.min(255, Math.floor(b + (255 - b) * f));
    return 'rgb(' + r + ',' + g + ',' + b + ')';
  }
  function nowMs() {
    return (typeof performance !== 'undefined' && performance && performance.now) ? performance.now() : Date.now();
  }

  // ------------------------------------------------------------ 인라인 아이콘 (SVG)
  var ICON_PATHS = {
    working: '<path d="M4 5h16v10H4z"/><path d="M2 19h20"/>',
    needs: '<path d="M12 3.5 21.5 20H2.5z"/><path d="M12 9.5v4.5"/><path d="M12 17h.01"/>',
    idle: '<path d="M20.5 14.6A8.6 8.6 0 1 1 9.4 3.5a7 7 0 0 0 11.1 11.1Z"/>',
    mail: '<rect x="3" y="5.5" width="18" height="13" rx="2"/><path d="M3.5 7.5 12 13l8.5-5.5"/>',
    crown: '<path d="M3 8l4 4 5-7 5 7 4-4-2 11H5z"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h8"/>',
    open: '<path d="M14 4h6v6"/><path d="M20 4 11 13"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/>',
    check: '<path d="M4 12.5l5 5L20 6.5"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    edit: '<path d="M4 20l4-1L19 8l-3-3L5 16z"/><path d="M14 6l3 3"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    diag: '<path d="M3 12h4l2-5 3 10 2-5h7"/>',
    clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    chat: '<path d="M4 5h16v11H9.5L4 20z"/>',
    gear: '<circle cx="12" cy="12" r="3.2"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M18.5 5.5l-1.7 1.7M7.2 16.8l-1.7 1.7"/>',
    send: '<path d="M21 3 3 10.5l7 2.5 2.5 7z"/><path d="m10 13 5-5"/>',
    inbox: '<path d="M4 13l2.5-7h11L20 13v5H4z"/><path d="M4 13h5l1.5 2.5h3L15 13h5"/>',
    outbox: '<path d="M4 13l2.5-7h11L20 13v5H4z"/><path d="M4 13h5l1.5 2.5h3L15 13h5"/>',
    refresh: '<path d="M4 12a8 8 0 0 1 14-5.3L20 9"/><path d="M20 4v5h-5"/><path d="M20 12a8 8 0 0 1-14 5.3L4 15"/><path d="M4 20v-5h5"/>',
    chip: '<rect x="7" y="7" width="10" height="10" rx="2"/><path d="M9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4"/>',
    chart: '<path d="M4 19V11M10 19V5M16 19v-6"/><path d="M3 19.5h18"/>'
  };
  function ico(name) {
    return '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">' + (ICON_PATHS[name] || '') + '</svg>';
  }

  var STATUS_LABEL = { working: '일하는 중', needs_input: '확인 필요', idle: '쉬는 중' };
  var STATUS_IND = { working: ico('working'), needs_input: ico('needs'), idle: ico('idle') };
  var TASK_LABEL = {
    queued: ico('clock') + ' 대기', working: ico('working') + ' 진행 중', waiting_manual: ico('needs') + ' 입력 대기',
    done: ico('check') + ' 완료', failed: ico('x') + ' 실패', cancelled: ico('x') + ' 취소'
  };
  var ADAPTER_LABEL = {
    cli: 'CLI', openai_compat: 'OpenAI 호환 API', http_proxy: 'HTTP 프록시',
    manual_handoff: '수동 핸드오프', bridge: '우편함 편지'
  };
  var ADAPTER_SHORT = {
    cli: 'CLI', openai_compat: 'API', http_proxy: '프록시', manual_handoff: '수동', bridge: '우편함'
  };

  // ------------------------------------------------------------ 상태
  var state = {
    agents: [], tasks: [], messages: [], mailbox_events: [],
    bridge: null, bridge_last_sync: null, stats: { working: 0, needs_input: 0, idle: 0 },
    chief_id: null, version: 0,
    adapterTypes: [], presets: [], skins: [],
    selectedId: null, drawerOpen: false, drawerHash: null, drawerTab: 'chat',
    diag: {}, drafts: {}, taskSignatures: {}, historySignatures: {}, chatSignatures: {}, chat: {},
    chatSending: false, chatForceScroll: false,
    usage: {}, usageSig: {}, usageCardSig: {}, modelCardSig: {}, modelDraft: {},
    modal: null, sseOk: false, shutdownOpen: false, serverDown: false,
    theme: 'day', panelsHidden: false, orgOpen: false,
    letters: [], bossIds: {}, hasMail: false,
    seenTasks: {}, seenMsgs: {}, seenInit: false, _skinSig: ''
  };

  function api(path, opts) {
    opts = opts || {};
    var init = { method: opts.method || 'GET', headers: {} };
    if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    return fetch(path, init).then(function (res) {
      return res.text().then(function (txt) {
        var data = null;
        try { data = txt ? JSON.parse(txt) : null; } catch (e) { data = null; }
        if (!res.ok) {
          var detail = data && data.detail ? data.detail : data && data.error ? data.error : '';
          if (typeof detail !== 'string') detail = JSON.stringify(detail);
          throw new Error(detail || ('요청 실패 (' + res.status + ')'));
        }
        return data;
      });
    });
  }

  var toastTimer = null;
  function toast(msg, isError) {
    var el = $('#toast');
    el.textContent = msg;
    el.classList.toggle('error', !!isError);
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove('show'); }, 2800);
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(function () { return true; }, function () { return legacyCopy(text); });
    }
    return Promise.resolve(legacyCopy(text));
  }
  function legacyCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0'; ta.style.top = '0';
    document.body.appendChild(ta); ta.focus(); ta.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  }

  function findAgent(id) {
    for (var i = 0; i < state.agents.length; i++) if (state.agents[i].id === id) return state.agents[i];
    return null;
  }
  function findTask(id) {
    for (var i = 0; i < state.tasks.length; i++) if (state.tasks[i].id === id) return state.tasks[i];
    return null;
  }

  // ============================================================ 캐릭터 스킨 & 아트 로딩
  var SKIN_IDS_DEFAULT = ['pickle', 'naver_bird', 'naver_bird_boy', 'codex', 'codex_girl', 'gemini', 'gemini_girl', 'pickle_boy'];
  for (var _si = 1; _si <= 25; _si++) SKIN_IDS_DEFAULT.push('s_' + (_si < 10 ? '0' + _si : '' + _si));
  // 1차 남자아이 페어 스킨 (s_01·s_02·s_04~s_08)
  var SKIN_PAIR_IDS = [1, 2, 4, 5, 6, 7, 8];
  for (var _pbi = 0; _pbi < SKIN_PAIR_IDS.length; _pbi++) SKIN_IDS_DEFAULT.push('s_0' + SKIN_PAIR_IDS[_pbi] + '_boy');
  // 2·3차 남자아이 페어 스킨 (s_09~s_25)
  for (var _pbi2 = 9; _pbi2 <= 25; _pbi2++) SKIN_IDS_DEFAULT.push('s_' + (_pbi2 < 10 ? '0' : '') + _pbi2 + '_boy');
  var FRAMES_DEFAULT = ['idle', 'walkA', 'walkB', 'work', 'raise', 'sleep', 'cheer', 'oops', 'wave', 'phone', 'tea', 'portrait'];

  var art = {
    manifest: null,
    skins: {},
    order: SKIN_IDS_DEFAULT.slice(),
    frames: {},
    cache: {}
  };

  var ART_VERSION = '20261228-bgm1';
  var ART_QS = '?v=' + ART_VERSION;

  function loadArtManifest() {
    return fetch('/art/manifest.json' + ART_QS).then(function (res) { return res.json(); }).then(function (data) {
      if (!data || !data.skins) return;
      art.manifest = data;
      var order = [];
      data.skins.forEach(function (s) {
        art.skins[s.id] = s;
        art.frames[s.id] = s.frames || FRAMES_DEFAULT;
        order.push(s.id);
      });
      if (order.length) art.order = order;
      var ids = [];
      art.order.forEach(function (id) { if (id && ids.indexOf(id) < 0) ids.push(id); });
      if (ids.length) state.skins = ids;
      if (state.modal) renderSkinPicker($('#f-skin') ? $('#f-skin').value : '');
    }).catch(function () { /* 매니페스트가 없어도 기본 목록으로 동작 */ });
  }

  function isValidSkin(skin) {
    if (!skin) return false;
    if (skin === 'pickle' || skin === 'naver_bird' || skin === 'naver_bird_boy' || skin === 'codex' || skin === 'codex_girl' ||
        skin === 'gemini' || skin === 'gemini_girl' || skin === 'pickle_boy') return true;
    var sm = /^s_([0-9]{2})(_boy)?$/.exec(skin);
    if (!sm) return false;
    var sn = parseInt(sm[1], 10);
    if (sn < 1 || sn > 25) return false;
    // 남자아이 페어: 1차 s_01·s_02·s_04~s_08 + 2·3차 s_09~s_25 (s_03_boy 없음)
    if (sm[2]) return sn === 1 || sn === 2 || (sn >= 4 && sn <= 25);
    return true;
  }

  function skinInfo(skin) {
    var meta = art.skins[skin];
    if (meta) {
      var nm = meta.name || skin;
      return { id: skin, name: nm, short: nm.length > 8 ? nm.slice(0, 8) + '…' : nm, desc: meta.desc || '' };
    }
    if (skin === 'pickle') return { id: 'pickle', name: '피클 촌장 (민트 도트)', short: '피클', desc: '민트 ㅊ 휘장과 금빛 왕관' };
    if (skin === 'naver_bird') return { id: 'naver_bird', name: '네이버 버드 (소녀)', short: '네이버 버드', desc: '네이버 버드 전용 여자아이 캐릭터 (새 인형)' };
    if (skin === 'naver_bird_boy') return { id: 'naver_bird_boy', name: '네이버 버드 (소년)', short: '버드 소년', desc: '네이버 버드 전용 남자아이 캐릭터 (새 인형)' };
    if (skin === 'codex') return { id: 'codex', name: '코덱스 소년 (GPT 인형)', short: '코덱스', desc: '' };
    if (skin === 'codex_girl') return { id: 'codex_girl', name: '코덱스 (소녀)', short: '코덱스 소녀', desc: '코덱스 매듭 인형 여자아이 캐릭터' };
    if (skin === 'gemini') return { id: 'gemini', name: '제미나이 소년 (별 인형)', short: '제미나이', desc: '' };
    if (skin === 'gemini_girl') return { id: 'gemini_girl', name: '제미나이 (소녀)', short: '제미나이 소녀', desc: '제미나이 별 인형 여자아이 캐릭터' };
    if (skin === 'pickle_boy') return { id: 'pickle_boy', name: '피클 (소년)', short: '피클 소년', desc: '피클 인형 남자아이 캐릭터' };
    return { id: skin, name: '스킨 ' + skin, short: skin, desc: '' };
  }

  function autoSkinFor(agent) {
    if (!agent) return 's_03';
    var id = String(agent.id || '').toLowerCase();
    var nm = String(agent.name || '').toLowerCase();
    var role = String(agent.role || '').toLowerCase();
    if (id.indexOf('naver') >= 0 || nm.indexOf('버드') >= 0 || nm.indexOf('bird') >= 0) return 'naver_bird';
    if (agent.is_chief || id === 'pickle' || id === 'pickle-mayor' || id === 'mayor' || nm.indexOf('피클') >= 0) return 's_03';
    if (id.indexOf('claude') >= 0 || nm.indexOf('claude') >= 0 || nm.indexOf('클로드') >= 0) return 's_08';
    if (id.indexOf('codex') >= 0 || nm.indexOf('codex') >= 0 || nm.indexOf('코덱스') >= 0) return 'codex';
    if (id.indexOf('gemini') >= 0 || nm.indexOf('gemini') >= 0 || nm.indexOf('제미나이') >= 0) return 'gemini';
    if (id.indexOf('muse') >= 0 || nm.indexOf('뮤즈') >= 0 || nm.indexOf('muse') >= 0) return 's_15';
    if (id.indexOf('adot') >= 0 || nm.indexOf('에이닷') >= 0) return 's_01';
    if (id.indexOf('eumcube') >= 0 || nm.indexOf('이음') >= 0) return 's_14';
    if (id.indexOf('toktalk') >= 0 || nm.indexOf('톡톡') >= 0) return 's_10';
    if (id.indexOf('ollama') >= 0 || nm.indexOf('올라마') >= 0) return 's_20';
    if (role.indexOf('개발') >= 0 || role.indexOf('engineer') >= 0) return 's_07';
    if (role.indexOf('조사') >= 0 || role.indexOf('리서치') >= 0) return 's_23';
    if (role.indexOf('콘텐츠') >= 0 || role.indexOf('작가') >= 0) return 's_25';
    var n = 1 + (hashStr(agent.id || agent.name || 'x') % 25);
    return 's_' + (n < 10 ? '0' + n : '' + n);
  }

  function resolveSkin(agent) {
    if (!agent) return 's_03';
    var s = String(agent.skin || '').trim().toLowerCase();
    if (isValidSkin(s)) return s;
    return autoSkinFor(agent);
  }

  function getArtRec(skin, frame) {
    if (!skin || skin === 'pickle' || !frame) return null;
    var key = skin + '/' + frame;
    if (Object.prototype.hasOwnProperty.call(art.cache, key)) return art.cache[key];
    if (typeof Image === 'undefined') return null;
    var rec = { ok: false, err: false, img: new Image() };
    art.cache[key] = rec;
    try {
      rec.img.onload = function () { rec.ok = true; };
      rec.img.onerror = function () { rec.err = true; art.cache[key] = null; };
      rec.img.src = '/art/' + skin + '/' + frame + '.webp' + ART_QS;
    } catch (e) { art.cache[key] = null; return null; }
    return rec;
  }
  function artImage(skin, frame) {
    var rec = getArtRec(skin, frame);
    if (rec && rec.ok && rec.img) return rec.img;
    return null;
  }
  function getArtRecByName(name) {
    // 소품(web/art/props/*.webp)
    var key = 'props/' + name;
    if (Object.prototype.hasOwnProperty.call(art.cache, key)) return art.cache[key];
    if (typeof Image === 'undefined') return null;
    var rec = { ok: false, err: false, img: new Image() };
    art.cache[key] = rec;
    try {
      rec.img.onload = function () { rec.ok = true; };
      rec.img.onerror = function () { rec.err = true; art.cache[key] = null; };
      rec.img.src = '/art/props/' + name + '.webp';
    } catch (e) { art.cache[key] = null; return null; }
    return rec;
  }
  function propImage(name) {
    var rec = getArtRecByName(name);
    if (rec && rec.ok && rec.img) return rec.img;
    return null;
  }

  function preloadSkin(skin) {
    if (!skin || skin === 'pickle') return;
    var frames = art.frames[skin] || FRAMES_DEFAULT;
    frames.forEach(function (fr) {
      if (fr === 'portrait') return;
      getArtRec(skin, fr);
    });
  }
  function preloadActiveSkins() {
    state.agents.forEach(function (a) { preloadSkin(resolveSkin(a)); });
    ['tree', 'flowers', 'mailbox', 'mailboxFlag', 'letter', 'sign', 'crown', 'sparkle'].forEach(getArtRecByName);
  }

  // ------------------------------------------------------------ 초상화 (DOM <img> / 픽셀 canvas)
  function portraitHtml(agent, cls, w, h) {
    var skin = resolveSkin(agent);
    var cw = w || 68, ch = h || 84;
    if (skin === 'pickle') {
      return '<canvas class="' + cls + ' pix" width="' + cw + '" height="' + ch + '" data-pix="' + esc(agent.id) + '" aria-hidden="true"></canvas>';
    }
    return '<img class="' + cls + '" src="/art/' + esc(skin) + '/portrait.webp' + ART_QS + '" alt="" data-pix="' + esc(agent.id) + '" data-pw="' + cw + '" data-ph="' + ch + '">';
  }
  function hydratePortraits(root) {
    if (!root) return;
    $$('img[data-pix]', root).forEach(function (img) {
      if (img._pixBound) return;
      img._pixBound = true;
      img.addEventListener('error', function () {
        var id = img.getAttribute('data-pix');
        var agent = findAgent(id);
        var cv = document.createElement('canvas');
        cv.className = (img.className || '') + ' pix';
        cv.width = parseInt(img.getAttribute('data-pw') || '48', 10) || 48;
        cv.height = parseInt(img.getAttribute('data-ph') || '60', 10) || 60;
        cv.setAttribute('data-pix', id);
        cv.setAttribute('aria-hidden', 'true');
        if (img.parentNode) img.parentNode.replaceChild(cv, img);
        if (agent) paintPortrait(cv, agent);
        else paintPicklePortrait(cv);
      });
    });
    $$('canvas[data-pix]', root).forEach(function (cv) {
      var agent = findAgent(cv.getAttribute('data-pix'));
      if (agent) paintPortrait(cv, agent);
    });
  }
  function paintPortrait(cv, agent) {
    if (!cv || !cv.getContext) return;
    var c = cv.getContext('2d');
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.clearRect(0, 0, cv.width, cv.height);
    c.imageSmoothingEnabled = false;
    var spr = getPixelSprite(agent, false);
    drawSpriteCentered(c, spr, cv.width, cv.height);
  }
  function paintPicklePortrait(cv) {
    if (!cv || !cv.getContext) return;
    var c = cv.getContext('2d');
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.clearRect(0, 0, cv.width, cv.height);
    c.imageSmoothingEnabled = false;
    drawSpriteCentered(c, getPixelSprite(null, false), cv.width, cv.height);
  }
  function drawSpriteCentered(c, spr, w, h) {
    var fit = Math.min(w / 24, h / 30);
    if (fit <= 0) return;
    var scale = fit >= 2 ? Math.floor(fit) : fit;
    var dw = 24 * scale, dh = 30 * scale;
    c.drawImage(spr, Math.floor((w - dw) / 2), Math.floor((h - dh) / 2), dw, dh);
  }

  // ============================================================ 픽셀 도트 스프라이트 (쉐프 + 폴백)
  var SPR_W = 24, SPR_H = 30;

  var SPR_BASE = [

    '........................',
    '........................',
    '........................',
    '.......oooooooooo.......',
    '......ohhhhhhhhhho......',
    '......ohhhhhhhhhho......',
    '......ohhhhhhhhhho......',
    '......ohhhsssshhho......',
    '......ohssssssssho......',
    '......ohswesswesho......',
    '......ohreesseerho......',
    '......ohsssmmsssho......',
    '......ohssssssssho......',
    '.......osssssssso.......',
    '........occcccco........',
    '......obbbbbbbbbbo......',
    '.....obLbbbbbbbbBbo.....',
    '.....oBbbbbbbbbbbBo.....',
    '.....oBbbbbbbbbbbBo.....',
    '.....oBbbGggggGbbBo.....',
    '.....osBbbbbbbbbBso.....',
    '......oBBBBBBBBBBo......',
    '.......oppppppppo.......',
    '.......oppppppppo.......',
    '.......oPPPooPPPo.......',
    '.......oPPPooPPPo.......',
    '.......oooo..oooo.......',
    '........................',
    '........................',
    '........................'

  ];

  var SPR_EYES_IDLE = {
    9: '......ohssssssssho......',
    10: '......ohreesseerho......'
  };
  var SPR_GLASSES = {
    9: '......ohkeekkeekho......',
    10: '......ohkkkrrkkkho......'
  };
  var SPR_HATS = {
    crown: {
      0: '...........gg...........',
      1: '........g..gg..g........',
      2: '.......GggggggggG.......',
      3: '.......GgggjjgggG.......',
      4: '.......GGGGGGGGGG.......'
    },
    beret: {
      1: '.......oooooooo.........',
      2: '......obbbbbbbbo........',
      3: '.....obbbbbbbbbbo.......',
      4: '.....oBBbbbbbbBBo.......',
      5: '......oooooooooo........'
    },
    wizard: {
      0: '...........yy...........',
      1: '..........oBBo..........',
      2: '.........obyybo.........',
      3: '........obbyybbo........',
      4: '........obbbbbbo........',
      5: '.....oBBBBBBBBBBBBo.....',
      6: '......oooooooooooo......'
    },
    feather: {
      0: '.................W......',
      1: '................WW......',
      2: '.......ooooooooooW......',
      3: '......obbbbbbbbbbo......',
      4: '......oBBbbbbbbBBo......',
      5: '......oBBBBBBBBBBo......',
      6: '.......oooooooooo.......'
    },
    cap: {
      2: '.......oooooooooo.......',
      3: '......obbbbbbbbbbo......',
      4: '......obbbbbbbbbbo......',
      5: '.....oBBBBBBBBBBBBo.....',
      6: '......oooooooooooo......'
    }
  };
  var SPR_SCARF = {
    14: '........rrrrrrrr........',
    15: '......obbbbbbbbrro......',
    16: '.....obLbbbbbbbbrro.....'
  };
  var SPR_EMBLEM = ['.tt.', 'tttt', '.tt.', 't..t'];

  var SPR_ACCESSORY = {
    book: {
      ox: 15, oy: 18, pal: { '1': '#c9583c', '2': '#fff4dd' },
      rows: ['..oooo..', '.o1111o.', '.o1222o.', '.o1222o.', '.o1222o.', '.o1111o.', '..oooo..']
    },
    laptop: {
      ox: 14, oy: 18, pal: { '1': '#8ea3c2', '3': '#7ef0a8' },
      rows: ['ooooooooo', 'o1111111o', 'o1333331o', 'o1333331o', 'o1111111o', 'ooooooooo']
    },
    staff: {
      ox: 17, oy: 3, pal: { '1': '#b98a4a', '2': '#f472b6', '3': '#ffe066' },
      rows: ['..3..', '.323.', '33133', '.323.', '..3..', '..1..', '..2..', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..']
    },
    brush: {
      ox: 19, oy: 9, pal: { '1': '#c98a4a', '2': '#7a5230', '3': '#f472b6' },
      rows: ['.33.', '.33.', '.11.', '.11.', '.21.', '.21.', '.21.', '.21.', '.21.', '.21.']
    },
    palette: {
      ox: 15, oy: 19, pal: { '1': '#c98a4a', '2': '#fff4dd', '3': '#f472b6' },
      rows: ['.ooooo.', 'o12212o', 'o21121o', 'o12211o', '.ooooo.']
    },
    wing: {
      ox: 3, oy: 14, pal: { 'W': '#fff8e7', 'f': '#d9d2c0' },
      rows: ['..oo.', '.oWWo', '.oWWo', '.oWWo', '..oWo', '..oWo', '...oo']
    },
    clipboard: {
      ox: 15, oy: 17, pal: { '1': '#b07a44', '2': '#fff4dd' },
      rows: ['.ooooo.', 'o11111o', 'o12222o', 'o12222o', 'o12112o', 'o12222o', 'o12222o', 'o11111o', '.ooooo.']
    },
    wrench: {
      ox: 19, oy: 14, pal: { '1': '#9aa7b8' },
      rows: ['.1.1.', '.111.', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..', '..1..']
    },
    envelope: {
      ox: 13, oy: 18, pal: { '1': '#fff4dd' },
      rows: ['ooooooooo', 'o1111111o', 'o1o111o1o', 'o11ooo11o', 'o1111111o', 'ooooooooo']
    },
    bag: {
      ox: 16, oy: 19, pal: { '1': '#b8824c', '3': '#f6c344' },
      rows: ['..ooo..', '.o111o.', 'o11111o', 'o11311o', 'o11111o', '.o111o.', '..ooo..']
    },
    spark: {
      ox: 19, oy: 11, pal: { '1': '#c98a4a', '2': '#ffe066' },
      rows: ['..2..', '.222.', '22122', '.222.', '..2..', '..1..', '..1..', '..1..', '..1..', '..1..']
    }
  };

  var SPR_HAIR_COLORS = ['#6b4a2c', '#3d3348', '#8a5a3c', '#2f4a6b', '#7a3f5c', '#4a5a3a'];
  var pixelSpriteCache = {};

  function profileFor(agent) {
    var chiefSkin = !agent || !!agent.is_chief || resolveSkin(agent) === 'pickle';
    if (chiefSkin) {
      return {
        key: 'chief',
        pal: { b: '#34d399', B: '#0f8a66', L: '#7ff0c8', h: '#1d8a6a', p: '#2f6d58', P: '#1d4739', t: '#0b4f3c' },
        hat: 'crown', glasses: false, scarf: true, emblem: true, accessory: null
      };
    }
    var col = normalizeColor(agent.color);
    var adapter = agent.adapter_type || 'manual_handoff';
    var hair = SPR_HAIR_COLORS[hashStr(agent.id || agent.name || 'x') % SPR_HAIR_COLORS.length];
    var hat = 'cap';
    if (adapter === 'openai_compat') hat = 'wizard';
    else if (adapter === 'http_proxy') hat = 'beret';
    else if (adapter === 'manual_handoff') hat = 'cap';
    else if (adapter === 'bridge') hat = 'feather';
    else if (adapter === 'cli') hat = (hashStr(agent.id || 'c') % 2 === 0) ? 'cap' : 'beret';
    var accessory = 'bag';
    if (adapter === 'cli') accessory = 'laptop';
    else if (adapter === 'openai_compat') accessory = 'spark';
    else if (adapter === 'manual_handoff') accessory = 'clipboard';
    else if (adapter === 'http_proxy') accessory = 'wrench';
    else if (adapter === 'bridge') accessory = 'envelope';
    return {
      key: 'gen:' + col + ':' + adapter + ':' + hair,
      pal: { b: col, B: darken(col, 0.72), L: lighten(col, 0.3), h: hair, t: '#083c2e' },
      hat: hat, glasses: (hashStr(agent.id || 'g') % 5 === 0), scarf: false, emblem: false, accessory: accessory
    };
  }

  function bakePixelSprite(profile, eyesClosed) {
    var ck = profile.key + (eyesClosed ? ':idle' : '');
    if (pixelSpriteCache[ck]) return pixelSpriteCache[ck];
    var grid = [];
    var y, x, row;
    for (y = 0; y < SPR_H; y++) {
      row = SPR_BASE[y] || '';
      grid.push(row.split(''));
    }
    function overlay(rows) {
      for (var ry in rows) {
        if (!Object.prototype.hasOwnProperty.call(rows, ry)) continue;
        var r = parseInt(ry, 10);
        var s = rows[ry];
        if (r < 0 || r >= SPR_H) continue;
        for (var cx = 0; cx < s.length && cx < SPR_W; cx++) {
          var ch = s.charAt(cx);
          if (ch !== '.' && ch !== ' ') grid[r][cx] = ch;
        }
      }
    }
    function stamp(rows, ox, oy) {
      for (var r = 0; r < rows.length; r++) {
        var s = rows[r];
        for (var cx = 0; cx < s.length; cx++) {
          var ch = s.charAt(cx);
          if (ch === '.' || ch === ' ') continue;
          var gx = ox + cx, gy = oy + r;
          if (gx < 0 || gx >= SPR_W || gy < 0 || gy >= SPR_H) continue;
          grid[gy][gx] = ch;
        }
      }
    }
    if (profile.hat && SPR_HATS[profile.hat]) overlay(SPR_HATS[profile.hat]);
    if (profile.scarf) overlay(SPR_SCARF);
    if (eyesClosed) overlay(SPR_EYES_IDLE);
    if (profile.glasses) overlay(SPR_GLASSES);
    if (profile.emblem) stamp(SPR_EMBLEM, 10, 16);
    var accPal = {};
    if (profile.accessory && SPR_ACCESSORY[profile.accessory]) {
      var acc = SPR_ACCESSORY[profile.accessory];
      stamp(acc.rows, acc.ox, acc.oy);
      for (var k in acc.pal) if (Object.prototype.hasOwnProperty.call(acc.pal, k)) accPal[k] = acc.pal[k];
    }
    var fullPal = {
      o: '#2f241d', s: '#ffd7ad', S: '#eab48a', r: '#f2a48e',
      e: '#2b2118', w: '#ffffff', k: '#2a2a35', m: '#c76b5a',
      c: '#fff3d6', g: '#f6c344', G: '#c9911c', j: '#e2534b',
      p: '#6b5645', P: '#3f3229', y: '#ffe066', W: '#fff8e7', f: '#d9d2c0', R: '#e2534b'
    };
    var palKey;
    for (palKey in profile.pal) if (Object.prototype.hasOwnProperty.call(profile.pal, palKey)) fullPal[palKey] = profile.pal[palKey];
    for (palKey in accPal) if (Object.prototype.hasOwnProperty.call(accPal, palKey)) fullPal[palKey] = accPal[palKey];

    var cv = document.createElement('canvas');
    cv.width = SPR_W; cv.height = SPR_H;
    var c = cv.getContext('2d');
    for (y = 0; y < SPR_H; y++) {
      for (x = 0; x < SPR_W; x++) {
        var key = grid[y][x];
        var col = fullPal[key];
        if (!col) continue;
        c.fillStyle = col;
        c.fillRect(x, y, 1, 1);
      }
    }
    pixelSpriteCache[ck] = cv;
    return cv;
  }
  function getPixelSprite(agent, eyesClosed) {
    return bakePixelSprite(profileFor(agent), !!eyesClosed);
  }

  // ============================================================ 마을 캔버스 (동적 뷰포트/카메라)
  var LW = 480, LH = 320, SCALE = 2, TILE = 16;
  var canvas = $('#village');
  var ctx = canvas.getContext('2d');
  var scenery = null;
  var grassTile = null;
  var SCENERY_SCALE = 2;  // view.dpr * zoom 에 맞춰 2~4배로 재베이크
  var cloudShadow = null;
  var glowCanvas = null;
  var shadowCanvas = null;
  var ringGreen = null, ringRed = null, ringGold = null;
  var sprites = new Map();
  var tagEls = new Map();
  var chiefPos = { x: 240, y: 150 };
  // 주민 드래그 배치(마우스·터치 공통 포인터) 상태
  var homeOverrides = {};
  var drag = { pending: false, active: false, id: null, origin: '', pointerId: null,
    startCX: 0, startCY: 0, grabDX: 0, grabDY: 0, tx: 0, ty: 0, sp: null, tagEl: null,
    origBaseX: 0, origBaseY: 0, origHomeX: null, origHomeY: null };
  var DRAG_THRESHOLD = 6;
  var suppressTagClick = false;

  function clampWorldX(x) { return Math.max(0, Math.min(LW, x)); }
  function clampWorldY(y) { return Math.max(0, Math.min(LH, y)); }
  function hasHomeCoords(a) {
    return !!(a && typeof a.home_x === 'number' && typeof a.home_y === 'number' && isFinite(a.home_x) && isFinite(a.home_y));
  }
  // 자동 배치 기본 좌표(촌장은 광장 중앙, 나머지는 sort_order 순 슬롯)
  function autoBaseFor(a, slotIndex) {
    if (a.is_chief) return { x: chiefPos.x, y: chiefPos.y, radius: 4 };
    if (typeof slotIndex !== 'number') {
      var inVillage = state.agents.filter(function (x) { return x.in_village; }).slice().sort(function (p, q) {
        if (!!q.is_chief !== !!p.is_chief) return q.is_chief ? 1 : -1;
        return (p.sort_order || 0) - (q.sort_order || 0);
      });
      slotIndex = 0;
      for (var i = 0; i < inVillage.length; i++) {
        if (inVillage[i].is_chief) continue;
        if (inVillage[i].id === a.id) break;
        slotIndex++;
      }
    }
    var slot = slots[slotIndex % slots.length];
    return { x: slot[0], y: slot[1], radius: 9 };
  }
  // 캐릭터 아트(높이 208px) → 논리 px 배율: 기존 0.1 대비 약 1.7배, 촌장은 약 1.95배
  var CHAR_UNIT = 0.17;
  var MAYOR_UNIT = 0.195;
  var PX_SCALE = 1.15;        // 픽셀 도트 폴백(24×30) 확대 배율 → 약 27.6×34.5
  var PX_SCALE_CHIEF = 1.3;    // 촌장 픽셀 도트 폴백 → 약 31×39

  // 동적 뷰포트 상태 (ResizeObserver + window.devicePixelRatio)
  var view = {
    w: 0, h: 0, dpr: 1, zoom: 2, camX: LW / 2, camY: LH / 2,
    visW: LW, visH: LH, visX0: 0, visY0: 0, visX1: LW, visY1: LH,
    mobile: false, ready: false, _lastMobile: null
  };
  var MOBILE_MAX = 768;
  var resizeTimer = null;
  // 캐릭터가 커진 만큼 말풍선·이름표가 서로 겹치지 않도록 가로 48·세로 62 논리 px 간격의 엇갈림 배치
  var slots = [
    [192, 192], [288, 192],
    [144, 254], [336, 254], [240, 254], [96, 254], [384, 254],
    [48, 126], [144, 126], [336, 126], [432, 126],
    [96, 308], [192, 308], [288, 308], [384, 308],
    [12, 190], [468, 190], [48, 254], [432, 254]
  ];
  var windowLights = [];
  var smokeSources = [];
  var lampLights = [];
  var pondGlints = [[382, 262], [402, 258], [420, 268], [394, 276], [432, 274], [372, 270], [412, 282], [442, 264]];

  var TREES = [
    [22, 60], [66, 48], [112, 42], [154, 36],
    [326, 36], [368, 42], [414, 48], [458, 60],
    [12, 106], [10, 160], [14, 214], [12, 268],
    [468, 106], [470, 160], [468, 214],
    [20, 320]
  ];
  var PROPS = {
    flowers: [[44, 316], [68, 318], [92, 316], [170, 134], [312, 134], [358, 288], [368, 304],
      [30, 138], [110, 138], [366, 138], [452, 138], [214, 246], [266, 246], [352, 130], [368, 182], [470, 280]],
    signs: [[258, 242], [52, 162]],
    mailboxes: [{ x: 308, y: 118, h: 27 }, { x: 176, y: 118, h: 21 }]
  };

  function mulberry32(a) {
    return function () {
      a |= 0; a = a + 0x6D2B79F5 | 0;
      var t = Math.imul(a ^ a >>> 15, 1 | a);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }
  function px(c, x, y, w, h, col) { if (col) c.fillStyle = col; c.fillRect(x, y, w, h); }
  function fillPixelEllipse(c, cx, cy, rx, ry, col) {
    c.fillStyle = col;
    var ryI = Math.max(1, Math.round(ry));
    for (var dy = -ryI; dy <= ryI; dy++) {
      var t = dy / ry;
      var k = 1 - t * t;
      if (k < 0) continue;
      var dx = rx * Math.sqrt(k);
      var x0 = Math.round(cx - dx), x1 = Math.round(cx + dx);
      if (x1 > x0) c.fillRect(x0, Math.round(cy) + dy, x1 - x0, 1);
    }
  }
  function fillPixelRoundRect(c, x, y, w, h, col) {
    c.fillStyle = col;
    c.fillRect(x + 2, y, w - 4, h);
    c.fillRect(x, y + 2, w, h - 4);
    c.fillRect(x + 1, y + 1, w - 2, h - 2);
  }

  // ------------------------------------------------------------ 뷰포트 · 카메라 (PC/모바일 동적 UI)
  function isMobileLayout() {
    var winW = view.w;
    try { if (window.innerWidth) winW = window.innerWidth; } catch (e) { /* 무시 */ }
    return winW <= MOBILE_MAX;
  }

  function worldToScreenX(wx) { return (wx - view.camX) * view.zoom + view.w / 2; }
  function worldToScreenY(wy) { return (wy - view.camY) * view.zoom + view.h / 2; }
  function screenToWorldX(sx) { return (sx - view.w / 2) / view.zoom + view.camX; }
  function screenToWorldY(sy) { return (sy - view.h / 2) / view.zoom + view.camY; }

  function clampCamera() {
    var visW = view.w / view.zoom, visH = view.h / view.zoom;
    var padX = view.mobile ? 14 : 36, padY = view.mobile ? 14 : 22;
    var x0 = visW / 2 - padX, x1 = LW + padX - visW / 2;
    view.camX = (x0 > x1) ? LW / 2 : Math.max(x0, Math.min(x1, view.camX));
    var y0 = visH / 2 - padY, y1 = LH + padY - visH / 2;
    view.camY = (y0 > y1) ? LH / 2 : Math.max(y0, Math.min(y1, view.camY));
    view.visW = visW; view.visH = visH;
    view.visX0 = view.camX - visW / 2; view.visX1 = view.camX + visW / 2;
    view.visY0 = view.camY - visH / 2; view.visY1 = view.camY + visH / 2;
  }

  function computeCamera() {
    var mobile = isMobileLayout();
    view.mobile = mobile;
    if (mobile) {
      // 모바일: 광장(중심 240,182)이 화면 폭 약 250 논리 px 로 크게 들어오도록 자동 줌
      view.zoom = Math.max(1.15, Math.min(2.4, view.w / 250));
    } else {
      // PC: 마을 전체(480×320)가 잘리지 않게 핏. 와이드 화면은 높이 기준으로 꽉 채우고 좌우를 숲으로 연장
      view.zoom = Math.min(view.h / (LH + 6), view.w / LW);
    }
    if (!isFinite(view.zoom) || view.zoom <= 0) view.zoom = mobile ? 1.5 : 2;
    var layoutChanged = view._lastMobile !== null && view._lastMobile !== mobile;
    if (!view.ready || layoutChanged) {
      view.camX = mobile ? 240 : LW / 2;
      view.camY = mobile ? 182 : LH / 2;
      view.zoom0 = view.zoom;
    }
    clampCamera();
  }

  function ensureSceneryScale() {
    var desired = Math.max(2, Math.min(4, Math.ceil((view.dpr || 1) * (view.zoom || 1))));
    if (!scenery || desired !== SCENERY_SCALE) {
      SCENERY_SCALE = desired;
      buildScenery();
      buildGrassTile();
    }
  }

  function resizeCanvas() {
    var rect = null;
    try { rect = canvas.getBoundingClientRect ? canvas.getBoundingClientRect() : null; } catch (e) { rect = null; }
    var winW = 960, winH = 640;
    try { winW = window.innerWidth || winW; winH = window.innerHeight || winH; } catch (e) { /* 무시 */ }
    var cw = Math.max(120, Math.round((rect && rect.width) || winW));
    var ch = Math.max(120, Math.round((rect && rect.height) || winH));
    var dpr = 1;
    try { dpr = Math.min(3, Math.max(1, window.devicePixelRatio || 1)); } catch (e) { dpr = 1; }
    view.w = cw; view.h = ch; view.dpr = dpr;
    var pxW = Math.max(1, Math.round(cw * dpr));
    var pxH = Math.max(1, Math.round(ch * dpr));
    if (canvas.width !== pxW) canvas.width = pxW;
    if (canvas.height !== pxH) canvas.height = pxH;
    computeCamera();
    ensureSceneryScale();
    var layoutChanged = view._lastMobile !== null && view._lastMobile !== view.mobile;
    view.ready = true;
    view._lastMobile = view.mobile;
    updatePlaceTags();
    if (layoutChanged) applyPanelsDefault();
  }

  function onViewportChange() {
    if (resizeTimer) return;
    resizeTimer = setTimeout(function () { resizeTimer = null; resizeCanvas(); }, 30);
  }

  function updatePlaceTags() {
    var tags = [];
    try { tags = document.querySelectorAll ? document.querySelectorAll('.place-tag') : []; } catch (e) { tags = []; }
    for (var i = 0; i < tags.length; i++) {
      var el = tags[i];
      var wx = parseFloat(el.getAttribute ? el.getAttribute('data-wx') : NaN);
      var wy = parseFloat(el.getAttribute ? el.getAttribute('data-wy') : NaN);
      if (isNaN(wx) || isNaN(wy)) continue;
      var sx = worldToScreenX(wx), sy = worldToScreenY(wy);
      el.style.left = sx.toFixed(1) + 'px';
      el.style.top = sy.toFixed(1) + 'px';
      el.style.display = (sx < -70 || sx > view.w + 70 || sy < -30 || sy > view.h + 30) ? 'none' : '';
    }
  }

  function buildGrassTile() {
    var S = SCENERY_SCALE || 2;
    var gw = TILE * 4, gh = TILE * 4; // 64×64 논리 px 반복 타일 (마을 밖 연장 잔디)
    grassTile = document.createElement('canvas');
    grassTile.width = gw * S; grassTile.height = gh * S;
    var c = grassTile.getContext('2d');
    c.setTransform(S, 0, 0, S, 0, 0);
    c.imageSmoothingEnabled = false;
    var turf = ['#86c967', '#8bcf6c', '#8fd473', '#82c463'];
    for (var ty = 0; ty < 4; ty++) {
      for (var tx = 0; tx < 4; tx++) {
        var th = hash2(tx + 91, ty + 57);
        c.fillStyle = turf[th % 4];
        c.fillRect(tx * TILE, ty * TILE, TILE, TILE);
      }
    }
    for (var i = 0; i < 16; i++) {
      var hh = hash2(i * 7 + 3, i * 13 + 11);
      var gx = hh % (gw - 4), gy = (hh >>> 8) % (gh - 5);
      c.fillStyle = (hh % 2 === 0) ? '#6db45a' : '#a3dd86';
      c.fillRect(gx, gy, 1, 3); c.fillRect(gx + 2, gy + 1, 1, 2);
    }
  }

  function drawExtendedGrass(c, x0, y0, x1, y1) {
    if (!grassTile) return;
    var gw = TILE * 4, gh = TILE * 4;
    var sx = Math.floor(x0 / gw) * gw, sy = Math.floor(y0 / gh) * gh;
    for (var yy = sy; yy < y1; yy += gh) {
      for (var xx = sx; xx < x1; xx += gw) c.drawImage(grassTile, xx, yy, gw, gh);
    }
  }

  function buildScenery() {
    windowLights = [];
    smokeSources = [];
    lampLights = [];
    scenery = document.createElement('canvas');
    scenery.width = LW * SCENERY_SCALE; scenery.height = LH * SCENERY_SCALE;
    var c = scenery.getContext('2d');
    c.setTransform(SCENERY_SCALE, 0, 0, SCENERY_SCALE, 0, 0);
    c.imageSmoothingEnabled = false;
    var rng = mulberry32(20261225);

    // ---------- 잔디 (다층 타일 + 결 + 들꽃 + 네잎클로버)
    c.fillStyle = '#8bcf6c';
    c.fillRect(0, 0, LW, LH);
    var turf = ['#86c967', '#8bcf6c', '#8fd473', '#82c463'];
    for (var ty = 0; ty < LH / TILE; ty++) {
      for (var tx = 0; tx < LW / TILE; tx++) {
        var th = hash2(tx, ty);
        c.fillStyle = turf[th % 4];
        c.fillRect(tx * TILE, ty * TILE, TILE, TILE);
      }
    }
    // 잔디 결
    for (var i = 0; i < 320; i++) {
      var gx = Math.floor(rng() * (LW - 4)) + 1, gy = Math.floor(rng() * (LH - 6)) + 2;
      c.fillStyle = rng() > 0.5 ? '#6db45a' : '#a3dd86';
      c.fillRect(gx, gy, 1, 3); c.fillRect(gx + 2, gy + 1, 1, 2);
    }
    // 잎 클러스터(어두운 풀숲)
    for (var b = 0; b < 26; b++) {
      var bx = Math.floor(rng() * (LW - 20)) + 6, by = Math.floor(rng() * (LH - 16)) + 8;
      c.fillStyle = '#79bf62';
      c.fillRect(bx, by, 4, 2); c.fillRect(bx + 3, by + 2, 3, 2); c.fillRect(bx + 1, by - 2, 2, 2);
    }
    // 작은 들꽃
    var flowerCols = ['#ffffff', '#ffe066', '#ffb3d1', '#cdb8ff', '#ffd8a8'];
    for (var f = 0; f < 54; f++) {
      var fx = Math.floor(rng() * (LW - 6)) + 3, fy = Math.floor(rng() * (LH - 8)) + 4;
      c.fillStyle = '#4f9445';
      c.fillRect(fx + 1, fy + 2, 1, 2);
      c.fillStyle = flowerCols[Math.floor(rng() * flowerCols.length)];
      c.fillRect(fx, fy, 2, 2);
    }
    // 네잎클로버 포인트
    var clovers = [[26, 88], [112, 166], [300, 44], [442, 178], [74, 232], [356, 236], [186, 302], [298, 310]];
    for (var cl = 0; cl < clovers.length; cl++) {
      var cx0 = clovers[cl][0], cy0 = clovers[cl][1];
      c.fillStyle = '#3f8f4a';
      c.fillRect(cx0, cy0, 2, 2); c.fillRect(cx0 + 2, cy0, 2, 2); c.fillRect(cx0, cy0 + 2, 2, 2); c.fillRect(cx0 + 2, cy0 + 2, 2, 2);
      c.fillStyle = '#66b26a';
      c.fillRect(cx0 + 1, cy0 + 1, 1, 1); c.fillRect(cx0 + 2, cy0 + 1, 1, 1);
      c.fillStyle = '#356f3d';
      c.fillRect(cx0 + 2, cy0 + 4, 1, 3);
    }

    // ---------- 흙길
    drawDirtRect(c, 12, 142, 456, 14);
    drawDirtRect(c, 232, 112, 16, 36);
    drawDirtRect(c, 232, 220, 16, 96);
    drawDirtRect(c, 248, 257, 112, 13);

    // ---------- 민트 돌바닥 원형 광장
    drawPlaza(c, 240, 172, 124, 66);
    // 광장 밖 작은 디딤돌
    var stones = [[150, 240], [176, 246], [240, 240], [304, 246], [330, 240], [120, 140], [360, 140]];
    for (var s = 0; s < stones.length; s++) {
      fillPixelEllipse(c, stones[s][0], stones[s][1], 6, 2.5, '#cdb98d');
      fillPixelEllipse(c, stones[s][0], stones[s][1] - 1, 5, 2, '#efe0b8');
    }

    // ---------- 연못
    drawPond(c);

    // ---------- 건물들
    drawPostOffice(c);
    drawLeftHouse(c);
    drawRightHouse(c);

    // ---------- 소품(픽셀): 게시판 · 벤치 · 울타리 · 가로등 · 덤불 · 돌
    drawNoticeBoard(c);
    drawBench(c, 372, 236);
    drawFence(c, 40, 292, 62);
    drawFence(c, 376, 304, 76);
    drawLamp(c, 200, 142);
    drawLamp(c, 280, 142);
    drawLamp(c, 158, 226);
    drawLamp(c, 330, 224);
    var bushes = [[22, 168], [462, 172], [126, 76], [346, 74], [196, 302], [298, 300], [452, 300]];
    for (var bu = 0; bu < bushes.length; bu++) drawBush(c, bushes[bu][0], bushes[bu][1], bu);
    var rocks = [[348, 254], [452, 286], [118, 162], [26, 134], [134, 300]];
    for (var rk = 0; rk < rocks.length; rk++) drawRock(c, rocks[rk][0], rocks[rk][1]);
    // 정원 튤립(픽셀)
    var tulips = ['#ff8fb1', '#ffd166', '#ffffff', '#c4b5fd', '#ff9f6e'];
    for (var tu = 0; tu < 16; tu++) {
      var tx2 = 44 + tu * 4, ty2 = 311 - (tu % 2) * 3;
      px(c, tx2, ty2, 1, 5, '#4f9445');
      px(c, tx2 - 1, ty2 - 3, 3, 3, tulips[tu % tulips.length]);
      px(c, tx2, ty2 - 4, 1, 1, tulips[tu % tulips.length]);
    }
  }

  function drawDirtRect(c, x, y, w, h) {
    c.fillStyle = '#e6cf9f'; c.fillRect(x, y, w, h);
    c.fillStyle = '#d2b57d'; c.fillRect(x, y, w, 1);
    c.fillStyle = '#c4a366'; c.fillRect(x, y + h - 1, w, 1);
    for (var i = 0; i < (w * h) / 70; i++) {
      var hh = hash2(x + i * 7, y + i * 13);
      var sx = x + (hh % Math.max(1, w - 2)), sy = y + 2 + ((hh >>> 8) % Math.max(1, h - 3));
      c.fillStyle = (hh % 3 === 0) ? '#d3b884' : ((hh % 3 === 1) ? '#f2e2bd' : '#c9aa72');
      c.fillRect(sx, sy, 2, 1);
    }
  }

  function drawPlaza(c, cx, cy, rx, ry) {
    fillPixelEllipse(c, cx, cy, rx, ry, '#4aa482');
    fillPixelEllipse(c, cx, cy, rx - 3, ry - 3, '#a9dcc1');
    fillPixelEllipse(c, cx, cy, rx - 6, ry - 6, '#bfe6cf');
    fillPixelEllipse(c, cx, cy, 92, 46, '#d6f1e1');
    fillPixelEllipse(c, cx, cy, 86, 42, '#bfe6cf');
    fillPixelEllipse(c, cx, cy, 32, 16, '#8ed8b5');
    fillPixelEllipse(c, cx, cy, 25, 12, '#d6f1e1');
    // 중앙 ㅊ 모티프(민트 잎 엠블럼)
    fillPixelRoundRect(c, cx - 9, cy - 6, 18, 3, '#2fbf8a');
    px(c, cx - 2, cy - 9, 4, 4, '#2fbf8a');
    fillPixelRoundRect(c, cx - 3, cy - 3, 6, 3, '#2fbf8a');
    px(c, cx - 7, cy, 3, 5, '#2fbf8a'); px(c, cx + 4, cy, 3, 5, '#2fbf8a');
    // 조약돌 이음매(벽돌 결)
    var rng = mulberry32(77);
    for (var yy = cy - 54; yy <= cy + 54; yy += 9) {
      var ty = (yy - cy) / 60;
      var k = 1 - ty * ty; if (k < 0) continue;
      var dx = 112 * Math.sqrt(k) - 6;
      if (dx < 10) continue;
      var off = ((yy - cy) / 9) % 2 === 0 ? 0 : 7;
      c.fillStyle = '#a5d8bd';
      for (var xx = cx - dx + off; xx < cx + dx - 6; xx += 14) {
        c.fillRect(Math.round(xx), yy, 6, 1);
        if ((Math.round(xx) - cx) % 28 === 0) c.fillRect(Math.round(xx) + 5, yy, 1, 5);
      }
    }
    for (var m = 0; m < 36; m++) {
      var ang = rng() * Math.PI * 2, rr = Math.sqrt(rng()) * 0.86;
      var mx = cx + Math.cos(ang) * rx * rr, my = cy + Math.sin(ang) * ry * rr;
      c.fillStyle = rng() > 0.5 ? '#a9dcc1' : '#d9f3e6';
      c.fillRect(Math.round(mx), Math.round(my), 4, 2);
    }
    // 가장자리 하이라이트
    fillPixelEllipse(c, cx, cy - 60, 92, 3, 'rgba(255,255,255,0.28)');
  }

  function drawPond(c) {
    fillPixelEllipse(c, 408, 268, 58, 32, '#c9a86c');
    fillPixelEllipse(c, 408, 268, 55, 29, '#e0c48f');
    fillPixelEllipse(c, 408, 268, 51, 26, '#6cc0e6');
    fillPixelEllipse(c, 408, 271, 42, 19, '#58b1dc');
    fillPixelEllipse(c, 402, 256, 24, 5, 'rgba(255,255,255,0.32)');
    fillPixelEllipse(c, 424, 264, 7, 4, '#3f9a57');
    px(c, 421, 262, 2, 2, '#7fd48a'); px(c, 423, 261, 3, 2, '#ff9fc0');
    fillPixelEllipse(c, 382, 277, 6, 3.5, '#4aa862');
    px(c, 379, 275, 2, 2, '#7fd48a');
    // 갈대
    px(c, 358, 252, 1, 13, '#4a7f3f'); px(c, 357, 250, 3, 4, '#7a5230');
    px(c, 362, 255, 1, 11, '#4a7f3f'); px(c, 361, 253, 3, 4, '#7a5230');
    px(c, 455, 272, 1, 12, '#4a7f3f'); px(c, 454, 270, 3, 4, '#7a5230');
    // 나무다리(작은 부두)
    px(c, 350, 257, 2, 17, '#6b4a2a'); px(c, 370, 257, 2, 17, '#6b4a2a');
    px(c, 350, 264, 24, 9, '#b07a44');
    px(c, 350, 264, 24, 1, '#7a5230'); px(c, 350, 272, 24, 1, '#7a5230');
    for (var p = 0; p < 5; p++) px(c, 353 + p * 5, 265, 1, 7, '#8a5a33');
    px(c, 350, 259, 24, 2, '#8a5a33');
  }

  function drawWindow(c, winX, wy, shutterCol) {
    px(c, winX - 2, wy - 2, 20, 20, '#5a3c20');
    px(c, winX, wy, 16, 16, '#ffe08a');
    px(c, winX, wy, 16, 4, '#fff2c4');
    px(c, winX + 7, wy, 2, 16, '#7a5230');
    px(c, winX, wy + 7, 16, 2, '#7a5230');
    if (shutterCol) {
      px(c, winX - 6, wy - 2, 4, 20, shutterCol);
      px(c, winX + 18, wy - 2, 4, 20, shutterCol);
      px(c, winX - 6, wy + 6, 4, 1, 'rgba(0,0,0,0.25)');
      px(c, winX + 18, wy + 6, 4, 1, 'rgba(0,0,0,0.25)');
    }
    // 화분 걸이
    px(c, winX - 3, wy + 18, 22, 5, '#8a5a33');
    px(c, winX - 3, wy + 18, 22, 1, '#a87144');
    var fc = ['#ff8fb1', '#ffd166', '#ffffff'];
    for (var i = 0; i < 4; i++) {
      px(c, winX - 1 + i * 5, wy + 15, 3, 3, fc[i % 3]);
      px(c, winX + i * 5, wy + 17, 1, 2, '#4f9445');
      px(c, winX + 1 + i * 5, wy + 17, 1, 2, '#4f9445');
    }
    windowLights.push({ x: winX, y: wy, w: 16, h: 16 });
  }

  function drawGableHouse(c, opt) {
    var x = opt.x, y = opt.y, w = opt.w, h = opt.h, peakY = opt.peakY;
    var cx = x + w / 2;
    fillPixelEllipse(c, cx, y + h + 3, w / 2 + 8, 6, 'rgba(30,50,25,0.22)');
    // 벽
    px(c, x, y, w, h, opt.wall);
    px(c, x + w - 8, y, 8, h, opt.wallShade);
    px(c, x, y + h - 6, w, 6, '#cfbd9c');
    px(c, x, y, w, 2, '#5a3c20'); px(c, x, y + h - 2, w, 2, '#5a3c20');
    px(c, x, y, 2, h, '#5a3c20'); px(c, x + w - 2, y, 2, h, '#5a3c20');
    // 목재 기둥(반목조)
    px(c, x + 2, y, 3, h - 6, '#7a5230');
    px(c, x + w - 5, y, 3, h - 6, '#7a5230');
    px(c, cx - 2, y, 3, h - 6, '#7a5230');
    px(c, x, y + h - 30, w, 2, '#7a5230');
    // 지붕(계단식 삼각형 + 기와 줄)
    var eaveHalf = w / 2 + 8;
    for (var yy = peakY; yy < y + 2; yy++) {
      var f = (yy - peakY) / (y + 2 - peakY);
      var hw = 3 + f * eaveHalf;
      var rowCol = ((yy - peakY) % 6 < 2) ? opt.roofDark : opt.roof;
      c.fillStyle = rowCol;
      c.fillRect(Math.round(cx - hw), yy, Math.round(hw * 2), 1);
      c.fillStyle = opt.roofLight;
      c.fillRect(Math.round(cx - hw), yy, 2, 1);
      c.fillStyle = opt.roofLine;
      c.fillRect(Math.round(cx - hw), yy, 1, 1);
      c.fillRect(Math.round(cx + hw) - 1, yy, 1, 1);
    }
    // 처마
    px(c, x - 9, y + 1, w + 18, 4, opt.roofDark);
    px(c, x - 9, y + 5, w + 18, 1, opt.roofLine);
    px(c, x - 9, y + 1, w + 18, 1, opt.roofLight);
    // 굴뚝
    var chx = opt.chimneyX, chty = opt.chimneyY;
    px(c, chx - 1, chty - 3, 14, 4, '#7a3423');
    px(c, chx, chty, 12, 24, '#b35c44');
    px(c, chx, chty, 12, 2, '#8a3f2c');
    for (var mr = chty + 4; mr < chty + 24; mr += 4) px(c, chx, mr, 12, 1, '#8a3f2c');
    px(c, chx + 5, chty + 2, 1, 2, '#8a3f2c'); px(c, chx + 2, chty + 6, 1, 2, '#8a3f2c');
    px(c, chx + 8, chty + 6, 1, 2, '#8a3f2c'); px(c, chx + 5, chty + 10, 1, 2, '#8a3f2c');
    smokeSources.push({ x: chx + 6, y: chty - 4, rate: 0.7 });
    // 문
    var dx = opt.doorX, dw = 16, dh = 24;
    px(c, dx - 1, y + h - dh - 1, dw + 2, dh + 1, '#5a3c20');
    px(c, dx, y + h - dh, dw, dh, '#a3683a');
    px(c, dx, y + h - dh, dw, 2, '#c98757');
    px(c, dx + 5, y + h - dh + 2, 1, dh - 2, '#7a4c26');
    px(c, dx + 10, y + h - dh + 2, 1, dh - 2, '#7a4c26');
    px(c, dx + 11, y + h - 12, 2, 2, '#f6c344');
    px(c, dx - 3, y + h, dw + 6, 3, '#d8c7a4');
    // 창문
    for (var wi = 0; wi < opt.wins.length; wi++) drawWindow(c, opt.wins[wi], y + 8, opt.shutter);
  }

  function drawLeftHouse(c) {
    drawGableHouse(c, {
      x: 34, y: 94, w: 70, h: 38, peakY: 58,
      wall: '#fdf1d8', wallShade: '#ecd9b6',
      roof: '#e07856', roofDark: '#c25d3d', roofLight: '#f59f80', roofLine: '#8a3c26',
      doorX: 61, wins: [40, 82], shutter: '#e8a37e', chimneyX: 86, chimneyY: 60
    });
    // 문 앞 화분
    px(c, 80, 124, 6, 6, '#b3593c'); px(c, 81, 120, 4, 4, '#4f9445'); px(c, 82, 118, 2, 2, '#ff8fb1');
  }
  function drawRightHouse(c) {
    drawGableHouse(c, {
      x: 376, y: 94, w: 70, h: 38, peakY: 58,
      wall: '#eef3f7', wallShade: '#d5e0ea',
      roof: '#5b8def', roofDark: '#3f6fd0', roofLight: '#96b9ff', roofLine: '#274a94',
      doorX: 403, wins: [380, 424], shutter: '#7fa8f0', chimneyX: 388, chimneyY: 60
    });
    // 작업장 간판(망치)
    px(c, 419, 86, 22, 11, '#5a3c20');
    px(c, 421, 88, 18, 7, '#e6c58f');
    px(c, 429, 89, 2, 6, '#7a5230'); px(c, 425, 89, 8, 3, '#4b5563');
    // 작업대 자재
    px(c, 360, 122, 12, 5, '#b07a44'); px(c, 360, 122, 12, 1, '#d29b60'); px(c, 364, 118, 5, 4, '#8a5a33');
    px(c, 364, 127, 2, 5, '#6b4a2a'); px(c, 368, 127, 2, 5, '#6b4a2a');
  }

  function drawPostOffice(c) {
    // 그림자
    fillPixelEllipse(c, 240, 118, 66, 9, 'rgba(30,50,25,0.22)');
    // 벽
    px(c, 184, 60, 112, 54, '#fff4dd');
    px(c, 284, 60, 12, 54, '#efdcb8');
    px(c, 184, 108, 112, 6, '#cdbb9a');
    px(c, 184, 60, 112, 2, '#5a3c20'); px(c, 184, 112, 112, 2, '#5a3c20');
    px(c, 184, 60, 2, 54, '#5a3c20'); px(c, 294, 60, 2, 54, '#5a3c20');
    // 목재 기둥
    px(c, 186, 60, 3, 48, '#7a5230'); px(c, 223, 60, 3, 48, '#7a5230');
    px(c, 254, 60, 3, 48, '#7a5230'); px(c, 291, 60, 3, 48, '#7a5230');
    px(c, 184, 104, 112, 3, '#7a5230');
    // 문(아치)
    px(c, 227, 83, 26, 31, '#5a3c20');
    px(c, 229, 86, 22, 28, '#a3683a');
    px(c, 229, 86, 22, 3, '#c98757');
    px(c, 230, 84, 4, 3, '#5a3c20'); px(c, 242, 84, 4, 3, '#5a3c20'); px(c, 240-3, 85, 8, 2, '#a3683a');
    px(c, 239, 89, 2, 25, '#7a4c26');
    px(c, 234, 100, 1, 14, '#7a4c26'); px(c, 246, 100, 1, 14, '#7a4c26');
    px(c, 245, 100, 2, 2, '#f6c344'); px(c, 233, 100, 2, 2, '#f6c344');
    // 계단
    px(c, 222, 114, 36, 4, '#d8c7a4'); px(c, 222, 114, 36, 1, '#efe0c0');
    px(c, 218, 118, 44, 3, '#c9b48e'); px(c, 218, 120, 44, 1, '#a98f66');
    // 둥근 창
    fillPixelEllipse(c, 240, 74, 9, 9, '#5a3c20');
    fillPixelEllipse(c, 240, 74, 7, 7, '#ffe08a');
    fillPixelEllipse(c, 240, 74, 5, 5, '#fff2c4');
    px(c, 239, 68, 2, 12, '#7a5230'); px(c, 233, 73, 14, 2, '#7a5230');
    windowLights.push({ round: true, x: 240, y: 74, r: 6 });
    // 좌우 창문
    drawWindow(c, 196, 78, '#2f9e78');
    drawWindow(c, 262, 78, '#2f9e78');
    // 간판
    px(c, 205, 61, 70, 12, '#5a3c20');
    px(c, 207, 63, 66, 8, '#8a5a33');
    px(c, 207, 63, 66, 1, '#b07a44');
    // 봉투 아이콘
    px(c, 212, 65, 11, 6, '#fff4dd');
    px(c, 213, 66, 2, 1, '#b07a44'); px(c, 214, 67, 2, 1, '#b07a44'); px(c, 216, 68, 3, 1, '#b07a44');
    px(c, 219, 67, 2, 1, '#b07a44'); px(c, 221, 66, 1, 1, '#b07a44');
    px(c, 228, 65, 18, 2, '#fff4dd'); px(c, 250, 65, 18, 2, '#fff4dd');
    px(c, 228, 68, 26, 1, '#e6cfa6');
    // 지붕(민트)
    var peakY = 28, bottomY = 64, cx = 240;
    for (var yy = peakY; yy <= bottomY; yy++) {
      var f = (yy - peakY) / (bottomY - peakY);
      var hw = 5 + f * 63;
      c.fillStyle = ((yy - peakY) % 6 < 2) ? '#1f9c70' : '#2fbf8a';
      c.fillRect(Math.round(cx - hw), yy, Math.round(hw * 2), 1);
      c.fillStyle = '#6fe0b6'; c.fillRect(Math.round(cx - hw), yy, 2, 1);
      c.fillStyle = '#17855f'; c.fillRect(Math.round(cx + hw) - 2, yy, 2, 1);
      c.fillStyle = '#0f5a43'; c.fillRect(Math.round(cx - hw), yy, 1, 1); c.fillRect(Math.round(cx + hw) - 1, yy, 1, 1);
    }
    px(c, 168, 63, 144, 4, '#1f9c70');
    px(c, 168, 63, 144, 1, '#5ed9aa');
    px(c, 170, 67, 140, 2, '#0f5a43');
    // 탑(시계)
    px(c, 225, 17, 30, 20, '#5a3c20');
    px(c, 227, 19, 26, 16, '#fff4dd');
    for (var cy2 = 6; cy2 <= 19; cy2++) {
      var f2 = (cy2 - 6) / 13;
      var hw2 = 2 + f2 * 16;
      c.fillStyle = ((cy2 - 6) % 5 < 2) ? '#1f9c70' : '#2fbf8a';
      c.fillRect(Math.round(240 - hw2), cy2, Math.round(hw2 * 2), 1);
      c.fillStyle = '#0f5a43'; c.fillRect(Math.round(240 - hw2), cy2, 1, 1); c.fillRect(Math.round(240 + hw2) - 1, cy2, 1, 1);
    }
    px(c, 223, 19, 34, 2, '#1f9c70');
    // 시계
    fillPixelEllipse(c, 240, 27, 7, 7, '#5a3c20');
    fillPixelEllipse(c, 240, 27, 5.5, 5.5, '#d6f8ea');
    fillPixelEllipse(c, 240, 27, 4.5, 4.5, '#34d399');
    px(c, 239, 23, 2, 5, '#0b4f3c'); px(c, 239, 26, 4, 2, '#0b4f3c');
    // 깃발 기둥 + 페넌트
    px(c, 171, 58, 2, 30, '#5a3c20');
    px(c, 173, 60, 12, 8, '#2fbf8a');
    px(c, 173, 68, 8, 2, '#1f9c70');
    px(c, 176, 62, 2, 4, '#eafff5'); px(c, 178, 62, 3, 2, '#eafff5');
    // 굴뚝
    px(c, 281, 19, 18, 4, '#7a3423');
    px(c, 282, 22, 14, 28, '#b35c44');
    px(c, 282, 22, 14, 2, '#8a3f2c');
    for (var mr = 26; mr < 50; mr += 4) px(c, 282, mr, 14, 1, '#8a3f2c');
    px(c, 288, 24, 1, 2, '#8a3f2c'); px(c, 285, 28, 1, 2, '#8a3f2c'); px(c, 291, 28, 1, 2, '#8a3f2c');
    px(c, 288, 32, 1, 2, '#8a3f2c'); px(c, 285, 36, 1, 2, '#8a3f2c');
    smokeSources.push({ x: 289, y: 15, rate: 1 });
    // 문 옆 랜턴
    px(c, 221, 86, 4, 6, '#5a3c20'); px(c, 222, 87, 2, 4, '#ffd980');
    px(c, 255, 86, 4, 6, '#5a3c20'); px(c, 256, 87, 2, 4, '#ffd980');
  }

  function drawNoticeBoard(c) {
    px(c, 100, 204, 3, 12, '#7a5230'); px(c, 118, 204, 3, 12, '#7a5230');
    px(c, 88, 176, 36, 22, '#5a3c20');
    px(c, 90, 178, 32, 18, '#b07a44');
    px(c, 90, 178, 32, 1, '#d29b60');
    px(c, 86, 172, 40, 5, '#d97757'); px(c, 86, 176, 40, 1, '#8a3c26');
    px(c, 93, 181, 8, 11, '#fff4dd'); px(c, 94, 183, 6, 1, '#8a7a62'); px(c, 94, 185, 5, 1, '#8a7a62'); px(c, 94, 188, 6, 1, '#8a7a62');
    px(c, 103, 180, 9, 12, '#ffe9b8'); px(c, 104, 182, 7, 1, '#8a7a62'); px(c, 104, 185, 6, 1, '#8a7a62'); px(c, 104, 188, 7, 1, '#8a7a62');
    px(c, 114, 182, 7, 9, '#cfe8ff'); px(c, 115, 184, 5, 1, '#6f7a8a'); px(c, 115, 187, 4, 1, '#6f7a8a');
    px(c, 96, 179, 2, 2, '#e2534b'); px(c, 106, 178, 2, 2, '#3f6fb5'); px(c, 116, 180, 2, 2, '#e2534b');
  }

  function drawFence(c, x, y, len) {
    px(c, x, y + 3, len, 2, '#c9a36a'); px(c, x, y + 8, len, 2, '#c9a36a');
    px(c, x, y + 4, len, 1, '#a8814c'); px(c, x, y + 9, len, 1, '#a8814c');
    for (var i = 0; i + 3 <= len; i += 10) {
      px(c, x + i, y, 3, 14, '#b58b52');
      px(c, x + i, y, 3, 1, '#8a6238');
      px(c, x + i, y + 13, 3, 1, '#8a6238');
    }
  }

  function drawLamp(c, x, y) {
    fillPixelEllipse(c, x, y + 1, 7, 2, 'rgba(20,30,15,0.22)');
    px(c, x - 3, y - 4, 7, 5, '#4a4038'); px(c, x - 2, y - 4, 5, 1, '#6b5f52');
    px(c, x - 1, y - 25, 2, 22, '#5b4636'); px(c, x - 1, y - 25, 1, 22, '#7a6552');
    px(c, x - 5, y - 32, 10, 3, '#3f3327');
    px(c, x - 4, y - 29, 8, 7, '#ffe8a8');
    px(c, x - 4, y - 29, 8, 2, '#fff6d0');
    px(c, x - 5, y - 29, 1, 7, '#3f3327'); px(c, x + 4, y - 29, 1, 7, '#3f3327');
    px(c, x - 5, y - 23, 10, 2, '#3f3327');
    px(c, x - 1, y - 25, 2, 2, '#3f3327');
    lampLights.push({ x: x, y: y - 26 });
  }

  function drawBush(c, x, y, seed) {
    fillPixelEllipse(c, x, y - 5, 11, 8, '#4a9552');
    fillPixelEllipse(c, x - 2, y - 8, 7, 5, '#63b266');
    fillPixelEllipse(c, x + 3, y - 7, 5, 4, '#74c477');
    px(c, x - 3, y - 5, 2, 2, (seed % 2 === 0) ? '#ff8fb1' : '#ffe066');
    px(c, x + 2, y - 3, 2, 2, (seed % 2 === 0) ? '#ffe066' : '#ff8fb1');
    px(c, x + 4, y - 7, 1, 2, '#3a7a42');
  }
  function drawRock(c, x, y) {
    fillPixelEllipse(c, x, y - 2, 6, 3, 'rgba(20,30,15,0.18)');
    fillPixelEllipse(c, x, y - 3, 5, 3.5, '#9aa3a8');
    fillPixelEllipse(c, x - 1, y - 5, 3, 2, '#c2c9cc');
    px(c, x + 2, y - 2, 2, 1, '#7c858a');
  }
  function drawBench(c, x, y) {
    fillPixelEllipse(c, x + 16, y + 8, 20, 3, 'rgba(20,30,15,0.2)');
    px(c, x, y - 4, 32, 3, '#b07a44'); px(c, x, y, 32, 2, '#8a5a33');
    px(c, x, y + 3, 32, 1, '#5a3c20'); px(c, x, y - 6, 32, 2, '#8a5a33');
    px(c, x + 1, y + 4, 2, 6, '#6b4a2a'); px(c, x + 29, y + 4, 2, 6, '#6b4a2a');
    px(c, x - 1, y - 7, 2, 10, '#6b4a2a'); px(c, x + 31, y - 7, 2, 10, '#6b4a2a');
  }

  function bakeGlow() {
    var g = document.createElement('canvas');
    g.width = 64; g.height = 64;
    var c = g.getContext('2d');
    for (var y = 0; y < 64; y++) {
      for (var x = 0; x < 64; x++) {
        var dx = (x - 31.5) / 32, dy = (y - 31.5) / 32;
        var d = Math.sqrt(dx * dx + dy * dy);
        if (d >= 1) continue;
        var a = Math.pow(1 - d, 2.2) * 0.85;
        if (a < 0.015) continue;
        c.fillStyle = 'rgba(255,206,112,' + a.toFixed(3) + ')';
        c.fillRect(x, y, 1, 1);
      }
    }
    glowCanvas = g;
  }
  function bakeCloudShadow() {
    var cv = document.createElement('canvas');
    cv.width = 96; cv.height = 44;
    var c = cv.getContext('2d');
    var blobs = [[48, 24, 30, 13], [30, 25, 16, 9], [68, 21, 18, 9], [54, 16, 14, 7]];
    for (var y = 0; y < 44; y++) {
      for (var x = 0; x < 96; x++) {
        var best = 0;
        for (var i = 0; i < blobs.length; i++) {
          var bx = blobs[i][0], by = blobs[i][1], brx = blobs[i][2], bry = blobs[i][3];
          var d = ((x - bx) / brx) * ((x - bx) / brx) + ((y - by) / bry) * ((y - by) / bry);
          if (d < 1) best = Math.max(best, 0.25 + (1 - d) * 0.45);
        }
        if (best <= 0.02) continue;
        c.fillStyle = 'rgba(26, 42, 28, ' + Math.min(0.6, best).toFixed(2) + ')';
        c.fillRect(x, y, 1, 1);
      }
    }
    cloudShadow = cv;
  }
  function bakeShadow() {
    var cv = document.createElement('canvas');
    cv.width = 34; cv.height = 12;
    var c = cv.getContext('2d');
    fillPixelEllipse(c, 17, 6, 14, 4.2, 'rgba(20,30,20,0.32)');
    shadowCanvas = cv;
  }
  function bakeRing(rx, ry, col) {
    var cv = document.createElement('canvas');
    cv.width = rx * 2 + 2; cv.height = ry * 2 + 2;
    var c = cv.getContext('2d');
    var p = hexToRgb(col);
    var cx = rx + 1, cy = ry + 1;
    for (var dy = -ry - 1; dy <= ry + 1; dy++) {
      for (var dx = -rx - 1; dx <= rx + 1; dx++) {
        var d = Math.sqrt((dx / rx) * (dx / rx) + (dy / ry) * (dy / ry));
        if (d < 0.72 || d > 1.04) continue;
        var a = 1 - Math.abs(d - 0.88) / 0.16;
        if (a < 0) a = 0; if (a > 1) a = 1;
        if (a * 0.85 < 0.02) continue;
        c.fillStyle = 'rgba(' + p[0] + ',' + p[1] + ',' + p[2] + ',' + (a * 0.85).toFixed(3) + ')';
        c.fillRect(dx + cx, dy + cy, 1, 1);
      }
    }
    return cv;
  }
  function buildArt() {
    ensureSceneryScale();
    bakeGlow();
    bakeCloudShadow();
    bakeShadow();
    ringGreen = bakeRing(17, 6, '#2fa859');
    ringRed = bakeRing(17, 6, '#d8483e');
    ringGold = bakeRing(17, 6, '#f6c344');
  }

  // ------------------------------------------------------------ 주민 스프라이트 상태
  function ensureSprites() {
    var inVillage = state.agents.filter(function (a) { return a.in_village; })
      .slice().sort(function (a, b) {
        if (!!b.is_chief !== !!a.is_chief) return b.is_chief ? 1 : -1;
        return (a.sort_order || 0) - (b.sort_order || 0);
      });
    var slotPtr = 0;
    inVillage.forEach(function (a) {
      var sp = sprites.get(a.id);
      if (!sp) {
        sp = {
          x: 0, y: 0, baseX: 0, baseY: 0, vx: 0, vy: 0,
          phase: Math.random() * 10, seed: sprites.size + 1, radius: 8, init: false,
          stepPhase: 0, pauseTimer: 1 + Math.random() * 2, paused: false,
          cheerUntil: 0, oopsUntil: 0, waveUntil: 0, teaUntil: 0, curH: 34, curW: 16, tagAnchorY: undefined
        };
        sprites.set(a.id, sp);
      }
      sp.agent = a;
      sp.skin = resolveSkin(a);
      // 자동 슬롯은 home 좌표 유무와 무관하게 항상 같은 순번(slotPtr)을 유지한다(초기화 시 제자리로 돌아오게)
      var auto = autoBaseFor(a, slotPtr);
      if (!a.is_chief) slotPtr++;
      sp.radius = auto.radius;
      var draggedNow = drag.active && drag.id === a.id;
      if (!draggedNow) {
        // 드래그·저장 중에는 서버 응답(SSE)이 위치를 되돌리지 않도록 보호한다(homeOverrides 적용분 사용)
        var useHome = hasHomeCoords(a);
        sp.baseX = useHome ? clampWorldX(a.home_x) : auto.x;
        sp.baseY = useHome ? clampWorldY(a.home_y) : auto.y;
      }
      if (!sp.init) { sp.x = sp.baseX; sp.y = sp.baseY; sp.init = true; }
    });
    var alive = {};
    inVillage.forEach(function (a) { alive[a.id] = true; });
    Array.from(sprites.keys()).forEach(function (id) { if (!alive[id]) sprites.delete(id); });
  }

  function cheerSprite(id, now, dur) { var sp = sprites.get(id); if (sp) sp.cheerUntil = now + (dur || 2400); }
  function oopsSprite(id, now, dur) { var sp = sprites.get(id); if (sp) sp.oopsUntil = now + (dur || 2400); }
  function waveSprite(id, now, dur) { var sp = sprites.get(id); if (sp && now > sp.waveUntil) sp.waveUntil = now + (dur || 1400); }

  function launchLetter(fromId, toId, now, kind) {
    if (!fromId || !toId || fromId === toId) return;
    var a = sprites.get(fromId), b = sprites.get(toId);
    if (!b || !b.agent || !b.agent.in_village) return;
    if (!a || !a.agent) return;
    state.letters.push({ from: fromId, to: toId, t0: now, dur: 2000, kind: kind || 'task', arrived: false });
    if (state.letters.length > 14) state.letters.shift();
  }
  function launchLetterForTask(t, now) {
    var fromId = t.from_agent_id || state.chief_id;
    var toId = t.to_agent_id;
    if (!fromId) fromId = state.chief_id;
    launchLetter(fromId, toId, now, 'task');
  }

  // ------------------------------------------------------------ 상태별 프레임
  function frameForSprite(sp, t, now) {
    var agent = sp.agent;
    if (sp.oopsUntil && now < sp.oopsUntil) return 'oops';
    if (sp.cheerUntil && now < sp.cheerUntil) return (Math.floor((sp.cheerUntil - now) / 280) % 2 === 0) ? 'cheer' : 'wave';
    if (sp.waveUntil && now < sp.waveUntil) return 'wave';
    var st = agent.status;
    if (st === 'working') return sp.paused ? 'work' : (Math.floor(sp.stepPhase) % 2 < 1 ? 'walkA' : 'walkB');
    if (st === 'needs_input') return 'raise';
    if (sp.teaUntil && now < sp.teaUntil) return 'tea';
    return state.theme === 'night' ? 'sleep' : 'idle';
  }

  // ------------------------------------------------------------ 그리기 헬퍼
  function drawRing(c, img, x, y, alpha) {
    if (!img) return;
    c.globalAlpha = Math.max(0, Math.min(1, alpha));
    c.drawImage(img, Math.round(x - img.width / 2), Math.round(y - img.height / 2));
    c.globalAlpha = 1;
  }
  function drawSparkleAt(c, x, y, size, alpha) {
    x = Math.round(x); y = Math.round(y);
    var img = propImage('sparkle');
    if (img) {
      c.globalAlpha = Math.max(0, Math.min(1, alpha));
      c.imageSmoothingEnabled = true;
      c.drawImage(img, x - size / 2, y - size / 2, size, size);
      c.imageSmoothingEnabled = false;
      c.globalAlpha = 1;
    } else {
      c.fillStyle = 'rgba(255,244,180,' + alpha.toFixed(2) + ')';
      c.fillRect(x - size / 2, y, size, 2);
      c.fillRect(x, y - size / 2, 2, size);
    }
  }
  function drawPixelCrown(c, cx, y, w) {
    var h = Math.max(5, Math.round(w * 0.7));
    px(c, Math.round(cx - w / 2), Math.round(y) + 1, Math.round(w), h - 1, '#c9911c');
    px(c, Math.round(cx - w / 2), Math.round(y) + 2, Math.round(w), h - 3, '#f6c344');
    px(c, Math.round(cx - w / 2), Math.round(y), 2, 3, '#f6c344');
    px(c, Math.round(cx) - 1, Math.round(y) - 1, 2, 4, '#f6c344');
    px(c, Math.round(cx + w / 2) - 2, Math.round(y), 2, 3, '#f6c344');
    px(c, Math.round(cx) - 1, Math.round(y) + Math.round(h / 2), 2, 2, '#e2534b');
  }
  function drawFallbackTree(c, x, y, sway) {
    fillPixelEllipse(c, x, y + 1, 14, 4, 'rgba(20,40,20,0.22)');
    px(c, x - 3, y - 14, 6, 15, '#7a5230');
    fillPixelEllipse(c, x + sway, y - 28, 16, 14, '#3f8f4f');
    fillPixelEllipse(c, x - 5 + sway, y - 32, 10, 8, '#55a862');
    fillPixelEllipse(c, x + 5 + sway, y - 34, 7, 6, '#6cb974');
  }
  function drawLetterIcon(c, x, y, w, h) {
    var img = propImage('letter');
    if (img) {
      c.imageSmoothingEnabled = true;
      c.drawImage(img, Math.round(x - w / 2), Math.round(y - h / 2), w, h);
      c.imageSmoothingEnabled = false;
      return;
    }
    var bx = Math.round(x - w / 2), by = Math.round(y - h / 2);
    px(c, bx, by, w, h, '#b07a44');
    px(c, bx + 1, by + 1, w - 2, h - 2, '#fff4dd');
    px(c, bx + 2, by + 2, 2, 1, '#b07a44'); px(c, bx + 3, by + 3, 2, 1, '#b07a44');
    px(c, bx + Math.floor(w / 2) - 1, by + 3, 2, 2, '#e2534b');
    px(c, bx + w - 4, by + 2, 2, 1, '#b07a44'); px(c, bx + w - 5, by + 3, 2, 1, '#b07a44');
  }
  function drawBubbleBase(c, cx, topY, outline, fill) {
    var bx = Math.round(cx), by = Math.round(topY - 12);
    px(c, bx - 2, by + 9, 5, 2, outline); px(c, bx - 1, by + 11, 3, 2, outline);
    px(c, bx - 1, by + 8, 3, 2, fill);
    fillPixelRoundRect(c, bx - 13, by - 8, 27, 18, outline);
    fillPixelRoundRect(c, bx - 12, by - 7, 25, 16, fill);
  }
  function drawWorkBubble(c, sp, t, topY) {
    var agent = sp.agent;
    var adapter = agent.adapter_type;
    drawBubbleBase(c, sp.x, topY, '#3a2a17', '#fff8e6');
    var bx = Math.round(sp.x), by = Math.round(topY - 12);
    if (adapter === 'cli') {
      px(c, bx - 5, by - 5, 11, 7, '#3f6fb5'); px(c, bx - 4, by - 4, 9, 5, '#7ef0a8');
      px(c, bx - 3, by - 2, 4, 1, '#1a5a3e'); px(c, bx - 3, by - 1, 2, 1, '#1a5a3e');
      px(c, bx - 6, by + 2, 13, 2, '#8ea3c2');
    } else if (adapter === 'manual_handoff') {
      px(c, bx - 4, by - 5, 9, 10, '#b07a44'); px(c, bx - 3, by - 3, 7, 8, '#fff4dd');
      px(c, bx - 2, by - 1, 5, 1, '#6a5440'); px(c, bx - 2, by + 1, 5, 1, '#6a5440'); px(c, bx - 2, by + 3, 3, 1, '#6a5440');
      px(c, bx - 1, by - 6, 3, 2, '#8a5a33');
    } else if (adapter === 'bridge') {
      px(c, bx - 5, by - 4, 11, 8, '#b07a44'); px(c, bx - 4, by - 3, 9, 6, '#fff4dd');
      px(c, bx - 3, by - 2, 2, 1, '#b07a44'); px(c, bx - 2, by - 1, 2, 1, '#b07a44');
      px(c, bx - 1, by, 3, 1, '#b07a44'); px(c, bx + 1, by - 1, 2, 1, '#b07a44'); px(c, bx + 2, by - 2, 1, 1, '#b07a44');
    } else {
      var dots = 1 + (Math.floor(t * 2.2 + sp.phase) % 3);
      for (var i = 0; i < 3; i++) {
        px(c, bx - 7 + i * 5, by - 1, 3, 3, i < dots ? '#1f9d72' : '#c9b68f');
      }
    }
  }
  function drawNeedsBubble(c, sp, t, topY) {
    var pulse = 0.5 + 0.5 * Math.sin(t * 6 + sp.phase);
    var lift = pulse * 1.5;
    drawBubbleBase(c, sp.x, topY - lift, '#8f1f18', '#fff0e8');
    var bx = Math.round(sp.x), by = Math.round(topY - 12 - lift);
    if (pulse > 0.55) {
      c.fillStyle = 'rgba(216,72,62,0.35)';
      c.fillRect(bx - 15, by - 10, 31, 2); c.fillRect(bx - 15, by + 10, 31, 2);
      c.fillRect(bx - 15, by - 10, 2, 22); c.fillRect(bx + 13, by - 10, 2, 22);
    }
    px(c, bx - 1, by - 5, 3, 6, '#b42c25');
    px(c, bx - 1, by + 3, 3, 3, '#b42c25');
  }
  function drawZShape(c, x, y, s, col) {
    c.fillStyle = col;
    c.fillRect(x, y, s, 1);
    c.fillRect(x, y + s - 1, s, 1);
    if (s >= 7) {
      c.fillRect(x + s - 3, y + 1, 2, 1); c.fillRect(x + s - 4, y + 2, 2, 1);
      c.fillRect(x + s - 5, y + 3, 2, 1); c.fillRect(x + 2, y + 4, 2, 1);
      c.fillRect(x + 1, y + 5, 2, 1);
    } else {
      c.fillRect(x + 3, y + 1, 1, 1); c.fillRect(x + 2, y + 2, 1, 1); c.fillRect(x + 1, y + 3, 1, 1);
    }
  }
  function drawSleepZ(c, sp, t, topY) {
    var bx = Math.round(sp.x) + Math.round((sp.curW || 16) * 0.42) + 2, by = Math.round(topY) - 2;
    var k1 = (t * 0.45 + sp.phase) % 1;
    var zx1 = Math.round(bx + 2 + k1 * 5), zy1 = Math.round(by - k1 * 9);
    drawZShape(c, zx1 + 1, zy1 + 1, 5, 'rgba(36,26,12,0.65)');
    drawZShape(c, zx1, zy1, 5, 'rgba(255,248,230,' + (0.95 - k1 * 0.5).toFixed(2) + ')');
    var k2 = (t * 0.45 + sp.phase + 0.5) % 1;
    var zx2 = Math.round(bx + 8 + k2 * 5), zy2 = Math.round(by - 12 - k2 * 11);
    drawZShape(c, zx2 + 1, zy2 + 1, 7, 'rgba(36,26,12,0.65)');
    drawZShape(c, zx2, zy2, 7, 'rgba(255,248,230,' + (0.95 - k2 * 0.5).toFixed(2) + ')');
  }

  // 말풍선은 커진 캐릭터에 맞춰 살짝 확대해 그린다
  var BUBBLE_SCALE = 1.22;
  function drawBubbleScaled(c, cx, topY, fn) {
    c.save();
    c.translate(cx, topY);
    c.scale(BUBBLE_SCALE, BUBBLE_SCALE);
    c.translate(-cx, -topY);
    fn();
    c.restore();
  }

  // 드래그 중 바닥의 황금 점선 목표 링
  function drawDropTargetRing(c, x, y, t) {
    var rx = 21, ry = 8.5, segs = 20;
    var rot = Math.floor((t * 1.4) * segs) % segs;
    for (var i = 0; i < segs; i++) {
      if (((i + rot) % 5) >= 3) continue; // 점선 간격
      var a = (i / segs) * Math.PI * 2;
      var gx = Math.round(x + Math.cos(a) * rx), gy = Math.round(y + Math.sin(a) * ry);
      c.fillStyle = 'rgba(60,40,8,0.32)';
      c.fillRect(gx - 1, gy, 4, 3);
      c.fillStyle = 'rgba(246,195,68,0.96)';
      c.fillRect(gx, gy, 2, 2);
    }
  }

  function drawResident(c, sp, t, now, night) {
    var agent = sp.agent;
    if (!agent) return;
    var st = agent.status;
    var x = Math.round(sp.x), y = Math.round(sp.y);
    var phase = sp.phase;
    var dragging = drag.active && drag.id === agent.id;
    var lift = dragging ? 7 : 0;
    var bob = 0, jump = 0;
    if (sp.cheerUntil && now < sp.cheerUntil) jump = Math.abs(Math.sin(t * 9 + phase)) * 4;
    else if (st === 'working') bob = Math.abs(Math.sin(t * 6 + phase)) * 0.8;
    else if (st === 'needs_input') jump = Math.abs(Math.sin(t * 5 + phase)) * 4;

    if (dragging) {
      drawDropTargetRing(c, x, y, t);
      if (shadowCanvas) {
        c.globalAlpha = 0.55;
        c.drawImage(shadowCanvas, x - 17, y - 4);
        c.globalAlpha = 1;
      }
    } else if (shadowCanvas) {
      c.drawImage(shadowCanvas, x - 17, y - 6);
    }

    if (state.selectedId === agent.id) drawRing(c, ringGold, x, y, 0.95);
    if (st === 'working') drawRing(c, ringGreen, x, y, 0.42 + 0.26 * Math.sin(t * 5 + phase));
    else if (st === 'needs_input') drawRing(c, ringRed, x, y, 0.6 + 0.35 * Math.sin(t * 7 + phase));

    var frame = frameForSprite(sp, t, now);
    var skin = sp.skin;
    var isChief = !!agent.is_chief;
    var drawn = false;
    var unit = isChief ? MAYOR_UNIT : CHAR_UNIT;
    var img = artImage(skin, frame);
    if (img) {
      var iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height;
      if (iw && ih) {
        // 모든 모션의 시각적 면적을 해당 스킨의 sleep(자는 모습) 기준으로 통일
        var motionScale = 1;
        if (frame !== 'sleep') {
          var sleepImg = artImage(skin, 'sleep');
          if (sleepImg) {
            var sw = sleepImg.naturalWidth || sleepImg.width, sh = sleepImg.naturalHeight || sleepImg.height;
            if (sw && sh) {
              motionScale = Math.sqrt((sw * sh) / (iw * ih));
              if (motionScale < 0.85) motionScale = 0.85;
              else if (motionScale > 1.45) motionScale = 1.45;
            }
          }
        }
        c.imageSmoothingEnabled = true;
        var w = iw * unit * motionScale, h = ih * unit * motionScale;
        c.drawImage(img, sp.x - w / 2, sp.y - h - jump - bob - lift, w, h);
        c.imageSmoothingEnabled = false;
        drawn = true;
        sp.curH = h; sp.curW = w;
      }
    }
    if (!drawn) {
      var pxs = getPixelSprite(agent, (st === 'idle' && (frame === 'sleep' || frame === 'tea')));
      var pxsScale = isChief ? PX_SCALE_CHIEF : PX_SCALE;
      var pw = SPR_W * pxsScale, ph = SPR_H * pxsScale;
      c.imageSmoothingEnabled = false;
      c.drawImage(pxs, x - pw / 2, y - ph - Math.round(jump + bob) - lift, pw, ph);
      sp.curH = ph; sp.curW = pw;
    }

    // 왕관(촌장 + 상관) — 커진 머리 비율에 맞춰 크기 조정
    var crownImg = propImage('crown');
    var hasCrown = (isChief || skin === 'pickle' || state.bossIds[agent.id]);
    var cw = Math.max(8, Math.round(sp.curH * (isChief ? 0.36 : 0.22)));
    var chh = Math.round(cw / 1.266);
    var crownH = hasCrown ? chh : 0;
    var headTop = (sp.y - sp.curH) - jump - bob - lift;
    if (hasCrown) {
      var cy2 = Math.round(headTop - chh + 3);
      if (crownImg) {
        c.imageSmoothingEnabled = true;
        c.drawImage(crownImg, Math.round(sp.x - cw / 2), cy2, cw, chh);
        c.imageSmoothingEnabled = false;
      } else {
        drawPixelCrown(c, sp.x, cy2, cw);
      }
    }

    var topY = headTop - (hasCrown ? crownH + 1 : 2);
    sp.headTop = headTop;
    sp.topY = topY;
    var hasStatusBubble = (sp.oopsUntil && now < sp.oopsUntil)
      || (st === 'working' && !(sp.cheerUntil && now < sp.cheerUntil))
      || (st === 'needs_input' && !(sp.waveUntil && now < sp.waveUntil));
    sp.tagAnchorY = topY - (hasStatusBubble ? 22 : 3);   // 평소엔 머리 가까이, 말풍선이 있을 때만 띄움
    if (sp.cheerUntil && now < sp.cheerUntil) {
      drawSparkleAt(c, sp.x + sp.curW * 0.5 + 4, topY - 2, 9, 0.65 + 0.3 * Math.sin(t * 9 + phase));
    }
    if (sp.oopsUntil && now < sp.oopsUntil) {
      drawBubbleScaled(c, sp.x, topY, function () {
        drawBubbleBase(c, sp.x, topY, '#8a5a17', '#fff4d6');
        var oxb = Math.round(sp.x), oyb = Math.round(topY - 12);
        px(c, oxb - 5, oyb - 3, 2, 2, '#8a5a17'); px(c, oxb - 1, oyb - 3, 2, 2, '#8a5a17'); px(c, oxb + 3, oyb - 3, 2, 2, '#8a5a17');
        px(c, oxb - 4, oyb + 2, 8, 1, '#8a5a17'); px(c, oxb - 2, oyb + 3, 4, 1, '#8a5a17');
      });
    } else if (st === 'working' && !(sp.cheerUntil && now < sp.cheerUntil)) {
      drawBubbleScaled(c, sp.x, topY, function () { drawWorkBubble(c, sp, t, topY); });
      if ((Math.floor(t * 2 + phase) % 5) === 0) drawSparkleAt(c, sp.x + sp.curW * 0.5 + 4, topY + 16 + Math.sin(t * 8) * 2, 8, 0.85);
    } else if (st === 'needs_input' && !(sp.waveUntil && now < sp.waveUntil)) {
      drawBubbleScaled(c, sp.x, topY, function () { drawNeedsBubble(c, sp, t, topY); });
    } else if (st === 'idle' && frame === 'sleep') {
      drawSleepZ(c, sp, t, topY);
    }
  }

  function drawPropItem(c, it, t) {
    var img = propImage(it.prop);
    if (!img) return;
    var iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height;
    if (!iw || !ih) return;
    var h = it.h, w = h * iw / ih;
    c.imageSmoothingEnabled = true;
    c.drawImage(img, Math.round(it.x - w / 2), Math.round(it.y - h), Math.round(w), h);
    c.imageSmoothingEnabled = false;
  }

  function drawNightLights(c, t) {
    var i;
    for (i = 0; i < windowLights.length; i++) {
      var wl = windowLights[i];
      var gx = wl.round ? wl.x : (wl.x + wl.w / 2), gy = wl.round ? wl.y : (wl.y + wl.h / 2);
      var flick = 0.82 + 0.14 * Math.sin(t * 2.6 + wl.x * 0.13);
      if (glowCanvas) {
        c.globalAlpha = 0.85 * flick;
        c.imageSmoothingEnabled = true;
        c.drawImage(glowCanvas, Math.round(gx - 21), Math.round(gy - 21), 42, 42);
        c.imageSmoothingEnabled = false;
        c.globalAlpha = 1;
      }
      if (wl.round) {
        fillPixelEllipse(c, wl.x, wl.y, wl.r, wl.r, '#ffe89a');
        fillPixelEllipse(c, wl.x, wl.y, wl.r - 2, wl.r - 2, '#fff6cf');
        px(c, wl.x - 1, wl.y - wl.r + 1, 2, wl.r * 2 - 2, '#7a5230');
        px(c, wl.x - wl.r + 1, wl.y - 1, wl.r * 2 - 2, 2, '#7a5230');
      } else {
        px(c, wl.x, wl.y, wl.w, wl.h, '#ffe89a');
        px(c, wl.x, wl.y, wl.w, 4, 'rgba(255,255,255,0.5)');
        px(c, wl.x + wl.w / 2 - 1, wl.y, 2, wl.h, 'rgba(122,82,48,0.9)');
        px(c, wl.x, wl.y + wl.h / 2 - 1, wl.w, 2, 'rgba(122,82,48,0.9)');
      }
    }
    for (i = 0; i < lampLights.length; i++) {
      var lamp = lampLights[i];
      var lf = 0.8 + 0.16 * Math.sin(t * 3.1 + lamp.x * 0.2);
      if (glowCanvas) {
        c.globalAlpha = lf;
        c.imageSmoothingEnabled = true;
        c.drawImage(glowCanvas, Math.round(lamp.x - 32), Math.round(lamp.y - 32), 64, 64);
        c.imageSmoothingEnabled = false;
        c.globalAlpha = 1;
      }
      px(c, lamp.x - 4, lamp.y - 3, 8, 7, '#fff3b8');
      px(c, lamp.x - 2, lamp.y - 2, 3, 4, '#ffffff');
    }
  }

  function drawEffects(c, t, now, night) {
    var i;
    // 연못 물결 반짝임
    for (i = 0; i < pondGlints.length; i++) {
      var gp = pondGlints[i];
      var a = 0.2 + 0.65 * Math.max(0, Math.sin(t * 1.7 + i * 1.3));
      if (a < 0.25) continue;
      c.fillStyle = 'rgba(255,255,255,' + a.toFixed(2) + ')';
      c.fillRect(gp[0] - 1, gp[1], 3, 1);
      c.fillRect(gp[0], gp[1] - 1, 1, 3);
    }
    c.fillStyle = 'rgba(255,255,255,0.2)';
    c.fillRect(Math.round(388 + Math.sin(t * 1.2) * 3), 275, 14, 1);
    c.fillRect(Math.round(414 - Math.sin(t * 1.5) * 3), 263, 10, 1);
    // 굴뚝 연기
    for (i = 0; i < smokeSources.length; i++) {
      var src = smokeSources[i];
      for (var k = 0; k < 3; k++) {
        var p = ((t * 0.22 * src.rate) + k / 3 + i * 0.17) % 1;
        var sx = src.x + Math.sin(p * 6 + k * 1.7 + i) * 4 + p * 7;
        var sy = src.y - p * 24;
        var rr = 2 + p * 4.6;
        var sa = (1 - p) * (night ? 0.32 : 0.58);
        if (sa < 0.03) continue;
        fillPixelEllipse(c, Math.round(sx), Math.round(sy), rr, rr * 0.8, 'rgba(246,242,235,' + sa.toFixed(2) + ')');
        fillPixelEllipse(c, Math.round(sx) - 1, Math.round(sy) - 1, rr * 0.5, rr * 0.45, 'rgba(255,255,255,' + (sa * 0.8).toFixed(2) + ')');
      }
    }
    // 우편함 새 편지 반짝임
    if (state.hasMail) {
      var sa2 = 0.55 + 0.4 * Math.sin(t * 4);
      drawSparkleAt(c, 320, 88, 11, sa2);
      drawSparkleAt(c, 300, 80, 8, 0.4 + 0.45 * Math.sin(t * 4 + 1.6));
    }
    // 꽃잎(낮) / 반딧불이(밤)
    if (!night) {
      for (i = 0; i < 12; i++) {
        var px1 = ((i * 43 + t * (6 + (i % 4) * 2.5)) % (LW + 30)) - 15;
        var py1 = 24 + ((i * 67) % 270) + Math.sin(t * 1.6 + i) * 5;
        var pa = 0.55 + 0.35 * Math.sin(t * 2 + i);
        c.fillStyle = (i % 3 === 0) ? 'rgba(255,240,180,' + pa.toFixed(2) + ')' : 'rgba(255,182,206,' + pa.toFixed(2) + ')';
        c.fillRect(Math.round(px1), Math.round(py1), 2, 2);
      }
    } else {
      for (i = 0; i < 12; i++) {
        var fx1 = 30 + ((i * 83) % 420) + Math.sin(t * 0.7 + i * 1.9) * 16;
        var fy1 = 40 + ((i * 59) % 250) + Math.cos(t * 0.6 + i * 1.3) * 10;
        var fa = 0.3 + 0.65 * Math.abs(Math.sin(t * 1.4 + i));
        if (glowCanvas) {
          c.globalAlpha = fa * 0.5;
          c.imageSmoothingEnabled = true;
          c.drawImage(glowCanvas, Math.round(fx1 - 5), Math.round(fy1 - 5), 10, 10);
          c.imageSmoothingEnabled = false;
          c.globalAlpha = 1;
        }
        c.fillStyle = 'rgba(240,255,150,' + fa.toFixed(2) + ')';
        c.fillRect(Math.round(fx1), Math.round(fy1), 2, 2);
      }
    }
  }

  function drawDashedLine(c, x1, y1, x2, y2, col, t) {
    var dx = x2 - x1, dy = y2 - y1;
    var dist = Math.sqrt(dx * dx + dy * dy);
    if (dist < 6) return;
    var step = 7;
    var off = (t * 12) % step;
    var p = hexToRgb(col);
    for (var d = off; d < dist; d += step) {
      var f = d / dist;
      var x = Math.round(x1 + dx * f), y = Math.round(y1 + dy * f);
      c.fillStyle = 'rgba(40,26,10,0.35)';
      c.fillRect(x - 1, y, 4, 3);
      c.fillStyle = 'rgba(' + p[0] + ',' + p[1] + ',' + p[2] + ',0.88)';
      c.fillRect(x, y, 2, 2);
    }
  }

  function drawCommandLines(c, t, now) {
    var sel = state.selectedId ? sprites.get(state.selectedId) : null;
    if (!sel || !sel.agent) return;
    var conns = [];
    if (sel.agent.boss_id && findAgent(sel.agent.boss_id)) conns.push({ to: sel.agent.boss_id, col: '#f6c344' });
    state.agents.forEach(function (a) {
      if (a.boss_id === sel.agent.id) conns.push({ to: a.id, col: '#3ecf9b' });
    });
    state.tasks.forEach(function (tk) {
      if (tk.to_agent_id !== sel.agent.id) return;
      if (tk.status !== 'queued' && tk.status !== 'working' && tk.status !== 'waiting_manual') return;
      var fid = tk.from_agent_id;
      if (!fid || fid === sel.agent.id || fid === sel.agent.boss_id) return;
      var dup = false;
      for (var i = 0; i < conns.length; i++) if (conns[i].to === fid) dup = true;
      if (!dup) conns.push({ to: fid, col: '#ffb347' });
    });
    for (var k = 0; k < conns.length; k++) {
      var other = sprites.get(conns[k].to);
      if (!other || !other.agent || !other.agent.in_village) continue;
      drawDashedLine(c, sel.x, sel.y - (sel.curH || 34) * 0.55, other.x, other.y - (other.curH || 34) * 0.55, conns[k].col, t);
    }
  }

  function bodyMidY(sp) { return sp.y - (sp.curH || 34) * 0.62; }

  function drawFlyingLetters(c, t, now) {
    for (var i = state.letters.length - 1; i >= 0; i--) {
      var L = state.letters[i];
      var p = (now - L.t0) / L.dur;
      if (p >= 1) { state.letters.splice(i, 1); continue; }
      if (p < 0) continue;
      var a = sprites.get(L.from), b = sprites.get(L.to);
      if (!b || !b.agent || !b.agent.in_village) continue;
      if (p > 0.88 && !L.arrived) { L.arrived = true; waveSprite(L.to, now, 1500); }
      var sx = a && a.agent && a.agent.in_village ? a.x : b.x - 30, sy = (a && a.agent && a.agent.in_village ? bodyMidY(a) : bodyMidY(b));
      var ex = b.x, ey = bodyMidY(b);
      var cxp = (sx + ex) / 2, cyp = Math.min(sy, ey) - 38;
      var q = p;
      var x = (1 - q) * (1 - q) * sx + 2 * (1 - q) * q * cxp + q * q * ex;
      var y = (1 - q) * (1 - q) * sy + 2 * (1 - q) * q * cyp + q * q * ey;
      for (var k = 1; k <= 3; k++) {
        var qq = Math.max(0, q - k * 0.045);
        var tx = (1 - qq) * (1 - qq) * sx + 2 * (1 - qq) * qq * cxp + qq * qq * ex;
        var ty = (1 - qq) * (1 - qq) * sy + 2 * (1 - qq) * qq * cyp + qq * qq * ey;
        c.fillStyle = 'rgba(255,244,214,' + (0.55 - k * 0.14).toFixed(2) + ')';
        c.fillRect(Math.round(tx), Math.round(ty), 2, 2);
      }
      drawLetterIcon(c, x, y, 15, 11);
    }
  }

  function drawScene(t, now) {
    var c = ctx;
    var dpr = view.dpr || 1, zoom = view.zoom || 1;
    var k = zoom * dpr;
    var tx = dpr * (view.w / 2 - view.camX * zoom);
    var ty = dpr * (view.h / 2 - view.camY * zoom);
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.imageSmoothingEnabled = false;
    c.fillStyle = '#8bcf6c';
    c.fillRect(0, 0, canvas.width, canvas.height);
    c.setTransform(k, 0, 0, k, tx, ty);
    var night = state.theme === 'night';
    var i;
    // 마을 밖(와이드/울트라와이드 화면의 여유 공간)도 잔디 타일로 자연스럽게 이어 그린다
    drawExtendedGrass(c, view.visX0 - 2, view.visY0 - 2, view.visX1 + 2, view.visY1 + 2);
    if (scenery) c.drawImage(scenery, 0, 0, LW, LH);

    // 나무(그림 소품) — 살랑 흔들림. 마을 좌우 바깥으로는 숲 가장자리를 이어 그린다
    var treePts = TREES.slice();
    var step = 46, extYs = [58, 108, 158, 208, 258, 304];
    var colsL = Math.max(0, Math.ceil((0 - view.visX0) / step));
    var colsR = Math.max(0, Math.ceil((view.visX1 - LW) / step));
    for (var e = 1; e <= colsL; e++) {
      for (var j = 0; j < extYs.length; j++) treePts.push([-6 - (e - 1) * step - (j % 2 ? 8 : 0), extYs[j] + (e % 2) * 10]);
    }
    for (var e2 = 1; e2 <= colsR; e2++) {
      for (var j2 = 0; j2 < extYs.length; j2++) treePts.push([LW + 6 + (e2 - 1) * step + (j2 % 2 ? 8 : 0), extYs[j2] + (e2 % 2) * 10]);
    }
    var treeImg = propImage('tree');
    for (i = 0; i < treePts.length; i++) {
      var tp = treePts[i];
      var sway = Math.sin(t * 1.4 + i * 1.7) * 0.9;
      if (treeImg) {
        var tiw = treeImg.naturalWidth || treeImg.width, tih = treeImg.naturalHeight || treeImg.height;
        if (tiw && tih) {
          var th = 54, tw = th * tiw / tih;
          c.imageSmoothingEnabled = true;
          c.drawImage(treeImg, Math.round(tp[0] - tw / 2 + sway), Math.round(tp[1] - th), Math.round(tw), th);
          c.imageSmoothingEnabled = false;
        }
      } else {
        drawFallbackTree(c, tp[0], tp[1], Math.round(sway));
      }
    }

    // 밤: 어두운 물들임 + 창문·가로등 불빛 (보이는 영역 전체를 덮는다)
    if (night) {
      c.fillStyle = 'rgba(16, 22, 56, 0.58)';
      c.fillRect(view.visX0 - 4, view.visY0 - 4, view.visW + 8, view.visH + 8);
      drawNightLights(c, t);
    }

    // 구름 그림자
    if (cloudShadow) {
      c.globalAlpha = night ? 0.10 : 0.17;
      for (i = 0; i < 3; i++) {
        var cx = ((t * (4 + i) + i * 150 + 40) % (LW + 180)) - 90;
        var cy = 52 + i * 96 + Math.sin(t * 0.2 + i) * 6;
        c.drawImage(cloudShadow, Math.round(cx - 48), Math.round(cy - 22));
      }
      c.globalAlpha = 1;
    }

    // 깊이 정렬: 소품(꽃·간판·우체통) + 주민
    var items = [];
    for (i = 0; i < PROPS.flowers.length; i++) items.push({ y: PROPS.flowers[i][1], prop: 'flowers', x: PROPS.flowers[i][0], h: 15 });
    for (i = 0; i < PROPS.signs.length; i++) items.push({ y: PROPS.signs[i][1], prop: 'sign', x: PROPS.signs[i][0], h: 23 });
    for (i = 0; i < PROPS.mailboxes.length; i++) {
      var mb = PROPS.mailboxes[i];
      items.push({ y: mb.y, prop: state.hasMail ? 'mailboxFlag' : 'mailbox', x: mb.x, h: mb.h });
    }
    sprites.forEach(function (sp) {
      if (sp.agent && sp.agent.in_village) items.push({ y: sp.y, sp: sp });
    });
    items.sort(function (a, b) { return a.y - b.y; });
    for (i = 0; i < items.length; i++) {
      if (items[i].sp) drawResident(c, items[i].sp, t, now, night);
      else drawPropItem(c, items[i], t);
    }

    drawEffects(c, t, now, night);
    drawCommandLines(c, t, now);
    drawFlyingLetters(c, t, now);
  }

  var lastFrame = 0;
  function loop(now) {
    if (typeof now !== 'number') now = nowMs();
    if (!lastFrame) lastFrame = now;
    var dt = Math.min(0.05, Math.max(0.001, (now - lastFrame) / 1000));
    lastFrame = now;
    var t = now / 1000;
    sprites.forEach(function (sp) {
      if (!sp.agent) return;
      var st = sp.agent.status;
      if (drag.active && drag.id === sp.agent.id) {
        // 드래그 중: 포인터 목표 좌표를 부드럽게 따라간다
        var kd = Math.min(1, dt * 18);
        sp.x += (drag.tx - sp.x) * kd;
        sp.y += (drag.ty - sp.y) * kd;
        sp.vx = 0; sp.vy = 0;
      } else if (st === 'working') {
        sp.pauseTimer -= dt;
        if (sp.pauseTimer <= 0) {
          sp.paused = !sp.paused;
          sp.pauseTimer = sp.paused ? (1.6 + Math.random() * 1.4) : (2.0 + Math.random() * 2.4);
          if (sp.paused) { sp.vx *= 0.3; sp.vy *= 0.3; }
        }
        if (!sp.paused) {
          sp.vx += (Math.random() - 0.5) * 26 * dt;
          sp.vy += (Math.random() - 0.5) * 20 * dt;
          sp.vx *= 0.96; sp.vy *= 0.96;
          sp.x += sp.vx * dt * 2.2; sp.y += sp.vy * dt * 2.2;
          var dx = sp.x - sp.baseX, dy = sp.y - sp.baseY, d = Math.sqrt(dx * dx + dy * dy);
          if (d > sp.radius) {
            sp.x = sp.baseX + dx / d * sp.radius;
            sp.y = sp.baseY + dy / d * sp.radius;
            sp.vx = -sp.vx * 0.5; sp.vy = -sp.vy * 0.5;
          }
          sp.stepPhase += dt * 4.5;
        }
      } else {
        var k = Math.min(1, dt * 4);
        sp.x += (sp.baseX - sp.x) * k;
        sp.y += (sp.baseY - sp.y) * k;
      }
      var el = tagEls.get(sp.agent.id);
      if (el) {
        var anchorY = (sp.tagAnchorY !== undefined) ? sp.tagAnchorY : (sp.y - 46);
        var tsx = worldToScreenX(sp.x), tsy = worldToScreenY(anchorY);
        el.style.left = tsx.toFixed(1) + 'px';
        el.style.top = tsy.toFixed(1) + 'px';
        var onScreen = tsx > -70 && tsx < view.w + 70 && tsy > -12 && tsy < view.h + 40;
        el.style.display = onScreen ? '' : 'none';
        el.style.zIndex = String(1000 + Math.round(sp.y));
      }
    });
    drawScene(t, now);
    requestAnimationFrame(loop);
  }

  // ------------------------------------------------------------ 주민 태그 & 마을 밖 트레이
  function renderResidentTags() {
    ensureSprites();
    var layer = $('#residents-layer');
    var tray = $('#outside-tray');
    var alive = {};
    state.agents.forEach(function (a) { alive[a.id] = true; });
    tagEls.forEach(function (el, id) {
      if (!alive[id] || !a_inVillage(id)) { el.remove(); tagEls.delete(id); }
    });
    state.agents.forEach(function (a) {
      if (!a.in_village) return;
      var el = tagEls.get(a.id);
      if (!el) {
        el = document.createElement('button');
        el.type = 'button';
        el.className = 'res-tag';
        el.dataset.id = a.id;
        el.addEventListener('click', openDrawerFromEl);
        el.addEventListener('pointerdown', onTagPointerDown);
        layer.appendChild(el);
        tagEls.set(a.id, el);
      }
      el.className = 'res-tag ' + a.status + (a.is_chief ? ' chief' : '') + (state.selectedId === a.id ? ' selected' : '') + (drag.active && drag.id === a.id ? ' dragging' : '');
      el.setAttribute('aria-label', a.name + ' · ' + (STATUS_LABEL[a.status] || a.status));
      el.innerHTML = '<span class="dot"></span><span class="nm">' + (a.is_chief ? ico('crown') + ' ' : '') + esc(a.name) + '</span><span class="ind">' + (STATUS_LABEL[a.status] || '') + '</span>';
    });
    var outside = state.agents.filter(function (a) { return !a.in_village; });
    if (!outside.length) { tray.innerHTML = ''; tray.classList.add('hidden'); return; }
    tray.classList.remove('hidden');
    tray.innerHTML = '<span class="outside-tray-title">마을 밖</span>' + outside.map(function (a) {
      var skin = resolveSkin(a);
      var ava = skin === 'pickle'
        ? '<canvas class="tray-ava pix" width="24" height="30" data-pix="' + esc(a.id) + '" aria-hidden="true"></canvas>'
        : '<img class="tray-ava" src="/art/' + esc(skin) + '/portrait.webp' + ART_QS + '" alt="" data-pix="' + esc(a.id) + '" data-pw="24" data-ph="30">';
      return '<button type="button" class="res-tag out-tag ' + esc(a.status) + '" data-id="' + esc(a.id) + '">' + ava +
        '<span class="dot"></span><span class="nm">' + esc(a.name) + '</span><span class="ind">' + (STATUS_LABEL[a.status] || '') + '</span></button>';
    }).join('');
    $$('.res-tag', tray).forEach(function (el) {
      el.addEventListener('click', openDrawerFromEl);
    });
    hydratePortraits(tray);
  }
  function openDrawerFromEl(ev) {
    if (suppressTagClick) { suppressTagClick = false; return; }
    var el = ev && ev.currentTarget ? ev.currentTarget : ev;
    if (el && el.dataset && el.dataset.id) openDrawer(el.dataset.id);
  }
  function a_inVillage(id) {
    var a = findAgent(id);
    return !!(a && a.in_village);
  }
  function markSelectedTag() {
    tagEls.forEach(function (el, id) {
      if (el && el.classList) el.classList.toggle('selected', state.selectedId === id);
    });
  }

  // ============================================================ 렌더: HUD/목록
  function renderCounts() {
    $('#cnt-working').textContent = state.stats.working || 0;
    $('#cnt-needs').textContent = state.stats.needs_input || 0;
    $('#cnt-idle').textContent = state.stats.idle || 0;
    var pending = 0;
    state.agents.forEach(function (a) { if (a.mail_pending) pending++; });
    var letters = (state.bridge && state.bridge.letters) ? state.bridge.letters : 0;
    var mailCount = Math.max(pending, letters);
    $('#cnt-mail').textContent = mailCount;
    var mc = $('#mail-chip');
    if (mc) mc.classList.toggle('on', mailCount > 0);
    state.hasMail = mailCount > 0;
    var badge = $('#btn-sync');
    var text = $('#bridge-badge-text');
    if (state.bridge && state.bridge.enabled) {
      badge.classList.add('on'); badge.classList.remove('off');
      text.textContent = '우편함 연결 · 편지 ' + (state.bridge.letters || 0) + '통';
    } else {
      badge.classList.remove('on'); badge.classList.add('off');
      text.textContent = '우편함 미연결';
    }
  }

  function taskSnippet(t) {
    var m = t.meta || {};
    if (t.status === 'waiting_manual') {
      if (m.bridge_file) return '우편함 편지 배달됨: ' + m.bridge_file + ' — 답장 대기 중';
      if (m.app_name) return m.app_name + ' · 수동 핸드오프 — 결과를 붙여넣어 주세요';
      return '사용자 입력 대기 중';
    }
    if (t.status === 'failed') return (t.error || '실패');
    if (t.status === 'done') return String(t.result || '').replace(/\s+/g, ' ').slice(0, 180);
    if (t.status === 'cancelled') return '';
    return String(t.instruction || '').replace(/\s+/g, ' ').slice(0, 140);
  }

  function renderTaskList() {
    var list = $('#task-list');
    var tasks = state.tasks.slice(0, 30);
    $('#tasks-count').textContent = '최근 ' + tasks.length + '건';
    if (!tasks.length) { list.innerHTML = '<div class="empty">아직 작업이 없어요. 주민을 눌러 첫 지시를 보내 보세요!</div>'; return; }
    list.innerHTML = tasks.map(function (t) {
      var actions = '';
      if (t.status === 'waiting_manual') {
        actions = '<button class="btn tiny primary" data-act="open-task" data-agent="' + esc(t.to_agent_id) + '" data-task="' + esc(t.id) + '">결과 입력 →</button>';
      }
      if (t.status === 'queued' || t.status === 'working') {
        actions += '<button class="btn tiny" data-act="cancel-task" data-id="' + esc(t.id) + '">취소</button>';
      }
      var snippet = taskSnippet(t);
      return '<div class="task-item">' +
        '<div class="task-main">' +
          '<div class="task-title"><span class="pill ' + esc(t.status) + '">' + (TASK_LABEL[t.status] || esc(t.status)) + '</span><span>' + esc(t.title) + '</span></div>' +
          '<div class="task-route">' + esc(t.from_name || '촌장') + ' → ' + esc(t.to_name || '주민') + ' · ' + fmtTime(t.created_at) + ' (' + timeAgo(t.created_at) + ')</div>' +
          (snippet ? '<div class="task-snippet">' + esc(snippet) + '</div>' : '') +
          (actions ? '<div class="task-actions">' + actions + '</div>' : '') +
        '</div>' +
      '</div>';
    }).join('');
  }

  function renderLogs() {
    var list = $('#log-list');
    var msgs = state.messages.slice(0, 60);
    if (!msgs.length) { list.innerHTML = '<div class="empty">아직 활동 로그가 없어요.</div>'; return; }
    list.innerHTML = msgs.map(function (m) {
      var a = m.agent_id ? findAgent(m.agent_id) : null;
      var who = a ? '<span class="log-who" style="color:' + normalizeColor(a.color) + '">' + esc(a.name) + '</span>' : '';
      return '<div class="log-item kind-' + esc(m.kind) + '">' +
        '<span class="log-time">' + fmtTime(m.created_at) + '</span>' +
        '<span class="log-text">' + who + esc(m.content) + '</span>' +
      '</div>';
    }).join('');
  }

  function renderMailbox() {
    var box = $('#bridge-status');
    var b = state.bridge || { enabled: false, message: '우편함 상태를 불러오는 중…' };
    box.className = 'bridge-status' + (b.enabled ? ' on' : '');
    box.innerHTML = '<span class="b-dot"></span><span class="b-msg">' + esc(b.message || '') + '</span>';
    $('#bridge-last-sync').textContent = state.bridge_last_sync ? '마지막 동기화 ' + fmtTime(state.bridge_last_sync) : '';

    var list = $('#mailbox-list');
    var evs = state.mailbox_events.slice(0, 20);
    if (!evs.length) { list.innerHTML = '<div class="empty">주고받은 편지가 아직 없어요.</div>'; return; }
    list.innerHTML = evs.map(function (e) {
      var evStatus = e.status || '';
      var archiveBtn = (e.direction === 'in' && e.file_path && evStatus !== 'archived')
        ? '<button class="btn tiny" data-act="archive" data-path="' + esc(e.file_path) + '">보관</button>' : '';
      return '<div class="mail-item">' +
        '<span>' + (e.direction === 'in' ? ico('inbox') : ico('outbox')) + '</span>' +
        '<div class="mail-main">' +
          '<div class="mail-subject">' + esc(e.subject || e.filename || '편지') + '</div>' +
          '<div class="mail-route">' + esc(e.folder) + '/ · ' + esc(e.from_name || '?') + ' → ' + esc(e.to_name || '?') + ' · ' + fmtTime(e.created_at) + '</div>' +
        '</div>' +
        '<div class="task-side"><span class="pill ' + esc(evStatus) + '">' + esc(evStatus) + '</span>' + archiveBtn + '</div>' +
      '</div>';
    }).join('');
  }

  function renderAll() {
    renderCounts();
    renderResidentTags();
    renderTaskList();
    renderLogs();
    renderMailbox();
    if (state.drawerOpen) renderDrawerLive();
    if (state.orgOpen) renderOrgTree();
  }

  // ============================================================ 조직도
  function openOrgModal() {
    state.orgOpen = true;
    renderOrgTree();
    $('#org-modal').classList.remove('hidden');
    $('#org-modal').setAttribute('aria-hidden', 'false');
  }
  function closeOrgModal() {
    state.orgOpen = false;
    $('#org-modal').classList.add('hidden');
    $('#org-modal').setAttribute('aria-hidden', 'true');
  }
  function orgSort(list) {
    return list.slice().sort(function (a, b) {
      if (!!b.is_chief !== !!a.is_chief) return b.is_chief ? 1 : -1;
      return (a.sort_order || 0) - (b.sort_order || 0);
    });
  }
  function renderOrgTree() {
    var box = $('#org-tree');
    if (!box) return;
    var kids = {};
    state.agents.forEach(function (a) {
      var key = (a.boss_id && findAgent(a.boss_id)) ? a.boss_id : '__root__';
      if (!kids[key]) kids[key] = [];
      kids[key].push(a);
    });
    function nodeHtml(a, depth, seen) {
      if (seen[a.id] || depth > 12) return '';
      seen[a.id] = true;
      var ch = orgSort(kids[a.id] || []);
      var skin = resolveSkin(a);
      var meta = skinInfo(skin);
      var lead = a.is_chief ? '<span class="org-lead">촌장</span>' : (ch.length ? '<span class="org-lead">상관</span>' : '');
      return '<div class="org-branch">' +
        '<button type="button" class="org-node" data-org-id="' + esc(a.id) + '">' +
          portraitHtml(a, 'org-portrait', 36, 45) +
          '<span class="org-main">' +
            '<span class="org-name">' + esc(a.name) + ' ' + lead + '</span>' +
            '<span class="org-role">' + esc(a.role || '역할 없음') + '</span>' +
          '</span>' +
          '<span class="org-badges">' +
            '<span class="pill ' + esc(a.status) + '">' + (STATUS_LABEL[a.status] || esc(a.status)) + '</span>' +
            '<span class="org-skin" title="' + esc(meta.name) + '">' + esc(meta.short) + '</span>' +
          '</span>' +
        '</button>' +
        (ch.length ? '<div class="org-kids">' + ch.map(function (c) { return nodeHtml(c, depth + 1, seen); }).join('') + '</div>' : '') +
      '</div>';
    }
    var roots = orgSort(kids['__root__'] || []);
    if (!roots.length) { box.innerHTML = '<div class="empty">아직 주민이 없어요.</div>'; return; }
    box.innerHTML = roots.map(function (r) { return '<div class="org-root">' + nodeHtml(r, 0, {}) + '</div>'; }).join('');
    hydratePortraits(box);
  }

  // ============================================================ 사용량 · 잔여량 & 모델
  var MODEL_CUSTOM = '__custom__';

  function fmtInt(n) {
    n = Math.round(Number(n) || 0);
    var s = String(Math.abs(n));
    var out = '';
    while (s.length > 3) { out = ',' + s.slice(-3) + out; s = s.slice(0, -3); }
    return (n < 0 ? '-' : '') + s + out;
  }
  function fmtTok(n) {
    n = Number(n) || 0;
    if (n >= 1000000) return (n / 1000000).toFixed(n >= 10000000 ? 0 : 1) + 'M';
    if (n >= 1000) return (n / 1000).toFixed(n >= 10000 ? 0 : 1) + 'k';
    return String(n);
  }

  function modelDisplay(agent) {
    var mi = (agent && agent.model_info) || null;
    if (mi && mi.display) return mi.display;
    var t = agent && agent.adapter_type;
    var cur = agent && agent.config ? String(agent.config.model || '').trim() : '';
    if (t === 'bridge' || t === 'manual_handoff' || t === 'http_proxy') return cur || '서비스 기본';
    if (t === 'cli' || t === 'openai_compat') return cur || '기본 모델';
    return cur || '서비스 기본';
  }

  function modelHint(agent) {
    var mi = (agent && agent.model_info) || {};
    var t = agent && agent.adapter_type;
    if (mi.provider === 'claude-code') return '대화를 보낼 때 claude CLI에 --model 플래그로 전달돼요. "기본 · CLI 설정"은 claude CLI 자체 설정 모델을 써요.';
    if (mi.provider === 'codex') return '대화를 보낼 때 codex exec -m <모델>로 전달돼요. "기본 · CLI 설정"은 codex CLI 자체 설정 모델을 써요.';
    if (mi.provider === 'gemini') return '대화를 보낼 때 gemini CLI에 -m <모델>로 전달돼요. "기본 · CLI 설정"은 gemini CLI 자체 설정 모델을 써요.';
    if (mi.provider === 'meta-muse') return 'Meta Muse API 요청의 model 값으로 전달돼요.';
    if (t === 'openai_compat') return 'OpenAI 호환 API 요청의 model 값으로 전달돼요.';
    return '대화를 보낼 때 이 모델 이름이 사용돼요.';
  }

  function usageChipHtml(agent) {
    var s = (agent && agent.usage_summary) || {};
    var calls = Number(s.today_calls) || 0;
    var tokens = Number(s.today_tokens) || 0;
    var err = s.quota_error || '';
    var cls = 'usage-chip';
    var label, title;
    if (err === 'credit_low') {
      cls += ' warn danger';
      label = ico('needs') + ' 크레딧 부족';
      title = '마지막 호출에서 크레딧 부족 오류가 났어요 — 오늘 ' + calls + '회 · ' + fmtInt(tokens) + ' tok';
    } else if (err === 'rate_limit') {
      cls += ' warn';
      label = ico('needs') + ' 한도 주의';
      title = '마지막 호출에서 사용 한도(rate limit) 오류가 났어요 — 오늘 ' + calls + '회 · ' + fmtInt(tokens) + ' tok';
    } else if (calls > 0) {
      label = '오늘 ' + calls + '회 · ' + fmtTok(tokens) + ' tok';
      title = '오늘 호출 ' + calls + '회 · 토큰 ' + fmtInt(tokens) + ' (실측 ' + fmtInt(s.today_measured_tokens) + ' · 추정 ' + fmtInt(s.today_estimated_tokens) + ')';
    } else {
      label = '오늘 0회';
      title = '오늘 기록된 사용량이 없어요. 대화를 보내면 여기에 쌓여요.';
    }
    return '<button type="button" class="' + cls + '" data-act="open-usage" title="' + esc(title) + '">' + label + '</button>';
  }

  function ensureUsage(agent) {
    if (!agent) return;
    var sig = JSON.stringify([agent.usage_summary || null, (agent.model_info && agent.model_info.current) || (agent.config && agent.config.model) || '']);
    if (state.usage[agent.id] && state.usageSig[agent.id] === sig) return;
    state.usageSig[agent.id] = sig;
    var id = agent.id;
    api('/api/agents/' + encodeURIComponent(id) + '/usage').then(function (data) {
      if (!data || state.usageSig[id] !== sig) return;
      state.usage[id] = data;
      if (state.selectedId === id) renderUsageSection(selectedAgent());
    }).catch(function () { /* 사용량 조회 실패는 조용히 무시 */ });
  }

  function quotaBarHtml(label, remaining, limit, reset, unit) {
    var rem = Number(remaining) || 0, lim = Number(limit) || 0;
    var pct = lim > 0 ? Math.max(0, Math.min(100, Math.round((rem / lim) * 100))) : 0;
    var cls = pct <= 10 ? ' low' : (pct <= 25 ? ' warn' : '');
    return '<div class="quota-row">' +
      '<div class="quota-head"><span>' + esc(label) + '</span><span>' + fmtInt(rem) + ' / ' + fmtInt(lim) + esc(unit || '') + ' (' + pct + '%)</span></div>' +
      '<div class="quota-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="' + pct + '"><span class="quota-fill' + cls + '" style="width:' + pct + '%"></span></div>' +
      (reset ? '<div class="quota-reset muted">리셋: ' + esc(reset) + '</div>' : '') +
    '</div>';
  }

  function usageCardHtml(agent, u) {
    var t = u.today || {};
    var tot = u.total || {};
    var html = '';
    if (agent.adapter_type === 'manual_handoff' || agent.adapter_type === 'bridge' || agent.adapter_type === 'http_proxy') {
      html += '<p class="hint usage-adapter-note">이 주민의 어댑터(' + esc(ADAPTER_LABEL[agent.adapter_type] || agent.adapter_type) + ')는 호출 토큰과 잔여량을 자동으로 기록하지 않아요.</p>';
    }
    html += '<div class="usage-grid">' +
      '<div class="usage-stat"><span class="usage-k">오늘</span><b>' + fmtInt(t.calls || 0) + '회</b><span class="usage-sub">' + fmtInt(t.total_tokens || 0) + ' tok</span></div>' +
      '<div class="usage-stat"><span class="usage-k">누적</span><b>' + fmtInt(tot.calls || 0) + '회</b><span class="usage-sub">' + fmtInt(tot.total_tokens || 0) + ' tok</span></div>' +
    '</div>';
    if ((tot.calls || 0) > 0) {
      html += '<div class="usage-split">' +
        '<span class="usage-tag measured" title="API 응답의 usage 값으로 확인된 실측 토큰">실측 ' + fmtInt(tot.measured_tokens || 0) + ' tok</span>' +
        '<span class="usage-tag est" title="CLI는 글자 수(÷3)로 추정한 근사치">추정 ' + fmtInt(tot.estimated_tokens || 0) + ' tok</span>' +
      '</div>' +
      '<div class="usage-detail muted">누적 입력 ' + fmtInt(tot.prompt_tokens || 0) + ' · 출력 ' + fmtInt(tot.completion_tokens || 0) + ' tok</div>';
      if ((tot.estimated_tokens || 0) > 0) {
        html += '<p class="hint">추정 토큰은 CLI에 공식 사용량 API가 없어 입력·출력 글자 수(÷3)로 계산한 근사치예요. 정확한 수치는 공식 페이지에서 확인하세요.</p>';
      }
    }

    var q = u.recent_quota;
    var hasQuota = false;
    html += '<div class="usage-quota">';
    if (q) {
      if (q.quota_remaining != null && q.quota_limit != null && Number(q.quota_limit) > 0) {
        hasQuota = true;
        html += quotaBarHtml('토큰 잔여량 (API 응답 헤더)', q.quota_remaining, q.quota_limit, q.quota_reset, ' tok');
      }
      if (q.quota_remaining_requests != null && q.quota_limit_requests != null && Number(q.quota_limit_requests) > 0) {
        hasQuota = true;
        html += quotaBarHtml('요청 잔여량 (API 응답 헤더)', q.quota_remaining_requests, q.quota_limit_requests, q.quota_reset_requests, '회');
      }
      if (!hasQuota) {
        var parts = [];
        if (q.quota_remaining != null) parts.push('토큰 잔여 ' + fmtInt(q.quota_remaining) + ' tok');
        if (q.quota_remaining_requests != null) parts.push('요청 잔여 ' + fmtInt(q.quota_remaining_requests) + '회');
        if (q.quota_reset) parts.push('리셋 ' + q.quota_reset);
        if (parts.length) {
          hasQuota = true;
          html += '<div class="quota-row"><div class="quota-head"><span>API가 알려준 잔여량</span><span>' + esc(parts.join(' · ')) + '</span></div></div>';
        }
      }
      if (hasQuota && q.at) {
        html += '<div class="quota-at muted">마지막 확인: ' + esc(fmtDateTime(q.at)) + (q.model ? ' · ' + esc(q.model) : '') + '</div>';
      }
    }
    if (!hasQuota) {
      html += '<div class="usage-quota-none"><b>API에서 잔여 크레딧 미제공 — 공식 페이지에서 확인</b></div>';
    }
    html += '</div>';

    if (u.quota_error && u.quota_error.code) {
      var code = u.quota_error.code;
      var codeText = code === 'credit_low' ? '크레딧 부족 (credit_low)' : (code === 'rate_limit' ? '사용 한도 초과 (rate_limit)' : code);
      html += '<div class="usage-alert ' + (code === 'credit_low' ? 'danger' : 'warn') + '">' + ico('needs') + ' 마지막 호출 오류: <b>' + esc(codeText) + '</b>' +
        (u.quota_error.at ? ' · ' + esc(fmtDateTime(u.quota_error.at)) : '') + '</div>';
    }

    var urls = u.usage_urls || [];
    if (urls.length) {
      html += '<div class="usage-links"><span class="usage-links-cap">공식 사용량 확인</span>' +
        urls.map(function (x) {
          return '<a class="btn small usage-link" href="' + esc(x.url) + '" target="_blank" rel="noopener">' + ico('open') + ' ' + esc(x.label) + '</a>';
        }).join('') + '</div>';
    } else {
      html += '<p class="hint">이 주민은 공식 사용량 확인 페이지 링크가 없어요 — 연결된 AI 서비스의 콘솔·설정에서 직접 확인해 주세요.</p>';
    }
    return html;
  }

  function renderUsageSection(agent) {
    var box = $('#usage-card');
    if (!box || !agent) return;
    var u = state.usage[agent.id];
    var sig = JSON.stringify([u || null, agent.usage_summary || null, agent.adapter_type, agent.model_info || null]);
    if (state.usageCardSig[agent.id] === sig) return;
    state.usageCardSig[agent.id] = sig;
    if (!u) {
      box.innerHTML = '<div class="usage-loading muted">사용량을 불러오는 중…</div>';
      return;
    }
    box.innerHTML = usageCardHtml(agent, u);
  }

  function renderModelSection(agent) {
    var box = $('#model-card');
    if (!box || !agent) return;
    var mi = agent.model_info;
    if (!mi) {
      var curFallback = (agent.config && agent.config.model) || '';
      mi = {
        provider: '', current: curFallback,
        model_selectable: agent.adapter_type === 'cli' || agent.adapter_type === 'openai_compat',
        presets: [], display: modelDisplay(agent)
      };
    }
    var sig = JSON.stringify([mi.provider, mi.current, mi.model_selectable, mi.presets, mi.display, agent.adapter_type]);
    if (state.modelCardSig[agent.id] === sig) return;
    state.modelCardSig[agent.id] = sig;

    if (!mi.model_selectable) {
      box.innerHTML = '<div class="model-static"><div class="kv"><span class="k">모델</span><span class="v">' + esc(mi.display || '서비스 기본') + '</span></div>' +
        '<p class="hint">이 주민은 서비스 기본 모델을 사용해요 (모델 선택 대상이 아니에요).</p></div>';
      return;
    }
    var presets = Array.isArray(mi.presets) ? mi.presets : [];
    var draft = state.modelDraft[agent.id];
    var cur = mi.current || '';
    var custom = !presets.length || !presets.some(function (p) { return p.value === cur; });
    var choice = custom ? MODEL_CUSTOM : cur;
    if (draft) { choice = draft.choice; custom = choice === MODEL_CUSTOM; }
    var customText = (draft && draft.choice === MODEL_CUSTOM) ? draft.text : (custom ? cur : '');
    var opts = presets.map(function (p) {
      return '<option value="' + esc(p.value) + '"' + (choice === p.value ? ' selected' : '') + '>' + esc(p.label || p.value || '기본') + '</option>';
    }).join('');
    opts += '<option value="' + MODEL_CUSTOM + '"' + (choice === MODEL_CUSTOM ? ' selected' : '') + '>직접 입력...</option>';
    box.innerHTML =
      '<div class="model-form">' +
        '<label class="model-label">AI 모델' +
          '<select data-model="select">' + opts + '</select>' +
        '</label>' +
        '<label class="model-label' + (custom ? '' : ' hidden') + '" data-model="custom-wrap">직접 입력 모델 이름' +
          '<input type="text" data-model="custom" maxlength="120" placeholder="예: claude-sonnet-4-5" value="' + esc(customText) + '">' +
        '</label>' +
        '<div class="model-actions">' +
          '<button type="button" class="btn small primary" data-act="save-model">' + ico('check') + ' 저장</button>' +
          '<span class="muted">현재: ' + esc(mi.display || '기본 모델') + '</span>' +
        '</div>' +
        '<p class="hint">' + esc(modelHint(agent)) + '</p>' +
      '</div>';
  }

  function saveModel(agent) {
    var box = $('#model-card');
    if (!box || !agent) return;
    var sel = box.querySelector('[data-model="select"]');
    var inp = box.querySelector('[data-model="custom"]');
    if (!sel) return;
    var choice = sel.value;
    var value;
    if (choice === MODEL_CUSTOM) {
      value = inp && inp.value ? inp.value.trim() : '';
      if (!value) { toast('모델 이름을 입력해 주세요.', true); if (inp && inp.focus) inp.focus(); return; }
    } else {
      value = choice;
    }
    var cfg = clone(agent.config || {});
    if (value) cfg.model = value; else delete cfg.model;
    var btn = box.querySelector('[data-act="save-model"]');
    if (btn) btn.disabled = true;
    api('/api/agents/' + encodeURIComponent(agent.id), { method: 'PATCH', body: { config: cfg } })
      .then(function (updated) {
        delete state.modelDraft[agent.id];
        var a = findAgent(agent.id);
        if (a) {
          a.config = (updated && updated.config) ? updated.config : cfg;
          if (updated && updated.model_info) a.model_info = updated.model_info;
        }
        state.drawerHash = null;
        state.usageSig[agent.id] = null;
        toast('모델을 저장했어요: ' + modelDisplay(a || agent));
        refresh();
        if (state.drawerOpen && state.selectedId === agent.id) renderDrawerLive();
      })
      .catch(function (e) { if (btn) btn.disabled = false; toast(e.message, true); });
  }

  // ============================================================ 상세 드로어
  function selectedAgent() { return state.selectedId ? findAgent(state.selectedId) : null; }

  function openDrawer(id) {
    if (!findAgent(id)) return;
    var prevId = state.selectedId;
    state.selectedId = id;
    state.drawerOpen = true;
    state.drawerHash = null;
    state.drawerTab = 'chat';
    var drawer = $('#drawer');
    drawer.classList.add('open');
    drawer.setAttribute('aria-hidden', 'false');
    $('#drawer-backdrop').classList.remove('hidden');
    applyDrawerTabPanels();
    if (prevId !== id) {
      state.chatSignatures[id] = null;
      state.usageCardSig = {};
      state.modelCardSig = {};
      state.modelDraft = {};
      var input = $('#chat-input');
      if (input) input.value = '';
    }
    markSelectedTag();
    renderDrawerLive();
    loadChatHistory(id);
  }

  function closeDrawer() {
    state.drawerOpen = false;
    state.selectedId = null;
    var drawer = $('#drawer');
    drawer.classList.remove('open');
    drawer.setAttribute('aria-hidden', 'true');
    $('#drawer-backdrop').classList.add('hidden');
    markSelectedTag();
  }

  function renderDrawerLive() {
    var agent = selectedAgent();
    if (!agent) { closeDrawer(); return; }
    var skin = resolveSkin(agent);
    var hash = JSON.stringify([agent.id, agent.name, agent.role, agent.color, agent.skin, skin, agent.status, agent.adapter_type, agent.config,
      agent.boss_id, agent.in_village, agent.is_chief, agent.mail_pending, agent.status_detail, agent.home_x, agent.home_y,
      agent.usage_summary || null, agent.model_info || null]);
    if (hash !== state.drawerHash) {
      state.drawerHash = hash;
      renderDrawerHead(agent);
      renderDrawerInfo(agent);
      updateFormOptions(agent);
      renderDrawerTabs();
      updateChatComposer(agent);
    }
    ensureUsage(agent);
    renderUsageSection(agent);
    renderModelSection(agent);
    renderDrawerActive(agent);
    renderDrawerHistory(agent);
    if (state.drawerTab === 'chat') renderDrawerChat(false);
  }

  function renderDrawerHead(agent) {
    var boss = agent.boss_id ? findAgent(agent.boss_id) : null;
    var skin = resolveSkin(agent);
    var meta = skinInfo(skin);
    $('#drawer-head').innerHTML =
      '<div class="dh-avatar" style="border-color:' + normalizeColor(agent.color) + '">' + portraitHtml(agent, 'dh-portrait', 68, 84) + '</div>' +
      '<div class="dh-main">' +
        '<div class="dh-name">' + esc(agent.name) + (agent.is_chief ? ' <span class="pill done">' + ico('crown') + ' 촌장</span>' : '') + '</div>' +
        '<div class="dh-role">' + esc(agent.role || '역할 없음') + '</div>' +
        '<div class="dh-badges">' +
          '<span class="pill ' + esc(agent.status) + '">' + (STATUS_IND[agent.status] || '') + ' ' + (STATUS_LABEL[agent.status] || esc(agent.status)) + '</span>' +
          '<span class="pill queued">' + esc(ADAPTER_LABEL[agent.adapter_type] || agent.adapter_type) + '</span>' +
          '<span class="pill queued" title="캐릭터 스킨">' + esc(meta.name) + '</span>' +
          '<span class="pill model-pill" title="현재 AI 모델">' + ico('chip') + ' ' + esc(modelDisplay(agent)) + '</span>' +
          '<span class="dh-usage">' + usageChipHtml(agent) + '</span>' +
          (agent.in_village ? '' : '<span class="pill cancelled">마을 밖</span>') +
          (boss ? '<span class="pill">상관: ' + esc(boss.name) + '</span>' : '') +
        '</div>' +
      '</div>' +
      '<div class="dh-actions">' +
        '<button type="button" class="btn small" data-act="test">' + ico('diag') + ' 연결 진단</button>' +
        '<button type="button" class="btn small" data-act="edit">' + ico('edit') + ' 편집</button>' +
        '<button type="button" class="btn small" data-act="skin" title="캐릭터 스킨 바꾸기">' + ico('crown') + ' 스킨</button>' +
        (hasHomeCoords(agent) ? '<button type="button" class="btn small" data-act="reset-home" title="드래그로 정한 위치를 지우고 자동 배치로 되돌려요">' + ico('refresh') + ' 위치 초기화</button>' : '') +
        (agent.is_chief ? '' : '<button type="button" class="btn small danger" data-act="delete">' + ico('trash') + ' 삭제</button>') +
        '<button type="button" class="btn small ghost" data-act="close" style="margin-left:auto">닫기 ' + ico('x') + '</button>' +
      '</div>';
    hydratePortraits($('#drawer-head'));
  }

  function configSummary(agent) {
    var c = agent.config || {};
    var rows = [];
    var t = agent.adapter_type;
    if (t === 'cli') {
      var args = Array.isArray(c.args) ? c.args : [];
      rows.push(['실행 명령', [c.command || '(미설정)'].concat(args).join(' ')]);
      rows.push(['모델', c.model ? (c.model + ' (CLI 플래그로 자동 전달)') : '기본 모델 (CLI 설정)']);
      rows.push(['작업 폴더', c.cwd || '(현재 폴더)']);
      rows.push(['타임아웃', (c.timeout_s || 300) + '초']);
      if (c.folder) rows.push(['우편함 받는 폴더', c.folder]);
    } else if (t === 'openai_compat') {
      rows.push(['API 주소', c.base_url || '(미설정)']);
      rows.push(['모델', c.model || '(미설정)']);
      rows.push(['키 환경변수', c.env_var ? (c.env_var + ' (.env 값)') : '없음 (키 불필요)']);
    } else if (t === 'http_proxy') {
      rows.push(['요청 URL', (c.method || 'POST') + ' ' + (c.url || '(미설정)')]);
      rows.push(['응답 경로', c.response_path || '(본문 전체)']);
      if (c.env_var) rows.push(['토큰 환경변수', c.env_var + ' (.env 값)']);
      rows.push(['모델', '서비스 기본']);
    } else if (t === 'manual_handoff') {
      rows.push(['대상 앱', c.app_name || agent.name]);
      if (c.app_url) rows.push(['앱 주소', c.app_url]);
      rows.push(['모델', '서비스 기본']);
    } else if (t === 'bridge') {
      rows.push(['우편함 폴더', c.folder || '(미설정)']);
      rows.push(['편지 from → to', (c.bridge_from || 'village') + ' → ' + (c.bridge_to || '-')]);
      rows.push(['모델', '서비스 기본']);
    }
    return rows;
  }

  function renderDrawerInfo(agent) {
    var rows = configSummary(agent);
    var subs = state.agents.filter(function (a) { return a.boss_id === agent.id; });
    var diag = state.diag[agent.id];
    var diagHtml = '';
    if (diag) {
      diagHtml = '<div class="diag ' + (diag.ok ? 'ok' : 'bad') + '">' +
        '<b>' + (diag.ok ? ico('check') + ' ' : ico('needs') + ' ') + esc(diag.summary || '') + '</b>' +
        (diag.checks && diag.checks.length ? '<ul>' + diag.checks.map(function (chk) {
          return '<li>' + (chk.ok ? '✔' : '✘') + ' ' + esc(chk.name) + ' — ' + esc(chk.detail || '') + '</li>';
        }).join('') + '</ul>' : '') +
      '</div>';
    }
    $('#drawer-info').innerHTML =
      (agent.mail_pending ? '<div class="mailbox-alert">' + ico('mail') + ' 새 편지가 도착했어요! <button type="button" class="btn tiny" data-act="ack">확인 완료</button></div>' : '') +
      '<div class="d-card">' +
        rows.map(function (r) {
          return '<div class="kv"><span class="k">' + esc(r[0]) + '</span><span class="v">' + esc(r[1]) + '</span></div>';
        }).join('') +
        (subs.length ? '<div class="kv"><span class="k">부하 주민</span><span class="v sub-list">' +
          subs.map(function (s) {
            return '<button type="button" class="sub-chip" data-act="jump" data-id="' + esc(s.id) + '">' + esc(s.name) + '</button>';
          }).join('') + '</span></div>' : '') +
        diagHtml +
      '</div>';
  }

  function updateFormOptions(agent) {
    var chief = null;
    state.agents.forEach(function (a) { if (a.is_chief) chief = a; });
    var fromSel = $('#order-from');
    fromSel.innerHTML = state.agents.map(function (a) {
      return '<option value="' + esc(a.id) + '">' + esc(a.name) + (a.is_chief ? ' (촌장)' : '') + '</option>';
    }).join('');
    if (chief) fromSel.value = chief.id;
    else if (state.agents.length) fromSel.value = state.agents[0].id;

    var subs = state.agents.filter(function (a) { return a.boss_id === agent.id; });
    var cb = $('#order-cascade');
    if (subs.length) {
      cb.disabled = false;
      $('#order-cascade-count').textContent = '(부하 ' + subs.length + '명: ' + subs.map(function (s) { return s.name; }).join(', ') + ')';
    } else {
      cb.disabled = true; cb.checked = false;
      $('#order-cascade-count').textContent = '(부하 없음)';
    }

    var others = state.agents.filter(function (a) { return a.id !== agent.id; });
    var toSel = $('#collab-to');
    if (!others.length) {
      toSel.innerHTML = '<option value="">다른 주민 없음</option>';
    } else {
      toSel.innerHTML = others.map(function (a) {
        return '<option value="' + esc(a.id) + '">' + esc(a.name) + (a.is_chief ? ' (촌장)' : '') + '</option>';
      }).join('');
      var def = others.filter(function (a) { return a.is_chief; })[0] || others[0];
      toSel.value = def.id;
    }
  }

  function renderActiveTaskCard(t) {
    var m = t.meta || {};
    var draft = esc(state.drafts[t.id] || '');
    if (t.status === 'waiting_manual' && m.bridge_file) {
      return '<div class="bridge-wait" data-task="' + esc(t.id) + '">' +
        '<div class="hc-head"><span class="pill waiting_manual">' + ico('needs') + ' 답장 대기</span> <b>' + esc(t.title) + '</b></div>' +
        '<div>우편함에 편지를 넣었어요: <code>' + esc(m.bridge_file) + '</code><br>' +
          '상대가 <code>reply_to</code>에 이 편지를 달아 답장하면 자동으로 완료돼요. 먼저 결과를 받았다면 아래에 붙여넣어도 돼요.</div>' +
        '<textarea rows="3" data-draft="' + esc(t.id) + '" placeholder="받은 답장/결과를 여기에 붙여넣기">' + draft + '</textarea>' +
        '<div class="hc-row">' +
          '<button type="button" class="btn small primary" data-act="complete-task" data-task="' + esc(t.id) + '">' + ico('check') + ' 완료 보고</button>' +
          '<button type="button" class="btn small" data-act="cancel-task" data-task="' + esc(t.id) + '">취소</button>' +
        '</div>' +
      '</div>';
    }
    if (t.status === 'waiting_manual') {
      var prompt = m.handoff_prompt || t.instruction || '';
      var steps = Array.isArray(m.steps) ? m.steps : [];
      var app = m.app_name || '외부 AI';
      var urlBtn = m.app_url ? '<a class="btn small" href="' + esc(m.app_url) + '" target="_blank" rel="noopener">' + ico('open') + ' ' + esc(app) + ' 열기</a>' : '';
      return '<div class="handoff-card" data-task="' + esc(t.id) + '">' +
        '<div class="hc-head"><img class="hc-ico" src="/art/props/letter.webp" alt=""><span class="pill waiting_manual">' + ico('needs') + ' 수동 입력 필요</span> <b>' + esc(t.title) + '</b></div>' +
        '<div class="hc-flow"><span class="cur">1 지시 복사</span><span>2 앱에서 실행</span><span>3 결과 붙여넣기</span><span>4 완료 보고</span></div>' +
        '<div class="muted">대상: ' + esc(app) + '</div>' +
        (steps.length ? '<ol class="hc-steps">' + steps.map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('') + '</ol>' : '') +
        '<pre class="hc-prompt">' + esc(prompt) + '</pre>' +
        '<div class="hc-row">' +
          '<button type="button" class="btn small" data-act="copy-prompt" data-task="' + esc(t.id) + '">' + ico('copy') + ' 지시 복사</button>' +
          urlBtn +
          '<button type="button" class="btn small" data-act="cancel-task" data-task="' + esc(t.id) + '">취소</button>' +
        '</div>' +
        '<textarea rows="3" data-draft="' + esc(t.id) + '" placeholder="해당 AI의 결과를 여기에 붙여넣고 완료 보고를 눌러 주세요">' + draft + '</textarea>' +
        '<button type="button" class="btn small primary" data-act="complete-task" data-task="' + esc(t.id) + '">' + ico('check') + ' 결과 제출 · 완료 보고</button>' +
      '</div>';
    }
    return '<div class="d-card" data-task="' + esc(t.id) + '" style="display:flex;gap:8px;align-items:center;justify-content:space-between">' +
      '<div><span class="pill ' + esc(t.status) + '">' + (TASK_LABEL[t.status] || esc(t.status)) + '</span> <b>' + esc(t.title) + '</b></div>' +
      '<button type="button" class="btn tiny" data-act="cancel-task" data-task="' + esc(t.id) + '">취소</button>' +
    '</div>';
  }

  function renderDrawerActive(agent) {
    var active = state.tasks.filter(function (t) {
      return t.to_agent_id === agent.id && (t.status === 'queued' || t.status === 'working' || t.status === 'waiting_manual');
    }).sort(function (a, b) {
      var pa = a.status === 'waiting_manual' ? 0 : 1, pb = b.status === 'waiting_manual' ? 0 : 1;
      if (pa !== pb) return pa - pb;
      return a.created_at < b.created_at ? -1 : 1;
    });
    var sig = JSON.stringify(active.map(function (t) {
      var m = t.meta || {};
      return [t.id, t.status, t.title, (m.handoff_prompt || '').length, m.bridge_file || '', m.app_name || ''];
    }));
    if (state.taskSignatures[agent.id] === sig) return;
    state.taskSignatures[agent.id] = sig;
    var box = $('#drawer-active');
    if (!active.length) {
      box.innerHTML = '<h3>' + ico('needs') + ' 진행 중인 작업</h3><div class="empty">지금 진행 중인 작업이 없어요. 아래에서 지시를 보내 보세요!</div>';
      return;
    }
    box.innerHTML = '<h3>' + ico('needs') + ' 진행 중인 작업</h3>' + active.map(renderActiveTaskCard).join('');
  }

  function renderDrawerHistory(agent) {
    var msgs = state.messages.filter(function (m) { return m.agent_id === agent.id; }).slice(0, 40);
    var sig = msgs.length + ':' + (msgs[0] ? msgs[0].id : 0);
    if (state.historySignatures[agent.id] === sig) return;
    state.historySignatures[agent.id] = sig;
    var box = $('#drawer-history');
    if (!msgs.length) { box.innerHTML = '<div class="empty">아직 이력이 없어요.</div>'; return; }
    box.innerHTML = msgs.map(function (m) {
      return '<div class="h-item"><span class="h-time">' + fmtDateTime(m.created_at) + '</span>' + esc(m.content) + '</div>';
    }).join('');
  }

  // ============================================================ 1:1 대화 탭
  function chatSortAsc(list) {
    return list.slice().sort(function (a, b) {
      var ca = a.created_at || '', cb = b.created_at || '';
      if (ca < cb) return -1;
      if (ca > cb) return 1;
      return (a.id < b.id) ? -1 : (a.id > b.id ? 1 : 0);
    });
  }

  function mergeChatTasks(agentId, tasks, replace) {
    if (!agentId) return;
    if (!state.chat[agentId] || replace) state.chat[agentId] = [];
    var byId = {};
    state.chat[agentId].forEach(function (t) { if (t && t.id) byId[t.id] = t; });
    (tasks || []).forEach(function (t) { if (t && t.id) byId[t.id] = t; });
    state.chat[agentId] = chatSortAsc(Object.keys(byId).map(function (k) { return byId[k]; }));
  }

  function chatTasksFor(agentId) {
    var live = {};
    state.tasks.forEach(function (t) { if (t && t.to_agent_id === agentId) live[t.id] = t; });
    var byId = {};
    (state.chat[agentId] || []).forEach(function (t) { if (t && t.id) byId[t.id] = t; });
    Object.keys(live).forEach(function (id) { byId[id] = live[id]; });
    return chatSortAsc(Object.keys(byId).map(function (k) { return byId[k]; }));
  }

  function findChatTask(agentId, taskId) {
    var list = chatTasksFor(agentId);
    for (var i = 0; i < list.length; i++) if (list[i].id === taskId) return list[i];
    return findTask(taskId);
  }

  function loadChatHistory(agentId) {
    if (!agentId) return;
    api('/api/agents/' + encodeURIComponent(agentId) + '/messages').then(function (res) {
      var tasks = (res && res.tasks) || [];
      mergeChatTasks(agentId, tasks, true);
      if (state.selectedId === agentId) {
        state.chatSignatures[agentId] = null;
        renderDrawerChat(false);
        scrollChatToBottom();
      }
    }).catch(function () { /* 실패해도 state.tasks 기반으로 이미 보여 준다 */ });
  }

  function chatSuggestions(agent) {
    var t = agent.adapter_type;
    if (t === 'bridge') return ['지금 마을 상황을 요약해 줘', '오늘 남은 할 일을 정리해 줘', '이번 주 일정을 알려 줘'];
    if (t === 'manual_handoff') return ['오늘 날씨와 옷차림을 알려 줘', '이 문장을 더 쉽게 다듬어 줘', '주말에 갈 만한 곳을 추천해 줘'];
    if (t === 'openai_compat') return ['블로그 글 주제 3개를 추천해 줘', '방금 한 이야기를 한 줄로 요약해 줘', '친근한 인사말을 써 줘'];
    if (t === 'cli') return ['간단한 오류 원인이 궁금해', '이 코드를 리뷰해 줘', '조사한 내용을 정리해 줘'];
    return ['간단한 질문에 답해 줘', '도움말을 알려 줘'];
  }

  function chatEmptyHtml(agent) {
    var chips = chatSuggestions(agent).map(function (text) {
      return '<button type="button" class="chat-chip" data-act="fill-chip" data-text="' + esc(text) + '">' + esc(text) + '</button>';
    }).join('');
    return '<div class="chat-empty">' +
      '<div class="chat-empty-emoji" aria-hidden="true">💬</div>' +
      '<div class="chat-empty-title">아직 대화가 없어요. 아래에서 첫 질문을 보내 보세요!</div>' +
      '<div class="chat-empty-sub">' + esc(agent.name) + '에게 직접 물어보면 여기에 대화가 쌓여요.</div>' +
      '<div class="chat-chips">' + chips + '</div>' +
    '</div>';
  }

  function chatHandoffHtml(agent, t, m) {
    var prompt = m.handoff_prompt || t.instruction || '';
    var steps = Array.isArray(m.steps) ? m.steps : [];
    var app = m.app_name || agent.name || '외부 AI';
    var urlBtn = m.app_url ? '<a class="btn small" href="' + esc(m.app_url) + '" target="_blank" rel="noopener">' + ico('open') + ' 앱 열기</a>' : '';
    var draft = esc(state.drafts[t.id] || '');
    return '<div class="handoff-card chat-handoff" data-task="' + esc(t.id) + '">' +
      '<div class="hc-head"><img class="hc-ico" src="/art/props/letter.webp" alt=""><b>' + esc(app) + '</b> <span class="muted">' + esc(t.title) + '</span></div>' +
      '<div class="hc-flow"><span class="cur">1 지시 복사</span><span>2 앱에서 실행</span><span>3 결과 붙여넣기</span><span>4 회신 등록</span></div>' +
      (steps.length ? '<ol class="hc-steps">' + steps.map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('') + '</ol>' : '') +
      '<details class="chat-prompt-wrap"><summary>지시 내용 보기</summary><pre class="hc-prompt">' + esc(prompt) + '</pre></details>' +
      '<div class="hc-row">' +
        '<button type="button" class="btn small" data-act="copy-prompt" data-task="' + esc(t.id) + '">' + ico('copy') + ' 지시 복사</button>' +
        urlBtn +
        '<button type="button" class="btn small" data-act="cancel-task" data-task="' + esc(t.id) + '">취소</button>' +
      '</div>' +
      '<textarea rows="3" data-draft="' + esc(t.id) + '" placeholder="해당 AI의 답변을 여기에 붙여넣고 회신 등록을 눌러 주세요">' + draft + '</textarea>' +
      '<button type="button" class="btn small primary" data-act="complete-task" data-task="' + esc(t.id) + '">' + ico('check') + ' 회신 등록</button>' +
    '</div>';
  }

  function chatExchangeHtml(agent, t) {
    var m = t.meta || {};
    var sender = t.from_name || (t.from_agent_id === 'user' ? '나' : '지시');
    var question = t.instruction || t.title || '';
    var questionTime = fmtDateTime(t.created_at);
    var replyTime = fmtDateTime(t.finished_at || t.started_at || t.created_at);
    var status = t.status || 'queued';
    var badgeLabel = status === 'queued' ? '대기 중…'
      : status === 'working' ? '응답 생성 중…'
      : status === 'waiting_manual' ? (m.bridge_file ? '회신 대기' : '수동 입력 대기')
      : status === 'done' ? '완료'
      : status === 'failed' ? '실패'
      : status === 'cancelled' ? '취소' : status;
    var badgeCls = (status === 'waiting_manual' && m.bridge_file) ? 'queued' : status;

    var userHtml =
      '<div class="chat-msg chat-right">' +
        '<div class="chat-bubble chat-bubble-user">' +
          '<div class="chat-meta"><span class="chat-who">' + esc(sender) + '</span><span class="chat-time">' + esc(questionTime) + '</span>' +
            '<button type="button" class="chat-copy" data-act="copy-msg" data-task="' + esc(t.id) + '" data-kind="q" title="질문 복사" aria-label="질문 복사">' + ico('copy') + '</button>' +
          '</div>' +
          '<div class="chat-text">' + esc(question) + '</div>' +
        '</div>' +
      '</div>';

    var body = '';
    var wide = '';
    if (status === 'queued' || status === 'working') {
      var waitText = status === 'working' ? '응답 생성 중…' : '차례를 기다리는 중…';
      body = '<div class="chat-typing-row"><span class="chat-typing" role="status" aria-label="' + esc(waitText) + '"><span class="dot"></span><span class="dot"></span><span class="dot"></span></span><span class="chat-typing-label">' + esc(waitText) + '</span></div>';
    } else if (status === 'waiting_manual' && m.bridge_file) {
      body = '<div class="chat-text">우편함에 편지를 보냈어요 · 회신 대기 중</div>' +
        '<div class="chat-sub">📮 <code>' + esc(m.bridge_file) + '</code></div>' +
        '<div class="chat-sub">답장 편지가 도착하면 자동으로 완료돼요. 먼저 답을 받았다면 <b>작업 · 설정</b> 탭에서 붙여넣을 수 있어요.</div>';
    } else if (status === 'waiting_manual') {
      wide = ' chat-wide';
      body = chatHandoffHtml(agent, t, m);
    } else if (status === 'done') {
      body = '<div class="chat-text">' + esc(t.result || '(결과 본문 없음)') + '</div>';
    } else if (status === 'failed') {
      body = '<div class="chat-text chat-error-text">' + esc(t.error || t.result || '알 수 없는 오류가 났어요.') + '</div>';
    } else if (status === 'cancelled') {
      body = '<div class="chat-text chat-muted-text">취소된 작업이에요.</div>';
    } else {
      body = '<div class="chat-text">' + esc(t.result || t.error || '') + '</div>';
    }

    var copyBtn = (status === 'done' || status === 'failed')
      ? '<button type="button" class="chat-copy" data-act="copy-msg" data-task="' + esc(t.id) + '" data-kind="a" title="답변 복사" aria-label="답변 복사">' + ico('copy') + '</button>'
      : '';

    var aiHtml =
      '<div class="chat-msg chat-left">' +
        '<div class="chat-avatar" style="border-color:' + normalizeColor(agent.color) + '" aria-hidden="true">' + portraitHtml(agent, 'chat-portrait', 30, 38) + '</div>' +
        '<div class="chat-bubble chat-bubble-ai' + wide + '">' +
          '<div class="chat-meta"><span class="chat-who">' + esc(agent.name) + '</span>' +
            '<span class="pill ' + esc(badgeCls) + '">' + esc(badgeLabel) + '</span>' +
            '<span class="chat-time">' + esc(replyTime) + '</span>' + copyBtn +
          '</div>' +
          body +
        '</div>' +
      '</div>';

    return '<div class="chat-exchange" data-task="' + esc(t.id) + '">' + userHtml + aiHtml + '</div>';
  }

  function chatSignature(agent, tasks) {
    return JSON.stringify([agent.id, agent.name, agent.color, resolveSkin(agent), tasks.map(function (t) {
      var m = t.meta || {};
      return [t.id, t.status || '', (t.instruction || '').length, (t.result || '').length, (t.error || '').length,
        t.finished_at || '', m.app_name || '', m.app_url || '', m.bridge_file || '', m.handoff_prompt ? 1 : 0].join(':');
    }).join('|')]);
  }

  function renderDrawerChat(force) {
    var agent = selectedAgent();
    var box = $('#chat-timeline');
    if (!agent || !box) return;
    var tasks = chatTasksFor(agent.id);
    var sig = chatSignature(agent, tasks);
    if (!force && state.chatSignatures[agent.id] === sig) return;
    state.chatSignatures[agent.id] = sig;

    var stick = true;
    if (typeof box.scrollHeight === 'number' && box.clientHeight) {
      stick = (box.scrollHeight - box.scrollTop - box.clientHeight) < 140;
    }
    if (state.chatForceScroll) { stick = true; state.chatForceScroll = false; }

    var active = document.activeElement && document.activeElement.getAttribute ? document.activeElement : null;
    var focusDraft = active ? active.getAttribute('data-draft') : null;
    var selStart = focusDraft && typeof active.selectionStart === 'number' ? active.selectionStart : null;

    box.innerHTML = tasks.length ? tasks.map(function (t) { return chatExchangeHtml(agent, t); }).join('') : chatEmptyHtml(agent);
    hydratePortraits(box);

    if (focusDraft) {
      var inputs = $$('textarea[data-draft]', box);
      for (var i = 0; i < inputs.length; i++) {
        if (inputs[i].getAttribute('data-draft') === focusDraft && inputs[i].focus) {
          inputs[i].focus();
          if (selStart !== null && inputs[i].setSelectionRange) {
            try { inputs[i].setSelectionRange(selStart, selStart); } catch (e) { /* 무시 */ }
          }
          break;
        }
      }
    }
    if (stick) scrollChatToBottom();
  }

  function scrollChatToBottom() {
    var box = $('#chat-timeline');
    if (!box || typeof box.scrollHeight !== 'number') return;
    box.scrollTop = box.scrollHeight;
  }

  function autoSizeChatInput() {
    var el = $('#chat-input');
    if (!el || !el.style) return;
    try {
      el.style.height = 'auto';
      el.style.height = Math.max(44, Math.min(120, el.scrollHeight || 44)) + 'px';
    } catch (e) { /* 무시 */ }
  }

  function renderDrawerTabs() {
    var box = $('#drawer-tabs');
    if (!box) return;
    var tab = state.drawerTab === 'settings' ? 'settings' : 'chat';
    box.innerHTML =
      '<button type="button" class="drawer-tab' + (tab === 'chat' ? ' active' : '') + '" role="tab" aria-selected="' + (tab === 'chat' ? 'true' : 'false') + '" data-act="switch-tab" data-tab="chat">' + ico('chat') + ' 대화</button>' +
      '<button type="button" class="drawer-tab' + (tab === 'settings' ? ' active' : '') + '" role="tab" aria-selected="' + (tab === 'settings' ? 'true' : 'false') + '" data-act="switch-tab" data-tab="settings">' + ico('gear') + ' 작업 · 설정</button>';
  }

  function applyDrawerTabPanels() {
    var chatPanel = $('#drawer-panel-chat');
    var setPanel = $('#drawer-panel-settings');
    if (chatPanel) chatPanel.classList.toggle('hidden', state.drawerTab !== 'chat');
    if (setPanel) setPanel.classList.toggle('hidden', state.drawerTab !== 'settings');
  }

  function setDrawerTab(tab) {
    state.drawerTab = tab === 'settings' ? 'settings' : 'chat';
    applyDrawerTabPanels();
    renderDrawerTabs();
    var agent = selectedAgent();
    if (!agent) return;
    if (state.drawerTab === 'chat') {
      renderDrawerChat(true);
      scrollChatToBottom();
    } else {
      state.taskSignatures[agent.id] = null;
      state.historySignatures[agent.id] = null;
      renderDrawerActive(agent);
      renderDrawerHistory(agent);
      ensureUsage(agent);
      renderUsageSection(agent);
      renderModelSection(agent);
    }
  }

  function updateChatComposer(agent) {
    var input = $('#chat-input');
    if (input) input.setAttribute('placeholder', agent.name + '에게 직접 물어보기…');
  }

  function submitChat(ev) {
    if (ev && ev.preventDefault) ev.preventDefault();
    var agent = selectedAgent();
    if (!agent) return;
    var input = $('#chat-input');
    var text = input && input.value ? input.value.trim() : '';
    if (!text) { toast('질문 내용을 입력해 주세요.', true); return; }
    if (state.chatSending) return;
    state.chatSending = true;
    var btn = $('#chat-send');
    if (btn) btn.disabled = true;
    api('/api/agents/' + encodeURIComponent(agent.id) + '/chat', { method: 'POST', body: { message: text } })
      .then(function (res) {
        var task = res && res.task ? res.task : null;
        if (input) { input.value = ''; if (input.style) input.style.height = ''; }
        if (task) mergeChatTasks(agent.id, [task]);
        state.chatForceScroll = true;
        renderDrawerChat(true);
        scrollChatToBottom();
        refresh();
      })
      .catch(function (e) { toast(e.message, true); })
      .then(function () { state.chatSending = false; if (btn) btn.disabled = false; });
  }

  // ============================================================ 테마 · 패널
  function applyTheme(theme) {
    state.theme = theme === 'night' ? 'night' : 'day';
    document.documentElement.setAttribute('data-theme', state.theme);
    if (document.body) document.body.setAttribute('data-theme', state.theme);
    var btn = $('#btn-theme');
    if (btn) btn.setAttribute('aria-pressed', state.theme === 'night' ? 'true' : 'false');
    var lbl = $('#theme-label');
    if (lbl) lbl.textContent = state.theme === 'night' ? '낮 마을' : '밤 마을';
    try { if (typeof localStorage !== 'undefined') localStorage.setItem('village-theme', state.theme); } catch (e) { /* 무시 */ }
  }
  function toggleTheme() { applyTheme(state.theme === 'night' ? 'day' : 'night'); }
  function applyThemeFromPref() {
    var saved = null;
    try { if (typeof localStorage !== 'undefined') saved = localStorage.getItem('village-theme'); } catch (e) { saved = null; }
    applyTheme(saved === 'night' ? 'night' : 'day');
  }
  function togglePanels() {
    state.panelsHidden = !state.panelsHidden;
    $('#layout').classList.toggle('panels-hidden', state.panelsHidden);
    $('#btn-panels').setAttribute('aria-pressed', state.panelsHidden ? 'false' : 'true');
  }

  // ============================================================ 액션
  function refresh() {
    if (state.serverDown) return Promise.resolve();
    if (refresh._busy) { refresh._again = true; return refresh._promise || Promise.resolve(); }
    refresh._busy = true;
    refresh._again = false;
    refresh._promise = api('/api/state').then(function (data) {
      applyState(data);
    }).catch(function () {
      // 서버가 잠시 꺼져 있을 때는 조용히 다음 주기로
    }).then(function () {
      refresh._busy = false;
      if (refresh._again) { refresh._again = false; return refresh(); }
    });
    return refresh._promise;
  }

  function applyState(data) {
    if (!data) return;
    var prevTaskStatus = {};
    state.tasks.forEach(function (t) { prevTaskStatus[t.id] = t.status; });
    var hadInit = state.seenInit;
    state.agents = data.agents || [];
    // 드래그·저장 중(응답 대기)인 주민은 서버의 옛 위치로 튀지 않게 로컬 값을 유지한다
    Object.keys(homeOverrides).forEach(function (id) {
      var ov = homeOverrides[id];
      var ag = findAgent(id);
      if (ag) { ag.home_x = ov.x; ag.home_y = ov.y; }
    });
    state.tasks = data.tasks || [];
    state.messages = data.messages || [];
    state.mailbox_events = data.mailbox_events || [];
    if (state.drawerOpen && state.selectedId) {
      mergeChatTasks(state.selectedId, state.tasks.filter(function (t) { return t.to_agent_id === state.selectedId; }));
    }
    state.bridge = data.bridge || null;
    state.bridge_last_sync = data.bridge_last_sync || null;
    state.stats = data.stats || { working: 0, needs_input: 0, idle: 0 };
    state.chief_id = data.chief_id || null;
    state.version = data.version || 0;
    if (data.adapter_types && data.adapter_types.length) state.adapterTypes = data.adapter_types;
    if (data.skins && data.skins.length) state.skins = data.skins.slice();

    var bossIds = {};
    state.agents.forEach(function (a) { if (a.boss_id) bossIds[a.boss_id] = true; });
    state.bossIds = bossIds;

    var sig = state.agents.map(function (a) { return a.id + ':' + resolveSkin(a); }).join('|');
    if (sig !== state._skinSig) { state._skinSig = sig; preloadActiveSkins(); }

    var now = nowMs();
    state.tasks.forEach(function (t) {
      if (!state.seenTasks[t.id]) {
        state.seenTasks[t.id] = true;
        if (hadInit) {
          launchLetterForTask(t, now);
          if (t.status === 'working' || t.status === 'queued') waveSprite(t.to_agent_id, now, 1400);
        }
      } else if (hadInit && prevTaskStatus[t.id] && prevTaskStatus[t.id] !== t.status) {
        if (t.status === 'done') cheerSprite(t.to_agent_id, now, 2600);
        else if (t.status === 'failed') oopsSprite(t.to_agent_id, now, 2600);
        else if (t.status === 'waiting_manual') waveSprite(t.to_agent_id, now, 1500);
      }
    });
    state.messages.forEach(function (m) {
      var key = (m.id !== undefined && m.id !== null) ? ('m' + m.id) : ((m.created_at || '') + '|' + String(m.content || '').slice(0, 24));
      if (!state.seenMsgs[key]) {
        state.seenMsgs[key] = true;
        if (hadInit && m.kind === 'report' && m.agent_id) {
          launchLetter(m.agent_id, state.chief_id, now, 'report');
          cheerSprite(m.agent_id, now, 2000);
        }
      }
    });
    state.seenInit = true;
    ensureSprites();
    renderAll();
  }

  var refreshTimer = null;
  function scheduleRefresh() {
    if (refreshTimer) return;
    refreshTimer = setTimeout(function () { refreshTimer = null; refresh(); }, 130);
  }

  function runTest(agent) {
    toast('연결을 진단하는 중…');
    api('/api/agents/' + encodeURIComponent(agent.id) + '/test', { method: 'POST' }).then(function (res) {
      state.diag[agent.id] = res;
      renderDrawerInfo(agent);
      toast((res.ok ? '연결 정상 · ' : '확인 필요 · ') + (res.summary || ''), !res.ok);
    }).catch(function (e) { toast(e.message, true); });
  }

  function ackMail(agent) {
    api('/api/agents/' + encodeURIComponent(agent.id) + '/ack', { method: 'POST' }).then(function () {
      toast('새 편지 확인을 완료했어요.'); refresh();
    }).catch(function (e) { toast(e.message, true); });
  }

  function cancelTask(id) {
    api('/api/tasks/' + encodeURIComponent(id) + '/cancel', { method: 'POST' }).then(function () {
      toast('작업을 취소했어요.'); refresh();
    }).catch(function (e) { toast(e.message, true); });
  }

  function archiveMail(filePath) {
    api('/api/bridge/archive', { method: 'POST', body: { file_path: filePath } }).then(function () {
      toast('편지를 archive/로 보관했어요.'); refresh();
    }).catch(function (e) { toast(e.message, true); });
  }

  function deleteAgent(agent) {
    if (!window.confirm("'" + agent.name + "' 주민을 마을에서 삭제할까요?\n부하 주민은 상관의 상관에게 연결돼요.")) return;
    api('/api/agents/' + encodeURIComponent(agent.id), { method: 'DELETE' }).then(function () {
      toast('주민을 삭제했어요.'); closeDrawer(); refresh();
    }).catch(function (e) { toast(e.message, true); });
  }

  function submitOrder(ev) {
    if (ev && ev.preventDefault) ev.preventDefault();
    var agent = selectedAgent();
    if (!agent) return;
    var text = $('#order-text').value.trim();
    if (!text) { toast('지시 내용을 입력해 주세요.', true); return; }
    var from = $('#order-from').value || null;
    var cb = $('#order-cascade');
    var cascade = !cb.disabled && cb.checked;
    api('/api/tasks', { method: 'POST', body: { instruction: text, to_agent_id: agent.id, from_agent_id: from, cascade: cascade } })
      .then(function (res) {
        $('#order-text').value = '';
        var n = res && res.created ? res.created.length : 1;
        toast(n > 1 ? (agent.name + '에게 지시를 보냈어요 (부하 포함 ' + n + '건)') : (agent.name + '에게 지시를 보냈어요'));
        refresh();
      }).catch(function (e) { toast(e.message, true); });
  }

  function submitCollab(ev) {
    if (ev && ev.preventDefault) ev.preventDefault();
    var agent = selectedAgent();
    if (!agent) return;
    var to = $('#collab-to').value;
    var text = $('#collab-text').value.trim();
    if (!to) { toast('협업할 다른 주민이 없어요.', true); return; }
    if (!text) { toast('협업 요청 내용을 입력해 주세요.', true); return; }
    api('/api/tasks', { method: 'POST', body: { instruction: text, to_agent_id: to, from_agent_id: agent.id } })
      .then(function () {
        $('#collab-text').value = '';
        toast('협업 요청을 보냈어요'); refresh();
      }).catch(function (e) { toast(e.message, true); });
  }

  // ============================================================ 모달 (새 주민/편집)
  var CFG_FIELDS = {
    cli: [
      { key: 'command', label: '실행 명령 (PATH에 있는 이름, 예: claude)', type: 'text' },
      { key: 'args', label: '인자 (한 줄에 하나 · {prompt} 자리에 지시문이 들어가요)', type: 'lines' },
      { key: 'model', label: '모델 (비워 두면 CLI 기본값 · 예: claude-sonnet-4-5)', type: 'text' },
      { key: 'cwd', label: '작업 폴더 (비워 두면 현재 폴더)', type: 'text' },
      { key: 'timeout_s', label: '타임아웃(초)', type: 'number' },
      { key: 'folder', label: '우편함 받는 폴더 (선택, 예: to-claude)', type: 'text' }
    ],
    openai_compat: [
      { key: 'base_url', label: 'API 주소 (base_url, 예: https://api.meta.ai/v1)', type: 'text' },
      { key: 'model', label: '모델 이름', type: 'text' },
      { key: 'env_var', label: 'API 키 환경변수 이름 (.env에 넣은 변수 이름 · 키가 필요 없으면 비움)', type: 'text' },
      { key: 'temperature', label: 'temperature (0~1, 선택)', type: 'number', step: '0.1' },
      { key: 'max_tokens', label: 'max_tokens (선택)', type: 'number' },
      { key: 'timeout_s', label: '타임아웃(초)', type: 'number' },
      { key: 'system_prompt', label: '시스템 프롬프트 (비우면 기본)', type: 'textarea' }
    ],
    http_proxy: [
      { key: 'url', label: '요청 URL', type: 'text' },
      { key: 'method', label: 'HTTP 메서드', type: 'select', options: ['POST', 'GET', 'PUT', 'PATCH'] },
      { key: 'response_path', label: '응답에서 결과 꺼낼 경로 (점 표기 · 비우면 본문 전체 · 예: choices.0.message.content)', type: 'text' },
      { key: 'env_var', label: 'Bearer 토큰 환경변수 이름 (없으면 비움)', type: 'text' },
      { key: 'timeout_s', label: '타임아웃(초)', type: 'number' },
      { key: 'body_template', label: '요청 본문 JSON ({prompt} {title} {agent} 자리 사용)', type: 'json' }
    ],
    manual_handoff: [
      { key: 'app_name', label: '대상 AI 앱 이름', type: 'text' },
      { key: 'app_url', label: '앱 주소 (선택)', type: 'text' },
      { key: 'steps', label: '안내 단계 (한 줄에 하나)', type: 'lines' }
    ],
    bridge: [
      { key: 'folder', label: '보내는 폴더 (예: to-claude, to-gemini, to-pickle)', type: 'text' },
      { key: 'bridge_from', label: '편지 from 이름 (예: pickle)', type: 'text' },
      { key: 'bridge_to', label: '편지 to 이름 (예: claude-code)', type: 'text' },
      { key: 'app_name', label: '표시 이름 (선택)', type: 'text' }
    ]
  };

  function cfgFieldHtml(f, cfg) {
    var val = cfg ? cfg[f.key] : undefined;
    var textVal = '';
    if (f.type === 'lines') textVal = Array.isArray(val) ? val.join('\n') : (val || '');
    else if (f.type === 'json') textVal = val === undefined ? '' : JSON.stringify(val, null, 2);
    else textVal = (val === undefined || val === null) ? '' : String(val);

    if (f.type === 'textarea' || f.type === 'lines' || f.type === 'json') {
      var rows = f.type === 'json' ? 6 : (f.type === 'lines' ? 4 : 3);
      return '<label>' + esc(f.label) + '<textarea data-cfg="' + esc(f.key) + '" data-type="' + esc(f.type) + '" rows="' + rows + '">' + esc(textVal) + '</textarea></label>';
    }
    if (f.type === 'select') {
      var opts = (f.options || []).map(function (o) {
        return '<option value="' + esc(o) + '"' + (String(val) === o ? ' selected' : '') + '>' + esc(o) + '</option>';
      }).join('');
      return '<label>' + esc(f.label) + '<select data-cfg="' + esc(f.key) + '" data-type="select">' + opts + '</select></label>';
    }
    var inputType = f.type === 'number' ? 'number' : 'text';
    var step = f.step ? ' step="' + f.step + '"' : (f.type === 'number' ? ' step="any"' : '');
    return '<label>' + esc(f.label) + '<input type="' + inputType + '" data-cfg="' + esc(f.key) + '" data-type="' + esc(f.type) + '" value="' + esc(textVal) + '"' + step + '></label>';
  }

  function renderConfigFields(adapterType, cfg) {
    var defs = CFG_FIELDS[adapterType] || [];
    var box = $('#cfg-fields');
    if (!defs.length) { box.innerHTML = '<p class="hint">이 어댑터는 추가 설정이 없어요.</p>'; return; }
    box.innerHTML = defs.map(function (f) { return cfgFieldHtml(f, cfg || {}); }).join('');
  }

  function collectConfig(adapterType) {
    var base = (state.modal && adapterType === state.modal.originalType) ? clone(state.modal.originalConfig || {}) : {};
    $$('#cfg-fields [data-cfg]').forEach(function (el) {
      var key = el.dataset.cfg, kind = el.dataset.type, raw = el.value;
      var val;
      if (kind === 'number') {
        if (String(raw).trim() === '') { delete base[key]; return; }
        var n = Number(raw);
        if (isNaN(n)) throw new Error(key + '은(는) 숫자로 입력해 주세요.');
        val = n;
      } else if (kind === 'lines') {
        val = String(raw).split('\n').map(function (s) { return s.trim(); }).filter(function (s) { return s.length > 0; });
      } else if (kind === 'json') {
        try { val = String(raw).trim() ? JSON.parse(raw) : {}; }
        catch (e) { throw new Error(key + ' JSON 형식이 올바르지 않아요.'); }
      } else {
        val = String(raw).trim();
        if (val === '') { delete base[key]; return; }
      }
      base[key] = val;
    });
    return base;
  }

  function updateAdapterDesc() {
    var type = $('#f-adapter').value;
    var meta = null;
    state.adapterTypes.forEach(function (t) { if (t.value === type) meta = t; });
    $('#f-adapter-desc').textContent = meta ? (meta.label + ' — ' + meta.desc) : '';
  }

  // ---------- 스킨 선택 갤러리
  function renderSkinPicker(selected) {
    var box = $('#skin-picker');
    if (!box) return;
    var ids = (state.skins && state.skins.length) ? state.skins : SKIN_IDS_DEFAULT;
    var html = ['<button type="button" class="skin-chip' + (!selected ? ' active' : '') + '" data-skin="" role="option" aria-selected="' + (!selected ? 'true' : 'false') + '" title="자동 배정 — 어댑터·역할에 맞는 기본 캐릭터">' +
      '<span class="skin-auto" style="font-size:14px">자동</span><span class="skin-nm">자동 배정</span></button>'];
    ids.forEach(function (id) {
      var meta = skinInfo(id);
      var thumb = id === 'pickle'
        ? '<span class="skin-pick"><img src="/art/props/crown.webp" alt=""><span class="pick-face">ㅊ</span></span>'
        : '<img src="/art/' + esc(id) + '/portrait.webp' + ART_QS + '" alt="" loading="lazy" data-skin-thumb="' + esc(id) + '">';
      var act = (selected === id);
      html.push('<button type="button" class="skin-chip' + (act ? ' active' : '') + '" data-skin="' + esc(id) + '" role="option" aria-selected="' + (act ? 'true' : 'false') + '" title="' + esc(meta.name) + '">' +
        thumb + '<span class="skin-nm">' + esc(meta.short || meta.name) + '</span></button>');
    });
    box.innerHTML = html.join('');
    $$('img[data-skin-thumb]', box).forEach(function (img) {
      img.addEventListener('error', function () {
        var skin = img.getAttribute('data-skin-thumb');
        var sp = document.createElement('span');
        sp.className = 'pick-face';
        sp.style.cssText = 'width:34px;height:34px;border-radius:10px;background:#c9b68f;color:#3a2a17;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:15px;';
        sp.textContent = (skin || '?').replace('s_', '');
        if (img.parentNode) img.parentNode.replaceChild(sp, img);
      });
    });
  }
  function setSkinChoice(skin) {
    var input = $('#f-skin');
    if (input) input.value = skin || '';
    $$('#skin-picker .skin-chip').forEach(function (el) {
      var on = (el.dataset.skin || '') === (skin || '');
      el.classList.toggle('active', on);
      el.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    var nm = $('#f-skin-name');
    if (nm) nm.textContent = skin ? skinInfo(skin).name : '자동 배정';
  }

  function fillBossSelect(excludeId, selected) {
    var sel = $('#f-boss');
    var opts = ['<option value="">— 없음 (최상위) —</option>'];
    state.agents.forEach(function (a) {
      if (a.id === excludeId) return;
      opts.push('<option value="' + esc(a.id) + '">' + esc(a.name) + (a.role ? ' · ' + esc(a.role) : '') + '</option>');
    });
    sel.innerHTML = opts.join('');
    sel.value = '';
    state.agents.forEach(function (a) { if (a.id === selected && a.id !== excludeId) sel.value = a.id; });
  }

  function syncChiefFields() {
    var chief = $('#f-chief').checked;
    var boss = $('#f-boss');
    boss.disabled = chief;
    if (chief) boss.value = '';
  }

  function markActivePreset(key) {
    $$('#preset-chips .preset-chip').forEach(function (el) {
      el.classList.toggle('active', !!key && el.dataset.key === key);
    });
  }

  function renderPresetChips() {
    var box = $('#preset-chips');
    box.innerHTML = state.presets.map(function (p) {
      return '<button type="button" class="preset-chip" data-key="' + esc(p.key) + '" title="' + esc(p.note || '') + '">' +
        '<span>' + (p.label || p.key) + '</span></button>';
    }).join('');
  }

  function applyPreset(preset) {
    state.modal.originalType = preset.adapter_type;
    state.modal.originalConfig = clone(preset.config || {});
    state.modal.presetKey = preset.key;
    $('#f-name').value = preset.name || '';
    $('#f-role').value = preset.role || '';
    $('#f-color').value = normalizeColor(preset.color);
    $('#f-chief').checked = !!preset.is_chief;
    $('#f-invillage').checked = true;
    $('#f-adapter').value = preset.adapter_type;
    $('#f-note').textContent = preset.note || '';
    renderConfigFields(preset.adapter_type, preset.config || {});
    updateAdapterDesc();
    syncChiefFields();
    renderSkinPicker(preset.skin || '');
    setSkinChoice(preset.skin || '');
    markActivePreset(preset.key);
  }

  function openAgentModal(agent, preset) {
    state.modal = {
      mode: agent ? 'edit' : 'add',
      editingId: agent ? agent.id : null,
      originalType: agent ? agent.adapter_type : '',
      originalConfig: agent ? clone(agent.config || {}) : {},
      presetKey: null
    };
    $('#modal-title').textContent = agent ? ('주민 편집 — ' + agent.name) : '새 주민 추가';
    $('#preset-section').classList.toggle('hidden', !!agent);
    $('#modal-save').textContent = agent ? '변경 저장' : '주민 추가';

    var adapterSel = $('#f-adapter');
    adapterSel.innerHTML = state.adapterTypes.map(function (t) {
      return '<option value="' + esc(t.value) + '">' + esc(t.label) + '</option>';
    }).join('');

    var chief = null;
    state.agents.forEach(function (a) { if (a.is_chief) chief = a; });

    if (agent) {
      fillBossSelect(agent.id, agent.boss_id || '');
      $('#f-name').value = agent.name;
      $('#f-role').value = agent.role || '';
      $('#f-color').value = normalizeColor(agent.color);
      $('#f-chief').checked = !!agent.is_chief;
      $('#f-invillage').checked = !!agent.in_village;
      adapterSel.value = agent.adapter_type;
      $('#f-note').textContent = '';
      renderConfigFields(agent.adapter_type, agent.config || {});
      updateAdapterDesc();
      renderSkinPicker(agent.skin || '');
      setSkinChoice(agent.skin || '');
      markActivePreset(null);
    } else {
      fillBossSelect(null, chief ? chief.id : '');
      if (preset) applyPreset(preset);
      else if (state.presets.length) applyPreset(state.presets[0]);
      else {
        state.modal.originalType = 'manual_handoff';
        state.modal.originalConfig = { app_name: '외부 AI', app_url: '', steps: [] };
        $('#f-name').value = '새 주민'; $('#f-role').value = '에이전트'; $('#f-color').value = '#6ee7b7';
        $('#f-chief').checked = false; $('#f-invillage').checked = true;
        adapterSel.value = 'manual_handoff';
        renderConfigFields('manual_handoff', state.modal.originalConfig);
        updateAdapterDesc();
        renderSkinPicker('');
        setSkinChoice('');
      }
    }
    syncChiefFields();
    $('#modal').classList.remove('hidden');
    $('#modal').setAttribute('aria-hidden', 'false');
    if (!agent) {
      setTimeout(function () { var n = $('#f-name'); if (n && n.focus) { n.focus(); if (n.select) n.select(); } }, 60);
    }
  }

  function closeModal() {
    $('#modal').classList.add('hidden');
    $('#modal').setAttribute('aria-hidden', 'true');
    state.modal = null;
  }

  function saveAgent(ev) {
    if (ev && ev.preventDefault) ev.preventDefault();
    var m = state.modal;
    if (!m) return;
    var name = $('#f-name').value.trim();
    if (!name) { toast('이름을 입력해 주세요.', true); return; }
    var adapterType = $('#f-adapter').value;
    var config;
    try { config = collectConfig(adapterType); }
    catch (e) { toast(e.message, true); return; }
    var payload = {
      name: name,
      role: $('#f-role').value.trim(),
      adapter_type: adapterType,
      config: config,
      color: normalizeColor($('#f-color').value),
      skin: ($('#f-skin').value || '').trim(),
      is_chief: $('#f-chief').checked,
      in_village: $('#f-invillage').checked,
      boss_id: $('#f-boss').disabled ? null : ($('#f-boss').value || null)
    };
    var req;
    if (m.mode === 'edit') {
      req = api('/api/agents/' + encodeURIComponent(m.editingId), { method: 'PATCH', body: payload });
    } else {
      req = api('/api/agents', { method: 'POST', body: payload });
    }
    req.then(function () {
      toast(m.mode === 'edit' ? '주민 정보를 저장했어요.' : (name + ' 주민이 마을에 합류했어요!'));
      closeModal();
      state.drawerHash = null;
      refresh();
    }).catch(function (e) { toast(e.message, true); });
  }

  // ============================================================ 서버 종료
  function setShutdownModalOpen(open) {
    state.shutdownOpen = !!open;
    var m = $('#shutdown-modal');
    m.classList.toggle('hidden', !open);
    m.setAttribute('aria-hidden', open ? 'false' : 'true');
    if (open) {
      var btn = $('#shutdown-confirm');
      if (btn) { btn.disabled = false; btn.textContent = '종료'; }
      var cancel = $('#shutdown-cancel');
      if (cancel && cancel.focus) setTimeout(function () { try { cancel.focus(); } catch (e) { /* 무시 */ } }, 40);
    }
  }
  function openShutdownConfirm() {
    if (state.serverDown) return;
    setShutdownModalOpen(true);
  }
  function closeShutdownConfirm() { setShutdownModalOpen(false); }
  function probeHealth(timeoutMs) {
    return new Promise(function (resolve) {
      var done = false;
      var timer = setTimeout(function () { if (!done) { done = true; resolve(false); } }, timeoutMs || 1000);
      function finish(ok) { if (!done) { done = true; clearTimeout(timer); resolve(!!ok); } }
      fetch('/api/health', { cache: 'no-store' }).then(function (res) {
        return res.json().then(function (d) { finish(res.ok && d && d.ok); }, function () { finish(false); });
      }).catch(function () { finish(false); });
    });
  }
  function showShutdownScreen() {
    state.serverDown = true;
    state.shutdownOpen = false;
    var m = $('#shutdown-modal');
    m.classList.add('hidden');
    m.setAttribute('aria-hidden', 'true');
    var scr = $('#shutdown-screen');
    scr.classList.remove('hidden');
    scr.setAttribute('aria-hidden', 'false');
    var retry = $('#shutdown-retry');
    if (retry && retry.focus) setTimeout(function () { try { retry.focus(); } catch (e) { /* 무시 */ } }, 40);
  }
  function resetShutdownButton() {
    var btn = $('#shutdown-confirm');
    if (btn) { btn.disabled = false; btn.textContent = '종료'; }
  }
  function waitForServerDown(tries) {
    probeHealth(900).then(function (alive) {
      if (!alive) { showShutdownScreen(); return; }
      if (tries >= 5) { resetShutdownButton(); closeShutdownConfirm(); toast('서버를 종료하지 못했어요.', true); return; }
      setTimeout(function () { waitForServerDown(tries + 1); }, 300);
    });
  }
  function confirmShutdown() {
    var btn = $('#shutdown-confirm');
    if (btn) { btn.disabled = true; btn.textContent = '종료 중…'; }
    api('/api/shutdown', { method: 'POST' }).then(function (res) {
      if (res && res.ok) {
        // 서버는 응답을 돌려준 뒤 약 0.4초 후에 내려간다
        setTimeout(showShutdownScreen, 500);
      } else {
        resetShutdownButton();
        toast('서버를 종료하지 못했어요.', true);
      }
    }).catch(function (e) {
      // 응답을 받기 전에 연결이 끊겼을 수 있으니(서버가 먼저 내려감) 실제 상태를 확인한다
      if (e && e.name === 'TypeError') { waitForServerDown(0); return; }
      resetShutdownButton();
      closeShutdownConfirm();
      toast('서버를 종료하지 못했어요.' + (e && e.message ? ' ' + e.message : ''), true);
    });
  }
  function retryShutdownConnect() {
    probeHealth(1200).then(function (alive) {
      if (alive) { window.location.reload(); return; }
      toast('아직 서버가 꺼져 있어요. 바탕 화면의 Pickle AI Village 아이콘이나 start.bat 으로 다시 시작해 주세요.', true);
    });
  }

  // ============================================================ 이벤트 연결
  function bindEvents() {
    // 상단 버튼
    $('#btn-add').addEventListener('click', function () { openAgentModal(null, null); });
    $('#btn-shutdown').addEventListener('click', openShutdownConfirm);
    $('#shutdown-close').addEventListener('click', closeShutdownConfirm);
    $('#shutdown-cancel').addEventListener('click', closeShutdownConfirm);
    $('#shutdown-modal').addEventListener('click', function (ev) { if (ev.target === $('#shutdown-modal')) closeShutdownConfirm(); });
    $('#shutdown-confirm').addEventListener('click', confirmShutdown);
    $('#shutdown-retry').addEventListener('click', retryShutdownConnect);
    $('#btn-theme').addEventListener('click', toggleTheme);
    $('#btn-panels').addEventListener('click', togglePanels);
    $('#btn-org').addEventListener('click', openOrgModal);
    $('#org-close').addEventListener('click', closeOrgModal);
    $('#org-modal').addEventListener('click', function (ev) { if (ev.target === $('#org-modal')) closeOrgModal(); });
    $('#org-tree').addEventListener('click', function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest('[data-org-id]') : null;
      if (!btn) return;
      var id = btn.dataset.orgId;
      closeOrgModal();
      openDrawer(id);
    });
    $('#btn-sync').addEventListener('click', function () {
      api('/api/bridge/sync', { method: 'POST' }).then(function (res) {
        var b = res.bridge || {};
        if (!b.enabled) { toast('우편함이 미연결 상태예요. .env의 BRIDGE_DIR을 설정해 주세요.'); }
        else {
          var n = res.result && res.result.new ? res.result.new.length : 0;
          var r = res.result && res.result.replies ? res.result.replies.length : 0;
          toast('우편함 동기화 완료 · 새 편지 ' + n + '통' + (r ? (', 답장으로 완료 ' + r + '건') : ''));
        }
        refresh();
      }).catch(function (e) { toast(e.message, true); });
    });

    // 캔버스 클릭 → 주민 선택 (커진 캐릭터 히트박스에 맞춰 타원형 판정)
    canvas.addEventListener('click', function (ev) {
      if (suppressClick) { suppressClick = false; return; }
      var best = hitResidentAt(ev.clientX, ev.clientY);
      if (best) openDrawer(best.agent.id);
    });

    // 모바일/좁은 화면: 한 손가락 드래그로 마을 카메라 패닝
    canvas.addEventListener('pointerdown', onPointerDown);
    canvas.addEventListener('pointermove', onPointerMove);
    canvas.addEventListener('pointerup', onPointerUp);
    canvas.addEventListener('pointercancel', onPointerUp);
    canvas.addEventListener('pointerleave', onPointerUp);
    if (!window.PointerEvent) {
      canvas.addEventListener('touchstart', onTouchStart, { passive: true });
      canvas.addEventListener('touchmove', onTouchMove, { passive: false });
      canvas.addEventListener('touchend', onTouchEnd, { passive: true });
    }
    // 주민 드래그 이동(포인터가 캔버스·이름표 어디에 있든 이어지도록 window에서 추적)
    window.addEventListener('pointermove', onResidentPointerMove);
    window.addEventListener('pointerup', onResidentPointerUp);
    window.addEventListener('pointercancel', onResidentPointerCancel);
    window.addEventListener('blur', onResidentPointerCancel);

    // 드로어 닫기
    $('#drawer-backdrop').addEventListener('click', closeDrawer);

    // 드로어 위임 클릭
    $('#drawer').addEventListener('click', function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest('[data-act]') : null;
      if (!btn) return;
      var act = btn.dataset.act;
      var agent = selectedAgent();
      if (!agent) return;
      if (act === 'close') { closeDrawer(); return; }
      if (act === 'switch-tab') { setDrawerTab(btn.dataset.tab); return; }
      if (act === 'fill-chip') {
        var chipInput = $('#chat-input');
        if (chipInput) {
          chipInput.value = btn.dataset.text || '';
          if (chipInput.focus) chipInput.focus();
          autoSizeChatInput();
        }
        return;
      }
      if (act === 'copy-msg') {
        var msgTask = findChatTask(agent.id, btn.dataset.task);
        if (!msgTask) return;
        var msgKind = btn.dataset.kind;
        var msgText = msgKind === 'q' ? (msgTask.instruction || msgTask.title || '') : (msgTask.result || msgTask.error || '');
        copyText(msgText).then(function (ok) {
          toast(ok ? (msgKind === 'q' ? '질문을 복사했어요.' : '답변을 복사했어요.') : '복사에 실패했어요.', !ok);
        });
        return;
      }
      if (act === 'edit') { openAgentModal(agent, null); return; }
      if (act === 'skin') {
        openAgentModal(agent, null);
        setTimeout(function () {
          var pk = $('#skin-picker');
          if (pk && pk.scrollIntoView) { try { pk.scrollIntoView({ block: 'center' }); } catch (e) { /* 무시 */ } }
          var cur = pk ? pk.querySelector('.skin-chip.active') : null;
          if (cur && cur.focus) { try { cur.focus(); } catch (e2) { /* 무시 */ } }
        }, 80);
        return;
      }
      if (act === 'delete') { deleteAgent(agent); return; }
      if (act === 'reset-home') { resetAgentHome(agent); return; }
      if (act === 'test') { runTest(agent); return; }
      if (act === 'ack') { ackMail(agent); return; }
      if (act === 'jump') { openDrawer(btn.dataset.id); return; }
      if (act === 'open-usage') {
        setDrawerTab('settings');
        setTimeout(function () {
          var sec = $('#drawer-usage');
          if (sec && sec.scrollIntoView) { try { sec.scrollIntoView({ block: 'start' }); } catch (e) { /* 무시 */ } }
        }, 60);
        return;
      }
      if (act === 'save-model') { saveModel(agent); return; }
      if (act === 'copy-prompt') {
        var t = findTask(btn.dataset.task);
        var text = (t && ((t.meta || {}).handoff_prompt || t.instruction)) || '';
        copyText(text).then(function (ok) {
          toast(ok ? '지시문을 복사했어요. 해당 AI에 붙여넣어 주세요.' : '복사에 실패했어요. 지시문을 직접 선택해 복사해 주세요.', !ok);
        });
        return;
      }
      if (act === 'complete-task') {
        var taskId = btn.dataset.task;
        var card = btn.closest('.handoff-card') || $('#drawer');
        var ta = card && card.querySelector ? card.querySelector('textarea[data-draft="' + taskId + '"]') : null;
        if (!ta && card && card.querySelector) ta = card.querySelector('textarea[data-draft]');
        var result = (ta && ta.value ? ta.value : (state.drafts[taskId] || '')).trim();
        if (!result) { toast('결과를 붙여넣어 주세요.', true); return; }
        btn.disabled = true;
        api('/api/tasks/' + encodeURIComponent(taskId) + '/complete', { method: 'POST', body: { result: result } })
          .then(function () { delete state.drafts[taskId]; toast('완료로 보고했어요'); refresh(); })
          .catch(function (e) { btn.disabled = false; toast(e.message, true); });
        return;
      }
      if (act === 'cancel-task') { cancelTask(btn.dataset.task); return; }
    });

    // 드로어 입력(임시 저장)
    $('#drawer').addEventListener('input', function (ev) {
      var t = ev.target;
      if (t && t.matches && t.matches('textarea[data-draft]')) {
        state.drafts[t.dataset.draft] = t.value;
      }
      if (t && t.getAttribute && t.getAttribute('data-model') === 'custom') {
        var modelAgent = selectedAgent();
        if (modelAgent) state.modelDraft[modelAgent.id] = { choice: MODEL_CUSTOM, text: t.value };
      }
    });
    $('#drawer').addEventListener('change', function (ev) {
      var t = ev.target;
      if (!t || !t.getAttribute || t.getAttribute('data-model') !== 'select') return;
      var modelAgent = selectedAgent();
      if (!modelAgent) return;
      var box = $('#model-card');
      var custom = t.value === MODEL_CUSTOM;
      var wrap = box ? box.querySelector('[data-model="custom-wrap"]') : null;
      if (wrap && wrap.classList) wrap.classList.toggle('hidden', !custom);
      var inp = box ? box.querySelector('[data-model="custom"]') : null;
      state.modelDraft[modelAgent.id] = { choice: t.value, text: inp ? inp.value : '' };
      if (custom && inp && inp.focus) inp.focus();
    });

    // 드로어 폼
    $('#chat-form').addEventListener('submit', submitChat);
    $('#chat-input').addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter' && !ev.shiftKey && !ev.isComposing && ev.keyCode !== 229) {
        ev.preventDefault();
        submitChat(ev);
      }
    });
    $('#chat-input').addEventListener('input', autoSizeChatInput);
    $('#form-order').addEventListener('submit', submitOrder);
    $('#form-collab').addEventListener('submit', submitCollab);
    $('#order-text').addEventListener('keydown', function (ev) {
      if ((ev.ctrlKey || ev.metaKey) && ev.key === 'Enter') { ev.preventDefault(); submitOrder(ev); }
    });

    // 작업 목록 위임 클릭
    $('#task-list').addEventListener('click', function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest('[data-act]') : null;
      if (!btn) return;
      if (btn.dataset.act === 'open-task') {
        openDrawer(btn.dataset.agent);
        setDrawerTab('settings');
        setTimeout(function () {
          var el = document.querySelector('#drawer-active [data-task="' + btn.dataset.task + '"]');
          if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
          var ta = el && el.querySelector ? el.querySelector('textarea[data-draft]') : null;
          if (ta && ta.focus) ta.focus();
        }, 90);
      } else if (btn.dataset.act === 'cancel-task') {
        cancelTask(btn.dataset.id);
      }
    });

    // 우편함 보관
    $('#mailbox-list').addEventListener('click', function (ev) {
      var btn = ev.target && ev.target.closest ? ev.target.closest('[data-act="archive"]') : null;
      if (btn) archiveMail(btn.dataset.path);
    });

    // 모달
    $('#modal-close').addEventListener('click', closeModal);
    $('#modal-cancel').addEventListener('click', closeModal);
    $('#modal').addEventListener('click', function (ev) { if (ev.target === $('#modal')) closeModal(); });
    $('#preset-chips').addEventListener('click', function (ev) {
      var chip = ev.target && ev.target.closest ? ev.target.closest('.preset-chip') : null;
      if (!chip || !state.modal) return;
      var preset = null;
      state.presets.forEach(function (p) { if (p.key === chip.dataset.key) preset = p; });
      if (preset) { fillBossSelect(null, state.chief_id || ''); applyPreset(preset); }
    });
    $('#skin-picker').addEventListener('click', function (ev) {
      var chip = ev.target && ev.target.closest ? ev.target.closest('.skin-chip') : null;
      if (!chip) return;
      setSkinChoice(chip.dataset.skin || '');
    });
    $('#btn-skin-auto').addEventListener('click', function () { setSkinChoice(''); });
    $('#f-adapter').addEventListener('change', function () {
      if (!state.modal) return;
      var type = $('#f-adapter').value;
      if (type !== state.modal.originalType) {
        state.modal.originalType = type;
        state.modal.originalConfig = {};
      }
      $('#f-note').textContent = '';
      renderConfigFields(type, state.modal.originalConfig || {});
      updateAdapterDesc();
      markActivePreset(null);
    });
    $('#f-chief').addEventListener('change', syncChiefFields);
    $('#agent-form').addEventListener('submit', saveAgent);

    // 키보드
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') {
        if (state.shutdownOpen) closeShutdownConfirm();
        else if (!$('#modal').classList.contains('hidden')) closeModal();
        else if (state.orgOpen) closeOrgModal();
        else if (state.drawerOpen) closeDrawer();
        else if (bgm.panelOpen) bgmSetPanelOpen(false);
      }
    });

    // 탭 다시 보이면 새로고침
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) scheduleRefresh();
    });

    // 뷰포트 변화(창 크기·회전·주소창 표시 변화) 감지 → 캔버스 동적 리사이즈
    window.addEventListener('resize', onViewportChange);
    window.addEventListener('orientationchange', onViewportChange);
    if (typeof ResizeObserver !== 'undefined') {
      try {
        if (!view._ro) { view._ro = new ResizeObserver(function () { onViewportChange(); }); }
        view._ro.observe(canvas);
      } catch (e) { /* 구형 브라우저는 resize 이벤트만 사용 */ }
    }
  }

  // ------------------------------------------------------------ 카메라 패닝 상태
  var suppressClick = false;
  var pan = { active: false, id: null, lastX: 0, lastY: 0, moved: 0 };
  var BRIEF_TOUCH = null;

  function canPan() {
    return view.mobile || (view.visW < LW - 1) || (view.visH < LH - 1);
  }

  function panStart(clientX, clientY, pid) {
    if (!canPan()) return;
    pan.active = true; pan.id = pid; pan.lastX = clientX; pan.lastY = clientY; pan.moved = 0;
    if (canvas.classList) canvas.classList.add('panning');
  }
  function panMove(clientX, clientY) {
    if (!pan.active) return;
    var dx = clientX - pan.lastX, dy = clientY - pan.lastY;
    pan.lastX = clientX; pan.lastY = clientY;
    pan.moved += Math.abs(dx) + Math.abs(dy);
    if (pan.moved > 6) {
      view.camX -= dx / view.zoom; view.camY -= dy / view.zoom;
      clampCamera();
      updatePlaceTags();
    }
  }
  function panEnd() {
    if (!pan.active) return;
    pan.active = false; pan.id = null;
    if (canvas.classList) canvas.classList.remove('panning');
    if (pan.moved > 6) {
      suppressClick = true;
      setTimeout(function () { suppressClick = false; }, 350);
    }
  }
  // ------------------------------------------------------------ 주민 드래그 배치 (마우스·터치 공통 포인터)
  function canvasOrigin() {
    var rect = null;
    try { rect = canvas.getBoundingClientRect ? canvas.getBoundingClientRect() : null; } catch (e) { rect = null; }
    return { left: rect ? rect.left : 0, top: rect ? rect.top : 0 };
  }

  function hitResidentAt(clientX, clientY) {
    var o = canvasOrigin();
    var lx = screenToWorldX(clientX - o.left);
    var ly = screenToWorldY(clientY - o.top);
    var best = null, bestD = 1e9;
    sprites.forEach(function (sp) {
      if (!sp.agent || !sp.agent.in_village) return;
      var hw = Math.max(11, (sp.curW || 16) * 0.62), hh = Math.max(20, (sp.curH || 34) * 0.56);
      var cy = sp.y - hh * 0.9;
      var nx = (lx - sp.x) / hw, ny = (ly - cy) / hh;
      var d = nx * nx + ny * ny;
      if (d <= 1 && d < bestD) { best = sp; bestD = d; }
    });
    return best;
  }

  function setDragClasses(on) {
    if (canvas.classList) canvas.classList.toggle('dragging-resident', !!on);
    var stage = $('#stage');
    if (stage && stage.classList) stage.classList.toggle('dragging-resident', !!on);
    if (drag.id) {
      var tel = tagEls.get(drag.id);
      if (tel && tel.classList) tel.classList.toggle('dragging', !!on);
    }
  }

  function beginResidentDragPending(sp, ev, origin) {
    if (!sp || !sp.agent || !sp.agent.in_village) return false;
    if (ev.pointerType === 'mouse' && ev.button !== undefined && ev.button !== 0) return false;
    if (drag.pending || drag.active) return false;
    drag.pending = true; drag.active = false;
    drag.id = sp.agent.id; drag.origin = origin; drag.sp = sp;
    drag.pointerId = (ev.pointerId !== undefined) ? ev.pointerId : null;
    drag.startCX = ev.clientX; drag.startCY = ev.clientY;
    var o = canvasOrigin();
    var wx = screenToWorldX(ev.clientX - o.left), wy = screenToWorldY(ev.clientY - o.top);
    drag.grabDX = sp.x - wx; drag.grabDY = sp.y - wy;
    drag.tx = sp.x; drag.ty = sp.y;
    return true;
  }

  function enterDragMode() {
    if (!drag.pending || drag.active) return;
    var sp = drag.sp;
    if (!sp || !sp.agent) { cancelResidentDrag(); return; }
    drag.active = true;
    drag.origBaseX = sp.baseX; drag.origBaseY = sp.baseY;
    drag.origHomeX = (typeof sp.agent.home_x === 'number') ? sp.agent.home_x : null;
    drag.origHomeY = (typeof sp.agent.home_y === 'number') ? sp.agent.home_y : null;
    drag.tx = sp.x; drag.ty = sp.y;
    sp.vx = 0; sp.vy = 0;
    if (pan.active) panEnd();
    setDragClasses(true);
    try {
      var capEl = drag.origin === 'tag' ? drag.tagEl : canvas;
      if (capEl && capEl.setPointerCapture && drag.pointerId !== null) capEl.setPointerCapture(drag.pointerId);
    } catch (e) { /* 무시 */ }
  }

  function onResidentPointerMove(ev) {
    if (!drag.pending && !drag.active) return;
    if (drag.pointerId !== null && ev.pointerId !== undefined && ev.pointerId !== drag.pointerId) return;
    if (!drag.active) {
      var ddx = ev.clientX - drag.startCX, ddy = ev.clientY - drag.startCY;
      if (Math.sqrt(ddx * ddx + ddy * ddy) < DRAG_THRESHOLD) return;
      enterDragMode();
    }
    var sp = drag.sp;
    if (!sp) return;
    if (ev.cancelable && ev.preventDefault) ev.preventDefault();
    var o = canvasOrigin();
    var wx = screenToWorldX(ev.clientX - o.left), wy = screenToWorldY(ev.clientY - o.top);
    drag.tx = clampWorldX(wx + drag.grabDX);
    drag.ty = clampWorldY(wy + drag.grabDY);
    sp.baseX = drag.tx; sp.baseY = drag.ty;
  }

  function finishResidentDrag() {
    if (!drag.pending && !drag.active) return;
    var wasActive = drag.active;
    var sp = drag.sp, origin = drag.origin, id = drag.id;
    var prev = { home_x: drag.origHomeX, home_y: drag.origHomeY, baseX: drag.origBaseX, baseY: drag.origBaseY };
    drag.pending = false; drag.active = false;
    setDragClasses(false);
    drag.id = null; drag.origin = ''; drag.sp = null; drag.tagEl = null; drag.pointerId = null;
    if (!wasActive || !sp || !sp.agent) return;
    var x = Math.round(clampWorldX(drag.tx) * 10) / 10;
    var y = Math.round(clampWorldY(drag.ty) * 10) / 10;
    sp.x = x; sp.y = y; sp.baseX = x; sp.baseY = y; sp.vx = 0; sp.vy = 0;
    if (origin === 'tag') {
      suppressTagClick = true;
      setTimeout(function () { suppressTagClick = false; }, 350);
    } else {
      suppressClick = true;
      setTimeout(function () { suppressClick = false; }, 350);
    }
    var agent = findAgent(id);
    if (agent) saveAgentHome(agent, x, y, prev);
  }

  function cancelResidentDrag() {
    if (!drag.pending && !drag.active) return;
    var wasActive = drag.active, sp = drag.sp;
    drag.pending = false; drag.active = false;
    setDragClasses(false);
    if (wasActive && sp) {
      sp.baseX = drag.origBaseX; sp.baseY = drag.origBaseY;
      sp.x = sp.baseX; sp.y = sp.baseY; sp.vx = 0; sp.vy = 0;
    }
    drag.id = null; drag.origin = ''; drag.sp = null; drag.tagEl = null; drag.pointerId = null;
  }

  function onResidentPointerUp(ev) {
    if (!drag.pending && !drag.active) return;
    if (ev && drag.pointerId !== null && ev.pointerId !== undefined && ev.pointerId !== drag.pointerId) return;
    finishResidentDrag();
  }
  function onResidentPointerCancel(ev) {
    if (!drag.pending && !drag.active) return;
    if (ev && drag.pointerId !== null && ev.pointerId !== undefined && ev.pointerId !== drag.pointerId) return;
    cancelResidentDrag();
  }

  function onTagPointerDown(ev) {
    var el = ev && ev.currentTarget ? ev.currentTarget : null;
    if (!el || !el.dataset || !el.dataset.id) return;
    var sp = sprites.get(el.dataset.id);
    if (!sp || !sp.agent || !sp.agent.in_village) return;
    if (beginResidentDragPending(sp, ev, 'tag')) {
      drag.tagEl = el;
      if (el.setPointerCapture && ev.pointerId !== undefined) {
        try { el.setPointerCapture(ev.pointerId); } catch (e) { /* 무시 */ }
      }
    }
  }

  function saveAgentHome(agent, x, y, prev) {
    var id = agent.id;
    var name = agent.name;
    var ov = { x: x, y: y, prevX: prev.home_x, prevY: prev.home_y, origBaseX: prev.baseX, origBaseY: prev.baseY, pending: true };
    homeOverrides[id] = ov;
    var fresh = findAgent(id) || agent;
    fresh.home_x = x; fresh.home_y = y;
    state.drawerHash = null;
    if (state.drawerOpen) renderDrawerLive();
    api('/api/agents/' + encodeURIComponent(id), { method: 'PATCH', body: { home_x: x, home_y: y } })
      .then(function () {
        if (homeOverrides[id] !== ov) return; // 더 새로운 저장이 이어서 진행 중
        delete homeOverrides[id];
        var a = findAgent(id);
        if (a) { a.home_x = x; a.home_y = y; }
        state.drawerHash = null;
        if (state.drawerOpen) renderDrawerLive();
        toast(name + ' 위치를 저장했어요');
      })
      .catch(function (e) {
        if (homeOverrides[id] !== ov) return;
        delete homeOverrides[id];
        var a = findAgent(id);
        if (a) { a.home_x = ov.prevX; a.home_y = ov.prevY; }
        var sp = sprites.get(id);
        if (sp) { sp.baseX = ov.origBaseX; sp.baseY = ov.origBaseY; sp.x = ov.origBaseX; sp.y = ov.origBaseY; sp.vx = 0; sp.vy = 0; }
        ensureSprites();
        state.drawerHash = null;
        if (state.drawerOpen) renderDrawerLive();
        toast(e.message || '위치를 저장하지 못했어요', true);
      });
  }

  function resetAgentHome(agent) {
    var id = agent.id;
    var name = agent.name;
    var sp = sprites.get(id);
    var ov = { x: null, y: null, prevX: agent.home_x, prevY: agent.home_y,
      origBaseX: sp ? sp.baseX : null, origBaseY: sp ? sp.baseY : null, pending: true };
    homeOverrides[id] = ov;
    agent.home_x = null; agent.home_y = null;
    if (sp) { sp.vx = 0; sp.vy = 0; }
    ensureSprites();
    state.drawerHash = null;
    if (state.drawerOpen) renderDrawerLive();
    api('/api/agents/' + encodeURIComponent(id), { method: 'PATCH', body: { home_x: null, home_y: null } })
      .then(function () {
        if (homeOverrides[id] !== ov) return;
        delete homeOverrides[id];
        state.drawerHash = null;
        if (state.drawerOpen) renderDrawerLive();
        toast(name + ' 위치를 자동 배치로 되돌렸어요');
      })
      .catch(function (e) {
        if (homeOverrides[id] !== ov) return;
        delete homeOverrides[id];
        var a = findAgent(id);
        if (a) { a.home_x = ov.prevX; a.home_y = ov.prevY; }
        ensureSprites();
        state.drawerHash = null;
        if (state.drawerOpen) renderDrawerLive();
        toast(e.message || '위치를 초기화하지 못했어요', true);
      });
  }

  function onPointerDown(ev) {
    if (ev.pointerType === 'mouse' && ev.button !== undefined && ev.button !== 0) return;
    if (drag.pending || drag.active) return; // 다른 손가락·두 번째 포인터는 무시
    // 주민 위에서 누르면 카메라 패닝 대신 주민 드래그 후보로 분기
    var hit = hitResidentAt(ev.clientX, ev.clientY);
    if (hit && beginResidentDragPending(hit, ev, 'canvas')) {
      if (canvas.setPointerCapture && ev.pointerId !== undefined) {
        try { canvas.setPointerCapture(ev.pointerId); } catch (e) { /* 무시 */ }
      }
      return;
    }
    panStart(ev.clientX, ev.clientY, ev.pointerId);
    if (pan.active && canvas.setPointerCapture && ev.pointerId !== undefined) {
      try { canvas.setPointerCapture(ev.pointerId); } catch (e) { /* 무시 */ }
    }
  }
  function onPointerMove(ev) {
    if (!pan.active) return;
    if (pan.id !== null && ev.pointerId !== undefined && ev.pointerId !== pan.id) return;
    panMove(ev.clientX, ev.clientY);
  }
  function onPointerUp(ev) {
    if (!pan.active) return;
    if (ev && pan.id !== null && ev.pointerId !== undefined && ev.pointerId !== pan.id) return;
    panEnd();
  }
  function onTouchStart(ev) {
    if (!ev.touches || ev.touches.length !== 1) return;
    var t = ev.touches[0];
    var fe = { clientX: t.clientX, clientY: t.clientY, pointerId: undefined, pointerType: 'touch', button: 0 };
    var hit = hitResidentAt(t.clientX, t.clientY);
    if (hit && beginResidentDragPending(hit, fe, 'canvas')) return;
    panStart(t.clientX, t.clientY, 't');
  }
  function onTouchMove(ev) {
    if (!ev.touches || ev.touches.length !== 1) return;
    var t = ev.touches[0];
    if (drag.pending || drag.active) {
      if (ev.preventDefault) ev.preventDefault();
      onResidentPointerMove({ clientX: t.clientX, clientY: t.clientY, pointerId: undefined, cancelable: true, preventDefault: ev.preventDefault ? function () { ev.preventDefault(); } : undefined });
      return;
    }
    if (!pan.active) return;
    if (ev.preventDefault) ev.preventDefault();
    panMove(t.clientX, t.clientY);
  }
  function onTouchEnd() {
    if (drag.pending || drag.active) { finishResidentDrag(); return; }
    panEnd();
  }

  function applyPanelsDefault() {
    state.panelsHidden = !view.mobile;
    var layout = $('#layout');
    if (layout) layout.classList.toggle('panels-hidden', state.panelsHidden);
    var btn = $('#btn-panels');
    if (btn) btn.setAttribute('aria-pressed', state.panelsHidden ? 'false' : 'true');
  }

  // ============================================================ 마을 BGM 플레이어 (YouTube IFrame Player API)
  // 음원 추출·다운로드 없이 공식 https://www.youtube.com/iframe_api 로 브라우저에서 바로 재생한다.
  // 플레이어 iframe 은 display:none 이 되지 않도록 화면 안의 투명 도크(#bgm-dock)에 살려 두고,
  // '영상 미리보기'를 켜면 패널의 미리보기 자리로 옮겨 보여 준다.
  var BGM_YT_API = 'https://www.youtube.com/iframe_api';
  var BGM_LOOP_ORDER = ['off', 'all', 'one'];
  var BGM_LOOP_LABEL = { off: '끔', all: '전체', one: '한 곡' };
  var BGM_LOOP_ICON = { off: '🔁', all: '🔁', one: '🔂' };
  var BGM_STATUS_LABEL = {
    idle: '대기', loading: '불러오는 중…', playing: '재생 중', paused: '일시정지',
    buffering: '버퍼링…', cued: '재생 준비', ended: '재생 끝', error: '오류'
  };
  var bgm = {
    loaded: false, tracks: [],
    settings: { volume: 60, loop_mode: 'all', muted: false, last_track_id: null },
    index: -1, panelOpen: false, previewOpen: false,
    player: null, playerTrackId: null, playerSeq: 0, playSeq: 0,
    apiLoading: false, apiWaiters: [], apiPromise: null,
    state: 'idle', error: '', errorUrl: '', adding: false,
    saveTimer: null, pendingSave: {}
  };

  function bgmFindIndexById(id) {
    if (id === null || id === undefined) return -1;
    for (var i = 0; i < bgm.tracks.length; i++) {
      if (bgm.tracks[i].id === id) return i;
    }
    return -1;
  }

  function bgmCurrentTrack() {
    return (bgm.index >= 0 && bgm.index < bgm.tracks.length) ? bgm.tracks[bgm.index] : null;
  }

  function bgmIsPlayingState() {
    return bgm.state === 'playing' || bgm.state === 'buffering' || bgm.state === 'loading';
  }

  function bgmApplyData(data) {
    bgm.tracks = (data && data.tracks) ? data.tracks.slice() : [];
    var s = (data && data.settings) || {};
    bgm.settings = {
      volume: (typeof s.volume === 'number') ? s.volume : 60,
      loop_mode: s.loop_mode || 'all',
      muted: !!s.muted,
      last_track_id: (s.last_track_id === undefined) ? null : s.last_track_id
    };
    if (bgm.index < 0 || !bgmCurrentTrack()) {
      var li = bgmFindIndexById(bgm.settings.last_track_id);
      bgm.index = li >= 0 ? li : (bgm.tracks.length ? 0 : -1);
    } else {
      var ci = bgmFindIndexById(bgmCurrentTrack().id);
      bgm.index = ci >= 0 ? ci : (bgm.tracks.length ? 0 : -1);
    }
  }

  function bgmLoad() {
    return api('/api/bgm').then(function (data) {
      bgm.loaded = true;
      bgmApplyData(data);
      bgmRender();
    }).catch(function () { bgm.loaded = false; });
  }

  function bgmSaveSettings(patch) {
    return api('/api/bgm/settings', { method: 'PATCH', body: patch }).then(function (res) {
      if (res && res.settings) bgm.settings = res.settings;
    }).catch(function () { /* 설정 저장 실패는 조용히 넘어간다 */ });
  }

  function bgmQueueSave(patch, immediate) {
    Object.keys(patch).forEach(function (k) { bgm.pendingSave[k] = patch[k]; });
    if (bgm.saveTimer) { clearTimeout(bgm.saveTimer); bgm.saveTimer = null; }
    var flush = function () {
      var body = bgm.pendingSave;
      bgm.pendingSave = {};
      if (!Object.keys(body).length) return;
      bgmSaveSettings(body);
    };
    if (immediate) { flush(); return; }
    bgm.saveTimer = setTimeout(function () { bgm.saveTimer = null; flush(); }, 350);
  }

  function bgmEnsureApi() {
    if (window.YT && window.YT.Player) return Promise.resolve(window.YT);
    if (bgm.apiPromise) return bgm.apiPromise;
    bgm.apiPromise = new Promise(function (resolve, reject) {
      bgm.apiWaiters.push({ resolve: resolve, reject: reject });
      if (bgm.apiLoading) return;
      bgm.apiLoading = true;
      var settle = function (ok) {
        bgm.apiLoading = false;
        var waiters = bgm.apiWaiters;
        bgm.apiWaiters = [];
        if (ok && window.YT && window.YT.Player) {
          waiters.forEach(function (w) { w.resolve(window.YT); });
        } else {
          bgm.apiPromise = null;
          var err = new Error('YouTube 플레이어를 불러오지 못했어요. 인터넷 연결을 확인해 주세요.');
          waiters.forEach(function (w) { w.reject(err); });
        }
      };
      var prev = window.onYouTubeIframeAPIReady;
      window.onYouTubeIframeAPIReady = function () {
        try { if (typeof prev === 'function') prev(); } catch (e) { /* 무시 */ }
        settle(true);
      };
      var script = document.createElement('script');
      script.src = BGM_YT_API;
      script.async = true;
      script.onerror = function () { settle(false); };
      document.head.appendChild(script);
    });
    return bgm.apiPromise;
  }

  function bgmDestroyPlayer() {
    if (bgm.player) {
      try { bgm.player.destroy(); } catch (e) { /* 이미 사라진 플레이어 */ }
    }
    bgm.player = null;
    bgm.playerTrackId = null;
    var host = $('#bgm-player-host');
    if (host) host.innerHTML = '';
  }

  function bgmApplyVolume() {
    var p = bgm.player;
    if (!p) return;
    var v = parseInt(bgm.settings.volume, 10);
    if (isNaN(v)) v = 60;
    v = Math.max(0, Math.min(100, v));
    try { if (p.setVolume) p.setVolume(v); } catch (e) { /* 무시 */ }
    try {
      if (bgm.settings.muted) { if (p.mute) p.mute(); }
      else { if (p.unMute) p.unMute(); }
    } catch (e) { /* 무시 */ }
  }

  function bgmCreatePlayer(track, autoplay, seq) {
    bgmDestroyPlayer();
    var host = $('#bgm-player-host');
    if (!host) return Promise.reject(new Error('BGM 플레이어 자리를 찾지 못했어요.'));
    return bgmEnsureApi().then(function (YT) {
      return new Promise(function (resolve, reject) {
        if (seq !== bgm.playSeq) { resolve(null); return; }
        host.innerHTML = '';
        var el = document.createElement('div');
        bgm.playerSeq += 1;
        el.id = 'bgm-player-el-' + bgm.playerSeq;
        host.appendChild(el);
        var playerVars = {
          enablejsapi: 1,
          origin: window.location.origin,
          rel: 0,
          playsinline: 1,
          modestbranding: 1,
          controls: 1,
          fs: 0
        };
        var opts = {
          width: 200,
          height: 112,
          playerVars: playerVars,
          events: {
            onReady: function (ev) {
              if (seq !== bgm.playSeq) return;
              bgm.player = ev.target;
              bgm.playerTrackId = track.id;
              bgmApplyVolume();
              if (autoplay) {
                try { ev.target.playVideo(); } catch (e) { /* 무시 */ }
              }
              resolve(ev.target);
            },
            onStateChange: function (ev) { if (seq === bgm.playSeq) bgmOnStateChange(ev); },
            onError: function (ev) { if (seq === bgm.playSeq) bgmOnPlayerError(ev); }
          }
        };
        if (track.kind === 'playlist') {
          playerVars.listType = 'playlist';
          playerVars.list = track.playlist_id;
        } else {
          opts.videoId = track.youtube_id;
          if (track.playlist_id) playerVars.list = track.playlist_id;
        }
        try {
          bgm.player = new YT.Player(el.id, opts);
        } catch (e) {
          reject(new Error('YouTube 플레이어를 시작하지 못했어요.'));
        }
      });
    });
  }

  function bgmShowError(msg, url) {
    bgm.state = 'error';
    bgm.error = msg;
    bgm.errorUrl = url || '';
    bgmRender();
    toast(msg, true);
  }

  function bgmOnStateChange(ev) {
    var data = ev && ev.data;
    if (data === -1) { bgm.state = bgm.state === 'loading' ? 'loading' : 'idle'; }
    else if (data === 1) { bgm.state = 'playing'; bgm.error = ''; bgm.errorUrl = ''; }
    else if (data === 2) { bgm.state = 'paused'; }
    else if (data === 3) { bgm.state = 'buffering'; }
    else if (data === 5) { bgm.state = 'cued'; }
    else if (data === 0) { bgmOnEnded(); return; }
    bgmRender();
  }

  function bgmOnEnded() {
    var mode = bgm.settings.loop_mode || 'all';
    var n = bgm.tracks.length;
    if (!n) { bgm.state = 'ended'; bgmRender(); return; }
    if (mode === 'one') {
      try { if (bgm.player) { bgm.player.seekTo(0, true); bgm.player.playVideo(); } } catch (e) { /* 무시 */ }
      return;
    }
    if (mode === 'off') {
      if (bgm.index < n - 1) { bgmPlayIndex(bgm.index + 1, true); }
      else { bgm.state = 'ended'; bgmRender(); }
      return;
    }
    if (n === 1) {
      try { if (bgm.player) { bgm.player.seekTo(0, true); bgm.player.playVideo(); } } catch (e) { /* 무시 */ }
      return;
    }
    bgmPlayIndex((bgm.index + 1) % n, true);
  }

  function bgmOnPlayerError(ev) {
    var code = ev && ev.data;
    var track = bgmCurrentTrack();
    var msg;
    if (code === 100) {
      msg = '이 영상은 외부 재생이 제한되었거나 비공개·삭제된 영상이에요. 원본 YouTube에서 열어 주세요.';
    } else if (code === 101 || code === 150) {
      msg = '이 영상은 외부 재생이 제한된 영상이에요. 원본 YouTube에서 열어 주세요.';
    } else if (code === 5) {
      msg = '이 영상은 현재 브라우저에서 재생할 수 없어요. 원본 YouTube에서 열어 주세요.';
    } else {
      msg = '이 영상은 외부 재생이 제한된 영상이에요. 원본 YouTube에서 열어 주세요.';
    }
    bgmShowError(msg, track ? track.url : '');
  }

  function bgmPlayIndex(index, autoplay) {
    if (!bgm.tracks.length) { bgm.state = 'idle'; bgm.error = ''; bgmRender(); return; }
    var n = bgm.tracks.length;
    index = ((index % n) + n) % n;
    var track = bgm.tracks[index];
    bgm.index = index;
    bgm.error = '';
    bgm.errorUrl = '';
    bgm.state = 'loading';
    bgm.playSeq += 1;
    var seq = bgm.playSeq;
    if (bgm.settings.last_track_id !== track.id) {
      bgm.settings.last_track_id = track.id;
      bgmQueueSave({ last_track_id: track.id }, true);
    }
    bgmRender();
    bgmCreatePlayer(track, autoplay !== false, seq).then(function () {
      if (seq === bgm.playSeq) bgmRender();
    }).catch(function (e) {
      if (seq !== bgm.playSeq) return;
      bgmShowError((e && e.message) ? e.message : 'YouTube 플레이어를 불러오지 못했어요.', track.url);
    });
  }

  function bgmTogglePlay() {
    if (!bgm.tracks.length) { toast('먼저 유튜브 링크를 추가해 주세요.', true); return; }
    var track = bgmCurrentTrack();
    if (!track) return;
    if (bgm.state === 'loading' && bgm.player && bgm.playerTrackId !== track.id) return;
    if (!bgm.player || bgm.playerTrackId !== track.id) {
      bgmPlayIndex(bgm.index < 0 ? 0 : bgm.index, true);
      return;
    }
    try {
      var st = bgm.player.getPlayerState ? bgm.player.getPlayerState() : -1;
      if (st === 1 || st === 3) {
        bgm.player.pauseVideo();
      } else {
        if (st === 0) { try { bgm.player.seekTo(0, true); } catch (e2) { /* 무시 */ } }
        bgm.player.playVideo();
      }
    } catch (e) {
      bgmPlayIndex(bgm.index < 0 ? 0 : bgm.index, true);
    }
  }

  function bgmSelectIndex(i) {
    var track = bgm.tracks[i];
    if (!track) return;
    if (bgm.index === i && bgm.player && bgm.playerTrackId === track.id) {
      bgmTogglePlay();
      return;
    }
    bgmPlayIndex(i, true);
  }

  function bgmStep(delta) {
    if (!bgm.tracks.length) { toast('저장된 BGM이 없어요. 유튜브 링크를 먼저 추가해 주세요.', true); return; }
    var n = bgm.tracks.length;
    var base = bgm.index < 0 ? 0 : bgm.index;
    bgmPlayIndex(((base + delta) % n + n) % n, true);
  }

  function bgmCycleLoop() {
    var cur = bgm.settings.loop_mode || 'all';
    var next = BGM_LOOP_ORDER[(BGM_LOOP_ORDER.indexOf(cur) + 1) % BGM_LOOP_ORDER.length];
    bgm.settings.loop_mode = next;
    bgmQueueSave({ loop_mode: next }, true);
    bgmRender();
    toast('반복 모드: ' + BGM_LOOP_LABEL[next]);
  }

  function bgmToggleMute() {
    bgm.settings.muted = !bgm.settings.muted;
    bgmApplyVolume();
    bgmQueueSave({ muted: bgm.settings.muted }, true);
    bgmRender();
    toast(bgm.settings.muted ? '음소거했어요.' : '소리를 켰어요.');
  }

  function submitBgmAdd(ev) {
    if (ev && ev.preventDefault) ev.preventDefault();
    if (bgm.adding) return;
    var urlInput = $('#bgm-url');
    var titleInput = $('#bgm-title');
    var btn = $('#bgm-add-btn');
    var url = urlInput ? urlInput.value.trim() : '';
    var title = titleInput ? titleInput.value.trim() : '';
    if (!url) {
      toast('유튜브 영상·재생목록 링크를 붙여넣어 주세요.', true);
      if (urlInput && urlInput.focus) urlInput.focus();
      return;
    }
    bgm.adding = true;
    if (btn) btn.disabled = true;
    api('/api/bgm/tracks', { method: 'POST', body: { url: url, title: title } }).then(function (res) {
      if (res && res.tracks) bgm.tracks = res.tracks;
      if (res && res.settings) bgm.settings = res.settings;
      if (urlInput) urlInput.value = '';
      if (titleInput) titleInput.value = '';
      var added = res && res.track;
      var idx = added ? bgmFindIndexById(added.id) : -1;
      if (!bgmIsPlayingState() && idx >= 0) {
        bgmPlayIndex(idx, true);
        toast('BGM을 추가하고 재생을 시작했어요: ' + added.title);
      } else {
        if (bgm.index < 0 && bgm.tracks.length) bgm.index = 0;
        toast('플레이리스트에 추가했어요: ' + (added ? added.title : ''));
        bgmRender();
      }
    }).catch(function (e) {
      toast(e.message || 'BGM을 추가하지 못했어요.', true);
    }).then(function () {
      bgm.adding = false;
      if (btn) btn.disabled = false;
    });
  }

  function bgmDeleteTrack(id) {
    var curBefore = bgmCurrentTrack();
    var curId = curBefore ? curBefore.id : null;
    api('/api/bgm/tracks/' + encodeURIComponent(id), { method: 'DELETE' }).then(function (res) {
      if (res && res.tracks) bgm.tracks = res.tracks;
      if (res && res.settings) bgm.settings = res.settings;
      if (curId === id || bgm.playerTrackId === id) {
        var wasPlaying = bgmIsPlayingState();
        bgm.playSeq += 1;
        bgmDestroyPlayer();
        bgm.state = 'idle';
        bgm.error = '';
        bgm.errorUrl = '';
        if (bgm.tracks.length) {
          var li = bgmFindIndexById(bgm.settings.last_track_id);
          bgm.index = li >= 0 ? li : 0;
          if (wasPlaying) { bgmPlayIndex(bgm.index, true); }
        } else {
          bgm.index = -1;
        }
      } else {
        var ci = bgmFindIndexById(curId);
        bgm.index = ci >= 0 ? ci : (bgm.tracks.length ? 0 : -1);
      }
      toast('BGM을 삭제했어요.');
      bgmRender();
    }).catch(function (e) { toast(e.message || 'BGM을 삭제하지 못했어요.', true); });
  }

  function bgmSetPanelOpen(open) {
    bgm.panelOpen = !!open;
    var panel = $('#bgm-panel');
    if (panel) {
      panel.classList.toggle('hidden', !bgm.panelOpen);
      panel.setAttribute('aria-hidden', bgm.panelOpen ? 'false' : 'true');
    }
    var btn = $('#btn-bgm');
    if (btn) btn.setAttribute('aria-pressed', bgm.panelOpen ? 'true' : 'false');
    if (bgm.panelOpen && !bgm.loaded) bgmLoad();
    bgmRender();
    if (bgm.panelOpen) bgmPositionDock();
  }

  function bgmSetPreview(open) {
    bgm.previewOpen = !!open;
    var slot = $('#bgm-preview-slot');
    if (slot) slot.classList.toggle('show', bgm.previewOpen);
    var tgl = $('#bgm-preview-toggle');
    if (tgl) {
      tgl.setAttribute('aria-pressed', bgm.previewOpen ? 'true' : 'false');
      tgl.classList.toggle('active', bgm.previewOpen);
    }
    bgmPositionDock();
  }

  function bgmPositionDock() {
    var dock = $('#bgm-dock');
    var slot = $('#bgm-preview-slot');
    if (!dock) return;
    if (bgm.previewOpen && bgm.panelOpen && slot) {
      var r = slot.getBoundingClientRect();
      if (r.width > 10 && r.height > 10) {
        dock.classList.add('show');
        dock.setAttribute('aria-hidden', 'false');
        dock.style.left = Math.round(r.left) + 'px';
        dock.style.top = Math.round(r.top) + 'px';
        dock.style.width = Math.round(r.width) + 'px';
        dock.style.height = Math.round(r.height) + 'px';
        return;
      }
    }
    dock.classList.remove('show');
    dock.setAttribute('aria-hidden', 'true');
    dock.style.left = '';
    dock.style.top = '';
    dock.style.width = '';
    dock.style.height = '';
  }

  function bgmRenderList() {
    var box = $('#bgm-list');
    if (!box) return;
    if (!bgm.tracks.length) {
      box.innerHTML = '<div class="empty bgm-empty">아직 저장된 BGM이 없어요.<br>위에 유튜브 영상·재생목록 링크를 붙여넣고 <b>추가</b>를 눌러 보세요.</div>';
      return;
    }
    box.innerHTML = bgm.tracks.map(function (t, i) {
      var active = i === bgm.index;
      var playing = active && (bgm.state === 'playing' || bgm.state === 'buffering');
      var kindTag = t.kind === 'playlist' ? '재생목록' : (t.playlist_id ? '영상 + 재생목록' : '영상');
      return '<div class="bgm-item' + (active ? ' active' : '') + (playing ? ' playing' : '') + '">' +
        '<button type="button" class="bgm-item-play" data-bgm-act="play" data-bgm-index="' + i + '" title="' + esc(t.title) + ' 재생">' +
          '<span class="bgm-item-ico" aria-hidden="true">' + (playing ? '♪' : '▶') + '</span>' +
          '<span class="bgm-item-main"><span class="bgm-item-title">' + esc(t.title) + '</span>' +
          '<span class="bgm-item-meta">' + kindTag + (t.youtube_id ? ' · ' + esc(t.youtube_id) : '') + '</span></span>' +
        '</button>' +
        '<button type="button" class="bgm-item-del" data-bgm-act="del" data-bgm-id="' + t.id + '" aria-label="' + esc(t.title) + ' 삭제" title="삭제">✕</button>' +
      '</div>';
    }).join('');
  }

  function bgmRender() {
    var track = bgmCurrentTrack();
    var isPlaying = bgm.state === 'playing' || bgm.state === 'buffering';
    var btn = $('#btn-bgm');
    if (btn) {
      btn.classList.toggle('playing', isPlaying);
      btn.setAttribute('aria-pressed', bgm.panelOpen ? 'true' : 'false');
    }
    var titleEl = $('#bgm-now-title');
    if (titleEl) titleEl.textContent = track ? track.title : '재생할 BGM을 추가해 보세요';
    var subEl = $('#bgm-now-sub');
    if (subEl) {
      subEl.textContent = track
        ? (track.kind === 'playlist' ? '재생목록' : (track.playlist_id ? '영상 + 재생목록' : '영상'))
        : '';
    }
    var stEl = $('#bgm-status');
    if (stEl) {
      stEl.textContent = BGM_STATUS_LABEL[bgm.state] || '대기';
      stEl.className = 'bgm-status ' + bgm.state;
    }
    var playBtn = $('#bgm-play');
    if (playBtn) {
      playBtn.textContent = isPlaying ? '⏸' : '▶';
      playBtn.setAttribute('aria-label', isPlaying ? '일시정지' : '재생');
      playBtn.setAttribute('title', isPlaying ? '일시정지' : '재생');
    }
    var empty = !bgm.tracks.length;
    var prev = $('#bgm-prev');
    var next = $('#bgm-next');
    if (prev) prev.disabled = empty;
    if (next) next.disabled = empty;
    var loopMode = bgm.settings.loop_mode || 'all';
    var loopBtn = $('#bgm-loop');
    if (loopBtn) {
      loopBtn.textContent = BGM_LOOP_ICON[loopMode] || '🔁';
      loopBtn.classList.toggle('active', loopMode !== 'off');
      loopBtn.setAttribute('title', '반복 모드: ' + (BGM_LOOP_LABEL[loopMode] || '전체') + ' (누르면 변경)');
      loopBtn.setAttribute('aria-label', '반복 모드: ' + (BGM_LOOP_LABEL[loopMode] || '전체'));
    }
    var loopLbl = $('#bgm-loop-label');
    if (loopLbl) {
      loopLbl.textContent = '반복: ' + (BGM_LOOP_LABEL[loopMode] || '전체') +
        (loopMode === 'one' ? ' (한 곡 반복)' : loopMode === 'off' ? ' (반복 안 함)' : ' (전체 반복)');
    }
    var muteBtn = $('#bgm-mute');
    if (muteBtn) {
      muteBtn.textContent = bgm.settings.muted ? '🔇' : '🔊';
      muteBtn.classList.toggle('active', !!bgm.settings.muted);
      muteBtn.setAttribute('aria-pressed', bgm.settings.muted ? 'true' : 'false');
      muteBtn.setAttribute('title', bgm.settings.muted ? '음소거 해제' : '음소거');
    }
    var vol = $('#bgm-volume');
    var volVal = $('#bgm-volume-val');
    if (vol && document.activeElement !== vol) vol.value = String(bgm.settings.volume);
    if (volVal) volVal.textContent = String(bgm.settings.volume);
    var errBox = $('#bgm-error');
    var errText = $('#bgm-error-text');
    var errLink = $('#bgm-error-link');
    if (errBox && errText && errLink) {
      var hasErr = !!bgm.error;
      errBox.classList.toggle('hidden', !hasErr);
      if (hasErr) {
        errText.textContent = bgm.error;
        var link = bgm.errorUrl || (track ? track.url : '');
        if (link) { errLink.href = link; errLink.classList.remove('hidden'); }
        else { errLink.classList.add('hidden'); }
      }
    }
    var openLink = $('#bgm-open-link');
    if (openLink) {
      if (track && track.url) { openLink.href = track.url; openLink.classList.remove('hidden'); }
      else { openLink.classList.add('hidden'); }
    }
    bgmRenderList();
    bgmPositionDock();
  }

  function bgmImeGuard(ev) {
    // 한글 IME 조합 중 Enter 로 폼이 일찍 전송되지 않게 막는다
    if (ev.key === 'Enter' && (ev.isComposing || ev.keyCode === 229)) ev.preventDefault();
  }

  function bindBgmEvents() {
    var openBtn = $('#btn-bgm');
    if (openBtn) openBtn.addEventListener('click', function () { bgmSetPanelOpen(!bgm.panelOpen); });
    var closeBtn = $('#bgm-close');
    if (closeBtn) closeBtn.addEventListener('click', function () { bgmSetPanelOpen(false); });
    var playBtn = $('#bgm-play');
    if (playBtn) playBtn.addEventListener('click', bgmTogglePlay);
    var prevBtn = $('#bgm-prev');
    if (prevBtn) prevBtn.addEventListener('click', function () { bgmStep(-1); });
    var nextBtn = $('#bgm-next');
    if (nextBtn) nextBtn.addEventListener('click', function () { bgmStep(1); });
    var loopBtn = $('#bgm-loop');
    if (loopBtn) loopBtn.addEventListener('click', bgmCycleLoop);
    var muteBtn = $('#bgm-mute');
    if (muteBtn) muteBtn.addEventListener('click', bgmToggleMute);
    var vol = $('#bgm-volume');
    if (vol) {
      vol.addEventListener('input', function () {
        var v = parseInt(vol.value, 10);
        if (isNaN(v)) v = 0;
        v = Math.max(0, Math.min(100, v));
        bgm.settings.volume = v;
        var out = $('#bgm-volume-val');
        if (out) out.textContent = String(v);
        bgmApplyVolume();
        bgmQueueSave({ volume: v });
      });
      vol.addEventListener('change', function () { bgmQueueSave({ volume: bgm.settings.volume }, true); });
    }
    var form = $('#bgm-add-form');
    if (form) form.addEventListener('submit', submitBgmAdd);
    var urlInput = $('#bgm-url');
    if (urlInput) urlInput.addEventListener('keydown', bgmImeGuard);
    var titleInput = $('#bgm-title');
    if (titleInput) titleInput.addEventListener('keydown', bgmImeGuard);
    var previewBtn = $('#bgm-preview-toggle');
    if (previewBtn) previewBtn.addEventListener('click', function () { bgmSetPreview(!bgm.previewOpen); });
    var list = $('#bgm-list');
    if (list) {
      list.addEventListener('click', function (ev) {
        var el = ev.target && ev.target.closest ? ev.target.closest('[data-bgm-act]') : null;
        if (!el) return;
        if (el.dataset.bgmAct === 'play') {
          var i = parseInt(el.dataset.bgmIndex, 10);
          if (!isNaN(i)) bgmSelectIndex(i);
        } else if (el.dataset.bgmAct === 'del') {
          var id = parseInt(el.dataset.bgmId, 10);
          if (!isNaN(id)) bgmDeleteTrack(id);
        }
      });
    }
    var panel = $('#bgm-panel');
    if (panel) panel.addEventListener('scroll', bgmPositionDock);
    window.addEventListener('resize', bgmPositionDock);
  }

  // ============================================================ SSE + 시작
  function registerServiceWorker() {
    // PWA 설치 아이콘(Chrome·Samsung Internet) 지원 — 파일이 없거나 http LAN 주소여도 조용히 넘어간다
    if (typeof navigator === 'undefined' || !('serviceWorker' in navigator)) return;
    try {
      navigator.serviceWorker.register('/sw.js').catch(function () { /* 무시 */ });
    } catch (e) { /* 무시 */ }
  }

  function connectSSE() {
    if (typeof EventSource === 'undefined') return;
    try {
      var es = new EventSource('/api/events');
      es.addEventListener('state', function () { scheduleRefresh(); });
      es.onopen = function () { state.sseOk = true; };
      es.onerror = function () { state.sseOk = false; };
    } catch (e) { state.sseOk = false; }
  }

  function init() {
    bindEvents();
    bindBgmEvents();
    registerServiceWorker();
    resizeCanvas();
    loadArtManifest();
    buildArt();
    applyThemeFromPref();
    applyPanelsDefault();
    bgmLoad();
    bgmRender();
    requestAnimationFrame(loop);
    api('/api/presets').then(function (res) {
      state.presets = (res && res.presets) || [];
      state.adapterTypes = (res && res.adapter_types) || [];
      if (res && res.skins && res.skins.length) state.skins = res.skins.slice();
      renderPresetChips();
      if (state.modal) renderSkinPicker($('#f-skin') ? $('#f-skin').value : '');
    }).catch(function () { /* 나중에 state.adapter_types로 채워짐 */ });
    refresh().then(function () {
      connectSSE();
      setInterval(function () { if (!state.sseOk) scheduleRefresh(); }, 4000);
      setInterval(function () { scheduleRefresh(); }, 15000);
    });
  }

  // 디버그/검증용 훅 (테스트 하네스에서 뷰포트·카메라 상태를 읽는다)
  try {
    if (typeof window !== 'undefined') {
      window.__villageDebug = {
        view: function () {
          return { w: view.w, h: view.h, dpr: view.dpr, zoom: view.zoom, camX: view.camX, camY: view.camY,
            visX0: view.visX0, visX1: view.visX1, visY0: view.visY0, visY1: view.visY1, mobile: view.mobile, sceneryScale: SCENERY_SCALE };
        },
        panBy: function (dx, dy) {
          view.camX -= dx / view.zoom; view.camY -= dy / view.zoom;
          clampCamera(); updatePlaceTags();
          return window.__villageDebug.view();
        },
        resize: function () { resizeCanvas(); return window.__villageDebug.view(); },
        hitPoint: function (id) {
          var sp = sprites.get(id);
          if (!sp || !sp.agent) return null;
          var hh = Math.max(20, (sp.curH || 34) * 0.56);
          var wx = sp.x, wy = sp.y - hh * 0.9;
          var o = canvasOrigin();
          return { clientX: o.left + worldToScreenX(wx), clientY: o.top + worldToScreenY(wy), wx: wx, wy: wy };
        },
        spritePos: function (id) {
          var sp = sprites.get(id);
          if (!sp) return null;
          return { x: sp.x, y: sp.y, baseX: sp.baseX, baseY: sp.baseY, curH: sp.curH, curW: sp.curW };
        },
        dragState: function () { return { pending: drag.pending, active: drag.active, id: drag.id, tx: drag.tx, ty: drag.ty }; },
        homeOf: function (id) { var a = findAgent(id); return a ? { home_x: a.home_x, home_y: a.home_y } : null; }
      };
    }
  } catch (e) { /* 무시 */ }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
