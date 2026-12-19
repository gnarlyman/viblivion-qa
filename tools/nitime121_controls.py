"""Compile the pinned game functions against a small in-memory save stream.

Run with the QA virtualenv on Windows. No game or user save is modified.
"""

import subprocess
import tempfile
from pathlib import Path

from nitime121_probe import BASE, DOUBLE, HEAD

from vibqa.config import load_config
from vibqa.runners.viblivion_builder import resolve_vcvars_env

PRELUDE = r"""
#include <cstdio>
#include <cmath>
#include <cfloat>
#include <cstring>
#include "NiTime.h"
const float NI_INFINITY = FLT_MAX;
struct NiTimeController { enum { LOOP }; };
struct NiControllerSequence { enum { ANIMATING, EASEIN, EASEOUT }; };
struct Stream {
    char buf[128]; int w = 0, r = 0;
    int GetCurrentVersion() { return 0x71; }
    void SaveGameData(void* p, int n) { memcpy(buf+w,p,n); w+=n; }
    void LoadGameData(void* p, int n) { memcpy(p,buf+r,n); r+=n; }
};
struct Test {
    Stream* pSaveLoadGame;
    int m_eCycleType=NiTimeController::LOOP, m_eState=NiControllerSequence::ANIMATING;
    bool m_pkPartnerSequence=false;
    float m_fFrequency=1, m_fBeginKeyTime=0, m_fEndKeyTime=2, m_fDestFrame=0, m_fLastScaledTime=0;
    NiTime m_fOffset=0, m_fLastTime=-NI_INFINITY, m_fWeightedLastTime=0, m_fStartTime=0, m_fEndTime=0;
    enum { APP_INIT };
    int GetAnimType() { return APP_INIT; }
    float m_fPhase=0;
"""
MAIN = r"""
};
int main() {
    printf("controller");
    Test controller;
    for (int t: {10,12,11,12}) printf(",%g",controller.advance(t));
    puts("");
    for (float freq: {0.5f,1.f,1.5f,2.f,3.f}) {
        for (float t: {0.25f,2.f,3.75f,17.25f,4096.25f}) {
            Stream bytes;
            Test a, b;
            a.pSaveLoadGame=b.pSaveLoadGame=&bytes;
            a.m_fFrequency=b.m_fFrequency=freq;
            float before=a.ComputeScaledTime(t,true);
            a.SaveGame(t);
            b.LoadGame(t);
            printf("loop,%g,%g,%g,%g,%d\n",freq,t,before,b.m_fLastScaledTime,bytes.w);
        }
    }
    for (int hours: {0,50,200,1000,10000}) {
        for (int fps: {30,60,120,240,1000}) {
            NiTime t=hours*3600;
            NiTime origin=t;
            float dt=1.f/fps;
            for(int n=0;n<fps;++n) t+=dt;
            printf("step,%d,%d,%.17g,%.17g\n",hours,fps,(double)(t-origin),fps*(double)dt);
        }
    }
}
"""


def run(sha, out, env, repo):
    def read(name):
        return subprocess.check_output(["git", "-C", repo, "show", f"{sha}:src/{name}"]).decode(
            "utf-8", errors="replace"
        )

    gb = "Gamebryo2.0/CORELIBS/"
    (out / "NiTime.h").write_text(
        read(gb + "NiMain/NiTime.h") if sha != BASE else "typedef float NiTime;", encoding="utf-8"
    )
    save = read("TESShared/BSAnimGroupSequence.cpp")
    seq = read(gb + "NiAnimation/NiControllerSequence.cpp")
    ctl = read(gb + "NiMain/NiTimeController.cpp").split("float NiTimeController::ComputeScaledTime(", 1)[1]

    def method(text, signature, cls):
        start = text.index(signature)
        return text[start : text.index("\n}", start) + 2].replace(cls + "::", "", 1)

    methods = "\n".join(
        [
            method(seq, "float NiControllerSequence::ComputeScaledTime(", "NiControllerSequence"),
            method(save, "void BSAnimGroupSequence::SaveGame(", "BSAnimGroupSequence"),
            method(save, "void BSAnimGroupSequence::LoadGame(", "BSAnimGroupSequence"),
        ]
    )
    start = ctl.index("if (m_fLastTime == -NI_INFINITY)") if sha != BASE else ctl.index("float fDeltaTime;")
    end = ctl.index("CycleType eCycle = GetCycleType();", start)
    # The selected controller case is forward CLAMP, always inside the key range.
    body = ctl[start:end]
    result = "NiTimeToDouble(kUnboundedScaled)" if sha != BASE else "fScaledTime"
    source = (
        "#include <initializer_list>\n"
        + PRELUDE
        + methods
        + "\ndouble advance(NiTime fTime) { float fScaledTime=0;\n"
        + body
        + "\nreturn "
        + result
        + ";\n}\n"
        + MAIN
    )
    return compile_control(source, out, env)


def compile_control(source, out, env):
    (out / "control.cpp").write_text(source, encoding="utf-8")
    cl = Path(env["VCToolsInstallDir"]) / "bin/Hostx64/x64/cl.exe"
    subprocess.run(
        [cl, "/O2", "/std:c++17", "/fp:precise", "/nologo", "/DVIBLIVION", "control.cpp"],
        cwd=out,
        env=env,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return subprocess.check_output([out / "control.exe"], cwd=out).decode().splitlines()


if __name__ == "__main__":
    cfg = load_config()
    with tempfile.TemporaryDirectory() as tmp:
        for rev in [BASE, HEAD, DOUBLE]:
            for line in run(rev, Path(tmp), resolve_vcvars_env(cfg), cfg.viblivion_repo):
                print(rev[:7] + "," + line)
