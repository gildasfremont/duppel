// Injected into the tests' WebKit, on a Mac: its windows are transparent, and clicks pass through them.
// With no window asked for, WebKit opens one anyway, placed far off screen; when the displays change, macOS can bring it back
// into view (happened on 31 December 2026). Screenshots don't change: they come from WebKit, not from the screen.
#import <AppKit/AppKit.h>
#import <objc/runtime.h>

static IMP avant;

static void ordonner(NSWindow *w, SEL s, NSWindowOrderingMode m, NSInteger a) {
    w.alphaValue = 0;
    w.ignoresMouseEvents = YES;
    ((void (*)(id, SEL, NSWindowOrderingMode, NSInteger))avant)(w, s, m, a);
}

__attribute__((constructor)) static void poser(void) {
    avant = method_setImplementation(class_getInstanceMethod(NSWindow.class, @selector(orderWindow:relativeTo:)), (IMP)ordonner);
}
