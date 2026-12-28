// The panel on macOS: an NSView drawn with Core Graphics from the pictures in art/, which are in the bundle's Resources.
#include "view_mac.h"
#include "panel.h"
#include <algorithm>
#include <cmath>

// Objective-C class names are shared by everything in the host, so each format has its own: PANEL_VIEW comes from build.py
@interface PANEL_VIEW : NSView
- (instancetype)initWithControls:(std::shared_ptr<Controls>)c size:(NSSize)s;
@end

struct Image {
    CGImageRef ref = nullptr;
    ~Image() { CGImageRelease(ref); }
    void take(CGImageRef r) { CGImageRelease(ref); ref = r; }
    explicit operator bool() const { return ref; }
};

static CGColorSpaceRef colours() { static CGColorSpaceRef c = CGColorSpaceCreateWithName(kCGColorSpaceSRGB); return c; }
enum { ARGB = (uint32_t)kCGImageAlphaPremultipliedFirst | (uint32_t)kCGBitmapByteOrder32Little };

static CGImageRef load(NSString *name) {
    NSURL *u = [[NSBundle bundleForClass:[PANEL_VIEW class]] URLForResource:name withExtension:@"png"];
    CGDataProviderRef d = u ? CGDataProviderCreateWithURL((__bridge CFURLRef)u) : nullptr;
    CGImageRef i = d ? CGImageCreateWithPNGDataProvider(d, nullptr, true, kCGRenderingIntentDefault) : nullptr;
    CGDataProviderRelease(d);
    return i;
}

static CGImageRef scaled(CGImageRef from, int w, int h) {
    CGContextRef c = CGBitmapContextCreate(nullptr, w, h, 8, 0, colours(), ARGB);
    CGContextSetInterpolationQuality(c, kCGInterpolationHigh);
    CGContextDrawImage(c, CGRectMake(0, 0, w, h), from);
    CGImageRef i = CGBitmapContextCreateImage(c);
    CGContextRelease(c);
    return i;
}

static void put(CGContextRef g, CGImageRef i, CGRect r) {                                          // upright in a view whose y goes down
    CGContextSaveGState(g);
    CGContextTranslateCTM(g, r.origin.x, r.origin.y+r.size.height); CGContextScaleCTM(g, 1, -1);
    CGContextDrawImage(g, CGRectMake(0, 0, r.size.width, r.size.height), i);
    CGContextRestoreGState(g);
}

class MacPanel final : public Panel {
    std::shared_ptr<Controls> owner;
    __weak NSView *view;
    Image panel, parts, back, cut[PICTURES], glass;
    int made_for = 0; double pixels = 0;                 // width and pixels per point the pictures were scaled for
    CGContextRef on = nullptr;

public:
    MacPanel(std::shared_ptr<Controls> c, NSView *v) : Panel(*c), owner(c), view(v) { panel.take(load(@"panel")); parts.take(load(@"parts")); }

    void paint(CGContextRef g, NSRect dirty, double scale) {
        if (!panel || !parts) return;
        if (made_for != width || pixels != scale) prepare(scale);
        CGContextSetInterpolationQuality(g, kCGInterpolationNone);
        put(g, back.ref, CGRectMake(0, 0, width, height));
        on = g;
        draw({(int)floor(NSMinX(dirty)), (int)floor(NSMinY(dirty)), (int)ceil(NSMaxX(dirty)), (int)ceil(NSMaxY(dirty))});
        on = nullptr;
    }

private:
    void prepare(double scale) {
        made_for = width; pixels = scale;
        back.take(scaled(panel.ref, (int)lround(width*scale), (int)lround(height*scale)));
        for (int i = 0; i < PICTURES; i++) {
            const Piece &p = piece(i);
            CGImageRef own = CGImageCreateWithImageInRect(parts.ref, CGRectMake(p.x, p.y, p.w, p.h));
            cut[i].take(scaled(own, std::max(1, (int)lround(px(p.w/PER_MM)*scale)), std::max(1, (int)lround(px(p.h/PER_MM)*scale))));
            CGImageRelease(own);
        }
    }
    void redraw(const Area &a) override { [view setNeedsDisplayInRect:NSMakeRect(a.left, a.top, a.right-a.left, a.bottom-a.top)]; }
    void capture(bool) override {}                       // macOS does this by itself
    void picture(int i, float x, float y) override {
        double w = CGImageGetWidth(cut[i].ref), h = CGImageGetHeight(cut[i].ref);                  // on whole pixels, so nothing blurs
        put(on, cut[i].ref, CGRectMake(round(x*pixels-w/2)/pixels, round(y*pixels-h/2)/pixels, w/pixels, h/pixels));
    }
    void needle(float x0, float y0, float x1, float y1, float w) override {
        CGContextSetRGBStrokeColor(on, 24/255., 24/255., 26/255., 1);
        CGContextSetLineWidth(on, w); CGContextSetLineCap(on, kCGLineCapRound);
        CGContextMoveToPoint(on, x0, y0); CGContextAddLineToPoint(on, x1, y1); CGContextStrokePath(on);
    }
    void dots(const uint32_t *argb) override {
        CFDataRef d = CFDataCreate(nullptr, (const UInt8 *)argb, DOTS_W*DOTS_H*4);
        CGDataProviderRef p = CGDataProviderCreateWithCFData(d);
        glass.take(CGImageCreate(DOTS_W, DOTS_H, 8, 32, DOTS_W*4, colours(), (CGBitmapInfo)ARGB, p, nullptr, true, kCGRenderingIntentDefault));
        CGDataProviderRelease(p); CFRelease(d);
    }
    void display(float x, float y, float w, float h) override {
        CGContextSetInterpolationQuality(on, kCGInterpolationHigh);
        if (glass) put(on, glass.ref, CGRectMake(x, y, w, h));
        CGContextSetInterpolationQuality(on, kCGInterpolationNone);
    }
};

