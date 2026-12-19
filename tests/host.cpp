// Tiny VST2 host for offline testing: loads the plugin through its real
// VSTPluginMain entry point and drives it in MPC-sized blocks.
//   host lib.so in.f32 out.f32 sr [-b block] [-l] [-p log.txt] [-t note,cents,strobe idx] [idx=value ...]
// in.f32  : mono float32 (fed to both channels, or left only with -l)
// out.f32 : stereo interleaved float32
// idx=value are normalised (0..1) parameter values; "prog=N" selects a program.
#include "../src/vst2.h"
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vector>

static int nAuto[3], nUpdate, nOther, tIdx[3] = { 7, 8, 9 }; static float lastAuto[3];
static iptr hostCb(AEffect*, i32 op, i32 index, iptr, void*, float opt)
{
    for (int k = 0; k < 3; ++k) if (op == 0 && index == tIdx[k]) { nAuto[k]++; lastAuto[k] = opt; }
    if (op == 0 && index != tIdx[0] && index != tIdx[1] && index != tIdx[2]) nOther++;
    if (op == 42) nUpdate++;
    return 0;
}

int main(int argc, char** argv)
{
    if (argc < 5) { fprintf(stderr, "usage\n"); return 2; }
    void* h = dlopen(argv[1], RTLD_NOW);
    if (!h) { fprintf(stderr, "dlopen: %s\n", dlerror()); return 1; }
    typedef AEffect* (*Entry)(HostCallback);
    Entry entry = (Entry)dlsym(h, "VSTPluginMain");
    if (!entry) { fprintf(stderr, "no VSTPluginMain\n"); return 1; }
    AEffect* fx = entry(hostCb);
    if (!fx || fx->magic != kEffectMagic) { fprintf(stderr, "bad effect\n"); return 1; }
    float sr = (float)atof(argv[4]);
    int block = 128; bool leftOnly = false; const char* plog = 0;
    std::vector<std::pair<int, float>> sets; int prog = -1;
    for (int i = 5; i < argc; ++i)
    {
        if (!strcmp(argv[i], "-b")) block = atoi(argv[++i]);
        else if (!strcmp(argv[i], "-l")) leftOnly = true;
        else if (!strcmp(argv[i], "-p")) plog = argv[++i];
        else if (!strcmp(argv[i], "-t")) sscanf(argv[++i], "%d,%d,%d", &tIdx[0], &tIdx[1], &tIdx[2]);
        else if (!strncmp(argv[i], "prog=", 5)) prog = atoi(argv[i] + 5);
        else { int idx; float v; if (sscanf(argv[i], "%d=%f", &idx, &v) == 2) sets.push_back({ idx, v }); }
    }
    fx->dispatcher(fx, effOpen, 0, 0, 0, 0);
    fx->dispatcher(fx, effSetSampleRate, 0, 0, 0, sr);
    fx->dispatcher(fx, effSetBlockSize, 0, block, 0, 0);
    fx->dispatcher(fx, effMainsChanged, 0, 1, 0, 0);
    if (prog >= 0) fx->dispatcher(fx, effSetProgram, 0, prog, 0, 0);
    for (auto& s : sets) fx->setParameter(fx, s.first, s.second);

    FILE* f = fopen(argv[2], "rb"); if (!f) return 1;
    fseek(f, 0, SEEK_END); long n = ftell(f) / 4; fseek(f, 0, SEEK_SET);
    std::vector<float> in(n); fread(in.data(), 4, n, f); fclose(f);
    std::vector<float> out(n * 2);
    FILE* lg = plog ? fopen(plog, "w") : 0;
    std::vector<float> il(block), ir(block), ol(block), orr(block);
    for (long p = 0; p < n; p += block)
    {
        int m = (int)(n - p < block ? n - p : block);
        for (int i = 0; i < m; ++i) { il[i] = in[p + i]; ir[i] = leftOnly ? 0.f : in[p + i]; }
        float* ins[2] = { il.data(), ir.data() }; float* outs[2] = { ol.data(), orr.data() };
        fx->processReplacing(fx, ins, outs, m);
        for (int i = 0; i < m; ++i) { out[2 * (p + i)] = ol[i]; out[2 * (p + i) + 1] = orr[i]; }
        if (lg) fprintf(lg, "%ld %f %f %f\n", p, fx->getParameter(fx, tIdx[0]), fx->getParameter(fx, tIdx[1]), fx->getParameter(fx, tIdx[2]));
    }
    if (lg) fclose(lg);
    if (getenv("MG_HOSTLOG"))
    {
        FILE* hl = fopen(getenv("MG_HOSTLOG"), "w");
        fprintf(hl, "%d %d %d %d %f %f %d\n", nAuto[0], nAuto[1], nAuto[2], nUpdate, lastAuto[0], lastAuto[1], nOther); fclose(hl);
    }
    f = fopen(argv[3], "wb"); fwrite(out.data(), 4, out.size(), f); fclose(f);
    char buf[64];
    if (getenv("MG_DISPLAY"))
    {
        FILE* dl = fopen(getenv("MG_DISPLAY"), "w");
        for (int i = 0; i < fx->numParams; ++i) { buf[0] = 0; fx->dispatcher(fx, effGetParamDisplay, i, 0, buf, 0); fprintf(dl, "%d|%s\n", i, buf); }
        fclose(dl);
    }
    fx->dispatcher(fx, effClose, 0, 0, 0, 0);
    return 0;
}
