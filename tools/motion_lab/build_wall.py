"""Build a local SDL wall-timing overlay from the 2cb154e game checkout.

Run from the game checkout with VIBQA_HOME set, using the normal build_x64
arguments (usually --link). Local source changes, including MobileObject.cpp,
are built as-is. Generated sources and traces are under VIBQA_HOME.

At game runtime VIBQA_WALL_PACE_120=1 applies a real-clock 120 Hz limiter on
OnIdle frames 4650 through 5500. With the variable unset the original limiter
runs. Use iMaxFPS=0 and inline RHI (iRHIWorkerThreads=0) for shim comparisons.
"""

import hashlib
import json
import os
import sys
from pathlib import Path

MAIN_TRACE = r"""
namespace qa_wall
{
    constexpr int firstFrame = 4650;
    constexpr int lastFrame = 5500;
    constexpr int targetHz = 120;
    constexpr int mouseHz = 1000;

    struct Row
    {
        long long pumpBegin, pumpEnd, limiterBegin, limiterEnd, pollBegin, pollEnd;
        long long drawBegin, drawEnd, swapBegin, swapEnd, vkBegin, vkEnd;
        long long regularReports, lateReports, reportsSincePump;
        int dx, dy, ticks, vkCalls, vkResult;
        float gameSeconds, yaw, pitch;
        bool paced;
    };

    Row rows[lastFrame - firstFrame + 1];
    int frame, rowCount;
    thread_local Row* current;
    SRWLOCK presentLock = SRWLOCK_INIT;
    void* PresentRow() { return current; }
    void* BindPresentRow(void* tag)
    {
        Row* previous = current;
        current = static_cast<Row*>(tag);
        return previous;
    }
    long long pumpBegin, pumpEnd, previousPumpEnd, previousPollBegin;
    long long frequency, origin, nextLimit;
    bool paceWindow, written;

    using Counter = BOOL (WINAPI*)(LARGE_INTEGER*);
    Counter realCounter;

    long long Now()
    {
        LARGE_INTEGER now;
        return realCounter && realCounter(&now) ? now.QuadPart : 0;
    }

    long long Scale(long long ticks, int rate)
    {
        return (ticks / frequency) * rate + (ticks % frequency) * rate / frequency;
    }

    long long Micros(long long timestamp)
    {
        return timestamp ? Scale(timestamp - origin, 1000000) : -1;
    }

    long long ReportCount(long long previous, long long latest)
    {
        if (!previous || !latest)
            return -1;
        return Scale(latest - origin, mouseHz) - Scale(previous - origin, mouseHz);
    }

    void WriteTrace()
    {
        if (written || !rowCount || !frequency)
            return;
        written = true;
        char directory[1024] = {};
        const DWORD length = GetCurrentDirectoryA(sizeof(directory), directory);
        const char* leaf = length && length < sizeof(directory) ? strrchr(directory, '\\') : nullptr;
        char path[2048];
        if (leaf && strncmp(leaf + 1, "vib_run_", 8) == 0)
            snprintf(path, sizeof(path), "%s/%s_wall.csv", TRACE_DIRECTORY, leaf + 1);
        else
            snprintf(path, sizeof(path), "%s/wall_%lu.csv", TRACE_DIRECTORY, GetCurrentProcessId());
        FILE* file = fopen(path, "w");
        if (!file)
            return;
        fputs("frame,paced,pump_begin_us,pump_end_us,limiter_begin_us,limiter_end_us,"
              "poll_begin_us,poll_end_us,draw_begin_us,draw_end_us,swap_begin_us,swap_end_us,"
              "vk_call_begin_us,vk_call_end_us,vk_calls,last_vk_result,regular_1khz_reports,"
              "late_1khz_reports,pump_to_poll_1khz_reports,dx,dy,game_dt_s,world_ticks,yaw,pitch\n", file);
        AcquireSRWLockExclusive(&presentLock);
        for (int i = 0; i < rowCount; ++i)
        {
            const Row& r = rows[i];
            fprintf(file, "%d,%d,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,"
                          "%d,%d,%lld,%lld,%lld,%d,%d,%.9f,%d,%.9f,%.9f\n",
                    firstFrame + i, int(r.paced), Micros(r.pumpBegin), Micros(r.pumpEnd),
                    Micros(r.limiterBegin), Micros(r.limiterEnd), Micros(r.pollBegin), Micros(r.pollEnd),
                    Micros(r.drawBegin), Micros(r.drawEnd), Micros(r.swapBegin), Micros(r.swapEnd),
                    Micros(r.vkBegin), Micros(r.vkEnd), r.vkCalls, r.vkResult,
                    r.regularReports, r.lateReports, r.reportsSincePump,
                    r.dx, r.dy, r.gameSeconds, r.ticks, r.yaw, r.pitch);
        }
        ReleaseSRWLockExclusive(&presentLock);
        fclose(file);
    }

    bool WatchNextFrame()
    {
        return frame >= firstFrame - 2 && frame < lastFrame;
    }

    void PumpBegin()
    {
        if (WatchNextFrame())
            pumpBegin = Now();
    }

    void PumpEnd()
    {
        if (current)
        {
            current->pumpBegin = pumpBegin;
            current->pumpEnd = Now();
            current->regularReports = ReportCount(previousPumpEnd, current->pumpEnd);
            previousPumpEnd = current->pumpEnd;
            return;
        }
        if (WatchNextFrame())
            pumpEnd = Now();
    }

    struct Frame
    {
        Frame()
        {
            if (++frame == 1)
            {
                // The shim patches the EXE imports, but dynamically resolved
                // QPC and QPF still use the real monotonic counter.
                HMODULE kernel = GetModuleHandleW(L"kernel32.dll");
                realCounter = reinterpret_cast<Counter>(GetProcAddress(kernel, "QueryPerformanceCounter"));
                Counter realFrequency =
                    reinterpret_cast<Counter>(GetProcAddress(kernel, "QueryPerformanceFrequency"));
                LARGE_INTEGER units;
                if (realCounter && realFrequency && realFrequency(&units) && units.QuadPart > 0)
                {
                    frequency = units.QuadPart;
                    origin = Now();
                    atexit(WriteTrace);
                }

                char enabled[2];
                paceWindow = GetEnvironmentVariableA("VIBQA_WALL_PACE_120", enabled, sizeof(enabled)) == 1
                    && enabled[0] == '1';
            }
            if (frequency && frame >= firstFrame && frame <= lastFrame)
            {
                current = &rows[rowCount++];
                current->pumpBegin = pumpBegin;
                current->pumpEnd = pumpEnd;
                current->regularReports = ReportCount(previousPumpEnd, pumpEnd);
                current->lateReports = current->reportsSincePump = -1;
            }
            if (pumpEnd)
                previousPumpEnd = pumpEnd;
            pumpBegin = pumpEnd = 0;
        }

        ~Frame()
        {
            current = nullptr;
            if (frame == lastFrame)
                WriteTrace();
        }
    };

    void LimitFrame()
    {
        if (!current)
        {
            FpsUnlock::LimitFrame();
            return;
        }
        current->limiterBegin = Now();
        current->paced = paceWindow;
        if (paceWindow)
        {
            // Same deadline, catch-up and sleep/spin policy as FpsUnlock.
            // Use real time only for this limiter. Leave game time virtual.
            const long long period = frequency / targetHz;
            const long long now = current->limiterBegin;
            if (!nextLimit || now - nextLimit > period)
                nextLimit = now + period;
            else
            {
                for (;;)
                {
                    const long long remaining = nextLimit - Now();
                    if (remaining <= 0)
                        break;
                    const double ms = double(remaining) * 1000.0 / double(frequency);
                    if (ms > 2.0)
                        Sleep(DWORD(ms - 1.5));
                    else
                        _mm_pause();
                }
                nextLimit += period;
            }
        }
        else
            FpsUnlock::LimitFrame();
        current->limiterEnd = Now();
    }

    void PollBegin()
    {
        if (frame < firstFrame - 1 || frame > lastFrame)
            return;
        const long long start = Now();
        if (current)
        {
            current->pollBegin = start;
            current->lateReports = ReportCount(previousPollBegin, start);
            current->reportsSincePump = ReportCount(current->pumpEnd, start);
        }
        previousPollBegin = start;
    }

    void PollEnd(Controls* controls)
    {
        if (!current)
            return;
        current->pollEnd = Now();
        current->dx = controls->GetMouseAxis(1);
        current->dy = controls->GetMouseAxis(2);
        current->gameSeconds = appTimer.GetSeconds();
        current->ticks = bhkWorld::QSteps();
    }

    struct Draw
    {
        Row* row;

        explicit Draw(bool gameplay) : row(gameplay ? current : nullptr)
        {
            if (row)
            {
                row->drawBegin = Now();
                row->yaw = pPlayer->GetHeading();
                row->pitch = pPlayer->GetAngleX();
            }
        }

        ~Draw()
        {
            if (row)
                row->drawEnd = Now();
        }
    };

    struct Swap
    {
        Row* row = current;

        Swap()
        {
            if (row)
                row->swapBegin = Now();
        }

        ~Swap()
        {
            if (row)
                row->swapEnd = Now();
        }
    };

    long long VulkanPresentBegin()
    {
        return current ? Now() : 0;
    }

    void VulkanPresentEnd(long long start, int result)
    {
        if (!current || !start)
            return;
        const long long end = Now();
        AcquireSRWLockExclusive(&presentLock);
        if (!current->vkCalls++)
            current->vkBegin = start;
        current->vkEnd = end;
        current->vkResult = result;
        ReleaseSRWLockExclusive(&presentLock);
    }
}
"""


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Unexpected game source at overlay anchor {before!r}")
    return source.replace(before, after, 1)


