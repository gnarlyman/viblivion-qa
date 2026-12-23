"""Read-only Oblivion.esm survey for AI-364. Run from the repository with .venv Python."""

import argparse
import hashlib
import math
import mmap
import re
import struct
from collections import Counter, defaultdict, deque
from itertools import pairwise
from pathlib import Path

from vibqa.config import load_config
from vibqa.play import esm_names as E
from vibqa.play import world

KINDS = set(
    b"CONT LVLI LVLC NPC_ CREA FACT FLOR INGR ALCH APPA MISC DOOR SCPT GMST RACE SPEL BSGN MGEF".split()
)
HAMMER = 0xC
TAMRIEL = 0x3C


def num(raw):
    return int.from_bytes(raw, "little")


def fmt(i):
    return f"{i:08X}"


def unpack(data):
    """Keep repeated effect and inventory fields in on-disk order."""
    pairs = list(E._subrecords(data))
    x = dict(pairs)
    return dict(
        ed=E._zstr(x.get(b"EDID", b"")),
        name=E._zstr(x.get(b"FULL", b"")),
        owner=num(x.get(b"XOWN", b"")),
        rank=int.from_bytes(x.get(b"XRNK", b"\xff"), "little", signed=True),
        glob=num(x.get(b"XGLB", b"")),
        script=num(x.get(b"SCRI", b"")),
        script_refs=[fmt(num(v)) for k, v in pairs if k == b"SCRO"] if b"SCRO" in x else [],
        source_lines=E._zstr(x.get(b"SCTX", b"")).splitlines() if b"SCTX" in x else [],
        data=x.get(b"DATA", b""),
        attr=x.get(b"ATTR", b"").hex(),
        spit=x.get(b"SPIT", b"").hex(),
        spell=[fmt(num(v)) for k, v in pairs if k == b"SPLO"],
        params=[
            (v[:4].decode("ascii"), num(v[4:8]), num(v[12:16]), num(v[20:24]))
            for k, v in pairs
            if k == b"EFIT"
        ],
        inv=[struct.unpack("<Ii", v) for k, v in pairs if k == b"CNTO"],
        effects=[v.decode("ascii") for k, v in pairs if k == b"EFID"],
        choices=[
            struct.unpack_from("<H2xIH", v) if len(v) == 12 else (*struct.unpack_from("<H2xI", v), 1)
            for k, v in pairs
            if k == b"LVLO"
        ],
        none=num(x.get(b"LVLD", b"")),
        flags=num(x.get(b"LVLF", b"")),
        source=num(x.get(b"PFIG", b"")),
        seasons=list(x.get(b"PFPC", b"")),
        food=bool(x.get(b"ENIT", b"")[4:5] and x[b"ENIT"][4] & 2),
        ranks=[
            (k.decode(), v.hex() if k == b"RNAM" else E._zstr(v))
            for k, v in pairs
            if k in (b"RNAM", b"MNAM", b"FNAM") and len(v) < 64
        ],
    )


def read(path):
    # Use the harness walker for world/cell group context, including persistent references.
    forms = {}
    refs = {}
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m, memoryview(m) as buf:
        print("master", hashlib.sha256(buf).hexdigest())
        for kind, fid, data in E.group_records(KINDS, buf, 0, len(buf)):
            forms[fid] = dict(kind=kind.decode(), **unpack(data))
        wanted = {
            i
            for i, a in forms.items()
            if a["kind"] in ("CONT", "FLOR", "INGR", "ALCH", "APPA", "DOOR", "NPC_", "CREA", "LVLC")
        } | {HAMMER}
        for k, flags, fid, w, c, b, z in world._records(buf, 0, len(buf)):
            if flags & 0x20:
                continue
            if k in (b"WRLD", b"CELL"):
                forms[fid] = dict(kind=k.decode(), world=w, **unpack(E._record_data(buf, b, z, flags)))
            elif k in (b"REFR", b"ACHR", b"ACRE"):
                x = dict(E._subrecords(E._record_data(buf, b, z, flags)))
                base = num(x.get(b"NAME", b""))
                if base not in wanted and b"XMRK" not in x:
                    continue
                refs[fid] = dict(
                    base=base,
                    cell=c,
                    w=w,
                    p=struct.unpack_from("<3f", x[b"DATA"]),
                    flags=flags,
                    owner=num(x.get(b"XOWN", b"")),
                    rank=int.from_bytes(x.get(b"XRNK", b"\xff"), "little", signed=True),
                    glob=num(x.get(b"XGLB", b"")),
                    lock=x.get(b"XLOC", b"").hex(),
                    parent=num(x.get(b"XESP", b"")[:4]),
                    dest=num(x.get(b"XTEL", b"")[:4]),
                    label=E._zstr(x.get(b"FULL", b"")),
                    count=num(x.get(b"XCNT", b"\x01")),
                )
    return forms, refs


