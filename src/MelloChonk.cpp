// MelloChonk.cpp - a tape-replay keyboard for the MPC built from four Mellotron tapes, by BIG1990.
//
// SPDX-License-Identifier: MIT
//
// Samples: Content/Tapes/<tape>/<midi>.wav (35 notes, G2..F5 per tape) + click1..8.wav, described by Content/tapes.txt
//          (note, loop end, loop length, crossfade length).  They are loaded by a background thread (the plugin is silent
//          for a moment after loading, the selected tape first).  The tapes have no sustain loops, so a held note crossfades
//          its last stretch back into earlier tape (equal power), which is the "tape that never runs out" trick.
// Voices: up to 40, 4-point Hermite resampling from the nearest recorded note, Age adds wow/flutter drift per voice.
// Master: Clean/Formant/Cutoff -> Flavour -> compressor -> 4-band EQ -> level/limiter -> delay -> spring-style reverb.
//
// Everything on the audio thread is allocation free.

#include <atomic>
#include <thread>
#include <cstring>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include "mpc_plugin.h"
#include "dsp/math.h"
#include "dsp/adsr.h"
#include "dsp/smoother.h"
#include "dsp/midi_cc.h"
#include "dsp/biquad.h"
#include "dsp/wav.h"
#include "big_limiter.h"
#include "fx_chain.h"

using namespace mpc::dsp;

namespace {

constexpr int kPresetCC = 3;
constexpr int kTapes = 4;
constexpr int kFirstNote = 43, kNumNotes = 35;     // G2 .. F5
constexpr int kClicks = 8;
const char* const kTapeSlug[kTapes] = {"choir", "cello", "flute", "violins"};

struct Sample
{
    std::vector<int16_t> d;
    int le = 0, L = 0, X = 0;          // loop end, loop length, crossfade length (frames)
    int size() const { return (int)d.size(); }
};

struct Tape
{
    Sample notes[kNumNotes];
    Sample clicks[kClicks];
};

// 2-pole TPT low-pass.
class Lp2
{
public:
    void reset() { ic1_ = ic2_ = 0.0f; }
    void set(float hz, float res01, float sr)
    {
        hz = clamp(hz, 20.0f, sr * 0.45f);
        const float g = std::tan(kPi * hz / sr);
        k_ = 1.0f / (0.6f + clamp(res01, 0.0f, 1.0f) * 6.0f);
        a1_ = 1.0f / (1.0f + g * (g + k_)); a2_ = g * a1_; a3_ = g * a2_;
    }
    float process(float x)
    {
        const float v3 = x - ic2_;
        const float v1 = a1_ * ic1_ + a2_ * v3;
        const float v2 = ic2_ + a2_ * ic1_ + a3_ * v3;
        ic1_ = flushDenormal(2.0f * v1 - ic1_); ic2_ = flushDenormal(2.0f * v2 - ic2_);
        return v2;
    }
private:
    float ic1_ = 0, ic2_ = 0, a1_ = 0.1f, a2_ = 0.1f, a3_ = 0.01f, k_ = 1.0f;
};

inline float frac(float x) { return x - std::floor(x); }

inline float hermite(const int16_t* d, int n, double pos)
{
    const int i = (int)pos; const float f = (float)(pos - (double)i);
    auto at = [&](int k) { return k < 0 ? (float)d[0] : (k >= n ? (float)d[n - 1] : (float)d[k]); };
    const float y0 = at(i - 1), y1 = at(i), y2 = at(i + 1), y3 = at(i + 2);
    const float c0 = y1, c1 = 0.5f * (y2 - y0), c2 = y0 - 2.5f * y1 + 2.0f * y2 - 0.5f * y3, c3 = 0.5f * (y3 - y0) + 1.5f * (y1 - y2);
    return (((c3 * f + c2) * f + c1) * f + c0) * (1.0f / 32768.0f);
}

// Feed-forward stereo-linked compressor with soft knee.
class Comp
{
public:
    void reset() { env_ = 0.0f; gr_ = 1.0f; }
    void process(float& l, float& r, float thrDb, float ratio, float atkA, float relA, float makeup)
    {
        const float lvl = std::max(std::fabs(l), std::fabs(r));
        env_ += (lvl - env_) * (lvl > env_ ? atkA : relA);
        const float db = 20.0f * std::log10(env_ + 1.0e-9f);
        const float over = db - thrDb;
        float gdb = 0.0f;
        if (over > 3.0f) gdb = -(over - over / ratio);
        else if (over > -3.0f) { const float x = over + 3.0f; gdb = -(1.0f - 1.0f / ratio) * x * x / 12.0f; }
        const float tg = std::pow(10.0f, gdb * 0.05f);
        gr_ += (tg - gr_) * (tg < gr_ ? 0.2f : 0.002f);
        l *= gr_ * makeup; r *= gr_ * makeup;
    }
private:
    float env_ = 0.0f, gr_ = 1.0f;
};

} // namespace

