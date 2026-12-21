"""Automated Offline Learning Loop for Situation Model v1 (`vibqa play situation-learn`).

Reads completed `situation-v1` (or shadow-replayed) session artifacts:
- Scores combat exchanges per `(archetype, style)` excluding anomalous intervals.
- Updates Bayesian archetype priors (`knowledge/situation/v1/priors.json`) via partial pooling.
- Updates Beta `(alpha, beta)` confidence on Situation Cards (`knowledge/situation/v1/cards.json`)
  from verified combat wins vs losses/deaths.
- Extracts death / bad-exchange post-mortems (last state where a safe option existed).
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from vibqa.play.situation_v1.tracking import classify_archetype


def _knowledge_dir() -> Path:
    return Path(__file__).resolve().parents[4] / "knowledge" / "situation" / "v1"


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def learn_from_sessions(
    session_dirs: list[Path],
    *,
    write: bool = False,
    knowledge_dir: Path | None = None,
) -> dict[str, Any]:
    """Analyze completed sessions, compute Bayesian prior & card updates, and optionally write them."""
    kdir = knowledge_dir or _knowledge_dir()
    priors_path = kdir / "priors.json"
    cards_path = kdir / "cards.json"

    priors_doc = (
        json.loads(priors_path.read_text(encoding="utf-8"))
        if priors_path.is_file()
        else {"version": 2, "priors": {}}
    )
    cards_doc = (
        json.loads(cards_path.read_text(encoding="utf-8"))
        if cards_path.is_file()
        else {"version": 2, "cards": []}
    )

    arch_samples: dict[str, list[tuple[float, float]]] = defaultdict(list)  # (hp_loss, dt_s)
    style_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"kills": 0, "hp_low": 0, "total": 0})
    card_wins: dict[str, int] = defaultdict(int)
    card_losses: dict[str, int] = defaultdict(int)
    post_mortems: list[dict[str, Any]] = []
    sessions_analyzed = 0
    quarantined_turns = 0

    for sdir in session_dirs:
        if not sdir.is_dir():
            continue
        turns = _read_jsonl(sdir / "turns.jsonl")
        if not turns:
            continue
        sessions_analyzed += 1
        res = (
            json.loads((sdir / "result.json").read_text(encoding="utf-8"))
            if (sdir / "result.json").is_file()
            else {}
        )
        sit_dir = sdir / "situation"
        if not sit_dir.is_dir():
            sit_dir = sdir / "situation_shadow"
        anoms = _read_jsonl(sit_dir / "anomalies.jsonl")
        anom_frames = {int(a.get("sim_frame", -1)) for a in anoms}
        forecasts = _read_jsonl(sit_dir / "forecasts.jsonl")
        cards_by_frame: dict[int, list[str]] = {
            int(f.get("sim_frame", -1)): list(f.get("cards") or []) for f in forecasts
        }

        # Track last safe state for death post-mortems
        last_safe: dict[str, Any] | None = None
        for rec in turns:
            b = rec.get("before")
            a = rec.get("after")
            m = rec.get("model_obs") or {}
            act = rec.get("action") or {}
            outcome = ((rec.get("result") or {}).get("outcome")) or ""
            if not isinstance(b, dict) or not isinstance(a, dict):
                continue
            f0, f1 = b.get("world_frame"), a.get("world_frame")
            if isinstance(f1, int) and f1 in anom_frames:
                quarantined_turns += 1
                continue

            hp0, hp1 = b.get("hp"), a.get("hp")
            if isinstance(hp0, (int, float)) and hp0 >= 60.0:
                last_safe = {
                    "turn": rec.get("turn"),
                    "frame": f0,
                    "hp": round(hp0, 1),
                    "action": act,
                    "place": m.get("place") or m.get("cell"),
                }

            # Score attack styles and active cards
            if act.get("type") == "attack":
                style = str(act.get("style") or "auto")
                style_stats[style]["total"] += 1
                active_cards = cards_by_frame.get(int(f0 or -1), [])
                ref = str(act.get("ref") or "").upper().removeprefix("0X")
                killed_in_after = any(
                    str(n.get("ref") or "").upper().removeprefix("0X") == ref and n.get("dead") == 1
                    for n in (a.get("nearby") or [])
                )
                if outcome == "killed" or killed_in_after:
                    style_stats[style]["kills"] += 1
                    for cid in active_cards:
                        card_wins[cid] += 1
                elif outcome in ("hp_low", "low_hp", "exchange_reversed") or (
                    isinstance(hp0, (int, float)) and isinstance(hp1, (int, float)) and hp0 - hp1 >= 45.0
                ):
                    style_stats[style]["hp_low"] += 1
                    for cid in active_cards:
                        card_losses[cid] += 1

            # Empirical 1v1 damage intervals for Bayesian prior updates
            if (
                b.get("mode") == 1
                and a.get("mode") == 1
                and b.get("cell_id") == a.get("cell_id")
                and isinstance(f0, int)
                and isinstance(f1, int)
                and f1 > f0
                and isinstance(hp0, (int, float))
                and isinstance(hp1, (int, float))
            ):
                dt_s = (f1 - f0) / 60.0
                loss = hp0 - hp1
                if 1.0 < loss < 180.0 and 0.1 <= dt_s <= 12.0:
                    hostiles = [
                        r
                        for r in (m.get("nearby") or [])
                        if r.get("hostile") and not r.get("dead") and float(r.get("dist") or 9999) < 800
                    ]
                    if len(hostiles) == 1:
                        h = hostiles[0]
                        arch, _ = classify_archetype(str(h.get("name") or ""), str(h.get("type") or "CREA"))
                        arch_samples[arch].append((loss, dt_s))

        if res.get("stop_reason") == "dead":
            post_mortems.append(
                {
                    "session_id": sdir.name,
                    "last_safe_state": last_safe,
                    "turns": res.get("model_turns"),
                }
            )
            # Penalize cards active on the final turn before death
            if forecasts:
                for cid in forecasts[-1].get("cards") or []:
                    card_losses[cid] += 1

    # Compute conservative Bayesian updates to priors & cards
    prior_updates: dict[str, dict[str, Any]] = {}
    priors_map = priors_doc.setdefault("priors", {})
    for arch, rows in arch_samples.items():
        if len(rows) < 2:
            continue
        avg_dps = sum(loss / dt for loss, dt in rows) / len(rows)
        cur = priors_map.get(arch) or {
            "dmg_shape": 4.0,
            "dmg_rate": 0.25,
            "attack_cadence_s": 1.6,
            "reach": 150.0,
            "move_speed": 225.0,
            "ranged": arch in ("ranged_caster", "scamp_skirmisher"),
        }
        cadence = float(cur.get("attack_cadence_s", 1.6))
        # Blend observed DPS gently (25% weight) toward existing prior to avoid overfitting small batches
        old_mean_dmg = float(cur["dmg_shape"]) / max(1e-4, float(cur["dmg_rate"]))
        obs_mean_dmg = max(4.0, min(80.0, avg_dps * cadence * 2.0))  # account for ~0.5 hit_prob
        new_mean_dmg = 0.75 * old_mean_dmg + 0.25 * obs_mean_dmg
        new_rate = round(float(cur["dmg_shape"]) / max(1.0, new_mean_dmg), 4)
        prior_updates[arch] = {
            "samples": len(rows),
            "observed_avg_dps": round(avg_dps, 2),
            "old_dmg_rate": cur["dmg_rate"],
            "new_dmg_rate": new_rate,
        }
        if write:
            cur["dmg_rate"] = new_rate
            priors_map[arch] = cur

    card_updates: dict[str, dict[str, Any]] = {}
    for card in cards_doc.get("cards") or []:
        cid = card.get("id")
        wins, losses = card_wins.get(cid, 0), card_losses.get(cid, 0)
        if wins == 0 and losses == 0:
            continue
        old_a, old_b = float(card.get("alpha", 2.0)), float(card.get("beta", 1.0))
        # Cap per-batch step to preserve stability
        new_a = round(old_a + min(3.0, float(wins)), 2)
        new_b = round(old_b + min(3.0, float(losses)), 2)
        card_updates[cid] = {
            "wins": wins,
            "losses": losses,
            "old_conf": round(old_a / (old_a + old_b), 3),
            "new_conf": round(new_a / (new_a + new_b), 3),
        }
        if write:
            card["alpha"] = new_a
            card["beta"] = new_b

    if write and (prior_updates or card_updates):
        kdir.mkdir(parents=True, exist_ok=True)
        priors_doc["version"] = int(priors_doc.get("version", 2)) + 1
        priors_path.write_text(json.dumps(priors_doc, indent=2) + "\n", encoding="utf-8")
        cards_doc["version"] = int(cards_doc.get("version", 2)) + 1
        cards_path.write_text(json.dumps(cards_doc, indent=2) + "\n", encoding="utf-8")

    return {
        "sessions_analyzed": sessions_analyzed,
        "quarantined_anomalous_turns": quarantined_turns,
        "written": write,
        "style_stats": dict(style_stats),
        "prior_updates": prior_updates,
        "card_updates": card_updates,
        "post_mortems": post_mortems,
    }
