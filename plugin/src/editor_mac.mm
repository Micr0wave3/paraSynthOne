// The VST3 plugin's window on macOS.
#include "plugin.h"
#include "panel.h"
#include "view_mac.h"
#include <algorithm>
#include <cstring>

class Editor final : public IPlugView {
    std::atomic<uint32> refs{1};
    Plugin *plugin;
    IPlugFrame *frame = nullptr;
    NSView *view = nil;
    NSSize size = panel_opening_size();
public:
    explicit Editor(Plugin *p) : plugin(p) { p->addRef(); }
    ~Editor() { removed(); if (frame) frame->release(); plugin->release(); }
    tresult PLUGIN_API queryInterface(const TUID iid, void **obj) override {
        if (memcmp(iid, FUnknown_iid, 16) && memcmp(iid, IPlugView_iid, 16)) { *obj = nullptr; return kNoInterface; }
        *obj = static_cast<IPlugView *>(this); addRef();
        return kResultOk;
    }
    uint32 PLUGIN_API addRef() override { return ++refs; }
    uint32 PLUGIN_API release() override { uint32 r = --refs; if (!r) delete this; return r; }
    tresult PLUGIN_API isPlatformTypeSupported(FIDString t) override { return t && !strcmp(t, kPlatformTypeNSView) ? kResultTrue : kResultFalse; }
    tresult PLUGIN_API onWheel(float) override { return kResultFalse; }
    tresult PLUGIN_API onKeyDown(char16, int16, int16) override { return kResultFalse; }
    tresult PLUGIN_API onKeyUp(char16, int16, int16) override { return kResultFalse; }
    tresult PLUGIN_API onFocus(TBool) override { return kResultOk; }
    tresult PLUGIN_API canResize() override { return kResultTrue; }
    tresult PLUGIN_API getSize(ViewRect *r) override { *r = ViewRect(0, 0, (int32)size.width, (int32)size.height); return kResultOk; }
    tresult PLUGIN_API setFrame(IPlugFrame *f) override { if (f) f->addRef(); if (frame) frame->release(); frame = f; return kResultOk; }
    tresult PLUGIN_API checkSizeConstraint(ViewRect *r) override {
        int w = Panel::around(r->getWidth(), r->getHeight());
        r->right = r->left+w; r->bottom = r->top+Panel::height_of(w);
        return kResultTrue;
    }
    tresult PLUGIN_API onSize(ViewRect *r) override { size = NSMakeSize(std::max<int>(r->getWidth(), 1), std::max<int>(r->getHeight(), 1)); [view setFrameSize:size]; return kResultOk; }
    tresult PLUGIN_API attached(void *parent, FIDString type) override {
        if (view || !parent || isPlatformTypeSupported(type) != kResultTrue) return kResultFalse;
        @autoreleasepool {
            plugin->addRef();
            view = make_panel_view(std::shared_ptr<Controls>(plugin, [p = plugin](Controls *) { p->release(); }), size);
            [(__bridge NSView *)parent addSubview:view];
        }
        return kResultOk;
    }
    tresult PLUGIN_API removed() override { @autoreleasepool { [view removeFromSuperview]; view = nil; } return kResultOk; }
};

IPlugView *makeEditor(Plugin *p) { return new Editor(p); }
