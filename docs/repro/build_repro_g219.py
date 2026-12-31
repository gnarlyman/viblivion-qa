"""Generate repro_g219_hud_text_black.txt (standalone Oblivion64.exe @repro for G-219)."""
from __future__ import annotations

import argparse
from pathlib import Path

CYCLES = 520  # 520 * 8 HUD active-effect icon_timer (Health_Bar01.NIF) lights = 4,160 > 4,096


def build_text(cycles: int = CYCLES) -> str:
    lines = [
        "@repro G-219 HUD and menu text darkens/blacks out after 4096 HUD 3D light allocations",
        "@fps 240",
        "coc TestingHall",
        "set gamehour to 12",
        "fw 00038EEE 1",
        "@wait 80f",
        "player.additem 0000000F 1",
        "@wait 10f",
        "@screenshot g219_before_wrap",
        'SetMenuFloatValue "menufade" 1004 0',
        "@wait 2f",
    ]
    for _ in range(cycles):
        lines.extend([
            "player.additem 0004E93A 1",
            "player.equipitem 0004E93A 0",
            "@wait 2f",
            "player.dispel 0004E93A",
            "@wait 2f",
        ])
    lines.extend([
        'SetMenuFloatValue "menufade" 1004 0.25',
        "@wait 10f",
        "player.additem 0000000F 2",
        "@wait 10f",
        "@screenshot g219_after_wrap",
        "@expect player.GetAV Health > 0",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path(__file__).with_name("repro_g219_hud_text_black.txt"))
    args = ap.parse_args()
    args.out.write_text(build_text(), encoding="utf-8", newline="\n")
    print(f"Wrote {args.out} ({args.out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
