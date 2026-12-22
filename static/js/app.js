/* Monet Music 前端交互：播放内核、底部播放条、封面翻面、收藏、AI 电台、无损音乐上传。
   莫奈主题切换由 themes.css 的 .theme-* 类在服务端渲染完成。 */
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
    if (screen) screen.classList.add('is-playing');
    logPlay();
  });
  audio.addEventListener('pause', () => screen && screen.classList.remove('is-playing'));
  audio.addEventListener('ended', () => screen && screen.classList.remove('is-playing'));
  audio.addEventListener('timeupdate', updateProgress);
  audio.addEventListener('loadedmetadata', updateProgress);
  audio.addEventListener('durationchange', updateProgress);

  function togglePlay(e) {
    if (e) { e.preventDefault(); e.stopPropagation(); }
    if (audio.paused) {
      audio.play().catch(() => screen && screen.classList.remove('is-playing'));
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

  // ── AI 电台 ──
  const aiForm = $('#ai-form');
  if (aiForm) {
    const input = $('#ai-prompt');
    const btn = $('.generate-btn', aiForm);
    $$('[data-chip]').forEach((chip) => {
      chip.addEventListener('click', () => {
        input.value = chip.dataset.chip || '';
        input.focus();
      });
    });

    let busy = false;
    aiForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (busy) return;
      busy = true;
      btn.disabled = true;
      btn.style.opacity = '.65';
      try {
        const res = await fetch('/api/ai/playlist', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ prompt: (input.value || '').trim() }),
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        renderPlaylist(data);
        history.replaceState(null, '', `/ai?q=${encodeURIComponent(input.value.trim())}`);
      } catch (err) {
        const note = $('#ai-engine-note');
        if (note) note.textContent = `生成失败（${err.message}），请检查本地服务后重试。`;
      } finally {
        busy = false;
        btn.disabled = false;
        btn.style.opacity = '';
      }
    });
  }

  const esc = (text) => {
    const d = document.createElement('div');
    d.textContent = text == null ? '' : String(text);
    return d.innerHTML;
  };

  function renderPlaylist(data) {
    const nameEl = $('.result-name');
    const introEl = $('.result-intro');
    const listEl = $('#ai-result-list');
    if (nameEl) nameEl.textContent = data.name || '歌单';
    if (introEl) introEl.textContent = data.intro || '';
    if (listEl) {
      listEl.innerHTML = (data.items || []).map((it) => `
        <a class="result-item" href="/player/${it.id}">
          <img src="${esc(it.cover)}" alt="">
          <div class="track-main">
            <div class="track-title">${esc(it.title)}</div>
            <div class="track-sub">${esc(it.artist)} · ${esc(it.reason)}</div>
          </div>
          <span class="play-dot">${PLAY_SVG}</span>
        </a>`).join('');
    }
    const note = $('#ai-engine-note');
    if (note) {
      note.textContent = data.engine === 'llm'
        ? `由大模型（${cfg.aiModel || 'LLM'}）生成，经 Pydantic 结构校验后写入歌单。`
        : '当前为本地规则引擎：按「氛围标签 × 节奏区间」打分选曲，离线也能演示；配置 .env 后可切换为大模型生成，失败自动降级。';
    }
  }

  // ── 资料库：上传无损音乐 ──
  const uploadInput = $('[data-upload-input]');
  const uploadZone = $('[data-upload-zone]');
  const upProgress = $('[data-upload-progress]');
  const upBar = $('[data-upload-bar]');
  const upText = $('[data-upload-text]');
  const upResults = $('[data-upload-results]');
  if (uploadInput && upResults) {
    const STORE_KEY = 'monet-upload-results';
    const MAX_BYTES = 300 * 1024 * 1024;
    const UPLOAD_RE = /\.(flac|wav|aiff?|m4a|ape|wv)$/i;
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
          detail = `${r.source_format || '无损'} → FLAC（无损转码，兼容浏览器播放）`;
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
        if (!UPLOAD_RE.test(f.name)) {
          results.push({ file: f.name, status: 'failed', error: '不是支持的无损格式（FLAC / WAV / AIFF / ALAC-M4A / APE / WV）' });
        } else if (!f.size) {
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
})();
