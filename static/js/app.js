/* Monet Music 前端交互：播放内核、收藏、AI 电台。莫奈主题切换由 themes.css 的 .theme-* 类完成。 */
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

  const fillEl = $('.np-fill');
  const knobEl = $('.np-knob');
  const timeCur = $('[data-time-current]');

  function updateProgress() {
    if (cfg.page !== 'player' || !audio.duration || !isFinite(audio.duration)) return;
    const pct = Math.min(100, (audio.currentTime / audio.duration) * 100);
    if (fillEl) fillEl.style.width = `${pct}%`;
    if (knobEl) knobEl.style.left = `${pct}%`;
    if (timeCur) timeCur.textContent = fmt(audio.currentTime);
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

  function togglePlay(e) {
    if (e) { e.preventDefault(); e.stopPropagation(); }
    if (audio.paused) {
      audio.play().catch(() => screen && screen.classList.remove('is-playing'));
    } else {
      audio.pause();
    }
  }

  document.addEventListener('click', (e) => {
    const toggleBtn = e.target.closest('[data-player-toggle]');
    if (toggleBtn) { togglePlay(e); return; }

    const nextBtn = e.target.closest('[data-player-next]');
    if (nextBtn) {
      e.preventDefault();
      e.stopPropagation();
      if (cfg.nextUrl) window.location.href = cfg.nextUrl;
      return;
    }

    const favBtn = e.target.closest('[data-fav]');
    if (favBtn) {
      e.preventDefault();
      fetch(`/api/favorites/${favBtn.dataset.fav}`, { method: 'POST' })
        .then((r) => r.json())
        .then((data) => {
          favBtn.classList.toggle('is-fav', !!data.favorited);
          const backFav = $('[data-back-fav]');
          if (backFav) backFav.textContent = data.favorited ? '已收藏' : '未收藏';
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
      return;
    }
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
})();
