"""Build disposable clock probes from pinned, already built QA worktrees.

The game checkout is never edited. The builder uses separate staged labels for
these diagnostic binaries. Repro.log records sampled timestamp, requested step,
and observed step. Use only with harness scenarios that don't run @repro.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from vibqa.config import load_config
from vibqa.db import Database
from vibqa.runners import viblivion_builder as builder

BASE = "60e48ad62add4930749780e3a5f38bfe656b1455"
DOUBLE = "6145aa7c5d9949f7501f86a23ae6d11d0c8adf51"
HEAD = "68bbcd48d607e191f9db9eaf558b2f8893b3ce4f"

HEADER = r"""
#include <stdio.h>
#include <stdlib.h>
static double ntSeed() {
    const char* s = getenv("VIBQA_NITIME_SEED");
    return s ? atof(s) : 36000000.0;
}
static double ntValue(double x) { return x; }
template<class T> static double ntValue(const T& x) {
    return NiTimeToDouble(x);
}
static double ntValue(float x) { return x; }
static void ntWrite(const char* name, double t, double requested, double actual) {
    FILE* fp = fopen("Repro.log", "a");
    if (fp) {
        fprintf(fp, "nt,%s,%.17g,%.17g,%.17g\n", name, t, requested, actual);
        fclose(fp);
    }
}
#define NT_SAMPLE(name,t,requested,actual) do { \
    static thread_local unsigned n = 0; \
    if ((requested) != 0 && (++n <= 8 || (n & (n-1)) == 0 || n%4096 == 0)) \
        ntWrite(name,ntValue(t),requested,actual); \
    } while(0)
