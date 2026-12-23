"""听歌报告（数据分析层）：按自然周聚合播放事件，输出可视化所需的数据。"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta

from ..core.database import get_conn

WEEKDAY_LABELS = ["一", "二", "三", "四", "五", "六", "日"]


def _fmt_period(start: date, end: date) -> str:
    return f"{start.month:02d}.{start.day:02d} – {end.month:02d}.{end.day:02d}"


def _period_events(start: date, end: date) -> list[dict]:
    lo = f"{start.isoformat()} 00:00:00"
    hi = f"{(end + timedelta(days=1)).isoformat()} 00:00:00"
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT e.played_at, t.id, t.title, t.artist, t.album, t.duration_sec, t.bpm, t.moods, t.cover
            FROM play_events e JOIN tracks t ON t.id = e.track_id
            WHERE e.played_at >= ? AND e.played_at < ?
            """,
            (lo, hi),
        ).fetchall()
    return [dict(r) for r in rows]


def report_period(today: date | None = None) -> tuple[date, date]:
    """最近一个完整自然周（周一至周日）；若今天是周日则取本周。"""
    today = today or date.today()
    if today.weekday() == 6:
        end = today
    else:
        end = today - timedelta(days=today.weekday() + 1)
    return end - timedelta(days=6), end


def weekly_report(today: date | None = None) -> dict:
    start, end = report_period(today)
    events = _period_events(start, end)
    prev_events = _period_events(start - timedelta(days=7), end - timedelta(days=7))

    daily_sec = [0] * 7
    for ev in events:
        d = datetime.strptime(ev["played_at"][:10], "%Y-%m-%d").date()
        daily_sec[(d - start).days] += ev["duration_sec"]
    daily_min = [round(s / 60) for s in daily_sec]
    peak_idx = max(range(7), key=lambda i: daily_min[i]) if events else -1

    total_min = round(sum(daily_sec) / 60)
    prev_min = round(sum(e["duration_sec"] for e in prev_events) / 60)
    delta_pct = round((total_min - prev_min) / prev_min * 100) if prev_min else None

    hours, minutes = divmod(total_min, 60)
    total_text = f"{hours} 小时 {minutes} 分" if hours else f"{minutes} 分钟"

    artist_counts = Counter(e["artist"] for e in events)
    track_counts = Counter((e["id"], e["title"], e["artist"], e["cover"], e["bpm"]) for e in events)
    top_artist, top_artist_count = (artist_counts.most_common(1)[0] if artist_counts else ("—", 0))
    top_track_row = track_counts.most_common(1)[0] if track_counts else None
    top_track = None
    if top_track_row:
        (tid, title, artist, cover, bpm), count = top_track_row
        top_track = {"id": tid, "title": title, "artist": artist, "cover": cover, "count": count}

    # 关键词：按播放次数加权统计氛围标签
    mood_counts: Counter = Counter()
    first_seen: dict[str, int] = {}
    for i, ev in enumerate(events):
        for m in (ev["moods"] or "").split(","):
            if m:
                mood_counts[m] += 1
                first_seen.setdefault(m, i)
    keywords = [m for m, _ in sorted(mood_counts.items(), key=lambda kv: (-kv[1], first_seen[kv[0]]))[:5]]

    total_sec = sum(e["duration_sec"] for e in events)
    avg_bpm = round(sum(e["bpm"] * e["duration_sec"] for e in events) / total_sec) if total_sec else 0

    # 规则化 AI 小结（离线可用；接入大模型后可替换为生成式文案）
    if events and peak_idx >= 0:
        ai_summary = (
            f"这周你一共听了 {total_text}，周{WEEKDAY_LABELS[peak_idx]}是高峰（{daily_min[peak_idx]} 分钟）。"
            f"{top_artist} 陪你最久，平均节奏约 {avg_bpm} BPM，整体偏爱「{' · '.join(keywords[:3])}」的气质。"
        )
        peak = {"label": "周" + WEEKDAY_LABELS[peak_idx], "minutes": daily_min[peak_idx]}
    else:
        ai_summary = "这周还没有播放记录，去听几首歌，报告就会生成。"
        peak = {"label": "—", "minutes": 0}

    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "period_label": _fmt_period(start, end),
        "total_min": total_min,
        "total_text": total_text,
        "delta_pct": delta_pct,
        "daily": [{"label": WEEKDAY_LABELS[i], "minutes": daily_min[i]} for i in range(7)],
        "peak_idx": peak_idx,
        "peak": peak,
        "max_minutes": max(daily_min) if daily_min else 0,
        "top_artist": top_artist,
        "top_artist_count": top_artist_count,
        "top_track": top_track,
        "keywords": keywords,
        "avg_bpm": avg_bpm,
        "play_count": len(events),
        "ai_summary": ai_summary,
    }
