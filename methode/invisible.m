// Glissé dans le WebKit des essais, sur un Mac : ses fenêtres sont transparentes, et les clics passent au travers.
// Sans fenêtre demandée, WebKit en ouvre quand même une, posée loin de l'écran ; quand les écrans changent, macOS peut la ramener
// à la vue (arrivé le 31 décembre 2026). Les images ne changent pas : elles viennent de WebKit, pas de l'écran.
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