"""


def patch(root: Path, head: bool, originals: dict[Path, bytes]) -> None:
    def change(file, old, new, count=1):
        path = root / "src" / file
        data = path.read_bytes()
        if path not in originals:
            originals[path] = data
            data = HEADER.encode() + data
        if data.count(old.encode()) != count:
            raise ValueError((file, old, data.count(old.encode())))
        path.write_bytes(data.replace(old.encode(), new.encode()))

    def step(file, name, clock, dt, seed=True, operation=None):
        line = operation or f"{clock} += {dt};"
        init = f"if ({clock} == 0.0f) {clock} = ntSeed();" if seed else ""
        change(
            file,
            line,
            "{ " + init + f" auto before = {clock}; {line} "
            f'NT_SAMPLE("{name}", before, (double)({dt}), (double)({clock} - before)); }}',
        )

    tes = "TESShared/TES.cpp"
    load = (
        (
            "fCellAppTime = (_finite(fCellTimeLoad) && fCellTimeLoad >= 0.0f) ? "
            "NiTime(fCellTimeLoad) : NiTime(0.0);"
        )
        if head
        else "pSaveLoadGame->LoadGameData(&fCellAppTime, 4);"
    )
    change(
        tes,
        load,
        load + ' ntWrite("load", ntValue(fCellAppTime),0,0); '
        "if (fCellAppTime < ntSeed()) fCellAppTime = ntSeed();",
    )
    step(tes, "cell", "fCellAppTime", "afTime")
    anim = "TESShared/Animation.cpp"
    change(anim, "    time = 0.0f;", "    time = ntSeed();")
    step(anim, "actor", "time", "fSecondsPassed", False)
    tree = "TESShared/SpeedTree/BSTreeManager.cpp"
    step(tree, "tree", "g_fSpeedTreeTime", "appTimer.GetSeconds()")
    phase = "NiTime kPhase" if head else "float fPhase"
    change(
        tree,
        phase + " = g_afWindPhase[i] + appTimer.fDelta;",
        "if (g_afWindPhase[i] == 0.0f) g_afWindPhase[i] = ntSeed(); "
        "auto prior = g_afWindPhase[i]; " + phase + " = g_afWindPhase[i] + appTimer.fDelta;",
    )
    store = "g_afWindPhase[i] = " + ("kPhase;" if head else "fPhase;")
    change(tree, store, store + ' NT_SAMPLE("wind", prior, appTimer.fDelta, g_afWindPhase[i] - prior);')
    for action in ("Rock", "Rustle"):
        step(
            "BSShader/SpeedTreeLeafShader.cpp", action.lower(), f"f{action}Time", f"afScaled{action}TimeDelta"
        )
    step("TESShared/Sky/Clouds.cpp", "cloud", "g_afCloudScroll[(UInt16)i]", "fSpeed")
    rain = "TESShared/Sky/Precipitation.cpp"
    change(
        rain,
        "g_fPrecipitationTimer += afSecondsPassed;",
        "if (g_fPrecipitationTimer < ntSeed()) g_fPrecipitationTimer = ntSeed(); "
        "g_fPrecipitationTimer += afSecondsPassed;",
    )
    step(rain, "rain", "g_fPrecipitationTimer", "afSecondsPassed", False)
    if head:
        step("TESShared/BSTimer.cpp", "qpc", "kPreciseTimeSeconds", "dScaledSeconds")
    step("Oblivion/Magic/MagicShaderHitEffect.cpp", "shader", "fAlphaTimer", "afTimeDelta", False)
    step("Oblivion/Magic/MagicHitEffect.cpp", "hit", "fAge", "afTimeDelta", False)
    step(
        "Oblivion/Magic/ActiveEffect.cpp",
        "effect",
        "kElapsedSeconds" if head else "dElapsedSeconds",
        "(double)fupdateTime",
        False,
        None if head else "dElapsedSeconds = (double)fupdateTime + dElapsedSeconds;",
    )
    change(
        "TESShared/FaceGen/BSFaceGenNiNode.cpp",
        "        fLastTime = afTime;",
        '        NT_SAMPLE("face", afTime, 1, afTime - fLastTime); fLastTime = afTime;',
    )
    temp = "float fDelta = CalcDelta(afTime);" if head else "afTime = CalcDelta(afTime);"
    change(
        "TESShared/BSTempNodeManager.cpp",
        temp,
        "auto inputTime = afTime; "
        + temp
        + ' NT_SAMPLE("temp", inputTime, 1, '
        + ("fDelta" if head else "afTime")
        + ");",
    )
    change(
        "Gamebryo2.0/CORELIBS/NiParticle/NiPSysAgeDeathModifier.cpp",
        "// Update age.",
        'NT_SAMPLE("particle", fTime, 1, fTime - pkCurrentParticle->m_fLastUpdate); // Update age.',
        2,
    )
    gpu = (
        "double dSignedDelta = NiTimeDiff(afTime, kPreciseTimer);"
        if head
        else "float fDelta = fabs(afTime - fTimer);"
    )
    change(
        "BSShader/ParticleShaderProperty.cpp",
        gpu,
        gpu + ' NT_SAMPLE("gpu", afTime, 1, ' + ("dSignedDelta" if head else "fDelta") + ");",
    )


def build(sha: str, check: bool) -> None:
    cfg = load_config()
    root = cfg.worktrees_dir / ("wt_" + sha[:10])
    if not root.is_dir() or not (root / "build/x64/Oblivion.exe").exists():
        raise RuntimeError("Build the clean pinned worktree with build_viblivion_ref first")
    if subprocess.check_output(["git", "-C", root, "rev-parse", "HEAD"]).decode().strip() != sha:
        raise RuntimeError("Unexpected worktree commit")
    if subprocess.check_output(["git", "-C", root, "status", "--porcelain", "--", "src"]):
        raise RuntimeError("Source changes already exist in the worktree")
    originals = {}
    try:
        patch(root, sha != BASE, originals)
        if check:
            return
        subprocess.run([sys.executable, "-I", "toolchain/build_x64.py", "--link"], cwd=root, check=True)
        label = "nitime121_probe_" + sha[:7]
        stage = cfg.builds_dir / label
        if stage.exists():
            raise FileExistsError(stage)
        exe = builder._stage_built_viblivion(cfg, root, stage)
        audit = builder.audit_viblivion_exe(exe)
        if not audit["ok"]:
            raise RuntimeError(audit)
        db = Database(cfg.db_path)
        print(
            db.create_build(
                engine_kind="viblivion",
                git_sha=sha,
                branch="nitime121-probe",
                label=label,
                exe_path=str(exe),
                status="ready",
                pe_audit=audit,
                meta={"diagnostic": "tools/nitime121_probe.py"},
            )
        )
    finally:
        for path, data in originals.items():
            path.write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", choices=("base", "head", "double"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    build({"base": BASE, "head": HEAD, "double": DOUBLE}[args.revision], args.check)