GUILDS = {0x2228F: "FG", 0x22296: "MG"}
TUTORIAL = {0x1FBB9, 0x22288, 0x380BD, 0x22282, 0x272F2}
ROUTE = [0xA395, 0x6ADD2, 0xAC544, 0x17510, 0xAC549, 0x1E6ED, 0x9DE87, 0x28552, 0x3F27F, 0x9DE88, 0x1E8A2]
AREAS = {
    "Sewer": 0xA395,
    "Weynon": 0x1E6ED,
    "Chorrol": 0x9DE87,
    "Skingrad": 0x9DE88,
    "Camp": 0x1E8A2,
    "Waterfront": 0x47388,
}


def area(r):
    c = r["cell"]
    ed = F[c]["ed"]
    if c in TUTORIAL:
        return "Tutorial"
    if re.search("MagesGuild|FightersGuild", ed, re.I) and "Destroyed" not in ed and "Well" not in ed:
        return re.split("MagesGuild|FightersGuild", ed)[0] + ("FG" if "Fighters" in ed else "MG")
    if not r["w"]:
        for prefix, key in [
            ("WeynonPriory", "Weynon"),
            ("ICWaterfront", "Waterfront"),
            ("Chorrol", "Chorrol"),
            ("Skingrad", "Skingrad"),
        ]:
            if ed.startswith(prefix):
                return key
    if r["w"] in (0x3633E, 0x1C31D):
        return "Chorrol" if r["w"] == 0x3633E else "Skingrad"
    if r["w"] == TAMRIEL:
        for zone, marker in AREAS.items():
            if math.dist(r["p"][:2], R[marker]["p"][:2]) <= 4096:
                return zone
        if ed.lower().startswith("icwaterfront"):
            return "Waterfront"
    return ""


def owner(r):
    c = F[r["cell"]]
    who = r["owner"] or c["owner"]
    rank = r["rank"] if r["rank"] != -1 else max(0, c["rank"])
    return who, rank, r["glob"] or c["glob"]


def hazards(r):
    b = F[r["base"]]
    return [
        name
        for name, test in (
            ("disabled", r["flags"] & 0x800),
            ("parent", r["parent"]),
            ("locked?", r["lock"]),
            ("script", b["script"]),
            ("global", owner(r)[2]),
            ("vendor?", re.search("vendor|sellchest|merchant", b["ed"], re.I)),
        )
        if test
    ]


def door_paths():
    """Exterior door chains with neither end locked, disabled or parent-controlled. No walkability claim."""
    links = defaultdict(list)
    paths = {}
    q = deque()
    for i, r in R.items():
        if r["dest"] not in R:
            continue
        d = R[r["dest"]]
        if any(x["lock"] or x["parent"] or x["flags"] & 0x800 for x in [d, r]):
            continue
        if r["w"] and not d["w"]:
            paths[d["cell"]] = [i]
            q.append(d["cell"])
        elif not r["w"] and not d["w"]:
            links[r["cell"]].append((d["cell"], i))
    while q:
        c = q.popleft()
        for d, i in links[c]:
            if d not in paths:
                paths[d] = paths[c] + [i]
                q.append(d)
    return paths


