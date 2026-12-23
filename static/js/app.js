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

  // ── 歌词页：动态歌词动画 ──
  // 每句歌词切成 2~4 行大字，按时间逐行以「由大到小 + 去模糊」入场；换句时旧句缩小虚化退场，
  // 镜头与绿色色块同时换一套取景（SCENES）；播放/暂停沿用全局 [data-player-toggle]，进度条沿用 [data-seek]。
  const lyRoot = $('[data-lyrics-root]');
  if (lyRoot) {
    const stage = $('[data-ly-stage]', lyRoot);
    const camera = $('[data-ly-camera]', lyRoot);
    const typo = $('[data-ly-typo]', lyRoot);
    const source = $('[data-ly-source]', lyRoot);
    const lyFill = $('[data-ly-fill]', lyRoot);
    const lyCur = $('[data-ly-cur]', lyRoot);
    const lyDur = $('[data-ly-dur]', lyRoot);
    const lySeek = $('.ly-progress', lyRoot);
    const blobs = $$('.ly-blob', lyRoot);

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
      let lo = 0;
      let hi = texts.length - 1;
      let ans = 0;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (times[mid] <= now) { ans = mid; lo = mid + 1; } else { hi = mid - 1; }
      }
      return ans;
    }

    // 把一句歌词切成排版行：按标点/空格分段，过长的段再均分成 2~3 行（每行不超过 4 个字）
    const SPLIT = /[\s，。、！？；：,.!?;:…—–\-~·/|]+/;
    function segment(text) {
      const rows = [];
      String(text).split(SPLIT).filter(Boolean).forEach((part) => {
        const chars = Array.from(part);
        const n = chars.length;
        if (n <= 4) { rows.push(part); return; }
        const k = Math.min(3, Math.ceil(n / 4));
        const size = Math.ceil(n / k);
        for (let p = 0; p < n; p += size) rows.push(chars.slice(p, p + size).join(''));
      });
      return rows.length ? rows.slice(0, 4) : [String(text)];
    }

    // 行布局：x=左边缘（舞台宽度的 %），y=上边缘（舞台高度的 %），k=字号（舞台宽度的 %），r=倾角
    const LAYOUTS = {
      1: [
        [{ x: 16, y: 16, k: 18, r: -2.5 }],
        [{ x: 10, y: 18, k: 17, r: 2 }],
        [{ x: 22, y: 14, k: 19, r: -1.5 }],
      ],
      2: [
        [{ x: 36, y: 4, k: 15, r: -2.5 }, { x: 5, y: 34, k: 17, r: 1.5 }],
        [{ x: 6, y: 5, k: 15, r: 2 }, { x: 24, y: 35, k: 16.5, r: -1.5 }],
        [{ x: 28, y: 4, k: 16, r: 1.5 }, { x: 8, y: 36, k: 16, r: -2 }],
      ],
      3: [
        [{ x: 6, y: 2.5, k: 13, r: -2 }, { x: 24, y: 26, k: 13.5, r: 1.5 }, { x: 3, y: 50, k: 14.5, r: -1.5 }],
        [{ x: 24, y: 2.5, k: 13, r: 2 }, { x: 8, y: 26.5, k: 14, r: -1.5 }, { x: 20, y: 50, k: 14, r: 1.5 }],
        [{ x: 10, y: 3, k: 14, r: 1.5 }, { x: 2, y: 27, k: 14.5, r: -2 }, { x: 16, y: 51, k: 13.5, r: 1.5 }],
      ],
      4: [
        [{ x: 34, y: 0.5, k: 10, r: -1.5 }, { x: 5, y: 19.5, k: 10.5, r: 1.5 }, { x: 20, y: 38.5, k: 11, r: -1.5 }, { x: 4, y: 57.5, k: 11, r: 1.5 }],
        [{ x: 6, y: 0.5, k: 10.5, r: 1.5 }, { x: 26, y: 19.5, k: 10.5, r: -1.5 }, { x: 10, y: 38.5, k: 11, r: 1.5 }, { x: 28, y: 57.5, k: 10.5, r: -1.5 }],
      ],
    };

    // 每句换一套取景：cam = [x%, y%, 缩放, 旋转°]，blobs = 三个色块的 [x%, y%, 缩放]
    const SCENES = [
      { cam: [1.4, -0.8, 1.05, -0.7], blobs: [[-6, 8, 1.02], [10, -4, 1.06], [-4, 10, 0.94]] },
      { cam: [-1.8, 1.2, 1.11, 0.8], blobs: [[12, 10, 1.1], [-8, 6, 0.92], [6, -10, 1.04]] },
      { cam: [1.0, 1.6, 1.08, 1.1], blobs: [[-12, -4, 0.95], [6, 12, 1.14], [12, 6, 1]] },
      { cam: [-1.4, -1.4, 1.14, -0.9], blobs: [[6, -12, 1.08], [14, 6, 1], [-10, -2, 0.9]] },
      { cam: [2.0, -0.4, 1.04, 0.6], blobs: [[-10, 12, 1.02], [-2, -10, 0.96], [14, 8, 1.12]] },
      { cam: [-1.0, 1.0, 1.1, -0.6], blobs: [[14, -6, 0.9], [-12, 8, 1.1], [2, 10, 1.02]] },
    ];

    let sceneIdx = -1;
    function moveScene(i) {
      if (i === sceneIdx) return;
      sceneIdx = i;
      const v = SCENES[i % SCENES.length];
      if (camera) {
        camera.style.transform =
          `translate3d(${v.cam[0]}%, ${v.cam[1]}%, 0) scale(${v.cam[2]}) rotate(${v.cam[3]}deg)`;
      }
      blobs.forEach((b, k) => {
        const t = v.blobs[k % v.blobs.length];
        b.style.setProperty('--tx', String(t[0]));
        b.style.setProperty('--ty', String(t[1]));
        b.style.setProperty('--ts', String(t[2]));
      });
    }

    // 稳定伪随机（同一句每次打开都排得一样）
    function jitter(a, b, c) {
      const s = Math.sin(a * 12.9898 + b * 78.233 + c * 37.719) * 43758.5453;
      return (s - Math.floor(s)) * 2 - 1;
    }

    function buildPhrase(idx, now) {
      const [start, end] = spanOf(idx);
      const rows = segment(texts[idx]);
      const table = LAYOUTS[Math.min(rows.length, 4)];
      const variant = table[idx % table.length];
      const step = Math.min(0.95, Math.max(0.42, (end - start) * 0.3));
      const lead = Math.min(Math.max(0, start - now), 0.7);
      const el = document.createElement('div');
      el.className = 'ly-phrase';
      el.dataset.phrase = String(idx);
      rows.forEach((line, i) => {
        const base = variant[i % variant.length];
        const len = Math.max(1, Array.from(line).length);
        const x = Math.min(80, Math.max(2, base.x + jitter(idx, i, 1) * 3.2));
        const y = Math.max(1, base.y + jitter(idx, i, 2) * 1.8);
        const k = Math.max(5, Math.min(base.k, (96 - x) / (len * 1.08)));
        const r = base.r + jitter(idx, i, 3) * 1.1;
        const row = document.createElement('div');
        row.className = 'ly-row';
        row.style.left = `${x.toFixed(2)}%`;
        row.style.top = `${y.toFixed(2)}%`;
        row.style.setProperty('--k', k.toFixed(2));
        row.style.setProperty('--r', `${r.toFixed(2)}deg`);
        row.style.setProperty('--d', `${(lead + i * step).toFixed(2)}s`);
        const word = document.createElement('span');
        word.className = 'ly-word';
        word.textContent = line;
        row.appendChild(word);
        el.appendChild(row);
      });
      return el;
    }

    let activeIdx = -2;
    let phraseEl = null;

    function showPhrase(idx, now) {
      if (idx === activeIdx || idx < 0 || idx >= texts.length) return;
      activeIdx = idx;
      const next = buildPhrase(idx, now);
      typo.appendChild(next);
      const old = phraseEl;
      phraseEl = next;
      requestAnimationFrame(() => next.classList.add('is-in'));
      if (old && old !== next) {
        old.classList.add('is-leaving');
        setTimeout(() => old.remove(), 480);
      }
      moveScene(idx);
    }

    // 舞台宽度 → 字号单位（--k × --u）
    function syncUnit() {
      if (!stage || !stage.clientWidth) return;
      stage.style.setProperty('--u', `${(stage.clientWidth / 100).toFixed(3)}px`);
    }

    function tick() {
      const dur = currentDuration();
      const cur = audio.currentTime || 0;
      const pct = dur ? Math.min(100, (cur / dur) * 100) : 0;
      if (lyFill) lyFill.style.width = `${pct}%`;
      if (lyCur) lyCur.textContent = fmt(cur);
      if (lyDur && audio.duration && isFinite(audio.duration)) lyDur.textContent = fmt(audio.duration);
      if (lySeek) lySeek.setAttribute('aria-valuenow', String(Math.round(pct)));
      if (texts.length) showPhrase(indexAt(cur), cur);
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

    window.addEventListener('resize', syncUnit);
    if (window.ResizeObserver && stage) new ResizeObserver(syncUnit).observe(stage);

    syncUnit();
    onLyricsTick = tick;
    tick();
  }
})();
