"""Exercise clock boundaries with code from the pinned game trees and synthetic inputs."""

import subprocess
import tempfile
from pathlib import Path

from nitime121_controls import compile_control
from nitime121_probe import BASE, DOUBLE

from vibqa.config import load_config
from vibqa.runners.viblivion_builder import resolve_vcvars_env

TEMPLATE = r"""
#include <cstdio>
#include <cmath>
#include <float.h>
#include <initializer_list>
#include "NiTime.h"
using UInt32 = unsigned int;
using SInt32 = int;
struct Process {
    bool bHasSystemTimeClock=false;
    float fSystemTimeClock=0, fLastSystemTimeClock=0;
    @clock@;
    @getter@
    void tick(float fSecondspassed) {
        @accumulate@
    }
};
struct Actor {
    float fLastUpdate;
    float tick(float afClockTime) {
        @actor@
        fLastUpdate = afClockTime;
        return fdelta;
    }
};
struct Projectile {
    float fLastUpdate;
    float tick(Process& g_processManager) {
        @projectile@
        return fdeltaTime;
    }
};
struct Platform {
    UInt32 now=0, iTotalPlayingTime=0, iLastPlayingTimeUpdate=0, uiData=0;
    UInt32 GetTickCount() { return now; }
    @playing@
    @retry@
};
struct Temp {
    float fAge, fLifetime;
    @temp@
};
struct Effect {
    bool bHasElapsedSeconds=false;
    float fElapsedSeconds, fLastElapsedSeconds=0, fDuration;
    @age@;
    int eSpellType=0;
    bool FromWornEnchantment() { return false; }
    bool tick(float afSecondsElapsed) {
        @effect@
        return @expire@;
    }
};
struct Vec { float x,y,z; };
float rain(@rain_type@ g_fPrecipitationTimer, bool diagonal) {
    Vec kVelocity={1,diagonal ? 1.f : 0.f,0}, kMin={}, kMax={10,10,10}, fParams={};
    @rain@
    return fParams.x;
}
int main() {
    for (float seed: {0.f,90000.f,99999.75f}) for (int fps: {60,144,240}) {
        Process p;
        p.fSystemTimeClock=seed;
        Actor actor{seed};
        Projectile projectile{seed};
        int actorZeros=0, projectileZeros=0;
        double elapsed=0;
        for (int n=0;n<fps;n++) {
            p.tick(1.f/fps);
            float dt=actor.tick(p.GetSystemTimeClock());
            actorZeros += dt==0;
            projectileZeros += projectile.tick(p)==0;
            elapsed+=dt;
        }
        printf("process,%.2f,%d,%d,%d,%.9f\n",seed,fps,actorZeros,projectileZeros,elapsed);
    }
    for (bool diagonal: {false,true}) for (double seed: {1.,36000000.}) {
        float a=rain(seed,diagonal), b=rain(seed+1./60,diagonal);
        printf("rain,%d,%.0f,%.9g,%.9g\n",diagonal,seed,a,b-a);
    }
    for (float age: {0.f,36000000.f}) {
        Temp t{age,age+8};
        Effect e;
        e.fElapsedSeconds=age;
        e.fDuration=age+8;
        int first=0;
        for(int n=1;n<=600;n++) {
            t.Update(1.f/60);
            if (!first && e.tick(1.f/60)) first=n;
        }
        printf("magic,%.0f,%.9g,%d\n",age,t.fAge-age,first);
    }
    for(UInt32 initial: {1000u,0x80000010u,0xfffffff0u}) {
        Platform p;
        p.now=initial;
        p.ResetLastPlayingTimeUpdate();
        p.iTotalPlayingTime=100;
        bool first=p.HandleCheckTime(1000);
        p.now+=32;
        p.UpdateTotalPlayingTime();
        printf("platform,%u,%d,%d,%u\n",initial,first,p.HandleCheckTime(1000),p.iTotalPlayingTime);
    }
    Platform p;
    p.iTotalPlayingTime=0xfffffff0u;
    p.now=32;
    p.UpdateTotalPlayingTime();
    printf("total,%u\n",p.iTotalPlayingTime);
}
"""


def between(text, start, stop):
    pos = text.index(start)
    return text[pos : text.index(stop, pos)]


def method(text, name, owner):
    return (between(text, name, "\n}") + "\n}").replace(owner + "::", "", 1)


def run(sha, out, env, repo):
    def read(path):
        return subprocess.check_output(["git", "-C", repo, "show", f"{sha}:src/{path}"]).decode(
            "utf-8", errors="replace"
        )

    head = sha != BASE
    header = read("Gamebryo2.0/CORELIBS/NiMain/NiTime.h") if head else ""
    (out / "NiTime.h").write_text(header, encoding="utf-8")
    proc = read("Oblivion/AI/ProcessLists.cpp")
    ai = read("Oblivion/AI/Actor.cpp").split("void Actor::UpdateTimedSystems(", 1)[1]
    projectile = read("Oblivion/Magic/MagicProjectile.cpp").split("void MagicProjectile::Process(", 1)[1]
    player = read("Oblivion/AI/PlayerCharacter.h")
    effect = read("Oblivion/Magic/ActiveEffect.cpp").split("void ActiveEffect::UpdateEffect(", 1)[1]
    shader = read("BSShader/PrecipitationShader.cpp")
    fragments = {
        "clock": "NiTime kSystemTimeClock" if head else "double dSystemTimeClock",
        "getter": method(proc, "float ProcessLists::GetSystemTimeClock()", "ProcessLists"),
        "accumulate": between(proc, "if (!bHasSystemTimeClock", "#else"),
        "actor": between(ai, "float fdelta =", "UpdateMagic(fdelta)"),
        "projectile": between(projectile, "float fcurrentTime =", "if (pFaderManager"),
        "playing": between(player, "void ResetLastPlayingTimeUpdate()", "UInt32 GetTotalPlayingTime()"),
        "retry": method(read("TESShared/Sky/Sky.cpp"), "bool SkySound::HandleCheckTime(", "SkySound"),
        "temp": method(
            read("TESShared/TempEffects/BSTempEffect.cpp"), "bool BSTempEffect::Update(", "BSTempEffect"
        ),
        "age": "NiTime kElapsedSeconds" if head else "double dElapsedSeconds",
        "effect": between(effect, "float fupdateTime = afSecondsElapsed;", "#else").replace(
            "#ifdef VIBLIVION", ""
        ),
        "expire": between(effect, "fElapsedSeconds >= fDuration", ")"),
        "rain_type": "NiTime" if head else "float",
        "rain": (
            between(shader, "int iNonZeroAxes =", "m_kPasses.SetAt")
            if head
            else between(shader, "fParams.x = g_fPrecipitationTimer;", "pProperty->GetParameters")
        ),
    }
    source = TEMPLATE
    for tag, code in fragments.items():
        source = source.replace("@" + tag + "@", code)
    return compile_control(source, out, env)


if __name__ == "__main__":
    cfg = load_config()
    with tempfile.TemporaryDirectory(dir=cfg.artifacts_root) as tmp:
        for revision in (BASE, DOUBLE):
            for result in run(revision, Path(tmp), resolve_vcvars_env(cfg), cfg.viblivion_repo):
                print(revision[:7] + "," + result)