def supply(b):
    a = F.get(b, {})
    if b == HAMMER:
        return "hammer"
    if a.get("kind") == "ALCH":
        return "restore" if "REHE" in a["effects"] else "otherALCH"
    if a.get("kind") == "INGR":
        return "healingINGR" if "REHE" in a["effects"][:2] else "otherINGR"
    if a.get("kind") == "APPA":
        return "apparatus"
    return ""


def perm(r):
    who, rank, gl = owner(r)
    return not gl and (not who or who in GUILDS and rank <= 0)


def storage(r):
    a = F.get(r["base"], {})
    return a.get("kind") == "CONT" and not a["data"][0] & 2


def local_refs():
    for i, r in sorted(R.items()):
        b = r["base"]
        if b not in F:
            continue
        zone = area(r)
        if zone:
            yield zone, i, r, F[b]


def segment(p, a, b):
    x, y = p[:2]
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - a[0] - t * dx, y - a[1] - t * dy)


def distance(p):
    return min((segment(p, R[a]["p"], R[b]["p"]), j) for j, (a, b) in enumerate(pairwise(ROUTE)))


def keyrow(i):
    r = R[i]
    a = F[r["base"]]
    who, rank, gl = owner(r)
    return (
        fmt(i),
        fmt(r["base"]),
        a["ed"],
        fmt(r["cell"]),
        F[r["cell"]]["ed"],
        fmt(r["w"] or 0),
        tuple(map(round, r["p"])),
        fmt(who),
        F.get(who, {}).get("ed", "-"),
        rank,
        fmt(gl),
        r["count"],
        hazards(r),
        r["lock"] or "-",
        fmt(r["parent"]),
        fmt(a["script"]),
    )


def harvest(detail):
    """Distances in XY only. Do not compare separate interior coordinate systems."""
    pool = defaultdict(list)
    for i, r in R.items():
        a = F.get(r["base"], {})
        ing = a.get("source") if a.get("kind") == "FLOR" else r["base"]
        if supply(ing) != "healingINGR":
            continue
        kind = "plant" if ing != r["base"] else "loose"
        if r["cell"] in TUTORIAL:
            print("CAVE", fmt(ing), kind, *keyrow(i))
        if r["w"] == TAMRIEL and not owner(r)[0] and not hazards(r):
            d, j = distance(r["p"])
            pool[ing, kind].append((d, j, i))
            if detail and d <= 4096:
                print("FIELD", fmt(ing), kind, round(d), j, *keyrow(i))
    for i, a in sorted(F.items()):
        if supply(i) != "healingINGR":
            continue
        print("INGR", fmt(i), a["ed"], a["name"], a["params"][:2], "food", a["food"])
        for j, b in F.items():
            if b["source"] == i:
                print("FLOR", fmt(j), b["ed"], b["seasons"])
            if b["kind"] == "CREA" and any(item == i for item, q in b["inv"]):
                print("CREA", fmt(j), b["ed"])
        for kind in ["plant", "loose"]:
            items = sorted(pool[i, kind])
            if not items:
                continue
            print(
                kind,
                "in band",
                sum(d <= 4096 for d, j, k in items),
                "by segment",
                sorted(Counter(j for d, j, k in items if d <= 4096).items()),
                "nearest",
                [(round(d), j, fmt(k), tuple(map(round, R[k]["p"][:2]))) for d, j, k in items[:3]],
            )
            if kind == "plant":
                for label, ref in AREAS.items():
                    ranked = sorted((math.dist(R[k]["p"][:2], R[ref]["p"][:2]), k) for _, _, k in items)
                    print(label, sum(d <= 4096 for d, k in ranked), round(ranked[0][0]), fmt(ranked[0][1]))


