/* 피클 AI 마을 — 프론트엔드 (외부 라이브러리 없이 자체 렌더링) */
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

  var STATUS_LABEL = { working: '일하는 중', needs_input: '확인 필요', idle: '쉬는 중' };
  var STATUS_IND = { working: '⚙️', needs_input: '✋', idle: '💤' };
  var TASK_LABEL = {
    queued: '⏳ 대기', working: '🟢 진행 중', waiting_manual: '✋ 입력 대기',
    done: '✅ 완료', failed: '❌ 실패', cancelled: '🚫 취소'
  };
  var ADAPTER_LABEL = {
    cli: 'CLI', openai_compat: 'OpenAI 호환 API', http_proxy: 'HTTP 프록시',
    manual_handoff: '수동 핸드오프', bridge: '우편함 편지'
  };
  var ADAPTER_ICON = { cli: '💻', openai_compat: '🔑', http_proxy: '🔌', manual_handoff: '📋', bridge: '📮' };

  var state = {
    agents: [], tasks: [], messages: [], mailbox_events: [],
    bridge: null, bridge_last_sync: null, stats: { working: 0, needs_input: 0, idle: 0 },
    chief_id: null, version: 0,
    adapterTypes: [], presets: [],
    selectedId: null, drawerOpen: false, drawerHash: null,
    diag: {}, drafts: {}, taskSignatures: {}, historySignatures: {},
    modal: null, sseOk: false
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

  // ============================================================ 마을 캔버스
  var LW = 480, LH = 320, SCALE = 2;
  var canvas = $('#village');
  var ctx = canvas.getContext('2d');
  var scenery = null;
  var sprites = new Map();
  var tagEls = new Map();
  var chiefPos = { x: 240, y: 136 };
  var slots = [
    [150, 152], [332, 152], [108, 204], [194, 232], [286, 232],
    [372, 206], [164, 270], [312, 268], [66, 258], [414, 196],
    [58, 150], [424, 152], [138, 128], [344, 128], [240, 206],
    [240, 262], [92, 298], [208, 300], [290, 300]
  ];

  function mulberry32(a) {
    return function () {
      a |= 0; a = a + 0x6D2B79F5 | 0;
      var t = Math.imul(a ^ a >>> 15, 1 | a);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }

  function buildScenery() {
    scenery = document.createElement('canvas');
    scenery.width = LW * SCALE; scenery.height = LH * SCALE;
    var c = scenery.getContext('2d');
    c.setTransform(SCALE, 0, 0, SCALE, 0, 0);
    var rng = mulberry32(20261225);

    // 잔디
    c.fillStyle = '#8ccf72';
    c.fillRect(0, 0, LW, LH);
    for (var gy = 0; gy < LH; gy += 16) {
      for (var gx = 0; gx < LW; gx += 16) {
        if (((gx / 16) + (gy / 16)) % 2 === 0) {
          c.fillStyle = 'rgba(120, 190, 95, .35)';
          c.fillRect(gx, gy, 16, 16);
        }
      }
    }
    // 풀숲
    for (var i = 0; i < 220; i++) {
      var tx = Math.floor(rng() * (LW - 6)) + 2, ty = Math.floor(rng() * (LH - 8)) + 4;
      c.fillStyle = rng() > 0.5 ? '#6fb65a' : '#79c064';
      c.fillRect(tx, ty, 2, 4); c.fillRect(tx + 3, ty + 1, 2, 3);
    }

    // 광장
    c.fillStyle = '#ead9ad';
    c.beginPath(); c.ellipse(240, 182, 168, 88, 0, 0, Math.PI * 2); c.fill();
    c.strokeStyle = '#d4c08a'; c.lineWidth = 3; c.stroke();
    c.fillStyle = '#f2e5c1';
    c.beginPath(); c.ellipse(240, 182, 132, 66, 0, 0, Math.PI * 2); c.fill();

    // 길
    c.fillStyle = '#e4d3a4';
    c.fillRect(58, 124, 364, 20);
    c.fillRect(228, 100, 24, 44);

    // 연못
    c.fillStyle = '#7cc4ea';
    c.beginPath(); c.ellipse(402, 272, 54, 28, 0, 0, Math.PI * 2); c.fill();
    c.strokeStyle = '#5aa7d2'; c.lineWidth = 3; c.stroke();
    c.fillStyle = 'rgba(255,255,255,.45)';
    c.beginPath(); c.ellipse(388, 265, 16, 5, -0.3, 0, Math.PI * 2); c.fill();
    c.beginPath(); c.ellipse(414, 277, 10, 3, -0.2, 0, Math.PI * 2); c.fill();
    // 연잎
    c.fillStyle = '#4fa25a';
    c.beginPath(); c.ellipse(420, 266, 7, 4, 0, 0, Math.PI * 2); c.fill();
    c.beginPath(); c.ellipse(380, 281, 6, 3.5, 0, 0, Math.PI * 2); c.fill();

    // 꽃
    var flowerColors = ['#ffffff', '#ffd166', '#ff9fc0', '#c4b5fd'];
    for (var f = 0; f < 46; f++) {
      var ang = rng() * Math.PI * 2, rr = 110 + rng() * 78;
      var fx = 240 + Math.cos(ang) * rr, fy = 182 + Math.sin(ang) * rr * 0.56;
      if (fx < 30 || fx > 450 || fy < 120 || fy > 308) continue;
      c.fillStyle = flowerColors[Math.floor(rng() * flowerColors.length)];
      c.fillRect(fx, fy, 3, 3);
      c.fillStyle = '#4d8f3f'; c.fillRect(fx + 1, fy + 3, 1, 3);
    }

    // 나무 (테두리)
    var trees = [
      [16, 58], [18, 120], [14, 196], [22, 252], [16, 302],
      [46, 24], [102, 20], [160, 24], [318, 20], [378, 24], [438, 22],
      [466, 66], [462, 136], [466, 210], [58, 312], [128, 314], [232, 316], [304, 310]
    ];
    trees.forEach(function (p) { drawTree(c, p[0], p[1], 12 + (p[0] % 4)); });

    // 집 그리기
    drawPostOffice(c);
    drawHouse(c, 40, 86, 72, 38, '#ffe9c4', '#f2b84b', '#8a5a33', '#9ad8ff', 70, 100);
    drawHouse(c, 368, 86, 72, 38, '#e4eef9', '#5b8def', '#6b4a2e', '#ffe28a', 398, 100);
    // 작업장 표지판(망치)
    c.fillStyle = '#4b5563'; c.fillRect(430, 64, 2, 18); c.fillStyle = '#f59e0b'; c.fillRect(425, 62, 12, 5);

    // 울타리 (왼쪽 아래)
    c.fillStyle = '#c9a36a';
    for (var px = 30; px < 74; px += 10) c.fillRect(px, 282, 3, 14);
    c.fillRect(28, 286, 48, 3);

    // 카페트? 촌장 깃발
    c.fillStyle = '#8a5a33'; c.fillRect(240, 12, 3, 20);
    c.fillStyle = '#34d399'; c.fillRect(243, 12, 18, 10);
    c.fillStyle = '#0f766e'; c.fillRect(248, 15, 8, 4);
  }

  function drawTree(c, x, y, r) {
    c.fillStyle = 'rgba(20,50,20,.22)';
    c.beginPath(); c.ellipse(x, y + 4, r * 0.9, 4, 0, 0, Math.PI * 2); c.fill();
    c.fillStyle = '#7a5230'; c.fillRect(x - 3, y - 12, 6, 16);
    c.fillStyle = '#3f8f4f';
    c.beginPath(); c.arc(x, y - 22, r, 0, Math.PI * 2); c.fill();
    c.fillStyle = '#4fa85c';
    c.beginPath(); c.arc(x - r * 0.35, y - 26, r * 0.62, 0, Math.PI * 2); c.fill();
    c.fillStyle = '#63b86e';
    c.beginPath(); c.arc(x + r * 0.3, y - 28, r * 0.42, 0, Math.PI * 2); c.fill();
  }

  function drawHouse(c, x, y, w, h, wall, roof, door, win, doorX, topY) {
    // 그림자
    c.fillStyle = 'rgba(20,40,20,.2)';
    c.beginPath(); c.ellipse(x + w / 2, y + h + 2, w / 2 + 2, 6, 0, 0, Math.PI * 2); c.fill();
    // 몸체
    c.fillStyle = wall; c.fillRect(x, y, w, h);
    c.strokeStyle = 'rgba(60,40,20,.35)'; c.lineWidth = 2; c.strokeRect(x, y, w, h);
    // 지붕
    c.fillStyle = roof;
    c.beginPath(); c.moveTo(x - 8, y + 2); c.lineTo(x + w / 2, topY); c.lineTo(x + w + 8, y + 2); c.closePath(); c.fill();
    c.strokeStyle = 'rgba(40,25,10,.3)'; c.lineWidth = 2; c.stroke();
    // 문
    c.fillStyle = door; c.fillRect(doorX - 7, y + h - 24, 14, 24);
    c.fillStyle = '#facc15'; c.fillRect(doorX + 3, y + h - 13, 2, 2);
    // 창문
    c.fillStyle = win; c.fillRect(x + 8, y + 10, 15, 13);
    c.strokeStyle = 'rgba(60,40,20,.5)'; c.lineWidth = 1.5; c.strokeRect(x + 8, y + 10, 15, 13);
    c.beginPath(); c.moveTo(x + 15.5, y + 10); c.lineTo(x + 15.5, y + 23); c.moveTo(x + 8, y + 16.5); c.lineTo(x + 23, y + 16.5); c.stroke();
    c.fillStyle = win; c.fillRect(x + w - 23, y + 10, 15, 13);
    c.strokeStyle = 'rgba(60,40,20,.5)'; c.strokeRect(x + w - 23, y + 10, 15, 13);
  }

  function drawPostOffice(c) {
    // 그림자
    c.fillStyle = 'rgba(20,40,20,.22)';
    c.beginPath(); c.ellipse(240, 104, 56, 8, 0, 0, Math.PI * 2); c.fill();
    // 몸체
    c.fillStyle = '#fff8e8'; c.fillRect(192, 50, 96, 52);
    c.strokeStyle = 'rgba(60,40,20,.4)'; c.lineWidth = 2; c.strokeRect(192, 50, 96, 52);
    // 지붕
    c.fillStyle = '#2fbf8a';
    c.beginPath(); c.moveTo(180, 52); c.lineTo(240, 18); c.lineTo(300, 52); c.closePath(); c.fill();
    c.strokeStyle = '#0f766e'; c.lineWidth = 2; c.stroke();
    c.fillStyle = 'rgba(255,255,255,.25)';
    c.beginPath(); c.moveTo(196, 50); c.lineTo(240, 24); c.lineTo(240, 34); c.lineTo(210, 50); c.closePath(); c.fill();
    // 현판
    c.fillStyle = '#0f3d2d'; c.fillRect(204, 56, 72, 12);
    // 탑(시계)
    c.fillStyle = '#fff8e8'; c.fillRect(232, 24, 16, 14);
    c.strokeStyle = 'rgba(60,40,20,.4)'; c.strokeRect(232, 24, 16, 14);
    c.fillStyle = '#34d399'; c.beginPath(); c.arc(240, 31, 4.5, 0, Math.PI * 2); c.fill();
    c.strokeStyle = '#0f3d2d'; c.lineWidth = 1.2;
    c.beginPath(); c.moveTo(240, 31); c.lineTo(240, 28); c.moveTo(240, 31); c.lineTo(242.5, 32.5); c.stroke();
    // 문
    c.fillStyle = '#8a5a33'; c.fillRect(232, 76, 16, 26);
    c.fillStyle = '#facc15'; c.fillRect(244, 90, 2, 2);
    // 둥근 창
    c.fillStyle = '#bde7ff'; c.beginPath(); c.arc(240, 68, 6, 0, Math.PI * 2); c.fill();
    c.strokeStyle = 'rgba(60,40,20,.45)'; c.stroke();
    // 우체통
    c.fillStyle = '#e2534b'; c.fillRect(270, 86, 11, 13);
    c.fillStyle = '#8f2a25'; c.fillRect(272, 89, 7, 2);
    c.fillStyle = '#5b3a1e'; c.fillRect(274, 99, 3, 6);
  }

  // ------------------------------------------------------------ 주민 스프라이트
  function ensureSprites() {
    var inVillage = state.agents.filter(function (a) { return a.in_village; })
      .slice().sort(function (a, b) { return (a.sort_order || 0) - (b.sort_order || 0); });
    var slotPtr = 0;
    inVillage.forEach(function (a) {
      var sp = sprites.get(a.id);
      if (!sp) {
        sp = {
          x: 0, y: 0, baseX: 0, baseY: 0, vx: 0, vy: 0,
          phase: Math.random() * 10, seed: sprites.size + 1, radius: 8, init: false
        };
        sprites.set(a.id, sp);
      }
      sp.agent = a;
      if (a.is_chief) {
        sp.baseX = chiefPos.x; sp.baseY = chiefPos.y; sp.radius = 4;
      } else {
        var slot = slots[slotPtr % slots.length]; slotPtr++;
        sp.baseX = slot[0]; sp.baseY = slot[1]; sp.radius = 9;
      }
      if (!sp.init) { sp.x = sp.baseX; sp.y = sp.baseY; sp.init = true; }
    });
    var alive = {};
    inVillage.forEach(function (a) { alive[a.id] = true; });
    Array.from(sprites.keys()).forEach(function (id) { if (!alive[id]) sprites.delete(id); });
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

  function drawResidentSprite(c, sp, t) {
    var agent = sp.agent;
    if (!agent) return;
    var st = agent.status;
    var bob = 0;
    if (st === 'working') bob = Math.abs(Math.sin(t * 7 + sp.phase)) * 1.6;
    else if (st === 'needs_input') bob = Math.abs(Math.sin(t * 4 + sp.phase)) * 1.6;
    else bob = Math.sin(t * 1.6 + sp.phase) * 0.5;

    var x = sp.x, y = sp.y - bob;
    var col = agent.color || '#6ee7b7';

    // 그림자
    c.fillStyle = 'rgba(20,40,20,.28)';
    c.beginPath(); c.ellipse(sp.x, sp.y + 1, 11, 4, 0, 0, Math.PI * 2); c.fill();

    // 발
    c.fillStyle = '#3b3f52';
    c.fillRect(x - 5.5, y - 5, 4.5, 5); c.fillRect(x + 1, y - 5, 4.5, 5);
    // 몸통
    c.fillStyle = col; c.fillRect(x - 8, y - 17, 16, 12);
    c.fillStyle = lighten(col, 0.28); c.fillRect(x - 8, y - 17, 16, 3);
    c.fillStyle = darken(col, 0.72); c.fillRect(x - 8, y - 7, 16, 2);
    // 팔
    c.fillStyle = darken(col, 0.8);
    c.fillRect(x - 11, y - 15, 3, 6); c.fillRect(x + 8, y - 15, 3, 6);
    // 머리
    c.fillStyle = '#ffe0bd'; c.fillRect(x - 7, y - 28, 14, 12);
    c.fillStyle = 'rgba(150,90,40,.25)'; c.fillRect(x - 7, y - 17, 14, 1.5);
    // 눈
    c.fillStyle = '#2b2118';
    c.fillRect(x - 4, y - 23.5, 2, 2.5); c.fillRect(x + 2, y - 23.5, 2, 2.5);
    // 입
    c.fillStyle = '#c76b5a';
    if (st === 'working') c.fillRect(x - 1.5, y - 19.5, 3, 1.5);
    else if (st === 'needs_input') { c.beginPath(); c.arc(x, y - 19, 2, 0, Math.PI); c.fill(); }
    else c.fillRect(x - 1, y - 19.5, 2, 1);

    // 모자/머리 (seed로 4종)
    var variant = sp.seed % 4;
    if (agent.is_chief) {
      // 촌장: 민트색 모자 + 왕관 + 'ㅊ' 휘장
      c.fillStyle = '#34d399'; c.fillRect(x - 8.5, y - 32, 17, 5.5);
      c.fillStyle = '#0f766e'; c.fillRect(x - 8.5, y - 27.2, 17, 1.4);
      c.fillStyle = '#fbbf24';
      c.beginPath(); c.moveTo(x - 5, y - 32); c.lineTo(x - 4, y - 36); c.lineTo(x - 2, y - 33.5); c.lineTo(x, y - 37); c.lineTo(x + 2, y - 33.5); c.lineTo(x + 4, y - 36); c.lineTo(x + 5, y - 32); c.closePath(); c.fill();
      c.fillStyle = '#052e22';
      c.font = 'bold 10px sans-serif'; c.textAlign = 'center'; c.textBaseline = 'middle';
      c.fillText('ㅊ', x, y - 11.5);
    } else if (variant === 0) {
      c.fillStyle = col; c.fillRect(x - 8.5, y - 31.5, 17, 5);
      c.fillStyle = darken(col, 0.8); c.fillRect(x + 3, y - 28, 7, 2);
    } else if (variant === 1) {
      c.fillStyle = darken(col, 0.85); c.fillRect(x - 8.5, y - 32.5, 17, 6);
      c.fillStyle = '#ffffff'; c.fillRect(x - 2, y - 35, 4, 3);
    } else if (variant === 2) {
      c.fillStyle = darken(col, 0.65); c.fillRect(x - 8, y - 30, 16, 4);
      c.fillStyle = '#ff9fc0';
      c.fillRect(x - 12, y - 32, 4, 4); c.fillRect(x - 10, y - 34, 3, 3);
    } else {
      c.fillStyle = col; c.fillRect(x - 9, y - 32.5, 18, 8);
      c.fillStyle = '#ffe0bd'; c.fillRect(x - 5, y - 27.5, 10, 4);
      c.fillStyle = '#2b2118';
      c.fillRect(x - 4, y - 23.5, 2, 2.5); c.fillRect(x + 2, y - 23.5, 2, 2.5);
    }
  }

  function drawScene(t) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    if (scenery) ctx.drawImage(scenery, 0, 0);
    ctx.setTransform(SCALE, 0, 0, SCALE, 0, 0);
    var list = Array.from(sprites.values()).sort(function (a, b) { return a.y - b.y; });
    for (var i = 0; i < list.length; i++) drawResidentSprite(ctx, list[i], t);
  }

  var lastFrame = performance.now();
  function loop(now) {
    var dt = Math.min(0.05, Math.max(0.001, (now - lastFrame) / 1000));
    lastFrame = now;
    var t = now / 1000;
    sprites.forEach(function (sp) {
      if (!sp.agent) return;
      var st = sp.agent.status;
      if (st === 'working') {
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
      } else {
        var k = Math.min(1, dt * 4);
        sp.x += (sp.baseX - sp.x) * k;
        sp.y += (sp.baseY - sp.y) * k;
      }
      var el = tagEls.get(sp.agent.id);
      if (el) {
        el.style.left = (sp.x / LW * 100).toFixed(2) + '%';
        el.style.top = ((sp.y - 33) / LH * 100).toFixed(2) + '%';
      }
    });
    drawScene(t);
    requestAnimationFrame(loop);
  }

  // ------------------------------------------------------------ 주민 태그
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
        el.addEventListener('click', function () { openDrawer(a.id); });
        layer.appendChild(el);
        tagEls.set(a.id, el);
      }
      el.className = 'res-tag ' + a.status + (a.is_chief ? ' chief' : '');
      el.setAttribute('aria-label', a.name + ' · ' + (STATUS_LABEL[a.status] || a.status));
      el.innerHTML = '<span class="dot"></span><span class="nm">' + (a.is_chief ? '👑 ' : '') + esc(a.name) + '</span><span class="ind">' + (STATUS_IND[a.status] || '') + '</span>';
    });
    // 마을 밖 주민
    var outside = state.agents.filter(function (a) { return !a.in_village; });
    if (!outside.length) { tray.innerHTML = ''; tray.classList.add('hidden'); return; }
    tray.classList.remove('hidden');
    tray.innerHTML = '<span class="outside-tray-title">🏕 마을 밖</span>' + outside.map(function (a) {
      return '<button type="button" class="res-tag ' + esc(a.status) + '" data-id="' + esc(a.id) + '">' +
        '<span class="dot"></span><span class="nm">' + esc(a.name) + '</span><span class="ind">' + (STATUS_IND[a.status] || '') + '</span></button>';
    }).join('');
    $$('.res-tag', tray).forEach(function (el) {
      el.addEventListener('click', function () { openDrawer(el.dataset.id); });
    });
  }
  function a_inVillage(id) {
    var a = findAgent(id);
    return !!(a && a.in_village);
  }

  // ============================================================ 렌더: HUD/목록
  function renderCounts() {
    $('#cnt-working').textContent = state.stats.working || 0;
    $('#cnt-needs').textContent = state.stats.needs_input || 0;
    $('#cnt-idle').textContent = state.stats.idle || 0;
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
      if (m.bridge_file) return '📮 우편함 편지 배달됨: ' + m.bridge_file + ' — 답장 대기 중';
      if (m.app_name) return '📋 ' + m.app_name + ' · 수동 핸드오프 — 결과를 붙여넣어 주세요';
      return '✋ 사용자 입력 대기 중';
    }
    if (t.status === 'failed') return '❌ ' + (t.error || '실패');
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
        '<span>' + (e.direction === 'in' ? '📥' : '📤') + '</span>' +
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
  }

  // ============================================================ 상세 드로어
  function selectedAgent() { return state.selectedId ? findAgent(state.selectedId) : null; }

  function openDrawer(id) {
    if (!findAgent(id)) return;
    state.selectedId = id;
    state.drawerOpen = true;
    state.drawerHash = null;
    var drawer = $('#drawer');
    drawer.classList.add('open');
    drawer.setAttribute('aria-hidden', 'false');
    $('#drawer-backdrop').classList.remove('hidden');
    renderDrawerLive();
  }

  function closeDrawer() {
    state.drawerOpen = false;
    state.selectedId = null;
    var drawer = $('#drawer');
    drawer.classList.remove('open');
    drawer.setAttribute('aria-hidden', 'true');
    $('#drawer-backdrop').classList.add('hidden');
  }

  function renderDrawerLive() {
    var agent = selectedAgent();
    if (!agent) { closeDrawer(); return; }
    var hash = JSON.stringify([agent.id, agent.name, agent.role, agent.color, agent.status, agent.adapter_type, agent.config,
      agent.boss_id, agent.in_village, agent.is_chief, agent.mail_pending, agent.status_detail]);
    if (hash !== state.drawerHash) {
      state.drawerHash = hash;
      renderDrawerHead(agent);
      renderDrawerInfo(agent);
      updateFormOptions(agent);
    }
    renderDrawerActive(agent);
    renderDrawerHistory(agent);
  }

  function renderDrawerHead(agent) {
    var boss = agent.boss_id ? findAgent(agent.boss_id) : null;
    $('#drawer-head').innerHTML =
      '<div class="dh-avatar" style="border-color:' + normalizeColor(agent.color) + '">' + (agent.is_chief ? '👑' : (ADAPTER_ICON[agent.adapter_type] || '🤖')) + '</div>' +
      '<div class="dh-main">' +
        '<div class="dh-name">' + esc(agent.name) + (agent.is_chief ? ' <span class="pill done">👑 촌장</span>' : '') + '</div>' +
        '<div class="dh-role">' + esc(agent.role || '역할 없음') + '</div>' +
        '<div class="dh-badges">' +
          '<span class="pill ' + esc(agent.status) + '">' + (STATUS_IND[agent.status] || '') + ' ' + (STATUS_LABEL[agent.status] || esc(agent.status)) + '</span>' +
          '<span class="pill queued">' + (ADAPTER_ICON[agent.adapter_type] || '') + ' ' + esc(ADAPTER_LABEL[agent.adapter_type] || agent.adapter_type) + '</span>' +
          (agent.in_village ? '' : '<span class="pill cancelled">🏕 마을 밖</span>') +
          (boss ? '<span class="pill">상관: ' + esc(boss.name) + '</span>' : '') +
        '</div>' +
      '</div>' +
      '<div class="dh-actions">' +
        '<button type="button" class="btn small" data-act="test">🩺 연결 진단</button>' +
        '<button type="button" class="btn small" data-act="edit">✏️ 편집</button>' +
        (agent.is_chief ? '' : '<button type="button" class="btn small danger" data-act="delete">🗑 삭제</button>') +
        '<button type="button" class="btn small ghost" data-act="close" style="margin-left:auto">닫기 ✕</button>' +
      '</div>';
  }

  function configSummary(agent) {
    var c = agent.config || {};
    var rows = [];
    var t = agent.adapter_type;
    if (t === 'cli') {
      var args = Array.isArray(c.args) ? c.args : [];
      rows.push(['실행 명령', [c.command || '(미설정)'].concat(args).join(' ')]);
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
    } else if (t === 'manual_handoff') {
      rows.push(['대상 앱', c.app_name || agent.name]);
      if (c.app_url) rows.push(['앱 주소', c.app_url]);
    } else if (t === 'bridge') {
      rows.push(['우편함 폴더', c.folder || '(미설정)']);
      rows.push(['편지 from → to', (c.bridge_from || 'village') + ' → ' + (c.bridge_to || '-')]);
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
        '<b>' + (diag.ok ? '✅ ' : '⚠️ ') + esc(diag.summary || '') + '</b>' +
        (diag.checks && diag.checks.length ? '<ul>' + diag.checks.map(function (chk) {
          return '<li>' + (chk.ok ? '✔' : '✘') + ' ' + esc(chk.name) + ' — ' + esc(chk.detail || '') + '</li>';
        }).join('') + '</ul>' : '') +
      '</div>';
    }
    $('#drawer-info').innerHTML =
      (agent.mail_pending ? '<div class="mailbox-alert">📮 새 편지가 도착했어요! <button type="button" class="btn tiny" data-act="ack">확인 완료</button></div>' : '') +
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
        '<div class="hc-head"><span class="pill waiting_manual">✋ 답장 대기</span> <b>' + esc(t.title) + '</b></div>' +
        '<div>📮 우편함에 편지를 넣었어요: <code>' + esc(m.bridge_file) + '</code><br>' +
          '상대가 <code>reply_to</code>에 이 편지를 달아 답장하면 자동으로 완료돼요. 먼저 결과를 받았다면 아래에 붙여넣어도 돼요.</div>' +
        '<textarea rows="3" data-draft="' + esc(t.id) + '" placeholder="받은 답장/결과를 여기에 붙여넣기">' + draft + '</textarea>' +
        '<div class="hc-row">' +
          '<button type="button" class="btn small primary" data-act="complete-task" data-task="' + esc(t.id) + '">✅ 완료 보고</button>' +
          '<button type="button" class="btn small" data-act="cancel-task" data-task="' + esc(t.id) + '">취소</button>' +
        '</div>' +
      '</div>';
    }
    if (t.status === 'waiting_manual') {
      var prompt = m.handoff_prompt || t.instruction || '';
      var steps = Array.isArray(m.steps) ? m.steps : [];
      var app = m.app_name || '외부 AI';
      var urlBtn = m.app_url ? '<a class="btn small" href="' + esc(m.app_url) + '" target="_blank" rel="noopener">↗ ' + esc(app) + ' 열기</a>' : '';
      return '<div class="handoff-card" data-task="' + esc(t.id) + '">' +
        '<div class="hc-head"><span class="pill waiting_manual">✋ 수동 입력 필요</span> <b>' + esc(t.title) + '</b></div>' +
        '<div class="muted">대상: ' + esc(app) + '</div>' +
        (steps.length ? '<ol class="hc-steps">' + steps.map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('') + '</ol>' : '') +
        '<pre class="hc-prompt">' + esc(prompt) + '</pre>' +
        '<div class="hc-row">' +
          '<button type="button" class="btn small" data-act="copy-prompt" data-task="' + esc(t.id) + '">📋 지시 복사</button>' +
          urlBtn +
          '<button type="button" class="btn small" data-act="cancel-task" data-task="' + esc(t.id) + '">취소</button>' +
        '</div>' +
        '<textarea rows="3" data-draft="' + esc(t.id) + '" placeholder="해당 AI의 결과를 여기에 붙여넣고 완료 보고를 눌러 주세요">' + draft + '</textarea>' +
        '<button type="button" class="btn small primary" data-act="complete-task" data-task="' + esc(t.id) + '">✅ 결과 제출 · 완료 보고</button>' +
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
      box.innerHTML = '<h3>✋ 진행 중인 작업</h3><div class="empty">지금 진행 중인 작업이 없어요. 아래에서 지시를 보내 보세요!</div>';
      return;
    }
    box.innerHTML = '<h3>✋ 진행 중인 작업</h3>' + active.map(renderActiveTaskCard).join('');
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

  // ============================================================ 액션
  function refresh() {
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
    state.agents = data.agents || [];
    state.tasks = data.tasks || [];
    state.messages = data.messages || [];
    state.mailbox_events = data.mailbox_events || [];
    state.bridge = data.bridge || null;
    state.bridge_last_sync = data.bridge_last_sync || null;
    state.stats = data.stats || { working: 0, needs_input: 0, idle: 0 };
    state.chief_id = data.chief_id || null;
    state.version = data.version || 0;
    if (data.adapter_types && data.adapter_types.length) state.adapterTypes = data.adapter_types;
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
    ev.preventDefault();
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
        toast(n > 1 ? (agent.name + '에게 지시를 보냈어요 (부하 포함 ' + n + '건)') : (agent.name + '에게 지시를 보냈어요 📨'));
        refresh();
      }).catch(function (e) { toast(e.message, true); });
  }

  function submitCollab(ev) {
    ev.preventDefault();
    var agent = selectedAgent();
    if (!agent) return;
    var to = $('#collab-to').value;
    var text = $('#collab-text').value.trim();
    if (!to) { toast('협업할 다른 주민이 없어요.', true); return; }
    if (!text) { toast('협업 요청 내용을 입력해 주세요.', true); return; }
    api('/api/tasks', { method: 'POST', body: { instruction: text, to_agent_id: to, from_agent_id: agent.id } })
      .then(function () {
        $('#collab-text').value = '';
        toast('협업 요청을 보냈어요 🤝'); refresh();
      }).catch(function (e) { toast(e.message, true); });
  }

  // ============================================================ 모달 (새 주민/편집)
  var CFG_FIELDS = {
    cli: [
      { key: 'command', label: '실행 명령 (PATH에 있는 이름, 예: claude)', type: 'text' },
      { key: 'args', label: '인자 (한 줄에 하나 · {prompt} 자리에 지시문이 들어가요)', type: 'lines' },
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
    $('#f-adapter-desc').textContent = meta ? (meta.icon + ' ' + meta.label + ' — ' + meta.desc) : '';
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
        '<span>' + (p.emoji || '✨') + '</span><span>' + esc(p.label) + '</span></button>';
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
      return '<option value="' + esc(t.value) + '">' + esc(t.icon) + ' ' + esc(t.label) + '</option>';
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
      }
    }
    syncChiefFields();
    $('#modal').classList.remove('hidden');
    $('#modal').setAttribute('aria-hidden', 'false');
    if (!agent) {
      setTimeout(function () { var n = $('#f-name'); if (n) { n.focus(); n.select(); } }, 60);
    }
  }

  function closeModal() {
    $('#modal').classList.add('hidden');
    $('#modal').setAttribute('aria-hidden', 'true');
    state.modal = null;
  }

  function saveAgent(ev) {
    ev.preventDefault();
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
      toast(m.mode === 'edit' ? '주민 정보를 저장했어요.' : (name + ' 주민이 마을에 합류했어요! 🏡'));
      closeModal();
      state.drawerHash = null;
      refresh();
    }).catch(function (e) { toast(e.message, true); });
  }

  // ============================================================ 이벤트 연결
  function bindEvents() {
    // 상단 버튼
    $('#btn-add').addEventListener('click', function () { openAgentModal(null, null); });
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

    // 캔버스 클릭 → 주민 선택
    canvas.addEventListener('click', function (ev) {
      var rect = canvas.getBoundingClientRect();
      var lx = (ev.clientX - rect.left) / rect.width * LW;
      var ly = (ev.clientY - rect.top) / rect.height * LH;
      var best = null, bestD = 1e9;
      sprites.forEach(function (sp) {
        if (!sp.agent || !sp.agent.in_village) return;
        var dx = lx - sp.x, dy = ly - (sp.y - 16);
        var d = Math.sqrt(dx * dx + dy * dy * 0.85 * 0.85);
        if (d < 24 && d < bestD) { best = sp; bestD = d; }
      });
      if (best) openDrawer(best.agent.id);
    });

    // 드로어 닫기
    $('#drawer-backdrop').addEventListener('click', closeDrawer);

    // 드로어 위임 클릭
    $('#drawer').addEventListener('click', function (ev) {
      var btn = ev.target.closest('[data-act]');
      if (!btn) return;
      var act = btn.dataset.act;
      var agent = selectedAgent();
      if (!agent) return;
      if (act === 'close') { closeDrawer(); return; }
      if (act === 'edit') { openAgentModal(agent, null); return; }
      if (act === 'delete') { deleteAgent(agent); return; }
      if (act === 'test') { runTest(agent); return; }
      if (act === 'ack') { ackMail(agent); return; }
      if (act === 'jump') { openDrawer(btn.dataset.id); return; }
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
        var card = btn.closest('[data-task]');
        var ta = card ? card.querySelector('textarea[data-draft]') : null;
        var result = ta ? ta.value.trim() : '';
        if (!result) { toast('결과를 붙여넣어 주세요.', true); return; }
        api('/api/tasks/' + encodeURIComponent(taskId) + '/complete', { method: 'POST', body: { result: result } })
          .then(function () { delete state.drafts[taskId]; toast('완료로 보고했어요 ✅'); refresh(); })
          .catch(function (e) { toast(e.message, true); });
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
    });

    // 드로어 폼
    $('#form-order').addEventListener('submit', submitOrder);
    $('#form-collab').addEventListener('submit', submitCollab);
    $('#order-text').addEventListener('keydown', function (ev) {
      if ((ev.ctrlKey || ev.metaKey) && ev.key === 'Enter') { ev.preventDefault(); submitOrder(ev); }
    });

    // 작업 목록 위임 클릭
    $('#task-list').addEventListener('click', function (ev) {
      var btn = ev.target.closest('[data-act]');
      if (!btn) return;
      if (btn.dataset.act === 'open-task') {
        openDrawer(btn.dataset.agent);
        setTimeout(function () {
          var el = document.querySelector('#drawer-active [data-task="' + btn.dataset.task + '"]');
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
          var ta = el ? el.querySelector('textarea[data-draft]') : null;
          if (ta) ta.focus();
        }, 90);
      } else if (btn.dataset.act === 'cancel-task') {
        cancelTask(btn.dataset.id);
      }
    });

    // 우편함 보관
    $('#mailbox-list').addEventListener('click', function (ev) {
      var btn = ev.target.closest('[data-act="archive"]');
      if (btn) archiveMail(btn.dataset.path);
    });

    // 모달
    $('#modal-close').addEventListener('click', closeModal);
    $('#modal-cancel').addEventListener('click', closeModal);
    $('#modal').addEventListener('click', function (ev) { if (ev.target === $('#modal')) closeModal(); });
    $('#preset-chips').addEventListener('click', function (ev) {
      var chip = ev.target.closest('.preset-chip');
      if (!chip || !state.modal) return;
      var preset = null;
      state.presets.forEach(function (p) { if (p.key === chip.dataset.key) preset = p; });
      if (preset) { fillBossSelect(null, state.chief_id || ''); applyPreset(preset); }
    });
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
        if (!$('#modal').classList.contains('hidden')) closeModal();
        else if (state.drawerOpen) closeDrawer();
      }
    });

    // 탭 다시 보이면 새로고침
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) scheduleRefresh();
    });
  }

  // ============================================================ SSE + 시작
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
    buildScenery();
    requestAnimationFrame(loop);
    api('/api/presets').then(function (res) {
      state.presets = (res && res.presets) || [];
      state.adapterTypes = (res && res.adapter_types) || [];
      renderPresetChips();
    }).catch(function () { /* 나중에 state.adapter_types로 채워짐 */ });
    refresh().then(function () {
      connectSSE();
      setInterval(function () { if (!state.sseOk) scheduleRefresh(); }, 4000);
      setInterval(function () { scheduleRefresh(); }, 15000);
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
