// Compile with /O2 /fp:precise /std:c++17 /DVIBLIVION and the pinned NiMain include path.
// One dependent clock per loop. Elapsed wall time includes input reads and loop overhead.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include "NiTime.h"

static volatile double sink;
static volatile float steps[256];
static volatile double exactSteps[256];
static volatile int64_t ticks[256];
constexpr int count = 2000000;

template<class T>
static double readClock(T t) { return static_cast<double>(t); }
static double readClock(NiTime t) { return NiTimeToDouble(t); }

template<class T>
__declspec(noinline) static void bench(const char* name, T start, volatile T* inputs) {
    double samples[11];
    for (int trial=0; trial<11; ++trial) {
        T clock=start;
        auto a=std::chrono::steady_clock::now();
        for (int i=0; i<count; ++i) clock+=inputs[i & 255];
        sink=readClock(clock);
        auto b=std::chrono::steady_clock::now();
        samples[trial]=std::chrono::duration<double,std::nano>(b-a).count()/count;
    }
    std::sort(samples,samples+11);
    printf("cost,%s,%.4f,%.4f,%.4f\n",name,samples[1],samples[5],samples[9]);
}

int main() {
    for(int i=0;i<256;++i) {
        // Identical source intervals at 10 MHz, near 240 Hz.
        ticks[i]=41666+i%3;
        exactSteps[i]=ticks[i]*1e-7;
        steps[i]=(float)exactSteps[i];
    }
    bench("float",36000000.f,steps);
    bench("double",36000000.,exactSteps);
    bench("int64_ticks",INT64_C(360000000000000),ticks);
    double samples[11];
    for (int trial=0;trial<11;++trial) {
        NiTime clock(36000000.);
        auto a=std::chrono::steady_clock::now();
        for(int i=0;i<count;++i) clock+=exactSteps[i & 255];
        sink=readClock(clock);
        auto b=std::chrono::steady_clock::now();
        samples[trial]=std::chrono::duration<double,std::nano>(b-a).count()/count;
    }
    std::sort(samples,samples+11);
    printf("cost,NiTime,%.4f,%.4f,%.4f\n",samples[1],samples[5],samples[9]);
    for (int fps: {30,60,120,240,1000}) {
        const double dt=1./fps;
        const int frames=10000;
        double d=36000000.;
        NiTime dd(d);
        int64_t ns=0,rounded=0;
        for(int i=0;i<frames;++i) {
            d+=dt;
            dd+=dt;
            rounded+=llround(1e9/fps);
            // Difference of adjacent integer deadlines carries fractional ticks forward.
            ns+=((i+1)*INT64_C(1000000000))/fps-(i*INT64_C(1000000000))/fps;
        }
        const double ref=(double)frames/fps;
        printf("error_ns,%d,%.9f,%.9f,%.9f,%.9f\n",fps,((d-36000000.)-ref)*1e9,
               (NiTimeDiff(dd,NiTime(36000000.))-ref)*1e9,rounded-ref*1e9,ns-ref*1e9);
    }
}