def hammers(detail):
    sources = {i for i, a in F.items() if a["kind"] == "LVLI" and any(v[1] == HAMMER for v in a["choices"])}
    assert not any(a["kind"] == "LVLI" and any(v[1] in sources for v in a["choices"]) for a in F.values())
    for v in sorted(sources | {HAMMER}):
        b = F[v]
        print("HAMMER", fmt(v), b["ed"], b["none"], b["flags"], b["choices"])
        totals = Counter()
        for i, a in sorted(F.items()):
            for k, q in a["inv"]:
                if k != v:
                    continue
                if detail:
                    print("SOURCE", fmt(i), a["kind"], a["ed"], fmt(v), q)
                if not a["ed"].lower().startswith(("test", "se")):
                    family = next(
                        (
                            f
                            for f in ("bandit", "marauder", "barrelclutter", "crateclutter")
                            if f in a["ed"].lower()
                        ),
                        "other",
                    )
                    totals[a["kind"], family, q] += 1
        print(totals)


def supplies(detail, pattern):
    for fid in (0x1EE20, 0xC7967, 0xC7966):
        record = F[fid]
        print(
            "SCRIPT",
            fmt(fid),
            record["ed"],
            [
                s.strip()
                for s in record["source_lines"]
                if re.search("MQ02JauffreChestRef|setstage mq01", s, re.I)
            ],
            [ref for ref in record["script_refs"] if ref in ("00024E5E", "0001DBCD")],
        )
    print(
        "ZONE name containers fixed candidates path rolls10 rolls25 / hammer restore otherALCH",
        "healingINGR otherINGR apparatus mortars foodINGR PotionEDID unitsByOwner",
    )
    if detail:
        print(
            "Placement columns: ref base editorID cell cellEditorID world xyz owner ownerEditorID rank",
            "global count cautions XLOC enableParent baseScript",
        )
    paths = door_paths()
    stock = defaultdict(Counter)
    containers = defaultdict(Counter)
    placed = defaultdict(Counter)
    for z, i, r, a in local_refs():
        if not re.search(pattern, z, re.I):
            continue
        if a["kind"] == "CONT":
            t = containers[z]
            t["all"] += 1
            if storage(r):
                t["fixed"] += 1
                if perm(r) and not hazards(r):
                    t["candidate"] += 1
                    if r["w"] or r["cell"] in paths:
                        t["path"] += 1
            if detail:
                print(
                    "CONT",
                    z,
                    *keyrow(i),
                    a["data"][0],
                    "outside" if r["w"] else [fmt(v) for v in paths.get(r["cell"], [])],
                    "candidate" if storage(r) and perm(r) and not hazards(r) else "exclude",
                )
            for b, q in a["inv"]:
                if not (supply(b) or F.get(b, {}).get("kind") == "LVLI"):
                    continue
                if detail:
                    print("CNTO", z, fmt(i), fmt(b), F[b]["ed"], q, "reset", not storage(r))
                if b in (0x14D22, 0x8359C) and perm(r) and not hazards(r):
                    t[fmt(b)] += q
            continue
        if r["dest"] and detail:
            print("DOOR", z, *keyrow(i), fmt(r["dest"]), R.get(r["dest"], {}).get("lock") or "-")
        typ = supply(r["base"])
        if not typ:
            continue
        if detail:
            print("LOOSE", z, *keyrow(i), typ, "food", a["food"])
        if not perm(r) or hazards(r):
            continue
        t = stock[z]
        t[typ] += r["count"]
        if a["food"] and a["kind"] == "INGR":
            t["food"] += r["count"]
        if a["kind"] == "ALCH" and a["ed"].startswith("Potion"):
            t["potions"] += r["count"]
        if a["ed"].startswith("Mortar"):
            t["mortars"] += r["count"]
        placed[z][fmt(owner(r)[0])] += r["count"]
    for z in sorted(set(stock) | set(containers)):
        print(
            "ZONE",
            z,
            *(containers[z][k] for k in ["all", "fixed", "candidate", "path", "00014D22", "0008359C"]),
            "/",
            *(
                stock[z][k]
                for k in [
                    "hammer",
                    "restore",
                    "otherALCH",
                    "healingINGR",
                    "otherINGR",
                    "apparatus",
                    "mortars",
                    "food",
                    "potions",
                ]
            ),
            dict(placed[z]),
        )