def game_source(path):
    return path.read_bytes().decode("latin1").replace("\r\n", "\n")


def main_overlay(source, traces):
    if os.environ.get("VIBQA_WALL_REFERENCE") == "1":
        source = replace_once(
            source,
            "#ifndef VIBLIVION_SDL\n        FpsUnlock::LimitFrame();\n#endif\n"
            "        appTimer.UpdateHiRes();",
            "        FpsUnlock::LimitFrame();\n        appTimer.UpdateHiRes();",
        )
        source = replace_once(
            source,
            "        FpsUnlock::LimitFrame();\n        port::PumpEvents();",
            "        port::PumpEvents();",
        )

    replacements = [
        (
            "void Main::OnIdle()\n{",
            "#ifdef VIBLIVION_SDL\n#include <intrin.h>\n"
            + MAIN_TRACE.replace("TRACE_DIRECTORY", json.dumps(traces.as_posix()))
            + "#endif\n\nvoid Main::OnIdle()\n{\n"
            + "#ifdef VIBLIVION_SDL\n    qa_wall::Frame wallFrame;\n#endif",
        ),
        (
            "        FpsUnlock::LimitFrame();\n        appTimer.UpdateHiRes();",
            "#ifdef VIBLIVION_SDL\n        qa_wall::LimitFrame();\n"
            "#else\n        FpsUnlock::LimitFrame();\n#endif\n"
            "        appTimer.UpdateHiRes();",
        ),
        (
            "    pControls->Poll();\n#endif",
            "#ifdef VIBLIVION_SDL\n    qa_wall::PollBegin();\n#endif\n"
            "    pControls->Poll();\n"
            "#ifdef VIBLIVION_SDL\n    qa_wall::PollEnd(pControls);\n#endif\n#endif",
        ),
        (
            "void Main::DrawWorld(BSRenderedTexture* apDestination)\n{",
            "void Main::DrawWorld(BSRenderedTexture* apDestination)\n{\n"
            "#ifdef VIBLIVION_SDL\n"
            "    qa_wall::Draw wallDraw(!apDestination && !Interface::GetMenuMode());\n#endif",
        ),
        (
            "void Main::Swap()\n{",
            "void Main::Swap()\n{\n#ifdef VIBLIVION_SDL\n    qa_wall::Swap wallSwap;\n#endif",
        ),
        (
            "        port::PumpEvents();\n",
            "        qa_wall::PumpBegin();\n        port::PumpEvents();\n        qa_wall::PumpEnd();\n",
        ),
    ]
    if "        FpsUnlock::LimitFrame();\n        port::PumpEvents();" in source:
        marker = "    qa_wall::Frame wallFrame;"
        before, after = replacements[0]
        replacements[0] = before, after.replace("#ifdef VIBLIVION_SDL\n" + marker + "\n#endif", "")
        replacements[1] = (
            "        FpsUnlock::LimitFrame();\n        port::PumpEvents();",
            "    " + marker + "\n        qa_wall::LimitFrame();\n        port::PumpEvents();",
        )
    for before, after in replacements:
        source = replace_once(source, before, after)
    return source