class MelloChonk : public mpc::Plugin
{
public:
    enum Params
    {
        kLevel, kModel, kPoly, kKeyOnLvl, kKeyOn, kKeyOffLvl, kKeyOff, kClean, kFormant, kAge, kStart, kCutoff,
        kAtk, kRel, kVelAmp, kLoop, kTune, kBend,
        kVibSpeed, kMwVib, kAtVib,
        kCompOn, kCompThr, kCompRatio, kCompAtk, kCompRel, kCompGain,
        kEqOn, kEqLow, kEqLoMid, kEqHiMid, kEqHigh,
        kDlOn, kDlTime, kDlRatio, kDlFb, kDlLp, kDlBellF, kDlBellG, kDlMix,
        kRvOn, kRvPre, kRvTime, kRvLoCut, kRvDiff, kRvWidth, kRvMix,
        kFlavMode, kFlavDepth, kFlavDrive, kFlavNoise, kFlavFlutter,
        kModelB, kTransA, kTransB, kBlend, kTapeSpeed,
        kNumParams
    };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "MelloChonk";
        i.vendor = "BIG1990";
        i.uniqueId = MPC_FOURCC('B', 'M', 'c', 'K');   // must match "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = true;
        i.numInputs = 0;
        i.numOutputs = 2;
        return i;
    }

    MelloChonk() : mpc::Plugin(makeInfo())
    {
        for (int i = 0; i < kMaxVoices; ++i) voices_[i].rng = 0x9E3779B9u * (uint32_t)(i + 1);
        using namespace mpc;
        addParam(floatParam("level",   "Level", -40.0f, 24.0f, -3.0f, "dB", 1));
        addParam(choiceParam("model",  "Model", {"Choir", "Cello", "Flute", "Violins"}, 0));
        addParam(intParam  ("poly",    "Poly", 1, 40, 16, ""));
        addParam(floatParam("keyonlvl","Key On Level", 0.0f, 100.0f, 35.0f, "%", 0));
        addParam(boolParam ("keyon",   "Key On", true));
        addParam(floatParam("keyofflvl","Key Off Level", 0.0f, 100.0f, 25.0f, "%", 0));
        addParam(boolParam ("keyoff",  "Key Off", true));
        addParam(boolParam ("clean",   "Clean", false));
        addParam(floatParam("formant", "Formant", -100.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("age",     "Age", 0.0f, 100.0f, 30.0f, "%", 0));
        addParam(floatParam("start",   "Sample Start", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(logParam  ("cutoff",  "Cutoff", 200.0f, 20000.0f, 16000.0f, "Hz", 0));
        addParam(logParam  ("atk",     "Attack", 1.0f, 4000.0f, 8.0f, "ms", 0));
        addParam(logParam  ("rel",     "Release", 5.0f, 5000.0f, 120.0f, "ms", 0));
        addParam(floatParam("velamp",  "Vel > Amp", 0.0f, 100.0f, 40.0f, "%", 0));
        addParam(choiceParam("loop",   "Loop", {"Loop", "One Shot"}, 0));
        addParam(floatParam("tune",    "Tune", -100.0f, 100.0f, 0.0f, "ct", 0));
        addParam(intParam  ("bend",    "Bend Range", 0, 12, 2, "st"));
        addParam(logParam  ("vibspd",  "Vib Speed", 0.5f, 10.0f, 5.5f, "Hz", 1));
        addParam(floatParam("mwvib",   "MW Vib", 0.0f, 100.0f, 40.0f, "%", 0));
        addParam(floatParam("atvib",   "AT Vib", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(boolParam ("compon",  "Comp On", false));
        addParam(floatParam("compthr", "Comp Threshold", -48.0f, 0.0f, -18.0f, "dB", 1));
        addParam(floatParam("compratio","Comp Ratio", 1.0f, 20.0f, 3.0f, ":1", 1));
        addParam(logParam  ("compatk", "Comp Attack", 0.5f, 100.0f, 10.0f, "ms", 1));
        addParam(logParam  ("comprel", "Comp Release", 20.0f, 1500.0f, 200.0f, "ms", 0));
        addParam(floatParam("compgain","Comp Gain", 0.0f, 18.0f, 3.0f, "dB", 1));
        addParam(boolParam ("eqon",    "EQ On", false));
        addParam(floatParam("eqlow",   "EQ Low",  -12.0f, 12.0f, 0.0f, "dB", 1));
        addParam(floatParam("eqlomid", "EQ Low Mid",  -12.0f, 12.0f, 0.0f, "dB", 1));
        addParam(floatParam("eqhimid", "EQ High Mid", -12.0f, 12.0f, 0.0f, "dB", 1));
        addParam(floatParam("eqhigh",  "EQ High", -12.0f, 12.0f, 0.0f, "dB", 1));
        addParam(boolParam ("dlon",    "Delay On", false));
        addParam(logParam  ("dltime",  "Delay Time", 20.0f, 1500.0f, 380.0f, "ms", 0));
        addParam(floatParam("dlratio", "Delay L:R", -100.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("dlfb",    "Delay Feedback", 0.0f, 90.0f, 35.0f, "%", 0));
        addParam(logParam  ("dllp",    "Delay LP Freq", 200.0f, 20000.0f, 9000.0f, "Hz", 0));
        addParam(logParam  ("dlbellf", "Delay Bell Freq", 200.0f, 8000.0f, 1200.0f, "Hz", 0));
        addParam(floatParam("dlbellg", "Delay Bell Gain", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("dlmix",   "Delay Mix", 0.0f, 100.0f, 25.0f, "%", 0));
        addParam(boolParam ("rvon",    "Reverb On", false));
        addParam(floatParam("rvpre",   "Reverb Pre-Delay", 0.0f, 150.0f, 12.0f, "ms", 0));
        addParam(logParam  ("rvtime",  "Reverb Time", 0.3f, 8.0f, 2.0f, "s", 1));
        addParam(logParam  ("rvlocut", "Reverb Lo Cut", 20.0f, 1000.0f, 120.0f, "Hz", 0));
        addParam(floatParam("rvdiff",  "Reverb Diffusion", 0.0f, 100.0f, 60.0f, "%", 0));
        addParam(floatParam("rvwid",   "Reverb Width", 0.0f, 100.0f, 80.0f, "%", 0));
        addParam(floatParam("rvmix",   "Reverb Mix", 0.0f, 100.0f, 25.0f, "%", 0));
        addParam(choiceParam("flavmode","Flavour", {"Neutral", "Radio", "Phone", "Tape"}, 0));
        addParam(floatParam("flavdep", "Flavour Depth", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("flavdrv", "Flavour Distortion", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("flavnz",  "Flavour Noise", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("flavflt", "Flavour Flutter", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(choiceParam("modelb", "Sound B", {"Choir", "Cello", "Flute", "Violins"}, 3));
        addParam(choiceParam("transa", "Transpose A", {"-12", "0", "+12"}, 1));
        addParam(choiceParam("transb", "Transpose B", {"-12", "0", "+12"}, 1));
        addParam(floatParam("blend",   "Blend", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("tspeed",  "Tape Speed", -100.0f, 100.0f, 0.0f, "%", 0));

        if (numParams() != kNumParams) mpc::log("MelloChonk: parameter count mismatch (%d vs %d)", numParams(), (int)kNumParams);

        auto program = [this](const char* name, std::initializer_list<std::pair<int, float>> overrides)
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const auto& o : overrides) v[(size_t)o.first] = o.second;
            addProgram(name, std::move(v));
        };
#include "presets.inc"
    }

    ~MelloChonk() override
    {
        stopLoading_.store(true);
        if (loader_.joinable()) loader_.join();
        for (auto* t : tapes_) delete t;
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        sr_ = (float)sampleRate;
        fxD_.prepare(sampleRate); fxR_.prepare(sampleRate);
        lim_.prepare(sampleRate, 0.84f);
        chordA_ = 1.0f - std::exp(-1.0f / (0.06f * (float)sampleRate)); chordG_ = 1.0f;
        for (auto& v : voices_) v.env.setSampleRate(sampleRate);
        controllers_.prepare(sampleRate, 10.0f);
        level_.setTime(10.0f, sampleRate); level_.snap(dbToGain(get(kLevel)));
        startLoading();
        reset();
    }

    void reset() override
    {
        fxD_.reset(); fxR_.reset(); lim_.reset(); comp_.reset();
        for (auto& v : voices_) { v.env.reset(); v.note = -1; v.held = v.sustained = false; v.s[0] = v.s[1] = nullptr; }
        for (auto& c : clicks_) c.s = nullptr;
        for (int c = 0; c < 2; ++c)
        {
            cutoff_[c].reset(); hp_[c].reset(); shelf_[c].reset(); form_[c].reset(); form2_[c].reset();
            flav_[c].reset(); flav2_[c].reset(); rvHp_[c].reset();
            for (int b = 0; b < 4; ++b) eq_[c][b].reset();
        }
        eqKey_[0] = -1.0f; formKey_ = 1.0e9f; cleanKey_ = -1.0f; flavKey_ = -1;
        controllers_.reset(); sustainDown_ = false; vibPh_ = 0.0f; counter_ = 0; chordG_ = 1.0f;
        level_.snap(dbToGain(get(kLevel)));
    }

    void process(mpc::ProcessContext& ctx) override
    {
        float* L = ctx.outputs[0];
        float* R = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        std::memset(L, 0, sizeof(float) * (size_t)ctx.numFrames);
        if (R != L) std::memset(R, 0, sizeof(float) * (size_t)ctx.numFrames);
        int pos = 0;
        for (int e = 0; e < ctx.numMidiEvents; ++e)
        {
            const mpc::MidiEvent& ev = ctx.midi[e];
            if (ev.sampleOffset > pos) { render(L, R, pos, ev.sampleOffset); pos = ev.sampleOffset; }
            handleMidi(ev);
        }
        render(L, R, pos, ctx.numFrames);
        if (R == L) return;
        master(L, R, ctx.numFrames, ctx.transport.bpm);
    }

    void handleMidi(const mpc::MidiEvent& ev)
    {
        if (ev.isNoteOn()) noteOn(ev.note(), ev.velocity());
        else if (ev.isNoteOff()) noteOff(ev.note());
        else if (ev.isProgramChange()) selectProgram(ev.data[1]);
        else if (ev.isAllNotesOff()) panic();
        else if (ev.isController() && ev.controller() == kPresetCC) selectProgram(ev.controllerValue());
        else if (ev.isController() && ev.controller() == cc::Sustain)
        {
            controllers_.handle(ev);
            sustainDown_ = ev.controllerValue() >= 64;
            if (!sustainDown_) for (auto& v : voices_) if (v.sustained) { v.sustained = false; v.env.noteOff(); }
        }
        else if (ev.isPitchBend()) bendSemis_ = (float)ev.pitchBend() / 8192.0f * (float)getInt(kBend);
        else controllers_.handle(ev);
    }

    void selectProgram(int index)
    {
        if (index < 0 || index >= (int)programs_.size()) return;
        currentProgram_ = index;
        const mpc::Program& p = programs_[(size_t)index];
        for (int k = 0; k < numParams() && k < (int)p.plainValues.size(); ++k) set(k, p.plainValues[(size_t)k]);
    }

private:
    static constexpr int kMaxVoices = 40;
    static constexpr int kChunk = 32;
    static constexpr int kBlock = 1024;

    struct Voice
    {
        ADSR env;
        const Sample* s[2] = {nullptr, nullptr};      // sound A and sound B
        double pos[2] = {0.0, 0.0};
        float baseRatio[2] = {1.0f, 1.0f};
        int note = -1; float vel = 1.0f, panL = 0.7f, panR = 0.7f, wow1 = 0.0f, wow2 = 0.0f, wowD = 0.0f, wowT = 0.0f;
        bool held = false, sustained = false; uint32_t order = 0, rng = 1;
        bool active() const { return env.isActive(); }
    };
    struct Click { const Sample* s = nullptr; int pos = 0; float gain = 0.0f; };

    float noise() { nz_ = nz_ * 1664525u + 1013904223u; return (float)(int32_t)nz_ * (1.0f / 2147483648.0f); }
    uint32_t rnd() { nz_ = nz_ * 1664525u + 1013904223u; return nz_ >> 8; }
    static float softclip(float x) { return x / (1.0f + std::fabs(x)); }

    // ---- sample loading (background thread) ----
    bool tapeReady(int t) const { return ready_[t].load(std::memory_order_acquire); }

    void startLoading()
    {
        if (started_) return;
        started_ = true;
        if (std::getenv("MELLOCHONK_SYNC_LOAD")) { loadAll(); return; }   // for offline tests only
        loader_ = std::thread([this] { loadAll(); });
    }

    void loadAll()
    {
        std::string manifest;
        if (!mpc::readTextFile(mpc::contentPath("tapes.txt"), manifest)) { mpc::log("MelloChonk: tapes.txt not found"); return; }
        // order: the tape selected now first
        int order[kTapes]; int first = clampi(getInt(kModel), 0, kTapes - 1), n = 0;
        order[n++] = first; for (int t = 0; t < kTapes; ++t) if (t != first) order[n++] = t;
        for (int k = 0; k < kTapes && !stopLoading_.load(); ++k) loadTape(order[k], manifest);
    }

    static bool toSample(const std::string& path, Sample& s)
    {
        ::dsp::WavData w;
        if (!::dsp::loadWav(path, w) || w.channels.empty() || w.numFrames() < 64) return false;
        const auto& c = w.channels[0];
        s.d.resize(c.size());
        for (size_t i = 0; i < c.size(); ++i) { float v = c[i] * 32767.0f; s.d[i] = (int16_t)(v > 32767.0f ? 32767 : (v < -32768.0f ? -32768 : v)); }
        return true;
    }

    void loadTape(int t, const std::string& manifest)
    {
        Tape* tp = new Tape();
        // parse this tape's lines of the manifest
        const std::string key = std::string("tape ") + kTapeSlug[t];
        size_t p = manifest.find(key);
        bool ok = p != std::string::npos;
        if (ok)
        {
            p = manifest.find('\n', p);
            while (p != std::string::npos && p + 1 < manifest.size())
            {
                ++p;
                if (manifest.compare(p, 5, "tape ") == 0) break;
                if (manifest.compare(p, 5, "note ") == 0)
                {
                    int midi = 0, le = 0, L = 0, X = 0; float r = 0;
                    if (std::sscanf(manifest.c_str() + p, "note %d %d %d %d %f", &midi, &le, &L, &X, &r) == 5 && midi >= kFirstNote && midi < kFirstNote + kNumNotes)
                    {
                        Sample& s = tp->notes[midi - kFirstNote];
                        if (toSample(mpc::contentPath(std::string("Tapes/") + kTapeSlug[t] + "/" + std::to_string(midi) + ".wav"), s))
                        { s.le = std::min(le, s.size() - 4); s.L = L; s.X = X; if (s.L < s.X + 1000 || s.le - s.L < 0 || s.le - s.X < 0) { s.le = s.size() - 4; s.L = 0; } }
                    }
                }
                p = manifest.find('\n', p);
            }
        }
        for (int c = 0; c < kClicks; ++c) toSample(mpc::contentPath(std::string("Tapes/") + kTapeSlug[t] + "/click" + std::to_string(c + 1) + ".wav"), tp->clicks[c]);
        tapes_[t] = tp;
        ready_[t].store(ok, std::memory_order_release);
    }

public:
    // ---- voices ----
    static int clampi(int v, int lo, int hi) { return v < lo ? lo : (v > hi ? hi : v); }

private:
    void panic() { for (auto& v : voices_) { v.env.noteOff(); v.held = v.sustained = false; } sustainDown_ = false; }

    void triggerClick(int tape, float gain)
    {
        if (!tapeReady(tape)) return;
        const Sample& s = tapes_[tape]->clicks[rnd() % kClicks];
        if (s.size() < 8) return;
        Click* pick = nullptr;
        for (auto& c : clicks_) if (!c.s) { pick = &c; break; }
        if (!pick) pick = &clicks_[rnd() % kClicks];
        pick->s = &s; pick->pos = 0; pick->gain = gain;
    }

    void noteOn(int note, int vel)
    {
        const int tapeA = clampi(getInt(kModel), 0, kTapes - 1), tapeB = clampi(getInt(kModelB), 0, kTapes - 1);
        const float blend = get(kBlend) * 0.01f;
        const bool okA = tapeReady(tapeA), okB = tapeReady(tapeB);
        if (!okA && !okB) return;
        const int clickTape = (blend < 0.5f ? okA : !okB) ? tapeA : tapeB;
        const int maxPoly = clampi(getInt(kPoly), 1, kMaxVoices);
        if (getBool(kKeyOn) && get(kKeyOnLvl) > 0.0f)
        { const float a = get(kKeyOnLvl) * 0.01f; triggerClick(clickTape, a * a * 0.5f * (0.6f + 0.4f * (float)vel / 127.0f)); }
        // choose a voice: retrigger same note, a free one inside the poly limit, else steal the quietest/oldest
        int count = 0; for (const auto& v : voices_) if (v.active()) ++count;
        Voice* pick = nullptr;
        for (auto& v : voices_) if (v.note == note && v.active() && !v.held) { pick = &v; break; }
        if (!pick && count < maxPoly) for (auto& v : voices_) if (!v.active()) { pick = &v; break; }
        if (!pick)
        {
            float best = 1.0e9f;
            for (auto& v : voices_)
            {
                if (!v.active()) continue;
                const float sc = v.env.level() + (v.held ? 3.0f : 0.0f) + (float)v.order * 1.0e-6f;
                if (sc < best) { best = sc; pick = &v; }
            }
            if (!pick) pick = &voices_[0];
        }
        Voice& v = *pick;
        v.s[0] = v.s[1] = nullptr;
        const float startSec = get(kStart) * 0.01f * 3.0f;
        for (int k = 0; k < 2; ++k)
        {
            const int tape = k == 0 ? tapeA : tapeB;
            if (!(k == 0 ? okA : okB)) continue;
            const int ne = note + (getInt(k == 0 ? kTransA : kTransB) - 1) * 12;
            const int idx = clampi(ne, kFirstNote, kFirstNote + kNumNotes - 1) - kFirstNote;
            const Sample* sm = &tapes_[tape]->notes[idx];
            if (sm->size() < 64) continue;
            v.s[k] = sm;
            v.baseRatio[k] = semitonesToRatio((float)(ne - (idx + kFirstNote))) * 44100.0f / sr_;
            v.pos[k] = std::min((double)(startSec * 44100.0f), (double)(sm->le - sm->X - 8));
        }
        if (!v.s[0] && !v.s[1]) return;
        v.note = note;
        v.vel = lerp(1.0f, (float)vel / 127.0f, get(kVelAmp) * 0.01f);
        v.held = true; v.sustained = false; v.order = ++counter_;
        v.wow1 = frac((float)rnd() * (1.0f / 16777216.0f)); v.wow2 = frac((float)rnd() * (1.0f / 16777216.0f)); v.wowD = 0.0f; v.wowT = 0.0f;
        const float pan = clamp(((float)(note - 60)) * 0.012f, -0.4f, 0.4f), ang = (pan + 1.0f) * 0.25f * kPi;
        v.panL = std::cos(ang) * 1.4142f; v.panR = std::sin(ang) * 1.4142f;
        v.env.set(get(kAtk), 1.0f, 1.0f, get(kRel));
        v.env.reset(); v.env.noteOn();
    }

    void noteOff(int note)
    {
        for (auto& v : voices_)
            if (v.note == note && v.held)
            {
                v.held = false;
                if (sustainDown_) v.sustained = true; else v.env.noteOff();
                if (getBool(kKeyOff) && get(kKeyOffLvl) > 0.0f && (v.s[0] || v.s[1]))
                { const float a = get(kKeyOffLvl) * 0.01f; triggerClick(clampi(getInt(get(kBlend) < 50.0f ? kModel : kModelB), 0, kTapes - 1), a * a * 0.3f); }
            }
    }

    void render(float* L, float* R, int start, int end)
    {
        const bool loop = getInt(kLoop) == 0;
        const float age = get(kAge) * 0.01f;
        const float tuneC = get(kTune) + get(kTapeSpeed) * 12.0f;
        const float blendV = get(kBlend) * 0.01f;
        const float gA = std::cos(blendV * 1.5707963f), gB = std::sin(blendV * 1.5707963f);
        const float flutter = get(kFlavFlutter) * 0.01f;
        for (int p = start; p < end; p += kChunk)
        {
            const int n = std::min(kChunk, end - p);
            for (auto& v : voices_) if (v.active()) v.env.set(get(kAtk), 1.0f, 1.0f, get(kRel));
            const float whl = controllers_.modWheel(), at = controllers_.aftertouch();
            const float vibD = clamp(whl * get(kMwVib) * 0.01f + at * get(kAtVib) * 0.01f, 0.0f, 1.0f);
            vibPh_ = frac(vibPh_ + get(kVibSpeed) * (float)n / sr_);
            const float vibCt = std::sin(2.0f * kPi * vibPh_) * vibD * 40.0f;
            const float bendC = bendSemis_ * 100.0f;
            struct Act { Voice* v; float inc[2]; };
            Act act[kMaxVoices]; int na = 0;
            for (auto& v : voices_)
            {
                if (!v.active() || (!v.s[0] && !v.s[1])) continue;
                v.wow1 = frac(v.wow1 + 0.55f * (float)n / sr_); v.wow2 = frac(v.wow2 + 6.3f * (float)n / sr_);
                v.wowT += (noise() - v.wowT) * 0.02f; v.wowD += (v.wowT - v.wowD) * 0.05f;
                const float wow = age * (7.0f * std::sin(2.0f * kPi * v.wow1) + 2.5f * std::sin(2.0f * kPi * v.wow2) + 8.0f * v.wowD)
                                + flutter * 14.0f * std::sin(2.0f * kPi * v.wow2);
                const float cr = centsToRatio(tuneC + bendC + vibCt + wow);
                act[na++] = Act{&v, {v.baseRatio[0] * cr, v.baseRatio[1] * cr}};
            }
            for (int i = 0; i < n; ++i)
            {
                controllers_.tick();
                float l = 0.0f, r = 0.0f;
                for (int a = 0; a < na; ++a)
                {
                    Voice& v = *act[a].v;
                    if (!v.env.isActive()) continue;
                    float y = 0.0f;
                    for (int k = 0; k < 2; ++k)
                    {
                        const Sample* sp = v.s[k];
                        if (!sp) continue;
                        const Sample& s = *sp;
                        const int sz = s.size();
                        const float g = k == 0 ? gA : gB;
                        double& pos = v.pos[k];
                        if (g > 0.0005f)
                        {
                            if (loop && s.L > 0 && pos >= (double)(s.le - s.X))
                            {
                                const float t = (float)((pos - (double)(s.le - s.X)) / (double)s.X);
                                const float g1 = std::cos(t * 1.5707963f), g2 = std::sin(t * 1.5707963f);
                                y += g * (hermite(s.d.data(), sz, pos) * g1 + hermite(s.d.data(), sz, pos - (double)s.L) * g2);
                            }
                            else y += g * hermite(s.d.data(), sz, pos);
                        }
                        pos += (double)act[a].inc[k];
                        if (loop && s.L > 0) { if (pos >= (double)s.le) pos -= (double)s.L; }
                        else if (pos >= (double)(sz - 4)) v.s[k] = nullptr;
                    }
                    if (!v.s[0] && !v.s[1]) { v.env.reset(); continue; }
                    y *= v.env.process() * v.vel;
                    l += y * v.panL; r += y * v.panR;
                }
                for (auto& c : clicks_)
                {
                    if (!c.s) continue;
                    const float y = (float)c.s->d[(size_t)c.pos] * (1.0f / 32768.0f) * c.gain;
                    l += y; r += y;
                    if (++c.pos >= c.s->size()) c.s = nullptr;
                }
                L[p + i] += l * 0.5f; R[p + i] += r * 0.5f;
            }
        }
    }

    void updateTone()
    {
        const float clean = getBool(kClean) ? 1.0f : 0.0f;
        if (clean != cleanKey_)
        {
            cleanKey_ = clean;
            const BiquadCoeffs h = BiquadCoeffs::highpass(sr_, 22.0f + clean * 95.0f, 0.7071f);
            const BiquadCoeffs s = BiquadCoeffs::highShelf(sr_, 5500.0f, 0.7f, -9.0f * clean);
            for (int c = 0; c < 2; ++c) { hp_[c].setCoeffs(h); shelf_[c].setCoeffs(s); }
        }
        const float f = get(kFormant);
        if (f != formKey_)
        {
            formKey_ = f;
            const float g = f * 0.01f;
            const BiquadCoeffs pk = BiquadCoeffs::peak(sr_, 1400.0f, 0.8f, 9.0f * g);
            const BiquadCoeffs ts = BiquadCoeffs::highShelf(sr_, 3000.0f, 0.7f, 6.0f * g);
            for (int c = 0; c < 2; ++c) { form_[c].setCoeffs(pk); form2_[c].setCoeffs(ts); }
        }
        for (int c = 0; c < 2; ++c) cutoff_[c].set(get(kCutoff), 0.05f, sr_);
    }

    void updateFlavour()
    {
        const int m = getInt(kFlavMode);
        if (m == flavKey_ || m == 0) return;
        flavKey_ = m;
        float hp = 350, lp = 4500, q = 0.9f;
        if (m == 2) { hp = 520; lp = 3000; q = 1.4f; }
        if (m == 3) { hp = 50; lp = 7500; q = 0.7f; }
        const BiquadCoeffs h = BiquadCoeffs::highpass(sr_, hp, 0.7071f), l = BiquadCoeffs::lowpass(sr_, lp, q);
        for (int c = 0; c < 2; ++c) { flav_[c].setCoeffs(h); flav2_[c].setCoeffs(l); }
    }

    void updateEq()
    {
        const float k = get(kEqLow) + 31.0f * get(kEqLoMid) + 977.0f * get(kEqHiMid) + 29791.0f * get(kEqHigh);
        if (k == eqKey_[0]) return;
        eqKey_[0] = k;
        const BiquadCoeffs c[4] = {BiquadCoeffs::lowShelf(sr_, 110.0f, 0.7f, get(kEqLow)), BiquadCoeffs::peak(sr_, 420.0f, 0.9f, get(kEqLoMid)),
                                   BiquadCoeffs::peak(sr_, 2600.0f, 0.9f, get(kEqHiMid)), BiquadCoeffs::highShelf(sr_, 8000.0f, 0.7f, get(kEqHigh))};
        for (int ch = 0; ch < 2; ++ch) for (int b = 0; b < 4; ++b) eq_[ch][b].setCoeffs(c[b]);
    }

    void master(float* L, float* R, int nFrames, double bpm)
    {
        updateTone(); updateFlavour(); updateEq();
        const int fm = getInt(kFlavMode);
        const float fd = get(kFlavDepth) * 0.01f, drive = 1.0f + get(kFlavDrive) * 0.04f, fnz = get(kFlavNoise) * 0.01f;
        const float hiss = fnz * fnz * 0.006f;
        const bool compOn = getBool(kCompOn), eqOn = getBool(kEqOn);
        const float thr = get(kCompThr), ratio = get(kCompRatio), gain = dbToGain(get(kCompGain));
        const float atkA = 1.0f - std::exp(-1.0f / (std::max(0.1f, get(kCompAtk)) * 0.001f * sr_));
        const float relA = 1.0f - std::exp(-1.0f / (std::max(5.0f, get(kCompRel)) * 0.001f * sr_));
        for (int i = 0; i < nFrames; ++i)
        {
            float l = L[i], r = R[i];
            l = cutoff_[0].process(form2_[0].process(form_[0].process(shelf_[0].process(hp_[0].process(l)))));
            r = cutoff_[1].process(form2_[1].process(form_[1].process(shelf_[1].process(hp_[1].process(r)))));
            if (fm > 0 || drive > 1.0f)
            {
                if (fm > 0)
                {
                    float wl = flav2_[0].process(flav_[0].process(l)), wr = flav2_[1].process(flav_[1].process(r));
                    if (fm == 3) { wl = softclip(wl * 1.4f) * 0.8f; wr = softclip(wr * 1.4f) * 0.8f; }
                    else { wl = softclip(wl * 1.8f) * 0.7f; wr = softclip(wr * 1.8f) * 0.7f; }
                    const float fh = fd * (fm == 3 ? 0.0012f : 0.0025f);
                    l = lerp(l, wl * (fm == 3 ? 1.0f : 1.5f) + fh * noise(), fd);
                    r = lerp(r, wr * (fm == 3 ? 1.0f : 1.5f) + fh * noise(), fd);
                }
                if (drive > 1.0f) { l = softclip(l * drive) / (0.5f + 0.5f * drive); r = softclip(r * drive) / (0.5f + 0.5f * drive); }
            }
            if (hiss > 0.0f) { l += hiss * noise(); r += hiss * noise(); }
            if (compOn) comp_.process(l, r, thr, ratio, atkA, relA, gain);
            if (eqOn) for (int b = 0; b < 4; ++b) { l = eq_[0][b].process(l); r = eq_[1][b].process(r); }
            L[i] = l; R[i] = r;
        }
        int sounding = 0; for (const auto& v : voices_) if (v.active()) ++sounding;
        const float chordT = 1.0f / std::sqrt(1.0f + 0.12f * (float)std::max(0, sounding - 1));
        for (int i = 0; i < nFrames; ++i)
        {
            chordG_ += (chordT - chordG_) * chordA_;
            const float g = level_.process() * chordG_;
            float l = L[i] * g, r = R[i] * g;
            lim_.process(l, r);
            L[i] = big::safeOut(l); R[i] = big::safeOut(r);
        }
        // delay (own chain), then the spring-style reverb on a copy that is high-passed, widened and mixed back
        big::FxParams d;
        d.dlOn = getBool(kDlOn); d.dlTimeMs = get(kDlTime); d.dlFb = get(kDlFb) * 0.01f; d.dlMix = get(kDlMix) * 0.01f; d.dlRatio = get(kDlRatio) * 0.005f;
        d.dlDamp = get(kDlLp); d.dlResoF = get(kDlBellF); d.dlReso = get(kDlBellG) * 0.01f;
        fxD_.process(L, R, nFrames, bpm, d);
        if (getBool(kRvOn))
        {
            if (rvKey_ != get(kRvLoCut)) { rvKey_ = get(kRvLoCut); const BiquadCoeffs h = BiquadCoeffs::highpass(sr_, rvKey_, 0.7071f); rvHp_[0].setCoeffs(h); rvHp_[1].setCoeffs(h); }
            big::FxParams rp; rp.rvOn = true; rp.rvType = 2; rp.rvDecay = get(kRvTime); rp.rvPreMs = get(kRvPre); rp.rvSize = 0.25f + get(kRvDiff) * 0.005f; rp.rvDamp = 4500.0f; rp.rvMix = 1.0f;
            const float mix = get(kRvMix) * 0.01f, wid = get(kRvWidth) * 0.01f;
            for (int p = 0; p < nFrames; p += kBlock)
            {
                const int n = std::min(kBlock, nFrames - p);
                for (int i = 0; i < n; ++i) { wetL_[i] = rvHp_[0].process(L[p + i]); wetR_[i] = rvHp_[1].process(R[p + i]); }
                fxR_.process(wetL_, wetR_, n, bpm, rp);
                for (int i = 0; i < n; ++i)
                {
                    const float m = 0.5f * (wetL_[i] + wetR_[i]), s = 0.5f * (wetL_[i] - wetR_[i]) * wid;
                    L[p + i] += (m + s) * mix * 0.8f; R[p + i] += (m - s) * mix * 0.8f;
                }
            }
        }
        else fxR_.reset();
        for (int i = 0; i < nFrames; ++i) { L[i] = flushDenormal(L[i]); R[i] = flushDenormal(R[i]); }
    }

    Voice voices_[kMaxVoices];
    Click clicks_[kClicks];
    Tape* tapes_[kTapes] = {nullptr, nullptr, nullptr, nullptr};
    std::atomic<bool> ready_[kTapes] = {{false}, {false}, {false}, {false}};
    std::atomic<bool> stopLoading_{false};
    std::thread loader_; bool started_ = false;
    Lp2 cutoff_[2];
    Biquad hp_[2], shelf_[2], form_[2], form2_[2], flav_[2], flav2_[2], rvHp_[2], eq_[2][4];
    Comp comp_;
    float eqKey_[1] = {-1.0f}, formKey_ = 1.0e9f, cleanKey_ = -1.0f, rvKey_ = -1.0f; int flavKey_ = -1;
    big::FxChain fxD_, fxR_;
    big::SmoothLimiter lim_; float chordG_ = 1.0f, chordA_ = 0.001f;
    MidiControllers controllers_;
    Smoother level_;
    float wetL_[kBlock], wetR_[kBlock];
    bool sustainDown_ = false;
    float bendSemis_ = 0.0f, vibPh_ = 0.0f, sr_ = 44100.0f;
    uint32_t counter_ = 0, nz_ = 12345u;
};

MPC_PLUGIN_ENTRY(MelloChonk)
