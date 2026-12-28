// The panel as an NSView, for both Mac formats. It holds on to the plugin behind it for as long as it lives.
#pragma once
#import <Cocoa/Cocoa.h>
#include <memory>
#include "controls.h"

NSSize panel_opening_size();                             // half the pictures' size, and at most three quarters of the screen
NSView *make_panel_view(std::shared_ptr<Controls> c, NSSize size);