def front_overlay(source):
    # Carry the originating game frame across the command stream. All rows
    # live in a static array. Do not insert any waits into frame production.
    source = "namespace qa_wall { void* PresentRow(); void* BindPresentRow(void*); }\n" + source
    source = replace_once(
        source,
        "    uint64_t uiFrame = m_uiApiFrame;\n    Emit([=]() {",
        "    uint64_t uiFrame = m_uiApiFrame;\n    void* rowTag = qa_wall::PresentRow();\n    Emit([=]() {",
    )
    return replace_once(
        source,
        "        W_Present(0, 0, 0, 0);",
        "        void* oldTag = qa_wall::BindPresentRow(rowTag);\n"
        "        W_Present(0, 0, 0, 0);\n"
        "        qa_wall::BindPresentRow(oldTag);",
    )


def vulkan_overlay(source):
    source = replace_once(
        source,
        "#include <algorithm>\n\nnamespace rhi\n{",
        "#include <algorithm>\n\nnamespace qa_wall\n{\n"
        "    long long VulkanPresentBegin();\n"
        "    void VulkanPresentEnd(long long start, int result);\n"
        "}\n\nnamespace rhi\n{",
    )
    return replace_once(
        source,
        "    r = vkQueuePresentKHR(m_hQueue, &kPresent);",
        "    const long long wallPresentStart = qa_wall::VulkanPresentBegin();\n"
        "    r = vkQueuePresentKHR(m_hQueue, &kPresent);\n"
        "    qa_wall::VulkanPresentEnd(wallPresentStart, int(r));",
    )