def build():
    # Formulas assume Luck 50, unmodified skills, default engine constants and only a novice mortar.
    for i in [0x191C0, 0x47ACF, 0x1FD92, 0x22A40, 0x136, 0x27442, 0x188C, 0xC7968]:
        a = F[i]
        print(fmt(i), a["ed"], a["data"][:16].hex(), a["attr"], a["spell"], a["spit"], a["params"])
    settings = {
        a["ed"]: struct.unpack("<f", a["data"])[0]
        for a in F.values()
        if a["kind"] == "GMST"
        and a["ed"]
        in (
            "fMagicCasterSkillCostBase",
            "fMagicCasterSkillCostMult",
            "fMagicCostScale",
            "fMagickaReturnMult",
            "fMagickaReturnBase",
        )
    }
    print(settings)
    for skill in (5, 15, 25, 50):
        mod = (
            settings["fMagicCasterSkillCostBase"] + (1 - skill / 100) * settings["fMagicCasterSkillCostMult"]
        )
        scale = settings["fMagicCostScale"]
        strength = skill + 0.25 * struct.unpack_from("<f", F[0xC7968]["data"], 9)[0]
        cost = struct.unpack_from("<f", F[0x188C]["data"], 4)[0]
        mag = (strength * 2.5 / cost) ** (1 / (1 + scale))
        print(
            "SKILL",
            skill,
            "spell MP",
            math.floor(mod * cost * 0.1 * 8**scale),
            "potion",
            int(mag + 0.5),
            int(4 * mag + 0.5),
        )


def patches(detail):
    for center in [0x1E8A2, 0x91CFF]:
        p = R[center]["p"][:2]
        for base in (0x336BE, 0x336BF):
            points = sorted(
                (math.dist(p, r["p"][:2]), i)
                for i, r in R.items()
                if r["w"] == TAMRIEL and r["base"] == base and not owner(r)[0] and not hazards(r)
            )
            print(
                "PATCH", fmt(center), fmt(base), [sum(d <= t for d, i in points) for t in (4096, 8192, 12288)]
            )
            if detail:
                for d, i in points:
                    if d <= 12288:
                        print("PICK", fmt(center), round(d), *keyrow(i))
    caps = defaultdict(list)
    for i, r in R.items():
        if F.get(r["base"], {}).get("source") == 0x6251E and not owner(r)[0] and not hazards(r):
            caps[r["cell"]].append(i)
    for i, r in sorted(R.items()):
        if r["w"] != TAMRIEL or r["dest"] not in R:
            continue
        cell = R[r["dest"]]["cell"]
        d, j = distance(r["p"])
        if d <= 15000 and len(caps[cell]) >= 3:
            print(
                "CAVE-DOOR",
                round(d),
                j,
                fmt(i),
                fmt(cell),
                F[cell]["name"],
                len(caps[cell]),
                hazards(r),
                hazards(R[r["dest"]]),
            )
            if detail:
                for k in sorted(caps[cell]):
                    print("CAP", *keyrow(k))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--master", type=Path, help="Override configured game Data/Oblivion.esm")
    parser.add_argument(
        "--detail", action="store_true", help="Include individual sources, owners, flags and coordinates"
    )
    parser.add_argument("--zone", default=".", help="Regular expression for supply and storage zone names")
    parser.add_argument("--section", choices=("all", "build", "storage", "harvest", "hammers"), default="all")
    args = parser.parse_args()
    F, R = read(args.master or load_config().game_dir / "Data/Oblivion.esm")
    print("ingredients", sum(a["kind"] == "INGR" for a in F.values()))
    for fid in GUILDS:
        print("FACTION", fmt(fid), F[fid]["ed"], F[fid]["ranks"][:3])
    if args.section in ("all", "build"):
        build()
    if args.section in ("all", "storage"):
        supplies(args.detail, args.zone)
    if args.section in ("all", "hammers"):
        hammers(args.detail)
    if args.section in ("all", "harvest"):
        harvest(args.detail)
        patches(args.detail)
