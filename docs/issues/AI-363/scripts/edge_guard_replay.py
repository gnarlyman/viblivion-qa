"""Which keys EDGE_GUARD refuses along a recorded duel. Usage: edge_guard_replay.py <session> <first seq> <last seq>"""
import json
import sys

from vibqa.config import load_config
from vibqa.play import duel, navgrid
from vibqa.play.session import sessions_root

sid, lo, hi = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
cfg = load_config()
nav = navgrid.load(cfg.game_dir / 'Data/Oblivion.esm', sessions_root(cfg) / '_cache')
for line in open(sessions_root(cfg) / sid / 'turns.jsonl', encoding='utf-8'):
    t = json.loads(line)
    b = t.get('before') or {}
    if not t.get('seq') or not lo <= t['seq'] <= hi or not b.get('pos'):
        continue
    grid = nav.for_cell(int(b['cell_id'], 16))
    keys = {0x11: 'forward', 0x1F: 'back', 0x1E: 'left', 0x20: 'right'}
    sent = [v for k, v in keys.items() if f'key_down 0x{k:02X}' in (t.get('compiled') or '')]
    no = duel._edge_keys(grid, b['pos'], duel.P.yaw_deg_of(b))
    print(t['seq'], (t['action'] or {}).get('kind'), 'sent', sent, 'refused', sorted(no),
          'STOPS IT' if set(sent) & set(no) else '')
