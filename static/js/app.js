/* 一 · 前端交互：播放内核、底部播放条、封面翻面、收藏、歌曲分析（AI）、任意格式音乐上传。
   封面主题切换由 themes.css 的 .theme-* 类在服务端渲染完成。 */
(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const screen = $('.screen');
  const audio = $('#monet-audio');
  const cfg = window.MONET || {};
  if (!audio) return;

  const currentTrack = cfg.track || cfg.nowPlaying || null;
  if (currentTrack && currentTrack.audio) audio.src = currentTrack.audio;

  const PLAY_SVG = '<svg viewBox="0 0 24 24" width="12" height="12" fill="currentColor" aria-hidden="true"><path d="M8.1 5.35c0-1.17 1.28-1.88 2.27-1.26l10.15 6.5a1.5 1.5 0 0 1 0 2.53l-10.15 6.5c-.99.62-2.27-.09-2.27-1.26V5.35Z"/></svg>';

  const fmt = (sec) => {
    const s = Math.max(0, Math.floor(sec || 0));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
  };

  // ── 播放条同步：播放页以当前曲目为准（服务端默认渲染 now_playing）──
  const pb = {
    link: $('[data-pb-link]'),
    cover: $('[data-pb-cover]'),
    title: $('[data-pb-title]'),
    artist: $('[data-pb-artist]'),
    fill: $('.pb-fill'),
    cur: $('[data-pb-cur]'),
    dur: $('[data-pb-dur]'),
  };
  if (currentTrack) {
    if (pb.title) pb.title.textContent = currentTrack.title;
    if (pb.artist) pb.artist.textContent = currentTrack.artist;
    if (pb.cover) pb.cover.style.backgroundImage = `url("${currentTrack.cover}")`;
    if (pb.link) pb.link.href = `/player/${currentTrack.id}`;
    if (pb.dur && currentTrack.duration_sec) pb.dur.textContent = fmt(currentTrack.duration_sec);
  }

  const fillEl = $('.np-fill');
  const knobEl = $('.np-knob');
  const timeCur = $('[data-time-current]');
  let onLyricsTick = null; // 歌词页（若存在）注册的逐行同步回调

  function currentDuration() {
    if (audio.duration && isFinite(audio.duration) && audio.duration > 0) return audio.duration;
    return (currentTrack && currentTrack.duration_sec) || 0;
  }

  function updateProgress() {
    const dur = currentDuration();
    const cur = audio.currentTime || 0;
    const pct = dur ? Math.min(100, (cur / dur) * 100) : 0;
    if (pb.fill) pb.fill.style.width = `${pct}%`;
    if (pb.cur) pb.cur.textContent = fmt(cur);
    if (pb.dur && audio.duration && isFinite(audio.duration)) pb.dur.textContent = fmt(audio.duration);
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

  let logged = false;
  function logPlay() {
    if (!currentTrack || logged) return;
    logged = true;
    fetch('/api/player/play', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ track_id: currentTrack.id }),
    }).catch(() => {});
  }

  audio.addEventListener('play', () => {
    markPlaying(true);
    logPlay();
  });
  audio.addEventListener('pause', () => markPlaying(false));
  audio.addEventListener('ended', () => markPlaying(false));
  audio.addEventListener('timeupdate', updateProgress);
  audio.addEventListener('loadedmetadata', updateProgress);
  audio.addEventListener('durationchange', updateProgress);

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

  document.addEventListener('click', (e) => {
    const seekEl = e.target.closest('[data-seek]');
    if (seekEl) { seekFromEvent(e, seekEl); return; }

    const toggleBtn = e.target.closest('[data-player-toggle]');
    if (toggleBtn) { togglePlay(e); return; }

    const nextBtn = e.target.closest('[data-player-next]');
    if (nextBtn) {
      e.preventDefault();
      e.stopPropagation();
      if (cfg.nextUrl) window.location.href = cfg.nextUrl;
      return;
    }

    const prevBtn = e.target.closest('[data-player-prev]');
    if (prevBtn) {
      if (!cfg.prevUrl) return; // 非播放页：沿用服务端链接
      e.preventDefault();
      e.stopPropagation();
      window.location.href = cfg.prevUrl;
      return;
    }

    const favBtn = e.target.closest('[data-fav]');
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

    const flipBtn = e.target.closest('[data-flip]');
    if (flipBtn) {
      const flipped = flipBtn.classList.toggle('is-flipped');
      flipBtn.setAttribute('aria-pressed', flipped ? 'true' : 'false');
      flipBtn.setAttribute(
        'aria-label',
        flipped ? '封面背面：再点一下翻回正面' : '翻到封面背面，查看这首歌的播放记录',
      );
    }
  });

  // ── 音量（记忆在本地） ──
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
    });
  }

  // ── 空格播放/暂停（输入框内不拦截） ──
  document.addEventListener('keydown', (e) => {
    if (e.code !== 'Space') return;
    const t = e.target;
    const tag = (t && t.tagName) || '';
    if (/^(INPUT|TEXTAREA|SELECT|BUTTON|A)$/.test(tag) || (t && t.isContentEditable)) return;
    e.preventDefault();
    togglePlay();
  });

  // ── 歌曲分析（AI）──
  const analyzeBtn = $('#ai-analyze-btn');
  const aiError = $('#ai-error');
  let aiState = { enabled: !!cfg.aiEnabled, model: cfg.aiModel || '' };

  function setAiError(text) {
    if (!aiError) return;
    aiError.textContent = text || '';
    aiError.hidden = !text;
  }

  function setChips(el, items, fallback) {
    if (!el) return;
    const list = (items || []).filter((x) => x != null && String(x).trim());
    el.innerHTML = (list.length ? list : [fallback || '暂无']).map((x) => `<span class="chip chip--static">${esc(x)}</span>`).join('');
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
    });
  }

  const cfgToggle = $('#ai-config-toggle');
  const cfgPanel = $('#ai-config-panel');
  if (cfgToggle && cfgPanel) {
    cfgToggle.addEventListener('click', () => {
      const open = cfgPanel.hidden;
      cfgPanel.hidden = !open;
      cfgToggle.setAttribute('aria-expanded', String(open));
    });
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
    });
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
      });
    }
  }

  const esc = (text) => {
    const d = document.createElement('div');
    d.textContent = text == null ? '' : String(text);
    return d.innerHTML;
  };

  // ── 资料库：上传任意格式音乐（浏览器不能直接播放的由服务端转 FLAC） ──
  const uploadInput = $('[data-upload-input]');
  const uploadZone = $('[data-upload-zone]');
  const upProgress = $('[data-upload-progress]');
  const upBar = $('[data-upload-bar]');
  const upText = $('[data-upload-text]');
  const upResults = $('[data-upload-results]');
  if (uploadInput && upResults) {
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
        setTimeout(() => window.location.reload(), 1000);
      }
    }

    const pick = () => { if (!uploading) uploadInput.click(); };
    $$('[data-upload-pick]').forEach((btn) => btn.addEventListener('click', pick));
    if (uploadZone) {
      uploadZone.addEventListener('click', pick);
      uploadZone.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); }
      });
      uploadZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadZone.classList.add('is-drag');
      });
      uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('is-drag'));
      uploadZone.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadZone.classList.remove('is-drag');
        handleFiles(e.dataTransfer ? e.dataTransfer.files : null);
      });
    }
    uploadInput.addEventListener('change', () => {
      handleFiles(uploadInput.files);
      uploadInput.value = '';
    });
    // 拖到页面其他位置时不要让浏览器直接打开音频文件
    ['dragover', 'drop'].forEach((evt) => {
      window.addEventListener(evt, (e) => {
        if (e.dataTransfer && Array.from(e.dataTransfer.types || []).includes('Files')) e.preventDefault();
      });
    });

    // 上传完成刷新页面后，把结果带回来继续显示
    try {
      const cached = sessionStorage.getItem(STORE_KEY);
      if (cached) {
        sessionStorage.removeItem(STORE_KEY);
        renderUploadResults(JSON.parse(cached));
      }
    } catch (err) { /* ignore */ }
  }

  // ── 歌词页：LRC 逐行同步 + 样式 / 动效设置（localStorage 记忆） ──
  const lyRoot = $('[data-lyrics-root]');
  if (lyRoot) {
    const stage = $('[data-ly-stage]', lyRoot);
    const viewport = $('[data-ly-viewport]', lyRoot);
    const linesBox = $('[data-ly-lines]', lyRoot);
    const lineEls = linesBox ? $$('.ly-line', linesBox) : [];
    const lyFill = $('[data-ly-fill]', lyRoot);
    const lyCur = $('[data-ly-cur]', lyRoot);
    const lyDur = $('[data-ly-dur]', lyRoot);
    const lySeek = $('.ly-progress', lyRoot);
    const synced = !!(cfg.lyrics && cfg.lyrics.synced) && lineEls.some((el) => el.dataset.t !== '');
    const times = lineEls.map((el) => (el.dataset.t === '' ? null : Number(el.dataset.t)));
    const styleIds = $$('[data-ly-style]', lyRoot).map((el) => el.dataset.lyStyle);

    const DEFAULTS = {
      style: styleIds[0] || 'liuguang',
      fx: true, emphasize: true, motion: 1, dur: 0.45,
      blur: 26, dim: 0.5, halo: true, grain: true,
      font: 'sans', size: 34, weight: 700, lead: 1.55,
      align: 'center', offset: 0, neighbors: true, times: false,
    };
    const RANGES = {
      motion: [0.5, 1.5], dur: [0.15, 0.8], blur: [8, 48], dim: [0.25, 0.75],
      size: [22, 54], lead: [1.2, 2.2], offset: [-0.5, 0.5],
    };
    const FMT = {
      motion: (v) => `${Number(v).toFixed(2)}x`,
      dur: (v) => `${Number(v).toFixed(2)}s`,
      blur: (v) => `${Math.round(v)}px`,
      dim: (v) => Number(v).toFixed(2),
      size: (v) => `${Math.round(v)}px`,
      lead: (v) => Number(v).toFixed(2),
      offset: (v) => `${v > 0 ? '+' : ''}${Number(v).toFixed(2)}s`,
    };
    const LS_KEY = 'monet-lyrics-v1';

    function normalize(raw) {
      const next = { ...DEFAULTS };
      if (!raw || typeof raw !== 'object') return next;
      Object.keys(DEFAULTS).forEach((key) => {
        const def = DEFAULTS[key];
        const val = raw[key];
        if (typeof def === 'boolean') {
          if (typeof val === 'boolean') next[key] = val;
        } else if (typeof def === 'number') {
          if (val !== null && val !== '' && isFinite(Number(val))) next[key] = Number(val);
        } else if (typeof val === 'string') {
          next[key] = val;
        }
      });
      Object.entries(RANGES).forEach(([key, [lo, hi]]) => {
        next[key] = Math.min(hi, Math.max(lo, next[key]));
      });
      if (!styleIds.includes(next.style)) next.style = DEFAULTS.style;
      if (!['sans', 'serif', 'mono'].includes(next.font)) next.font = DEFAULTS.font;
      if (!['center', 'left'].includes(next.align)) next.align = DEFAULTS.align;
      if (![500, 600, 700].includes(Number(next.weight))) next.weight = DEFAULTS.weight;
      return next;
    }

    let state = DEFAULTS;
    try {
      state = normalize(JSON.parse(localStorage.getItem(LS_KEY) || 'null'));
    } catch (err) {
      state = { ...DEFAULTS };
    }

    function saveState() {
      try { localStorage.setItem(LS_KEY, JSON.stringify(state)); } catch (err) { /* 隐私模式忽略 */ }
    }

    let activeTab = 'motion';

    function syncControls() {
      $$('[data-ly-toggle]', lyRoot).forEach((el) => el.setAttribute('aria-checked', String(!!state[el.dataset.lyToggle])));
      $$('[data-ly-range]', lyRoot).forEach((el) => {
        const key = el.dataset.lyRange;
        const val = state[key];
        if (document.activeElement !== el) el.value = String(val);
        const min = Number(el.min);
        const max = Number(el.max);
        const pct = max > min ? ((val - min) / (max - min)) * 100 : 0;
        el.style.setProperty('--p', `${Math.min(100, Math.max(0, pct)).toFixed(1)}%`);
        const out = $(`[data-ly-out="${key}"]`, lyRoot);
        if (out) out.textContent = FMT[key] ? FMT[key](val) : String(val);
      });
      $$('[data-ly-seg]', lyRoot).forEach((seg) => {
        const key = seg.dataset.lySeg;
        $$('button', seg).forEach((btn) => btn.setAttribute('aria-pressed', String(btn.dataset.value === String(state[key]))));
      });
      $$('[data-ly-style]', lyRoot).forEach((btn) => {
        const on = btn.dataset.lyStyle === state.style;
        btn.classList.toggle('is-active', on);
        btn.setAttribute('aria-pressed', String(on));
      });
      $$('[data-ly-tab]', lyRoot).forEach((tab) => {
        const on = tab.dataset.lyTab === activeTab;
        tab.classList.toggle('is-active', on);
        tab.setAttribute('aria-selected', String(on));
      });
      $$('[data-ly-pane]', lyRoot).forEach((pane) => {
        pane.hidden = pane.dataset.lyPane !== activeTab;
      });
    }

    let activeIdx = -2;

    function recenter() {
      if (!linesBox || !viewport || activeIdx < 0 || !lineEls[activeIdx]) return;
      const el = lineEls[activeIdx];
      const target = viewport.clientHeight / 2 - (el.offsetTop + el.offsetHeight / 2);
      linesBox.style.transform = `translate3d(0, ${Math.round(target)}px, 0)`;
    }

    function applyState() {
      if (stage) {
        stage.dataset.style = state.style;
        stage.dataset.fx = state.fx ? 'on' : 'off';
        stage.dataset.emphasize = state.emphasize ? 'on' : 'off';
        stage.dataset.halo = state.halo ? 'on' : 'off';
        stage.dataset.grain = state.grain ? 'on' : 'off';
        stage.dataset.font = state.font;
        stage.dataset.weight = String(state.weight);
        stage.dataset.align = state.align;
        stage.dataset.neighbors = state.neighbors ? 'on' : 'off';
        stage.dataset.times = state.times ? 'on' : 'off';
        stage.style.setProperty('--ly-motion', String(state.motion));
        stage.style.setProperty('--ly-dur', `${state.dur}s`);
        stage.style.setProperty('--ly-blur', `${state.blur}px`);
        stage.style.setProperty('--ly-dim', String(state.dim));
        stage.style.setProperty('--ly-size', `${state.size}px`);
        stage.style.setProperty('--ly-lead', String(state.lead));
      }
      syncControls();
      recenter();
    }

    const LINE_SEC = 4; // 没有时间戳的纯文本歌词：按每行约 4 秒估算推进

    function indexAt(now) {
      if (!lineEls.length) return -1;
      const t = (Number(now) || 0) + state.offset;
      if (synced) {
        let lo = 0;
        let hi = lineEls.length - 1;
        let ans = 0;
        while (lo <= hi) {
          const mid = (lo + hi) >> 1;
          if (times[mid] <= t) { ans = mid; lo = mid + 1; } else { hi = mid - 1; }
        }
        return ans;
      }
      return Math.min(lineEls.length - 1, Math.floor(Math.max(0, t) / LINE_SEC));
    }

    function setActive(idx) {
      if (idx === activeIdx) return;
      activeIdx = idx;
      lineEls.forEach((el, i) => {
        el.classList.toggle('is-active', i === idx);
        el.classList.toggle('is-next', i === idx + 1);
        el.classList.toggle('is-past', i < idx);
      });
      recenter();
    }

    function tick() {
      const dur = currentDuration();
      const cur = audio.currentTime || 0;
      const pct = dur ? Math.min(100, (cur / dur) * 100) : 0;
      if (lyFill) lyFill.style.width = `${pct}%`;
      if (lyCur) lyCur.textContent = fmt(cur);
      if (lyDur && audio.duration && isFinite(audio.duration)) lyDur.textContent = fmt(audio.duration);
      if (lySeek) lySeek.setAttribute('aria-valuenow', String(Math.round(pct)));
      if (lineEls.length) setActive(indexAt(cur));
    }

    let rafId = 0;
    function loop() {
      tick();
      if (!audio.paused) rafId = requestAnimationFrame(loop);
    }
    audio.addEventListener('play', () => {
      cancelAnimationFrame(rafId);
      rafId = requestAnimationFrame(loop);
    });
    audio.addEventListener('pause', () => cancelAnimationFrame(rafId));

    if (linesBox) {
      linesBox.addEventListener('click', (e) => {
        const li = e.target.closest('.ly-line');
        if (!li || !li.classList.contains('is-seekable')) return;
        const t = Number(li.dataset.t);
        const dur = currentDuration();
        if (!dur || !isFinite(t)) return;
        audio.currentTime = Math.min(Math.max(0, t + 0.01), Math.max(0, dur - 0.05));
        tick();
      });
    }

    window.addEventListener('resize', recenter);

    lyRoot.addEventListener('click', (e) => {
      const styleBtn = e.target.closest('[data-ly-style]');
      if (styleBtn) {
        state.style = styleBtn.dataset.lyStyle;
        applyState();
        saveState();
        return;
      }
      const tab = e.target.closest('[data-ly-tab]');
      if (tab) {
        activeTab = tab.dataset.lyTab;
        syncControls();
        return;
      }
      const toggle = e.target.closest('[data-ly-toggle]');
      if (toggle) {
        const key = toggle.dataset.lyToggle;
        state[key] = !state[key];
        applyState();
        saveState();
        return;
      }
      const segBtn = e.target.closest('[data-ly-seg] button');
      if (segBtn) {
        const key = segBtn.closest('[data-ly-seg]').dataset.lySeg;
        state[key] = key === 'weight' ? Number(segBtn.dataset.value) : segBtn.dataset.value;
        applyState();
        saveState();
        return;
      }
      if (e.target.closest('[data-ly-reset]')) {
        state = { ...DEFAULTS };
        applyState();
        saveState();
      }
    });
    lyRoot.addEventListener('input', (e) => {
      const range = e.target.closest('[data-ly-range]');
      if (!range) return;
      state[range.dataset.lyRange] = Number(range.value);
      applyState();
      saveState();
    });

    onLyricsTick = tick;
    applyState();
    tick();
    recenter();
  }
})();