@implementation PANEL_VIEW {
    std::unique_ptr<MacPanel> _panel;
    NSTimer *_timer;
}
- (instancetype)initWithControls:(std::shared_ptr<Controls>)c size:(NSSize)s {
    if ((self = [super initWithFrame:NSMakeRect(0, 0, s.width, s.height)])) { _panel = std::make_unique<MacPanel>(c, self); [self fit]; }
    return self;
}
- (void)dealloc { [self stop]; }
- (void)stop { if (_timer) { [_timer invalidate]; _timer = nil; _panel->close(); } }
- (void)viewDidMoveToWindow {
    [super viewDidMoveToWindow];
    if (!self.window) { [self stop]; return; }
    if (_timer) return;
    _panel->open();
    __weak PANEL_VIEW *me = self;
    _timer = [NSTimer timerWithTimeInterval:.03 repeats:YES block:^(NSTimer *) { if (PANEL_VIEW *v = me) if (v->_timer) v->_panel->tick(); }];
    [NSRunLoop.mainRunLoop addTimer:_timer forMode:NSRunLoopCommonModes];                          // also while a menu is open or the mouse is held
}
- (void)fit {                                            // the panel keeps its shape, whatever the host makes of the view
    int w = (int)lround(self.bounds.size.width), h = (int)lround(self.bounds.size.height);
    if (abs(Panel::height_of(w)-h) > 1) w = std::min(w, (int)(h*PANEL_W/PANEL_H));
    _panel->width = std::max(w, 1); _panel->height = std::max(Panel::height_of(w), 1);
    self.needsDisplay = YES;
}
- (void)setFrameSize:(NSSize)s { [super setFrameSize:s]; if (_panel) [self fit]; }
- (void)viewDidChangeBackingProperties { [super viewDidChangeBackingProperties]; self.needsDisplay = YES; }
- (BOOL)isFlipped { return YES; }
- (BOOL)isOpaque { return YES; }
- (BOOL)acceptsFirstMouse:(NSEvent *)e { return YES; }
- (BOOL)mouseDownCanMoveWindow { return NO; }
- (void)drawRect:(NSRect)dirty {
    [NSColor.blackColor setFill]; NSRectFill(dirty);
    _panel->paint(NSGraphicsContext.currentContext.CGContext, dirty, self.window ? self.window.backingScaleFactor : 1);
}
// ---- hands
static bool shifted(NSEvent *e) { return e.modifierFlags & NSEventModifierFlagShift; }
- (NSPoint)at:(NSEvent *)e { NSPoint p = [self convertPoint:e.locationInWindow fromView:nil]; return NSMakePoint(floor(p.x), floor(p.y)); }
- (void)mouseDown:(NSEvent *)e {
    NSPoint p = [self at:e];
    if (e.modifierFlags & NSEventModifierFlagControl) _panel->latch(p.x, p.y);                     // the Mac's other right click
    else _panel->press(p.x, p.y, e.clickCount > 1 && e.clickCount%2 == 0, shifted(e));
}
- (void)mouseDragged:(NSEvent *)e { NSPoint p = [self at:e]; _panel->drag(p.x, p.y, shifted(e)); }
- (void)mouseUp:(NSEvent *)e { _panel->drop(); }
- (void)rightMouseDown:(NSEvent *)e { NSPoint p = [self at:e]; _panel->latch(p.x, p.y); }
- (void)rightMouseUp:(NSEvent *)e {}
- (void)scrollWheel:(NSEvent *)e {
    if (e.momentumPhase != NSEventPhaseNone) return;     // a flick on the trackpad doesn't run on
    double d = e.scrollingDeltaY ? e.scrollingDeltaY : e.scrollingDeltaX;                          // SHIFT turns a wheel sideways
    if (!d) return;
    if (e.directionInvertedFromDevice) d = -d;           // up is more, whichever way the user scrolls
    d = e.hasPreciseScrollingDeltas ? d*6 : 120*(d > 0 ? std::max(1., round(d)) : std::min(-1., round(d)));
    NSPoint p = [self at:e];
    _panel->roll(p.x, p.y, (int)lround(d), shifted(e));
}
@end

NSSize panel_opening_size() {
    NSSize s = NSScreen.mainScreen ? NSScreen.mainScreen.visibleFrame.size : NSMakeSize(1440, 900);
    int w = Panel::fit(std::min(1205., s.width*.75), s.height*.75);
    return NSMakeSize(w, Panel::height_of(w));
}
NSView *make_panel_view(std::shared_ptr<Controls> c, NSSize size) { return [[PANEL_VIEW alloc] initWithControls:c size:size]; }
