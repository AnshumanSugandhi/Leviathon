"""lab/scripts/log_experiment.py — Sprint Experiment Scorecard & Promotion Gate.

Persists episode experiments to a JSON db (default lab/experiments.json) and computes
promotion readiness per style for LV Studio promotion.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

VALID_CHANNELS = ("chupchaap", "chitraverse")
DEFAULT_DB = Path("lab/experiments.json")
READY_STATUS = "READY_TO_PROMOTE_TO_LV_STUDIO"
TESTING_STATUS = "TESTING"


def _load_db(db_path: Path) -> dict[str, Any]:
    if not db_path.is_file():
        return {"episodes": []}
    try:
        data = json.loads(db_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and isinstance(data.get("episodes"), list) else {"episodes": []}
    except Exception:
        return {"episodes": []}


def _save_db(db_path: Path, data: dict[str, Any]) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def register_episode(
    db_path: Path,
    episode_id: str,
    episode_dir: str,
    channel: str,
    style: str,
    hook_type: str,
) -> dict[str, Any]:
    if channel not in VALID_CHANNELS:
        raise ValueError(f"channel must be one of {VALID_CHANNELS}, got: {channel}")
    data = _load_db(db_path)
    episodes = data.setdefault("episodes", [])
    for ep in episodes:
        if str(ep.get("episode_id")) == str(episode_id):
            ep.update({
                "episode_dir": episode_dir,
                "channel": channel,
                "style": style,
                "hook_type": hook_type,
            })
            _save_db(db_path, data)
            return {"ok": True, "episode_id": episode_id, "updated": True}
    episodes.append({
        "episode_id": episode_id,
        "episode_dir": episode_dir,
        "channel": channel,
        "style": style,
        "hook_type": hook_type,
        "metrics": None,
    })
    _save_db(db_path, data)
    return {"ok": True, "episode_id": episode_id, "updated": False}


def log_metrics(
    db_path: Path,
    episode_id: str,
    views: int,
    stayed_pct: float,
    avg_view_pct: float,
    shares: int,
    saves: int,
) -> dict[str, Any]:
    data = _load_db(db_path)
    episodes = data.setdefault("episodes", [])
    for ep in episodes:
        if str(ep.get("episode_id")) == str(episode_id):
            ep["metrics"] = {
                "views": int(views),
                "stayed_pct": float(stayed_pct),
                "avg_view_pct": float(avg_view_pct),
                "shares": int(shares),
                "saves": int(saves),
            }
            _save_db(db_path, data)
            return {"ok": True, "episode_id": episode_id, "metrics_logged": True}
    return {"ok": False, "episode_id": episode_id, "error": f"episode_id {episode_id} not registered"}


def build_report(db_path: Path) -> dict[str, Any]:
    data = _load_db(db_path)
    episodes = data.get("episodes", [])

    by_style: dict[str, list[dict[str, Any]]] = {}
    for ep in episodes:
        by_style.setdefault(str(ep.get("style") or "unknown"), []).append(ep)

    report: dict[str, Any] = {}
    for style, eps in by_style.items():
        n = len(eps)
        metrics_list = [ep.get("metrics") for ep in eps if isinstance(ep.get("metrics"), dict)]

        def _avg(key: str) -> float:
            vals = [float(m[key]) for m in metrics_list if key in m]
            return round(sum(vals) / len(vals), 2) if vals else 0.0

        winners = [
            m for m in metrics_list
            if float(m.get("stayed_pct") or 0.0) >= 65.0
            and float(m.get("avg_view_pct") or 0.0) >= 85.0
        ]

        status = READY_STATUS if (n >= 5 and len(winners) >= 2) else TESTING_STATUS

        report[style] = {
            "episodes": n,
            "avg_stayed_pct": _avg("stayed_pct"),
            "avg_view_pct": _avg("avg_view_pct"),
            "avg_views": _avg("views"),
            "avg_shares": _avg("shares"),
            "avg_saves": _avg("saves"),
            "winners": len(winners),
            "status": status,
        }

    return {
        "ok": True,
        "total_episodes": len(episodes),
        "styles": report,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Register lab experiments, log retention metrics, and report promotion gate status.")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Path to experiments JSON db")
    sub = parser.add_subparsers(dest="command", required=True)

    p_reg = sub.add_parser("register", help="Register a new episode experiment")
    p_reg.add_argument("--episode-id", required=True)
    p_reg.add_argument("--episode-dir", required=True)
    p_reg.add_argument("--channel", required=True, choices=list(VALID_CHANNELS))
    p_reg.add_argument("--style", required=True)
    p_reg.add_argument("--hook-type", required=True)

    p_met = sub.add_parser("metrics", help="Log retention metrics for a registered episode")
    p_met.add_argument("--episode-id", required=True)
    p_met.add_argument("--views", type=int, required=True)
    p_met.add_argument("--stayed-pct", type=float, required=True)
    p_met.add_argument("--avg-view-pct", type=float, required=True)
    p_met.add_argument("--shares", type=int, required=True)
    p_met.add_argument("--saves", type=int, required=True)

    sub.add_parser("report", help="Compute per-style averages and promotion-gate status")

    args = parser.parse_args()
    db_path = Path(args.db)

    if args.command == "register":
        res = register_episode(db_path, args.episode_id, args.episode_dir, args.channel, args.style, args.hook_type)
    elif args.command == "metrics":
        res = log_metrics(db_path, args.episode_id, args.views, args.stayed_pct, args.avg_view_pct, args.shares, args.saves)
    elif args.command == "report":
        res = build_report(db_path)
    else:
        parser.error(f"unknown command: {args.command}")
        return

    print(json.dumps(res))


if __name__ == "__main__":
    main()
