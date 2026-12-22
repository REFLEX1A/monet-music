"""命令行入口：python scripts/seed_demo.py [--force]"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services import analytics, seed as seed_service  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Monet Music demo data")
    parser.add_argument("--force", action="store_true", help="重绘封面与示例音频")
    args = parser.parse_args()
    seed_service.seed(force=args.force)
    report = analytics.weekly_report()
    top_track = report["top_track"]["title"] if report["top_track"] else "-"
    print(f"seed ok · period {report['period_label']} · total {report['total_text']} · "
          f"delta {report['delta_pct']}% · top {report['top_artist']} / {top_track}")


if __name__ == "__main__":
    main()
