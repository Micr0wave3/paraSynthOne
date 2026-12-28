// The VST3 side: one object that is both processor and controller.
#pragma once
#include <atomic>
#include "pluginterfaces/base/funknown.h"
#include "pluginterfaces/base/ibstream.h"
#include "pluginterfaces/gui/iplugview.h"
#include "pluginterfaces/vst/ivstaudioprocessor.h"
#include "pluginterfaces/vst/ivstcomponent.h"
#include "pluginterfaces/vst/ivsteditcontroller.h"
#include "controls.h"

using namespace Steinberg;

class Plugin final : public Controls, public Vst::IComponent, public Vst::IAudioProcessor, public Vst::IEditController, public Vst::IMidiMapping, public Vst::IProcessContextRequirements {
public:
    // Controls: what the panel sees and does
    double value(int id) const override { return shown[id]; }
    void begin(int id) override { if (handler) handler->beginEdit(id); }
    void edit(int id, double v) override;
    void end(int id) override { if (handler) handler->endEdit(id); }
    void dirty() override;

    tresult PLUGIN_API queryInterface(const TUID iid, void **obj) override;
    uint32 PLUGIN_API addRef() override { return ++refs; }
    uint32 PLUGIN_API release() override { uint32 r = --refs; if (!r) delete this; return r; }
    // IPluginBase
    tresult PLUGIN_API initialize(FUnknown *) override { return kResultOk; }
    tresult PLUGIN_API terminate() override { setComponentHandler(nullptr); return kResultOk; }
    // IComponent, and the state shared with IEditController
    tresult PLUGIN_API getControllerClassId(TUID) override { return kNotImplemented; }
    tresult PLUGIN_API setIoMode(Vst::IoMode) override { return kNotImplemented; }
    int32 PLUGIN_API getBusCount(Vst::MediaType type, Vst::BusDirection dir) override { return type == Vst::kEvent || dir == Vst::kOutput; }
    tresult PLUGIN_API getBusInfo(Vst::MediaType type, Vst::BusDirection dir, int32 index, Vst::BusInfo &bus) override;
    tresult PLUGIN_API getRoutingInfo(Vst::RoutingInfo &, Vst::RoutingInfo &) override { return kNotImplemented; }
    tresult PLUGIN_API activateBus(Vst::MediaType type, Vst::BusDirection dir, int32 index, TBool) override { return index == 0 && getBusCount(type, dir) ? kResultOk : kInvalidArgument; }
    tresult PLUGIN_API setActive(TBool on) override { if (on) synth.setRate(rate); return kResultOk; }
    tresult PLUGIN_API setState(IBStream *s) override;
    tresult PLUGIN_API getState(IBStream *s) override;
    // IAudioProcessor
    tresult PLUGIN_API setBusArrangements(Vst::SpeakerArrangement *in, int32 ins, Vst::SpeakerArrangement *out, int32 outs) override;
    tresult PLUGIN_API getBusArrangement(Vst::BusDirection dir, int32 index, Vst::SpeakerArrangement &arr) override;
    tresult PLUGIN_API canProcessSampleSize(int32 size) override { return size == Vst::kSample32 || size == Vst::kSample64 ? kResultTrue : kResultFalse; }
    uint32 PLUGIN_API getLatencySamples() override { return synth.latency(); }
    tresult PLUGIN_API setupProcessing(Vst::ProcessSetup &setup) override;
    tresult PLUGIN_API setProcessing(TBool) override { return kResultOk; }
    tresult PLUGIN_API process(Vst::ProcessData &data) override;
    uint32 PLUGIN_API getTailSamples() override { return (uint32)(rate/2); }
    uint32 PLUGIN_API getProcessContextRequirements() override { return kNeedProjectTimeMusic | kNeedTempo | kNeedTransportState; }
    // IEditController
    tresult PLUGIN_API setComponentState(IBStream *) override { return kResultOk; }         // the same object already has it
    int32 PLUGIN_API getParameterCount() override { return PARAMS+CONTROLLERS; }
    tresult PLUGIN_API getParameterInfo(int32 index, Vst::ParameterInfo &info) override;
    tresult PLUGIN_API getParamStringByValue(Vst::ParamID id, Vst::ParamValue v, Vst::String128 s) override;
    tresult PLUGIN_API getParamValueByString(Vst::ParamID id, Vst::TChar *s, Vst::ParamValue &v) override;
    Vst::ParamValue PLUGIN_API normalizedParamToPlain(Vst::ParamID id, Vst::ParamValue v) override;
    Vst::ParamValue PLUGIN_API plainParamToNormalized(Vst::ParamID id, Vst::ParamValue v) override;
    Vst::ParamValue PLUGIN_API getParamNormalized(Vst::ParamID id) override { return id < PARAMS ? shown[id].load() : is_cc(id) ? moved[id-CC_PARAM].load() : 0; }
    tresult PLUGIN_API setParamNormalized(Vst::ParamID id, Vst::ParamValue v) override;
    tresult PLUGIN_API setComponentHandler(Vst::IComponentHandler *h) override;
    IPlugView *PLUGIN_API createView(FIDString name) override;
    // IMidiMapping
    tresult PLUGIN_API getMidiControllerAssignment(int32 bus, int16 channel, Vst::CtrlNumber cc, Vst::ParamID &id) override;

    Plugin();
private:
    // VST3 hosts give a plugin MIDI controllers only as parameters, so there is one for each. They aren't for automation
    static const int CC_PARAM = 1000;
    static bool is_cc(Vst::ParamID id) { return id >= CC_PARAM && id < CC_PARAM+CONTROLLERS; }
    std::atomic<double> moved[CONTROLLERS] = {};
    ~Plugin() { if (handler) handler->release(); }
    std::atomic<uint32> refs{1};
    std::atomic<double> shown[PARAMS];                   // what the host and the panel see; synth.param is what sounds
    Vst::IComponentHandler *handler = nullptr;
    double rate = 48000;
    Vst::SpeakerArrangement arrangement = Vst::SpeakerArr::kStereo;
};

IPlugView *makeEditor(Plugin *p);
