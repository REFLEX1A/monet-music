/* 一 · 前端交互：站内 SPA 导航（切页不打断播放）、播放内核、底部播放条、封面翻面、收藏、
   歌曲分析（AI）、任意格式音乐上传、全屏动态歌词。
   封面主题切换由 themes.css 的 .theme-* 类在服务端渲染完成。 */
(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const audio = $('#monet-audio');
  if (!audio) return;

  const fmt = (sec) => {
    const s = Math.max(0, Math.floor(sec || 0));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  };

  // ── DeepSeek 等接口预设：点一下快捷预设就填好 Base URL 与模型，只需粘贴 API Key ──
  const AI_DEFAULT = { base_url: 'https://api.deepseek.com', model: 'deepseek-flash' };
  function bindPresetButtons(scope, sig) {
    const btns = $$('[data-ai-preset], [data-ly-preset]', scope);
    const baseEl = $('#ai-base-url', scope) || $('[data-ly-ai-base]', scope);
    const modelEl = $('#ai-model', scope) || $('[data-ly-ai-model]', scope);
    const keyEl = $('#ai-key', scope) || $('[data-ly-ai-key]', scope);
    btns.forEach((btn) => {
      btn.addEventListener('click', () => {
        if (baseEl && btn.dataset.base) baseEl.value = btn.dataset.base;
        if (modelEl && btn.dataset.model) modelEl.value = btn.dataset.model;
        btns.forEach((b) => b.classList.toggle('is-active', b === btn));
        const msg = $('[data-ly-ai-msg]', scope) || $('#ai-config-msg', scope);
        if (msg) msg.textContent = '';
        if (keyEl) keyEl.focus();
      }, { signal: sig });
    });
  }

  // ── 莫奈取色：整站强调色跟着「正在播放」的那张专辑封面走 ──
  // 首屏由服务端按页面曲目渲染 theme-{slug}；切歌 / 切页后这里再请求 /api/tracks/{id}/palette，
  // 把亮 / 暗两套强调色写到 .app 的内联变量上（优先于主题类，系统明暗切换时也会重绘）。
  const PALETTE_VARS = ['seed', 'accent', 'accent-text', 'accent-fill', 'accent-on'];
  const darkMq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  const paletteCache = new Map(); // trackId -> /api/tracks/{id}/palette 的结果
  const palettePending = new Set();
  let paletteTargetId = null;     // 当前想套用的曲目 id（切歌后用于丢弃过期响应）
  let activePalette = null;       // { id, pal }

  function clearPaletteVars() {
    const app = $('.app');
    if (!app) return;
    PALETTE_VARS.forEach((k) => app.style.removeProperty(`--${k}`));
  }

  function paintPalette() {
    const app = $('.app');
    if (!app || !activePalette) return;
    // 玻璃界面固定深色：始终取调色板里的暗色方案，浅色系统下强调色也不会掉到黑底上发灰
    const scheme = activePalette.pal.dark || activePalette.pal.light;
    if (!scheme) return;
    PALETTE_VARS.forEach((k) => {
      if (scheme[k]) app.style.setProperty(`--${k}`, scheme[k]);
    });
  }

  function applyPlayingPalette(track) {
    const app = $('.app');
    if (!app) return;
    if (!track || !track.id) {
      paletteTargetId = null;
      activePalette = null;
      clearPaletteVars();
      return;
    }
    const id = Number(track.id);
    if (paletteTargetId === id) {
      // 同一首：暗色切换 / SPA 切页后重绘到新挂载的 .app 上
      paintPalette();
      return;
    }
    paletteTargetId = id;
    activePalette = null;
    clearPaletteVars(); // 先用服务端主题类兜底，取色结果回来再覆盖
    const cached = paletteCache.get(id);
    if (cached) {
      activePalette = { id, pal: cached };
      paintPalette();
      return;
    }
    if (palettePending.has(id)) return;
    palettePending.add(id);
    fetch(`/api/tracks/${id}/palette`)
      .then((r) => (r.ok ? r.json() : null))
      .then((pal) => {
        if (!pal || !pal.light || !pal.dark) return;
        paletteCache.set(id, pal);
        if (paletteTargetId !== id) return; // 请求期间又切歌了
        activePalette = { id, pal };
        paintPalette();
      })
      .catch(() => { /* 取色失败保留服务端主题色 */ })
      .finally(() => palettePending.delete(id));
  }

  if (darkMq) {
    const onSchemeChange = () => paintPalette();
    if (darkMq.addEventListener) darkMq.addEventListener('change', onSchemeChange);
    else if (darkMq.addListener) darkMq.addListener(onSchemeChange);
  }

  // ── 跨页面常驻状态（切页只换 .app 里的内容，<audio> 不重建）──
  let cfg = {};              // 当前页面的数据块（<script type="application/json" id="monet-data">）
  let playingTrack = null;   // 音频元素里装着的曲目：新页面还是这首歌时不重新加载
  let screen = null;
  let fillEl = null;
  let knobEl = null;
  let timeCur = null;
  let pb = null;
  let onLyricsTick = null;   // 歌词页（若存在）注册的逐句刷新回调
  let logged = false;
  let navSeq = 0;
  let pageAbort = null;      // 当前页的监听器（abort 即随切页解绑）
  let pageCleanups = [];     // 当前页的 rAF / 观察者等清理函数
  let tracksCache = null;
  let tracksPromise = null;

  function readCfg() {
    const el = $('#monet-data');
    if (!el) return {};
    try {
      return JSON.parse(el.textContent || '{}') || {};
    } catch (err) {
      return {};
    }
  }

  function currentDuration() {
    if (audio.duration && isFinite(audio.duration) && audio.duration > 0) return audio.duration;
    return (playingTrack && playingTrack.duration_sec) || 0;
  }

  function updateProgress() {
    const dur = currentDuration();
    const cur = audio.currentTime || 0;
    const pct = dur ? Math.min(100, (cur / dur) * 100) : 0;
    if (pb) {
      if (pb.fill) pb.fill.style.width = `${pct}%`;
      if (pb.cur) pb.cur.textContent = fmt(cur);
      if (pb.dur && audio.duration && isFinite(audio.duration)) pb.dur.textContent = fmt(audio.duration);
    }
    if (cfg.page === 'player') {
      if (fillEl) fillEl.style.width = `${pct}%`;
      if (knobEl) knobEl.style.left = `${pct}%`;
      if (timeCur) timeCur.textContent = fmt(cur);
    }
    $$('[data-seek]').forEach((el) => el.setAttribute('aria-valuenow', String(Math.round(pct))));
    if (onLyricsTick) onLyricsTick();
  }

  // 播放状态：播放条（.playerbar）在 .screen 之外，所以同时给 body 加 .is-playing，
  // 让页面里的主播放键、播放条按钮、歌词舞台按钮全都从 ▶ 切成 ❚❚。
  function markPlaying(on) {
    if (screen) screen.classList.toggle('is-playing', on);
    document.body.classList.toggle('is-playing', on);
    $$('[data-player-toggle]').forEach((btn) => btn.setAttribute('aria-label', on ? '暂停' : '播放'));
  }

  function logPlay() {
    if (!playingTrack || logged) return;
    logged = true;
    fetch('/api/player/play', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ track_id: playingTrack.id }),
    }).catch(() => {});
  }

  function togglePlay(e) {
    if (e) { e.preventDefault(); e.stopPropagation(); }
    if (audio.paused) {
      audio.play().catch(() => markPlaying(false));
    } else {
      audio.pause();
    }
  }

  // ── 进度条拖动定位 ──
  function seekFromEvent(e, el) {
    if (!audio.duration || !isFinite(audio.duration)) return;
    const rect = el.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    audio.currentTime = ratio * audio.duration;
    updateProgress();
  }

  // ── 底部播放条：始终显示「音频里正在装的那首歌」，与当前页面上下文无关 ──
  function readPlayerbar() {
    return {
      link: $('[data-pb-link]'),
      cover: $('[data-pb-cover]'),
      title: $('[data-pb-title]'),
      artist: $('[data-pb-artist]'),
      fill: $('.pb-fill'),
      cur: $('[data-pb-cur]'),
      dur: $('[data-pb-dur]'),
      prev: $('.pb-controls [data-player-prev]'),
      next: $('.pb-controls [data-player-next]'),
    };
  }

  function ensureTracks() {
    if (!tracksPromise) {
      tracksPromise = fetch('/api/tracks')
        .then((r) => (r.ok ? r.json() : []))
        .then((list) => {
          tracksCache = Array.isArray(list) ? list : [];
          return tracksCache;
        })
        .catch(() => {
          tracksPromise = null;
          return [];
        });
    }
    return tracksPromise;
  }

  // 播放条的上一首 / 下一首按「音频里那首歌」在曲库里的相邻曲目算（服务端渲染的链接只作首屏兜底）
  function applyNeighborLinks(bar) {
    if (!bar || !pb || !tracksCache) return;
    const n = tracksCache.length;
    if (n < 2) return;
    const idx = tracksCache.findIndex((t) => t.id === bar.id);
    if (idx < 0) return;
    const prev = tracksCache[(idx - 1 + n) % n];
    const next = tracksCache[(idx + 1) % n];
    const prefix = cfg.page === 'player' ? '/player/' : '/lyrics/';
    if (pb.prev) pb.prev.href = prefix + prev.id;
    if (pb.next) pb.next.href = prefix + next.id;
  }

  function syncPlayerbar() {
    const bar = playingTrack || cfg.nowPlaying || null;
    if (bar && pb) {
      if (pb.title) pb.title.textContent = bar.title || '';
      if (pb.artist) pb.artist.textContent = bar.album ? `${bar.artist} · ${bar.album}` : (bar.artist || '');
      if (pb.cover && bar.cover) pb.cover.style.backgroundImage = `url("${bar.cover}")`;
      if (pb.link) {
        // 单击播放栏里的歌曲 → 进入它的全屏歌词界面
        pb.link.href = `/lyrics/${bar.id}`;
        pb.link.setAttribute('aria-label', `打开歌词页：${bar.title}`);
      }
      if (pb.dur && bar.duration_sec) pb.dur.textContent = fmt(bar.duration_sec);
    }
    applyNeighborLinks(bar);
    if (!tracksCache) {
      const seq = navSeq;
      ensureTracks().then(() => {
        if (seq === navSeq) applyNeighborLinks(playingTrack || cfg.nowPlaying || null);
      });
    }
  }

  // ── 选歌台 → 歌词的卡片转场：点中的封面先短暂悬浮，换页后飞到歌词页左侧的卡面落位 ──
  const MORPH_LIFT_MS = 280;   // 悬浮抬起
  const MORPH_HOLD_MS = 200;   // 悬浮停一下
  const MORPH_SWAP_MS = MORPH_LIFT_MS + MORPH_HOLD_MS;
  const MORPH_FLY_MS = 560;    // 飞向左侧卡面（与 desktop.css 里 .is-flying 的过渡时长一致）
  function prefersReducedMotion() {
    return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }
  function startPickerMorph(card) {
    if (!(card instanceof Element) || prefersReducedMotion()) return null;
    const sleeve = card.querySelector('.fan-sleeve') || card;
    const rect = sleeve.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    const picker = card.closest('[data-picker]');
    const startedAt = performance.now();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const el = document.createElement('div');
    el.className = 'pick-morph';
    el.setAttribute('aria-hidden', 'true');
    el.style.left = `${rect.left}px`;
    el.style.top = `${rect.top}px`;
    el.style.width = `${rect.width}px`;
    el.style.height = `${rect.height}px`;
    el.style.borderRadius = `${Math.min(24, rect.width * 0.11).toFixed(1)}px`;
    // 把选中卡的封面 / 着色 / 高光 / 序号 / 曲名原样搬进转场层，抬起来的那张就是点中的那张卡
    const cs = card.style;
    el.style.setProperty('--cover', cs.getPropertyValue('--cover').trim() || `url("${card.dataset.cover || ''}")`);
    el.style.setProperty('--glow', cs.getPropertyValue('--glow').trim() || '#8fe05a');
    el.style.setProperty('--glow-hi', cs.getPropertyValue('--glow-hi').trim() || '#d9f5b4');
    el.style.setProperty('--glow-deep', cs.getPropertyValue('--glow-deep').trim() || '#3f7a24');
    el.innerHTML = sleeve.innerHTML;
    document.body.appendChild(el);
    if (picker) picker.classList.add('is-picking');

    // 第一拍：短暂悬浮——卡片从原位轻轻抬起、微微放大，辉光跟着变亮
    let raf = 0;
    raf = requestAnimationFrame(() => {
      raf = requestAnimationFrame(() => {
        el.classList.add('is-lifting');
        el.style.transform = 'translate3d(0, -18px, 0) rotate(0deg) scale(1.055)';
      });
    });

    let closed = false;
    const cleanup = () => {
      cancelAnimationFrame(raf);
      el.remove();
      if (picker) picker.classList.remove('is-picking');
    };
    return {
      startedAt,
      cancel() {
        if (closed) return;
        closed = true;
        cleanup();
      },
      // 新页面已经挂上：卡片从悬浮处飞向歌词页左侧叠放封面最前的那张（.ly-sheet--1），落位后与真实卡面交叉溶解
      reveal() {
        if (closed) return;
        closed = true;
        const mainEl = $('.main');
        const sheet = mainEl ? mainEl.querySelector('.ly-stack .ly-sheet--1') : null;
        let target = null;
        if (sheet) {
          const box = sheet.getBoundingClientRect();
          // .ly-sheet--1 自身带 scale(1.02)：用布局尺寸还原它实际看到的大小
          const tw = (sheet.offsetWidth || box.width * 0.98) * 1.02;
          const th = (sheet.offsetHeight || box.height * 0.98) * 1.02;
          if (box.width > 1 && box.height > 1 && tw > 1 && th > 1) {
            target = {
              x: box.left + box.width / 2 - cx,
              y: box.top + box.height / 2 - cy,
              sx: tw / rect.width,
              sy: th / rect.height,
              radius: parseFloat(getComputedStyle(sheet).borderTopLeftRadius) || 22,
            };
          }
        }
        if (target) {
          const sc = (target.sx + target.sy) / 2;
          el.classList.remove('is-lifting');
          el.classList.add('is-flying');
          // 目标卡面带 -2deg 倾角：转场卡也转到同样的角度与大小，落位时与真实卡面完全重合
          el.style.transform = `translate3d(${target.x.toFixed(1)}px, ${target.y.toFixed(1)}px, 0) rotate(-2deg) scale(${target.sx.toFixed(4)}, ${target.sy.toFixed(4)})`;
          el.style.borderRadius = `${(target.radius / sc).toFixed(1)}px`;
          document.body.classList.add('is-lyrics-enter');
          setTimeout(() => {
            if (!el.isConnected) return;
            document.body.classList.add('is-card-landed');
            el.classList.add('is-revealing');
            setTimeout(() => {
              el.remove();
              document.body.classList.remove('is-lyrics-enter', 'is-card-landed');
            }, 420);
          }, MORPH_FLY_MS);
          return;
        }
        // 兜底：没量到左侧卡面（布局异常）就只淡出转场卡
        document.body.classList.add('is-lyrics-enter');
        document.body.classList.add('is-card-landed');
        el.classList.add('is-revealing');
        setTimeout(() => {
          el.remove();
          document.body.classList.remove('is-lyrics-enter', 'is-card-landed');
        }, 420);
      },
    };
  }

  // ── 站内 SPA 导航：只替换 .app 里的界面，<audio> 原封不动，所以切页不打断播放 ──
  async function navigate(url, opts = {}) {
    const current = location.pathname + location.search;
    if (!opts.force && !opts.pop && url === current) return;
    if (opts.pop) {
      // 后退 / 前进：清掉可能还停在屏幕上的转场层
      $$('.pick-morph').forEach((node) => node.remove());
      document.body.classList.remove('is-lyrics-enter', 'is-card-landed');
    }
    const seq = ++navSeq;
    const wasPlaying = !audio.paused && !audio.ended;
    const mainBefore = $('.main');
    const fromUrl = current;
    const morph = opts.morph ? startPickerMorph(opts.morph) : null;

    let html;
    try {
      const res = await fetch(url, { headers: { 'X-Monet-Nav': '1' } });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      html = await res.text();
    } catch (err) {
      if (morph) morph.cancel();
      location.href = url; // 拿不到就退回整页跳转
      return;
    }
    if (seq !== navSeq) { if (morph) morph.cancel(); return; }
    if (morph) {
      // 卡片悬浮到位再换页：接口再快也至少让悬浮这一拍播完
      const left = MORPH_SWAP_MS - (performance.now() - morph.startedAt);
      if (left > 0) await new Promise((r) => setTimeout(r, left));
      if (seq !== navSeq) { morph.cancel(); return; }
    }

    const doc = new DOMParser().parseFromString(html, 'text/html');
    const nextApp = doc.querySelector('.app');
    const app = $('.app');
    if (!nextApp || !app) { if (morph) morph.cancel(); location.href = url; return; }

    if (opts.pop) {
      history.replaceState(Object.assign({}, history.state || {}, { monet: true }), '', url);
    } else if (opts.replace) {
      history.replaceState({ monet: true, scroll: 0, from: opts.from || null }, '', url);
    } else {
      // 记住当前滚动位置，后退时恢复
      history.replaceState(Object.assign({}, history.state || {}, { monet: true, scroll: mainBefore ? mainBefore.scrollTop : 0 }), '', fromUrl);
      history.pushState({ monet: true, scroll: 0, from: fromUrl }, '', url);
    }

    app.className = nextApp.className;
    app.innerHTML = nextApp.innerHTML;
    if (doc.title) document.title = doc.title;

    bindPage();
    if (morph) morph.reveal();

    const mainEl = $('.main');
    if (mainEl) mainEl.scrollTop = opts.restoreScroll != null ? opts.restoreScroll : 0;

    // 导航前在播就继续播：新页面换了曲目时自动把新歌放起来；没换曲目时 audio 本来就没停
    if (opts.autoplay || wasPlaying) {
      if (audio.paused) audio.play().catch(() => markPlaying(false));
    }
  }

  // ── 退出全屏歌词：优先回到进入歌词前的页面，直接打开的就回资料库 ──
  function leaveLyrics() {
    const st = history.state;
    if (st && st.from) history.back();
    else navigate('/library', { replace: true });
  }

  // ── 切页后用到的曲目加载：只有页面曲目和音频里那首不同才换源，同一首原样续播 ──
  function setTrack(track) {
    if (!track || !track.audio) return false;
    const same = !!playingTrack && playingTrack.id === track.id && playingTrack.audio === track.audio;
    playingTrack = track;
    if (same) return false;
    logged = false;
    audio.src = track.audio;
    return true;
  }

  // ── 每次切页（以及首屏）都重新绑定当前 DOM 上的页面逻辑 ──
  function bindPage() {
    if (pageAbort) pageAbort.abort();
    pageCleanups.forEach((fn) => {
      try { fn(); } catch (err) { /* ignore */ }
    });
    pageCleanups = [];
    pageAbort = new AbortController();
    const sig = pageAbort.signal;

    cfg = readCfg();
    screen = $('.screen');
    // 全屏歌词：给 body 加类，把 .main 的层叠上下文抬到侧栏 / 播放条之上（否则 fixed 舞台会被它们盖住）
    document.body.classList.toggle('is-lyrics-view', !!$('.screen.lyrics.is-stage'));
    fillEl = $('.np-fill');
    knobEl = $('.np-knob');
    timeCur = $('[data-time-current]');
    pb = readPlayerbar();
    onLyricsTick = null;

    // 曲目：歌词页 / 播放页以页面曲目为准；其它页面不动正在播的歌（首屏才把默认曲目装进 audio）
    const pageTrack = cfg.track && cfg.track.audio ? cfg.track : null;
    if (pageTrack) {
      setTrack(pageTrack);
    } else if (!playingTrack && cfg.nowPlaying && cfg.nowPlaying.audio) {
      setTrack(cfg.nowPlaying);
    }

    syncPlayerbar();
    // 强调色跟着音频里正在播放的那张封面走（不只是当前页面上下文里的曲目）
    applyPlayingPalette(playingTrack || cfg.nowPlaying || pageTrack || null);

    // 列表里的「正在播放」高亮跟着音频里那首歌走，而不是页面上下文里的默认曲目
    $$('.track-row[data-track-id]').forEach((row) => {
      row.classList.toggle('is-playing', !!playingTrack && Number(row.dataset.trackId) === playingTrack.id);
    });

    // 音量（记忆在本地）
    const volumeEl = $('[data-volume]');
    if (volumeEl) {
      let saved = 0.8;
      try {
        const raw = localStorage.getItem('monet-volume');
        if (raw !== null && isFinite(Number(raw))) saved = Math.min(1, Math.max(0, Number(raw)));
      } catch (err) { /* 隐私模式下忽略 */ }
      audio.volume = saved;
      volumeEl.value = String(saved);
      volumeEl.addEventListener('input', () => {
        audio.volume = Math.min(1, Math.max(0, Number(volumeEl.value)));
        try { localStorage.setItem('monet-volume', String(audio.volume)); } catch (err) { /* ignore */ }
      }, { signal: sig });
    }

    markPlaying(!audio.paused);
    updateProgress();

    initAiPage(sig);
    initUpload(sig);
    initPicker(sig);
    initLyrics(sig);
  }

  // ── 选歌台：3D 封面扇面（点击 / 方向键 / 滑动选歌，再点选中项进入全屏歌词）──
  const pickerPaletteCache = new Map();
  function initPicker(sig) {
    const picker = $('[data-picker]');
    if (!picker) return;
    const deck = $('[data-fan-deck]', picker);
    const cards = $$('[data-fan-card]', picker);
    if (!deck || !cards.length) return;

    const total = Number(picker.dataset.total || 0);
    const copies = total > 0 ? Math.max(1, Math.round(cards.length / total)) : 1;
    const centerStart = Math.floor(copies / 2) * total;
    let activeIdx = Math.max(0, cards.findIndex((c) => Number(c.dataset.trackId) === Number(picker.dataset.activeId)) - centerStart);
    if (activeIdx < 0 || activeIdx >= total) activeIdx = 0;
    // 从歌词页返回时：选歌台默认停在音频里正在播放的那首（而不是服务端默认的演示曲）
    if (playingTrack && total) {
      for (let k = 0; k < total; k += 1) {
        if (Number(cards[centerStart + k].dataset.trackId) === Number(playingTrack.id)) { activeIdx = k; break; }
      }
    }

    const setText = (sel, text) => { const el = $(sel, picker); if (el) el.textContent = text == null ? '' : String(text); };
    const dots = $$('[data-pick-dots] i', picker);

    function setPickerGlow(info) {
      if (!info) return;
      if (info.glow) picker.style.setProperty('--pick-glow', info.glow);
      if (info['glow-hi']) picker.style.setProperty('--pick-glow-hi', info['glow-hi']);
      if (info['glow-deep']) picker.style.setProperty('--pick-glow-deep', info['glow-deep']);
      if (info['glow-soft']) picker.style.setProperty('--pick-glow-soft', info['glow-soft']);
      if (info.tint) picker.style.setProperty('--pick-tint', info.tint);
      if (info.edge) picker.style.setProperty('--pick-edge', info.edge);
    }

    function loadPickerGlow(trackId) {
      const id = Number(trackId);
      if (pickerPaletteCache.has(id)) { setPickerGlow(pickerPaletteCache.get(id)); return; }
      fetch(`/api/tracks/${id}/palette`)
        .then((r) => (r.ok ? r.json() : null))
        .then((pal) => {
          if (!pal || !pal.glass) return;
          pickerPaletteCache.set(id, pal.glass);
          if (cards[activeCardIndex()] && Number(cards[activeCardIndex()].dataset.trackId) === id) setPickerGlow(pal.glass);
        })
        .catch(() => {});
    }

    function activeCardIndex() {
      return copies > 1 ? centerStart + activeIdx : activeIdx;
    }

    function layoutFan(animate) {
      const center = activeCardIndex();
      const cardW = cards[0].offsetWidth || 210;
      const step = Math.min(158, Math.max(92, cardW * 0.62));
      const narrow = deck.clientWidth < 760;
      cards.forEach((card, i) => {
        const d = i - center;
        const ad = Math.abs(d);
        const dir = Math.sign(d);
        const visible = narrow ? ad <= 3 : ad <= 4;
        const x = dir * step * (ad <= 1 ? ad : 1 + (ad - 1) * 0.76);
        const y = ad === 0 ? -10 : 6 + ad * 7;
        const ry = ad === 0 ? 0 : -dir * Math.min(62, 22 + ad * 9);
        const rz = ad === 0 ? 0 : dir * (1.2 + ad * 0.35);
        const sc = Math.max(0.74, 1 - ad * 0.055);
        const z = -ad * 46;
        const op = !visible ? 0 : Math.max(0.16, 1 - ad * 0.17);
        const blur = !visible || ad < 2 ? 0 : Math.min(2.4, (ad - 1) * 0.72);
        card.style.setProperty('--x', `${x.toFixed(1)}px`);
        card.style.setProperty('--y', `${y.toFixed(1)}px`);
        card.style.setProperty('--z', `${z}px`);
        card.style.setProperty('--ry', `${ry.toFixed(1)}deg`);
        card.style.setProperty('--rz', `${rz.toFixed(2)}deg`);
        card.style.setProperty('--s', sc.toFixed(3));
        card.style.setProperty('--o', op.toFixed(2));
        card.style.setProperty('--blur', `${blur.toFixed(2)}px`);
        card.style.zIndex = String(100 - ad);
        card.style.pointerEvents = !visible || ad > 3 ? 'none' : '';
        card.tabIndex = ad === 0 ? 0 : -1;
        card.classList.toggle('is-active', ad === 0);
        card.setAttribute('aria-selected', ad === 0 ? 'true' : 'false');
        card.classList.toggle('is-far', ad > 1);
        if (!animate) card.classList.add('no-anim');
      });
    }

    function paintTile() {
      const card = cards[activeCardIndex()];
      if (!card) return;
      setText('[data-pick-count]', card.dataset.no);
      picker.style.setProperty('--pick-glow', card.style.getPropertyValue('--glow') || '#b8d96a');
      picker.style.setProperty('--pick-glow-hi', card.style.getPropertyValue('--glow-hi') || '#dcf5a6');
      picker.style.setProperty('--pick-glow-deep', card.style.getPropertyValue('--glow-deep') || '#4f7a1f');
      dots.forEach((dot, i) => dot.classList.toggle('is-on', i === activeIdx));
      loadPickerGlow(card.dataset.trackId);
    }

    function select(idx, opts = {}) {
      if (!total) return;
      const next = ((idx % total) + total) % total;
      if (next === activeIdx && !opts.force) return;
      activeIdx = next;
      layoutFan(true);
      paintTile();
    }

    // 点击扇面卡片：点旁边的卡片 = 选中它；点居中的卡片 = 播放并进入全屏歌词
    deck.addEventListener('click', (e) => {
      if (picker.classList.contains('is-picking')) return; // 转场进行中不再响应
      const card = e.target instanceof Element ? e.target.closest('[data-fan-card]') : null;
      if (!card) return;
      const i = cards.indexOf(card);
      if (i === activeCardIndex()) {
        // 点居中的封面：封面放大铺满视口做转场，再进入全屏歌词并自动播放
        navigate(card.dataset.lyricsUrl, { autoplay: true, morph: card });
      } else {
        select(Number(card.dataset.no) - 1);
      }
    }, { signal: sig });

    const prevBtn = $('[data-pick-prev]', picker);
    const nextBtn = $('[data-pick-next]', picker);
    if (prevBtn) prevBtn.addEventListener('click', () => select(activeIdx - 1), { signal: sig });
    if (nextBtn) nextBtn.addEventListener('click', () => select(activeIdx + 1), { signal: sig });

    // 滑动翻歌
    const stageEl = $('[data-fan-stage]', picker);
    let dragX = null;
    if (stageEl) {
      stageEl.addEventListener('pointerdown', (e) => {
        if (e.target.closest('a')) return;
        dragX = e.clientX;
      }, { signal: sig });
      stageEl.addEventListener('pointerup', (e) => {
        if (dragX == null) return;
        const dx = e.clientX - dragX;
        dragX = null;
        if (Math.abs(dx) > 42) select(activeIdx + (dx < 0 ? 1 : -1));
      }, { signal: sig });
      stageEl.addEventListener('pointercancel', () => { dragX = null; }, { signal: sig });
    }

    function onKey(e) {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      const tag = (e.target && e.target.tagName) || '';
      if (/^(INPUT|TEXTAREA|SELECT)$/.test(tag) || (e.target && e.target.isContentEditable)) return;
      e.preventDefault();
      select(activeIdx + (e.key === 'ArrowRight' ? 1 : -1));
    }
    document.addEventListener('keydown', onKey, { signal: sig });

    let resizeTimer = 0;
    window.addEventListener('resize', () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => layoutFan(false), 120);
    }, { signal: sig });
    pageCleanups.push(() => clearTimeout(resizeTimer));

    // 进入页面时不做位移动画：先落位，再让后续切换有过渡
    layoutFan(false);
    paintTile();
    requestAnimationFrame(() => requestAnimationFrame(() => cards.forEach((c) => c.classList.remove('no-anim'))));
  }

  // ── 歌曲分析（AI）──
  function initAiPage(sig) {
    const analyzeBtn = $('#ai-analyze-btn');
    const aiError = $('#ai-error');
    let aiState = { enabled: !!cfg.aiEnabled, model: cfg.aiModel || '' };

    function setAiError(text) {
      if (!aiError) return;
      aiError.textContent = text || '';
      aiError.hidden = !text;
    }

    function analysisMeta(data) {
      const parts = [];
      if (data.cached) parts.push(`已缓存 · ${data.created_at || ''}`.trim());
      else parts.push('刚刚分析');
      parts.push(data.lyrics_lines ? `内嵌歌词 ${data.lyrics_lines} 行` : '未内嵌歌词');
      if (data.fallback_reason) parts.push('大模型不可用，已降级本地规则');
      return parts.join(' · ');
    }

    function applyAiConfig(info) {
      aiState = { enabled: !!info.enabled, model: info.model || '' };
      const statusTag = $('#ai-status-tag');
      if (statusTag) {
        statusTag.textContent = info.enabled ? 'API 已连接' : '本地分析';
        statusTag.classList.toggle('pill-tag--accent', !!info.enabled);
      }
      const source = $('#ai-config-source');
      if (source) {
        source.textContent = info.source === 'file' ? '已保存到本机' : (info.source === 'env' ? '来自 .env' : '未配置');
        source.classList.toggle('pill-tag--accent', !!info.enabled);
      }
      const key = $('#ai-key');
      if (key) key.placeholder = info.has_api_key ? '已保存，留空则保持原 Key' : 'sk-...';
      const label = $('#ai-analyze-btn span');
      const engineTag = $('#analysis-engine');
      const isLlm = !!(engineTag && engineTag.textContent.includes('API'));
      if (label && analyzeBtn) label.textContent = info.enabled && !isLlm ? '用 API 分析' : '重新分析';
    }

    function renderAnalysis(data) {
      const set = (sel, text) => { const el = $(sel); if (el) el.textContent = text == null ? '' : String(text); };
      set('#analysis-summary', data.summary);
      set('#analysis-style', data.style);
      set('#analysis-mood', data.mood);
      set('#analysis-lyrics', data.lyrics || '暂无歌词解读。');
      set('#analysis-sound', data.sound || '暂无编曲与听感分析。');
      const energy = Math.min(10, Math.max(1, Math.round(Number(data.energy) || 5)));
      set('#analysis-energy-num', `${energy}/10`);
      const bar = $('#analysis-energy');
      if (bar) bar.style.width = `${energy * 10}%`;

      setChips($('#analysis-themes'), data.themes, '未标注');
      setChips($('#analysis-scenes'), data.scenes, '日常聆听');
      setChips($('#analysis-references'), data.references, '');

      const hlBlock = $('#analysis-highlights-block');
      const hl = $('#analysis-highlights');
      if (hl) hl.innerHTML = (data.highlights || []).map((h) => `<li>${esc(h)}</li>`).join('');
      if (hlBlock) hlBlock.hidden = !(data.highlights && data.highlights.length);
      const refBlock = $('#analysis-references-block');
      if (refBlock) refBlock.hidden = !(data.references && data.references.length);

      const engineTag = $('#analysis-engine');
      if (engineTag) {
        const isLlm = data.engine === 'llm';
        engineTag.textContent = isLlm ? `API · ${data.model || 'LLM'}` : '本地规则';
        engineTag.classList.toggle('pill-tag--accent', isLlm);
      }
      set('#analysis-meta', analysisMeta(data));
      const label = $('#ai-analyze-btn span');
      if (label) label.textContent = aiState.enabled && data.engine !== 'llm' ? '用 API 分析' : '重新分析';
    }

    if (analyzeBtn) {
      const label = $('#ai-analyze-btn span');
      const trackId = Number(analyzeBtn.dataset.trackId || 0);
      let busy = false;
      analyzeBtn.addEventListener('click', async () => {
        if (busy) return;
        busy = true;
        analyzeBtn.disabled = true;
        analyzeBtn.style.opacity = '.65';
        const prevLabel = label ? label.textContent : '';
        if (label) label.textContent = aiState.enabled ? 'AI 分析中…' : '分析中…';
        setAiError('');
        try {
          const res = await fetch('/api/ai/analyze', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ track_id: trackId, force: true }),
          });
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          const data = await res.json();
          renderAnalysis(data);
        } catch (err) {
          setAiError(`分析失败（${err.message}），请确认本地服务仍在运行后重试。`);
          if (label) label.textContent = prevLabel;
        } finally {
          busy = false;
          analyzeBtn.disabled = false;
          analyzeBtn.style.opacity = '';
        }
      }, { signal: sig });
    }

    const cfgToggle = $('#ai-config-toggle');
    const cfgPanel = $('#ai-config-panel');
    if (cfgPanel) bindPresetButtons(cfgPanel, sig);
    if (cfgToggle && cfgPanel) {
      cfgToggle.addEventListener('click', () => {
        const open = cfgPanel.hidden;
        cfgPanel.hidden = !open;
        cfgToggle.setAttribute('aria-expanded', String(open));
      }, { signal: sig });
    }

    const cfgForm = $('#ai-config-form');
    if (cfgForm) {
      const msg = $('#ai-config-msg');
      const keyInput = $('#ai-key');
      const postConfig = async (payload) => {
        const res = await fetch('/api/ai/config', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      };
      cfgForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        if (msg) msg.textContent = '正在保存…';
        try {
          const info = await postConfig({
            base_url: ($('#ai-base-url')?.value || '').trim(),
            model: ($('#ai-model')?.value || '').trim(),
            api_key: (keyInput?.value || '').trim(),
          });
          applyAiConfig(info);
          if (keyInput) keyInput.value = '';
          if (msg) msg.textContent = info.enabled ? '已保存，分析时将调用该接口。' : '已保存，但 Base URL / 模型 / API Key 还不齐全，暂时使用本地规则。';
        } catch (err) {
          if (msg) msg.textContent = `保存失败（${err.message}）`;
        }
      }, { signal: sig });
      const clearBtn = $('#ai-config-clear');
      if (clearBtn) {
        clearBtn.addEventListener('click', async () => {
          if (msg) msg.textContent = '正在清除…';
          try {
            const info = await postConfig({ clear: true });
            applyAiConfig(info);
            if (msg) msg.textContent = info.enabled ? '已清除页面配置，沿用 .env 中的设置。' : '已清除配置，使用本地规则分析。';
          } catch (err) {
            if (msg) msg.textContent = `清除失败（${err.message}）`;
          }
        }, { signal: sig });
      }
    }
  }

  const esc = (text) => {
    const d = document.createElement('div');
    d.textContent = text == null ? '' : String(text);
    return d.innerHTML;
  };

  function setChips(el, items, fallback) {
    if (!el) return;
    const list = (items || []).filter((x) => x != null && String(x).trim());
    el.innerHTML = (list.length ? list : [fallback || '暂无']).map((x) => `<span class="chip chip--static">${esc(x)}</span>`).join('');
  }

  // ── 资料库：上传任意格式音乐（浏览器不能直接播放的由服务端转 FLAC） ──
  function initUpload(sig) {
    const uploadInput = $('[data-upload-input]');
    const uploadZone = $('[data-upload-zone]');
    const upProgress = $('[data-upload-progress]');
    const upBar = $('[data-upload-bar]');
    const upText = $('[data-upload-text]');
    const upResults = $('[data-upload-results]');
    if (!uploadInput || !upResults) return;

    const STORE_KEY = 'monet-upload-results';
    const MAX_BYTES = 300 * 1024 * 1024;
    let uploading = false;

    const RESULT_META = {
      added: { icon: '✓', tag: '新增', cls: 'is-added' },
      updated: { icon: '↻', tag: '已更新', cls: 'is-updated' },
      failed: { icon: '!', tag: '失败', cls: 'is-failed' },
    };

    function renderUploadResults(results) {
      if (!results || !results.length) return;
      upResults.innerHTML = results.map((r) => {
        const meta = RESULT_META[r.status] || RESULT_META.failed;
        let detail;
        if (r.status === 'failed') {
          detail = r.error || '导入失败';
        } else if (r.transcoded) {
          detail = `${r.source_format || '该格式'} → FLAC（浏览器不能直接播放，已自动转码）`;
        } else {
          detail = `${r.format || '音频'} · 已保存到 data/music，可直接播放`;
        }
        const label = r.status === 'failed' ? (r.file || '文件') : `${r.title || r.file} — ${r.artist || ''}`;
        return `<li class="up-item ${meta.cls}">
          <span class="up-icon" aria-hidden="true">${meta.icon}</span>
          <span class="up-main"><b>${esc(label)}</b><small>${esc(detail)}</small></span>
          <span class="up-tag">${meta.tag}</span>
        </li>`;
      }).join('');
      upResults.hidden = false;
    }

    function setUploadProgress(ratio, text) {
      if (upProgress) upProgress.hidden = false;
      if (upBar) upBar.style.width = `${Math.round(Math.min(1, Math.max(0, ratio)) * 100)}%`;
      if (upText) upText.textContent = text;
    }

    function uploadOne(file, onProgress) {
      return new Promise((resolve) => {
        const xhr = new XMLHttpRequest();
        xhr.open('POST', '/api/tracks/upload');
        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable) onProgress(ev.loaded / ev.total);
        };
        xhr.onload = () => {
          let data = null;
          try { data = JSON.parse(xhr.responseText || '{}'); } catch (err) { data = null; }
          if (xhr.status >= 200 && xhr.status < 300 && data && Array.isArray(data.results) && data.results[0]) {
            resolve(data.results[0]);
            return;
          }
          let error = `服务器返回 ${xhr.status}`;
          if (data && data.detail) error = typeof data.detail === 'string' ? data.detail : '上传请求格式有误';
          resolve({ file: file.name, status: 'failed', error });
        };
        xhr.onerror = () => resolve({ file: file.name, status: 'failed', error: '网络错误：确认本地服务仍在运行' });
        const fd = new FormData();
        fd.append('files', file, file.name);
        xhr.send(fd);
      });
    }

    async function handleFiles(fileList) {
      if (uploading) return;
      const files = Array.from(fileList || []);
      if (!files.length) return;
      uploading = true;
      if (uploadZone) uploadZone.classList.add('is-busy');
      upResults.hidden = true;
      const results = [];
      const queue = [];
      files.forEach((f) => {
        if (!f.size) {
          results.push({ file: f.name, status: 'failed', error: '空文件' });
        } else if (f.size > MAX_BYTES) {
          results.push({ file: f.name, status: 'failed', error: '文件超过 300 MB 上限' });
        } else {
          queue.push(f);
        }
      });

      for (let i = 0; i < queue.length; i++) {
        const f = queue[i];
        const tip = f.size > 40 * 1024 * 1024 ? ' · 大文件正在处理，请稍候' : '';
        setUploadProgress(i / queue.length, `正在上传 (${i + 1}/${queue.length})：${f.name}${tip}`);
        const res = await uploadOne(f, (ratio) => {
          setUploadProgress((i + ratio) / queue.length, `正在上传 (${i + 1}/${queue.length})：${f.name}`);
        });
        results.push(res);
      }

      if (upProgress) upProgress.hidden = true;
      uploading = false;
      if (uploadZone) uploadZone.classList.remove('is-busy');
      renderUploadResults(results);

      const changed = results.some((r) => r.status === 'added' || r.status === 'updated');
      if (changed) {
        try { sessionStorage.setItem(STORE_KEY, JSON.stringify(results)); } catch (err) { /* ignore */ }
        // 用 SPA 导航刷新资料库列表（不整页重载，正在播的歌不中断）
        setTimeout(() => navigate(location.pathname + location.search, { replace: true, force: true }), 1000);
      }
    }

    const pick = () => { if (!uploading) uploadInput.click(); };
    $$('[data-upload-pick]').forEach((btn) => btn.addEventListener('click', pick, { signal: sig }));
    if (uploadZone) {
      uploadZone.addEventListener('click', pick, { signal: sig });
      uploadZone.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); }
      }, { signal: sig });
      uploadZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadZone.classList.add('is-drag');
      }, { signal: sig });
      uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('is-drag'), { signal: sig });
      uploadZone.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadZone.classList.remove('is-drag');
        handleFiles(e.dataTransfer ? e.dataTransfer.files : null);
      }, { signal: sig });
    }
    uploadInput.addEventListener('change', () => {
      handleFiles(uploadInput.files);
      uploadInput.value = '';
    }, { signal: sig });

    // 上传完成刷新页面后，把结果带回来继续显示
    try {
      const cached = sessionStorage.getItem(STORE_KEY);
      if (cached) {
        sessionStorage.removeItem(STORE_KEY);
        renderUploadResults(JSON.parse(cached));
      }
    } catch (err) { /* ignore */ }
  }

  // ── 歌词页（全屏）：动态歌词动画 ──
  // 每句歌词切成 2~4 行大字，按时间逐行以「由大到小 + 去模糊」入场；换句时旧句缩小虚化退场，
  // 镜头与绿色色块同时换一套取景（SCENES）；播放/暂停沿用全局 [data-player-toggle]，进度条沿用 [data-seek]。
  function initLyrics(sig) {
    const lyRoot = $('[data-lyrics-root]');
    if (!lyRoot) return;
    const stage = $('[data-ly-stage]', lyRoot);
    const typo = $('[data-ly-typo]', lyRoot);
    const source = $('[data-ly-source]', lyRoot);
    const lyFill = $('[data-ly-fill]', lyRoot);
    const lyCur = $('[data-ly-cur]', lyRoot);
    const lyDur = $('[data-ly-dur]', lyRoot);
    const lySeek = $('.ly-progress', lyRoot);
    const lyBar = $('[data-ly-bar]', lyRoot);
    const lyCount = $('[data-ly-count]', lyRoot);

    const lineEls = source ? $$('li', source) : [];
    const texts = lineEls.map((el) => (el.textContent || '').trim());
    const times = lineEls.map((el) => (el.dataset.t === '' ? null : Number(el.dataset.t)));
    const synced = lyRoot.dataset.synced === 'true' && lineEls.some((el) => el.dataset.t !== '');

    const LINE_SEC = 4;   // 没有时间戳的纯文本歌词：每行约 4 秒
    const HOLD_LAST = 6;  // 最后一句至少停留 6 秒

    // 每句的 [开始, 结束] 秒数
    function spanOf(i) {
      const start = synced ? times[i] : i * LINE_SEC;
      let end;
      if (i + 1 < texts.length) end = synced ? times[i + 1] : (i + 1) * LINE_SEC;
      else end = Math.max(start + HOLD_LAST, currentDuration() || 0);
      return [start, Math.max(end, start + 0.8)];
    }

    function indexAt(now) {
      if (!texts.length) return -1;
      if (!synced) return Math.min(texts.length - 1, Math.floor(Math.max(0, now) / LINE_SEC));
      // 二分找「已经开始」的最后一句；第一句时间戳之前返回 -1（前奏阶段不显示歌词）
      let lo = 0;
      let hi = texts.length - 1;
      let ans = -1;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (times[mid] <= now) { ans = mid; lo = mid + 1; } else { hi = mid - 1; }
      }
      return ans;
    }

    // 把一句歌词排成 1~3 行大字：有空格按词换行；中日文无空格则按总字数均分，不留孤字
    const MAX_ROW = 9;
    function wrapLyric(text) {
      const raw = String(text || '').trim();
      if (!raw) return [''];
      const chars = Array.from(raw);
      if (chars.length <= MAX_ROW) return [raw];
      const words = raw.split(/\s+/).filter(Boolean);
      if (words.length > 1) {
        const lines = [];
        let cur = '';
        words.forEach((w) => {
          if (!cur) cur = w;
          else if (Array.from(`${cur} ${w}`).length <= MAX_ROW) cur += ` ${w}`;
          else { lines.push(cur); cur = w; }
        });
        if (cur) lines.push(cur);
        return lines;
      }
      // 两行能放下时：优先在助词 / 标点后换行（避免「叩い / て」这种把词尾切开的断法）
      if (chars.length <= MAX_ROW * 2) {
        const BREAK_AFTER = new Set(Array.from('てをはがにでの、。，．！？!?,'));
        const cuts = [];
        for (let i = 3; i <= chars.length - 3; i += 1) {
          if (i <= MAX_ROW && chars.length - i <= MAX_ROW && BREAK_AFTER.has(chars[i - 1])) cuts.push(i);
        }
        if (cuts.length) {
          cuts.sort((a, b) => Math.abs(a - chars.length / 2) - Math.abs(b - chars.length / 2));
          const cut = cuts[0];
          return [chars.slice(0, cut).join(''), chars.slice(cut).join('')];
        }
      }
      const k = Math.min(3, Math.ceil(chars.length / MAX_ROW));
      const size = Math.ceil(chars.length / k);
      const rows = [];
      for (let p = 0; p < chars.length; p += size) rows.push(chars.slice(p, p + size).join(''));
      return rows;
    }

    function buildPhrase(idx, now) {
      const [start, end] = spanOf(idx);
      const rows = wrapLyric(texts[idx]);
      const step = Math.min(0.16, Math.max(0.07, (end - start) * 0.04));
      const el = document.createElement('div');
      el.className = 'ly-phrase';
      el.dataset.phrase = String(idx);
      const box = document.createElement('div');
      box.className = 'ly-rows';
      rows.forEach((line, i) => {
        const row = document.createElement('span');
        row.className = 'ly-row';
        row.style.setProperty('--d', `${(i * step).toFixed(2)}s`);
        row.textContent = line;
        box.appendChild(row);
      });
      el.appendChild(box);
      attachTrans(el, idx);
      return el;
    }

    let activeIdx = -2;
    let phraseEl = null;

    function dropPhrase(el) {
      if (!el) return;
      el.classList.add('is-leaving');
      setTimeout(() => el.remove(), 420);
    }

    // 首句等待态：第一句时间戳还没到，先把首句以暗淡、轻虚焦的样子放在窗里等（发光竖条还没亮）
    function showWait() {
      if (activeIdx === -1) return;
      activeIdx = -1;
      const prev = phraseEl;
      const wait = buildPhrase(0, 0);
      wait.classList.add('is-wait');
      typo.appendChild(wait);
      phraseEl = wait;
      if (lyCount) lyCount.textContent = '01';
      if (prev && prev !== wait) dropPhrase(prev);
    }

    function showPhrase(idx, now) {
      if (idx === activeIdx || idx < 0 || idx >= texts.length) return;
      activeIdx = idx;
      // 等待中的首句到点了：不换元素，原地去掉等待态，抬亮 + 聚焦 + 发光竖条亮起
      if (idx === 0 && phraseEl && phraseEl.classList.contains('is-wait')) {
        const el = phraseEl;
        if (lyCount) lyCount.textContent = '01';
        el.classList.remove('is-wait');
        void el.offsetWidth; // 先让等待态落定一帧，再切高亮，过渡才跑得起来
        el.classList.add('is-in');
        return;
      }
      const next = buildPhrase(idx, now);
      typo.appendChild(next);
      const old = phraseEl;
      phraseEl = next;
      if (lyCount) lyCount.textContent = String(idx + 1).padStart(2, '0');
      requestAnimationFrame(() => next.classList.add('is-in'));
      if (old && old !== next) dropPhrase(old);
    }

    // 前奏提示：首句已经在窗里等着了，左下角再轻提示一句它何时亮起
    const introEl = $('[data-ly-intro]', lyRoot);
    const firstTime = synced && times.length ? times[0] : 0;
    if (introEl) introEl.textContent = `♪ 前奏 · 首句将在 ${fmt(Math.round(firstTime))} 亮起`;
    function setIntro(on) {
      if (!introEl || introEl.hidden === !on) return;
      introEl.hidden = !on;
    }

    // ── AI 翻译：译文作为字幕跟在逐句歌词下方；按目标语言缓存在服务端（SQLite）──
    const transBtn = $('[data-ly-translate]', lyRoot);
    const transLabel = $('[data-ly-trans-label]', lyRoot);
    const langSel = $('[data-ly-lang]', lyRoot);
    const aiPanel = $('[data-ly-ai-panel]', lyRoot);
    const aiForm = $('[data-ly-ai-form]', lyRoot);
    const toastEl = $('[data-ly-toast]', lyRoot);
    const transStore = {};   // lang -> { lang, langLabel, translations, model }
    const savedPacks = cfg.translations && typeof cfg.translations === 'object' ? cfg.translations : {};
    Object.keys(savedPacks).forEach((code) => {
      const pack = savedPacks[code];
      if (pack && Array.isArray(pack.translations) && pack.translations.length === texts.length) {
        transStore[code] = pack;
      }
    });
    let targetLang = (langSel && langSel.value) || cfg.defaultLang || 'zh';
    let savedLang = '';
    try { savedLang = localStorage.getItem('monet-lyrics-lang') || ''; } catch (err) { /* 隐私模式忽略 */ }
    if (savedLang) {
      const known = langSel
        ? Array.from(langSel.options).some((o) => o.value === savedLang)
        : Object.prototype.hasOwnProperty.call(transStore, savedLang);
      if (known) targetLang = savedLang;
    }
    if (langSel) langSel.value = targetLang;
    let showTrans = !!transStore[targetLang];
    let transBusy = false;
    let toastTimer = 0;

    function transPack() {
      return transStore[targetLang] || null;
    }

    function updateTransBtn() {
      if (!transBtn) return;
      const pack = transPack();
      transBtn.classList.toggle('is-on', !!showTrans && !!pack);
      transBtn.setAttribute('aria-pressed', showTrans ? 'true' : 'false');
      transBtn.disabled = transBusy;
      if (transLabel) {
        transLabel.textContent = transBusy
          ? '翻译中…'
          : (showTrans && pack ? '隐藏译文' : (pack ? '显示译文' : 'AI 翻译'));
      }
    }

    function transFor(idx) {
      if (!showTrans) return '';
      const pack = transPack();
      if (!pack || !Array.isArray(pack.translations) || idx < 0 || idx >= texts.length) return '';
      return String(pack.translations[idx] || '').trim();
    }

    function attachTrans(el, idx) {
      const text = transFor(idx);
      if (!text) return;
      const pack = transPack();
      const box = document.createElement('div');
      box.className = 'ly-sub';
      const tag = document.createElement('span');
      tag.className = 'ly-sub-tag';
      tag.textContent = (pack && (pack.langLabel || pack.lang)) || '';
      const body = document.createElement('span');
      body.className = 'ly-sub-text';
      body.textContent = text;
      box.append(tag, body);
      el.appendChild(box);
    }

    // 当前已显示的句子在「开关译文 / 换语种 / 翻译返回」后立即补上或移除字幕（.ly-sub）
    function refreshTrans() {
      if (!phraseEl) return;
      const old = $('.ly-sub', phraseEl);
      const text = transFor(activeIdx);
      if (!text) {
        if (old) old.remove();
        return;
      }
      const pack = transPack();
      if (old) {
        const tag = $('.ly-sub-tag', old);
        const body = $('.ly-sub-text', old);
        if (body) body.textContent = text;
        if (tag) tag.textContent = (pack && (pack.langLabel || pack.lang)) || '';
        return;
      }
      attachTrans(phraseEl, activeIdx);
    }

    function showToast(text) {
      if (!toastEl) return;
      toastEl.textContent = text;
      toastEl.hidden = false;
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => { toastEl.hidden = true; }, 4200);
    }

    function openAiPanel(message) {
      if (!aiPanel) {
        showToast(message || '请先到「歌曲分析」页配置 AI 接口');
        return;
      }
      const msg = $('[data-ly-ai-msg]', aiPanel);
      if (msg) msg.textContent = message || '';
      const base = $('[data-ly-ai-base]', aiPanel);
      const model = $('[data-ly-ai-model]', aiPanel);
      const key = $('[data-ly-ai-key]', aiPanel);
      if (base) base.value = cfg.aiBaseUrl || AI_DEFAULT.base_url;
      if (model) model.value = cfg.aiModel || AI_DEFAULT.model;
      // 已有配置时把对应预设按钮点亮，让用户知道当前用的是哪一家
      $$('[data-ly-preset]', aiPanel).forEach((btn) => {
        btn.classList.toggle('is-active', !!base && !!model
          && base.value === (btn.dataset.base || '') && model.value === (btn.dataset.model || ''));
      });
      if (key) {
        key.value = '';
        key.placeholder = cfg.aiHasKey ? '已保存，留空则保持原 Key' : 'sk-...';
      }
      aiPanel.hidden = false;
      if (base && !base.value) base.focus();
      else if (model && !model.value) model.focus();
      else if (key) key.focus();
    }

    function closeAiPanel() {
      if (aiPanel) aiPanel.hidden = true;
    }

    async function runTranslate(force) {
      if (transBusy) return;
      const lang = targetLang;
      const pack = transStore[lang];
      if (pack && !force) {
        showTrans = true;
        updateTransBtn();
        refreshTrans();
        return;
      }
      if (!cfg.aiEnabled) {
        openAiPanel('AI 翻译需要使用大模型接口：填好下面的配置并保存，就会自动开始翻译。');
        return;
      }
      transBusy = true;
      updateTransBtn();
      try {
        const res = await fetch('/api/lyrics/translate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ track_id: cfg.track.id, lang, force: !!force }),
          signal: sig,
        });
        const payload = await res.json().catch(() => ({}));
        if (!res.ok) {
          const detail = payload && payload.detail;
          const code = detail && typeof detail === 'object' ? detail.code : '';
          const msg = detail && typeof detail === 'object'
            ? detail.message
            : (typeof detail === 'string' ? detail : `HTTP ${res.status}`);
          if (code === 'not_configured') {
            openAiPanel(msg);
            return;
          }
          throw new Error(msg || `HTTP ${res.status}`);
        }
        if (!Array.isArray(payload.translations) || payload.translations.length !== texts.length) {
          throw new Error('返回的译文行数与歌词不一致');
        }
        transStore[payload.lang] = {
          lang: payload.lang,
          langLabel: payload.langLabel || payload.lang,
          translations: payload.translations,
          model: payload.model || '',
        };
        if (targetLang === payload.lang) showTrans = true;
        refreshTrans();
      } catch (err) {
        if (err && err.name === 'AbortError') return;
        showToast(`AI 翻译失败：${err.message || '请稍后重试'}`);
      } finally {
        transBusy = false;
        updateTransBtn();
      }
    }

    if (transBtn) {
      transBtn.addEventListener('click', () => {
        if (transBusy) return;
        if (transPack()) {
          showTrans = !showTrans;
          updateTransBtn();
          refreshTrans();
          return;
        }
        runTranslate(false);
      }, { signal: sig });
    }

    if (langSel) {
      langSel.addEventListener('change', () => {
        targetLang = langSel.value;
        try { localStorage.setItem('monet-lyrics-lang', targetLang); } catch (err) { /* 隐私模式忽略 */ }
        const pack = transPack();
        showTrans = !!pack;
        updateTransBtn();
        refreshTrans();
        if (!pack) runTranslate(false);
      }, { signal: sig });
    }

    if (aiForm && aiPanel) {
      bindPresetButtons(aiPanel, sig);
      const aiMsg = $('[data-ly-ai-msg]', aiForm);
      const saveBtn = $('.ly-ai-save', aiForm);
      const cancelBtn = $('[data-ly-ai-cancel]', aiForm);
      aiForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const base = (($('[data-ly-ai-base]', aiForm) || {}).value || '').trim();
        const model = (($('[data-ly-ai-model]', aiForm) || {}).value || '').trim();
        const key = (($('[data-ly-ai-key]', aiForm) || {}).value || '').trim();
        if (!base || !model || (!key && !cfg.aiHasKey)) {
          if (aiMsg) aiMsg.textContent = '请填写 Base URL、模型与 API Key。';
          return;
        }
        if (saveBtn) saveBtn.disabled = true;
        if (aiMsg) aiMsg.textContent = '正在保存…';
        try {
          const res = await fetch('/api/ai/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ base_url: base, model, api_key: key }),
            signal: sig,
          });
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          const info = await res.json();
          cfg.aiEnabled = !!info.enabled;
          cfg.aiBaseUrl = info.base_url || base;
          cfg.aiModel = info.model || model;
          cfg.aiHasKey = !!info.has_api_key;
          if (!info.enabled) {
            if (aiMsg) aiMsg.textContent = '保存后接口仍不完整，请检查填写内容。';
            return;
          }
          if (aiMsg) aiMsg.textContent = '';
          closeAiPanel();
          runTranslate(true);
        } catch (err) {
          if (err && err.name === 'AbortError') return;
          if (aiMsg) aiMsg.textContent = `保存失败（${err.message}）`;
        } finally {
          if (saveBtn) saveBtn.disabled = false;
        }
      }, { signal: sig });
      if (cancelBtn) cancelBtn.addEventListener('click', closeAiPanel, { signal: sig });
      aiPanel.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closeAiPanel(); }
      }, { signal: sig });
    }

    // 舞台基准长度 → 字号单位（--k × --u）。全屏时舞台铺满视口：
    // 取 min(宽, 高 × 16/9)，超宽屏也不会把字放到顶出画面，竖屏则按宽度缩放
    function syncUnit() {
      if (!stage || !stage.clientWidth) return;
      const basis = Math.min(stage.clientWidth, stage.clientHeight * (16 / 9));
      stage.style.setProperty('--u', `${(basis / 100).toFixed(3)}px`);
    }

    function tick() {
      const dur = currentDuration();
      const cur = audio.currentTime || 0;
      const pct = dur ? Math.min(100, (cur / dur) * 100) : 0;
      if (lyFill) lyFill.style.width = `${pct}%`;
      if (lyBar) lyBar.style.width = `${pct}%`;
      if (lyCur) lyCur.textContent = fmt(cur);
      if (lyDur && audio.duration && isFinite(audio.duration)) lyDur.textContent = fmt(audio.duration);
      if (lySeek) lySeek.setAttribute('aria-valuenow', String(Math.round(pct)));
      if (!texts.length) return;
      const idx = indexAt(cur);
      if (idx < 0) {
        // 第一句时间戳之前：首句以等待态等在窗里，到点由 showPhrase 原地高亮显现
        showWait();
        setIntro(true);
      } else {
        setIntro(false);
        showPhrase(idx, cur);
      }
    }

    let rafId = 0;
    function loop() {
      tick();
      if (!audio.paused) rafId = requestAnimationFrame(loop);
    }
    function startLoop() {
      cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(loop);
    }
    audio.addEventListener('play', startLoop, { signal: sig });
    audio.addEventListener('pause', () => cancelAnimationFrame(rafId), { signal: sig });

    window.addEventListener('resize', syncUnit, { signal: sig });
    if (window.ResizeObserver && stage) {
      const ro = new ResizeObserver(syncUnit);
      ro.observe(stage);
      pageCleanups.push(() => ro.disconnect());
    }
    pageCleanups.push(() => {
      cancelAnimationFrame(rafId);
      clearTimeout(toastTimer);
    });

    syncUnit();
    updateTransBtn();
    onLyricsTick = tick;
    tick();
    // 进入歌词页时歌已经在播（从别的页面 SPA 切过来）：立即接上逐帧刷新
    if (!audio.paused) startLoop();
  }

  // ── 全局监听（整页生命周期只绑一次；DOM 被 SPA 换掉也不受影响）──
  audio.addEventListener('play', () => {
    markPlaying(true);
    logPlay();
  });
  audio.addEventListener('pause', () => markPlaying(false));
  audio.addEventListener('ended', () => markPlaying(false));
  audio.addEventListener('timeupdate', updateProgress);
  audio.addEventListener('loadedmetadata', updateProgress);
  audio.addEventListener('durationchange', updateProgress);

  document.addEventListener('click', (e) => {
    const t = e.target instanceof Element ? e.target : null;
    if (!t) return;

    const seekEl = t.closest('[data-seek]');
    if (seekEl) { seekFromEvent(e, seekEl); return; }

    const toggleBtn = t.closest('[data-player-toggle]');
    if (toggleBtn) { togglePlay(e); return; }

    // 上一首 / 下一首：走 SPA 导航，播着的时候无缝续播下一首
    const nextBtn = t.closest('[data-player-next]');
    if (nextBtn) {
      e.preventDefault();
      e.stopPropagation();
      const href = nextBtn.getAttribute('href');
      if (href) navigate(href, { autoplay: true });
      return;
    }

    const prevBtn = t.closest('[data-player-prev]');
    if (prevBtn) {
      e.preventDefault();
      e.stopPropagation();
      const href = prevBtn.getAttribute('href');
      if (href) navigate(href, { autoplay: true });
      return;
    }

    const backBtn = t.closest('[data-ly-back]');
    if (backBtn) { e.preventDefault(); leaveLyrics(); return; }

    const favBtn = t.closest('[data-fav]');
    if (favBtn) {
      e.preventDefault();
      fetch(`/api/favorites/${favBtn.dataset.fav}`, { method: 'POST' })
        .then((r) => r.json())
        .then((data) => {
          favBtn.classList.toggle('is-fav', !!data.favorited);
          $$('[data-back-fav]').forEach((backFav) => {
            backFav.textContent = data.favorited ? '已收藏' : '未收藏';
          });
        })
        .catch(() => {});
      return;
    }

    const flipBtn = t.closest('[data-flip]');
    if (flipBtn) {
      const flipped = flipBtn.classList.toggle('is-flipped');
      flipBtn.setAttribute('aria-pressed', flipped ? 'true' : 'false');
      flipBtn.setAttribute(
        'aria-label',
        flipped ? '封面背面：再点一下翻回正面' : '翻到封面背面，查看这首歌的播放记录',
      );
      return;
    }

    // 站内链接全部交给 SPA 导航：换页不刷新整页，<audio> 里的歌接着播
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const link = t.closest('a[href]');
    if (!link) return;
    if (link.target && link.target !== '_self') return;
    if (link.hasAttribute('download')) return;
    const href = link.getAttribute('href') || '';
    if (!href.startsWith('/') || href.startsWith('//')) return;
    e.preventDefault();
    navigate(href);
  });

  // 站内 GET 表单（首页 / 资料库的搜索）也走 SPA 导航
  document.addEventListener('submit', (e) => {
    const form = e.target;
    if (!(form instanceof HTMLFormElement)) return;
    if (e.defaultPrevented) return;
    const action = form.getAttribute('action');
    const method = (form.getAttribute('method') || 'get').toLowerCase();
    if (!action || method !== 'get' || !action.startsWith('/')) return;
    e.preventDefault();
    const params = new URLSearchParams();
    new FormData(form).forEach((v, k) => {
      if (typeof v === 'string' && v !== '') params.append(k, v);
    });
    const qs = params.toString();
    navigate(qs ? `${action}?${qs}` : action);
  });

  // 浏览器后退 / 前进
  window.addEventListener('popstate', (e) => {
    const st = e.state || {};
    navigate(location.pathname + location.search, { pop: true, restoreScroll: st.scroll || 0 });
  });

  // 拖到页面其他位置时不要让浏览器直接打开音频文件
  ['dragover', 'drop'].forEach((evt) => {
    window.addEventListener(evt, (e) => {
      if (e.dataTransfer && Array.from(e.dataTransfer.types || []).includes('Files')) e.preventDefault();
    });
  });

  // ── 空格播放/暂停（输入框内不拦截）；Esc 先关配置面板，再退出全屏歌词 ──
  document.addEventListener('keydown', (e) => {
    if (e.code === 'Escape' && $('.screen.lyrics.is-stage')) {
      e.preventDefault();
      const panel = $('[data-ly-ai-panel]:not([hidden])');
      if (panel) { panel.hidden = true; return; }
      leaveLyrics();
      return;
    }
    if (e.code !== 'Space') return;
    const t = e.target;
    const tag = (t && t.tagName) || '';
    if (/^(INPUT|TEXTAREA|SELECT|BUTTON|A)$/.test(tag) || (t && t.isContentEditable)) return;
    e.preventDefault();
    togglePlay();
  });

  if (!history.state || !history.state.monet) {
    try { history.replaceState({ monet: true, scroll: 0 }, '', location.href); } catch (err) { /* 忽略 */ }
  }
  bindPage();
})();