def prepare_overlays(root, home):
    traces = home / "traces"
    sources = {
        root / "src/Oblivion/Misc/Main.cpp": lambda source: main_overlay(source, traces),
        root / "src/RHI/Vulkan/VkDevice.cpp": vulkan_overlay,
        root / "src/RHI/Vulkan/VkFront.cpp": front_overlay,
    }
    results = {}
    generated = home / "wall_overlay"
    for path, transform in sources.items():
        rendered = transform(game_source(path)).encode("latin1")
        digest = hashlib.sha256(rendered).hexdigest()
        results[path] = generated / path.name, rendered, digest
    for directory in (traces, generated):
        directory.mkdir(parents=True, exist_ok=True)
    for path, rendered, _ in results.values():
        if not path.exists() or path.read_bytes() != rendered:
            path.write_bytes(rendered)
    return results


def main():
    root = Path.cwd()
    home = Path(os.environ["VIBQA_HOME"]).resolve()
    sys.path.insert(0, str(root / "toolchain"))
    import build_x64 as build

    if not build.SDL:
        raise SystemExit("The wall overlay requires the SDL build.")
    overlays = prepare_overlays(root, home)
    original_args = build.Unit.args
    original_key = build.Unit.key

    def args(unit, compiler):
        options = original_args(unit, compiler)
        path = Path(unit.src)
        if path in overlays:
            options[-1:] = ["/I" + str(path.parent), str(overlays[path][0])]
        return options

    def key(unit):
        path = Path(unit.src)
        original = original_key(unit)
        return original + overlays[path][2] if path in overlays else original

    build.Unit.args = args
    build.Unit.key = key
    build.main()


if __name__ == "__main__":
    main()
