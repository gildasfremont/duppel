// Dessine une matière par macOS lui-même, sur le fond qu'on lui donne (matieres.py, sur un Mac). Une vraie WKWebView, avec le réglage
// privé d'Apple, dans une fenêtre posée sous le fond d'écran : elle ne se voit pas, ne prend ni le clavier ni la souris.
// Une demande par ligne, en JSON : {fond, w, h, x, y, W, H, rayon, effet, sombre, echelle, garde: [x, y, w, h]}. Une réponse par ligne : {image} ou {rate}.
// S'arrête avec celui qui l'a lancé (fin de l'entrée).
#import <AppKit/AppKit.h>
#import <WebKit/WebKit.h>
#import <dlfcn.h>
#import <objc/message.h>

// Au premier plan aux yeux de macOS, qui grise sinon les matières d'une fenêtre inactive ; et jamais ramenée dans l'écran.
@interface Fond : NSWindow @end
@implementation Fond
- (BOOL)isKeyWindow { return YES; }
- (BOOL)isMainWindow { return YES; }
- (BOOL)canBecomeKeyWindow { return NO; }
- (BOOL)canBecomeMainWindow { return NO; }
- (BOOL)_hasActiveAppearance { return YES; }
- (BOOL)_hasKeyAppearance { return YES; }
- (BOOL)_hasMainAppearance { return YES; }
- (BOOL)_hasActiveAppearanceIgnoringKeyFocus { return YES; }
- (NSRect)constrainFrameRect:(NSRect)r toScreen:(NSScreen *)s { return r; }
@end

@interface Pret : NSObject <WKNavigationDelegate> @property BOOL oui; @end
@implementation Pret
- (void)webView:(WKWebView *)w didFinishNavigation:(WKNavigation *)n { self.oui = YES; }
@end

static const int BANDE = 8;                                  // la bande témoin, sous l'image, d'une teinte connue
static const int ECART = 48;                                 // entre les deux, le fond en miroir : le verre prend un peu de ce qui l'entoure
static const int TEMOIN[3] = {200, 40, 160};
static const double PATIENCE = 10;                           // le plus long qu'une matière met à ne plus changer, en secondes
typedef CGImageRef (*Prendre)(CGRect, uint32_t, uint32_t, uint32_t);

static void tour(double s) { [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:s]]; }
static BOOL regler(id o, NSString *nom, BOOL v) {
    SEL s = NSSelectorFromString(nom);
    if (![o respondsToSelector:s]) return NO;
    ((void (*)(id, SEL, BOOL))objc_msgSend)(o, s, v);
    return YES;
}
/// La photo de la fenêtre, ramenée à sRGB et à l'échelle demandée.
static NSMutableData *points(Prendre prendre, NSWindow *f, int l, int h) {
    CGImageRef i = prendre(CGRectNull, 1 << 3, (uint32_t)f.windowNumber, 1 << 0 | 1 << 3);   // cette fenêtre seule, sans son ombre, à la définition de l'écran
    if (!i) return nil;
    NSMutableData *d = [NSMutableData dataWithLength:(NSUInteger)l * h * 4];
    CGColorSpaceRef e = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGContextRef c = CGBitmapContextCreate(d.mutableBytes, l, h, 8, l * 4, e, (CGBitmapInfo)kCGImageAlphaPremultipliedLast);
    CGContextSetInterpolationQuality(c, CGImageGetWidth(i) == (size_t)l ? kCGInterpolationNone : kCGInterpolationHigh);
    CGContextDrawImage(c, CGRectMake(0, 0, l, h), i);
    CGContextRelease(c); CGColorSpaceRelease(e); CGImageRelease(i);
    return d;
}

static NSString *DESSINER = @"document.documentElement.innerHTML = '<head><style>*{margin:0}body{overflow:hidden;background:#fff}</style></head><body></body>';"
    "const pose = (s, dans) => { const e = document.createElement('div'); e.style.cssText = 'position:absolute;' + s; dans.append(e); return e; }, im = new Image();"
    "im.src = 'data:image/png;base64,' + fond; await im.decode(); im.style.cssText = `position:absolute;left:0;top:0;width:${w}px;height:${h}px`; document.body.append(im);"
    "const sous = im.cloneNode(); sous.style.top = h + 'px'; sous.style.transform = 'scaleY(-1)'; document.body.append(sous);"
    "const m = pose(`left:${x}px;top:${y}px;width:${W}px;height:${H}px;border-radius:${rayon}`, document.body); for (const [k, v] of effet) m.style.setProperty(k, v);"
    "pose(`left:0;top:${h + ecart}px;width:${w}px;height:${bande + h}px;background:rgb(${temoin});z-index:9`, document.body);"
    "await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))); return effet.every(([k]) => m.style.getPropertyValue(k));";

int main(void) { @autoreleasepool {
    NSApplication *app = NSApplication.sharedApplication;
    app.activationPolicy = NSApplicationActivationPolicyAccessory;
    Prendre prendre = (Prendre)dlsym(RTLD_DEFAULT, "CGWindowListCreateImage");
    NSScreen *ecran = nil;
    for (NSScreen *s in NSScreen.screens) if (!ecran || s.backingScaleFactor > ecran.backingScaleFactor) ecran = s;
    WKWebView *vue = [[WKWebView alloc] initWithFrame:NSMakeRect(0, 0, 100, 100)];
    NSString *manque = !prendre ? @"macOS ne laisse plus photographier une fenêtre ainsi" : !ecran ? @"aucun écran" : nil;
    if (!regler(vue, @"_setUseSystemAppearance:", YES)) manque = @"ce macOS n'a plus le réglage des matières";
    regler(vue, @"_setWindowOcclusionDetectionEnabled:", NO);    // sinon WebKit endort une page qu'on ne voit pas
    Fond *f = [[Fond alloc] initWithContentRect:vue.frame styleMask:NSWindowStyleMaskBorderless backing:NSBackingStoreBuffered defer:NO];
    f.level = CGWindowLevelForKey(kCGDesktopWindowLevelKey) - 1;
    f.colorSpace = NSColorSpace.sRGBColorSpace;
    f.ignoresMouseEvents = YES; f.releasedWhenClosed = NO; f.hasShadow = NO; f.animationBehavior = NSWindowAnimationBehaviorNone;
    f.collectionBehavior = NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorStationary | NSWindowCollectionBehaviorIgnoresCycle;
    f.contentView = vue;
    Pret *pret = [Pret new]; vue.navigationDelegate = pret;
    [vue loadHTMLString:@"<!doctype html>" baseURL:nil];
    for (NSDate *t = NSDate.date; !pret.oui && -t.timeIntervalSinceNow < 10;) tour(0.01);
    if (!pret.oui) manque = @"WebKit n'a pas démarré";

    char *ligne = NULL; size_t place = 0; ssize_t n;
    while ((n = getline(&ligne, &place, stdin)) > 0) @autoreleasepool {
        NSMutableDictionary *q = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:ligne length:n] options:NSJSONReadingMutableContainers error:nil];
        __block NSString *rate = manque ?: !q ? @"demande illisible" : CGDisplayIsAsleep(CGMainDisplayID()) ? @"l'écran est en veille" : nil;
        int w = [q[@"w"] intValue], h = [q[@"h"] intValue], L = 0, H = 0, bas = 0;
        double e = [q[@"echelle"] doubleValue]; L = (int)lround(w * e); H = (int)lround((h + ECART + BANDE) * e); bas = (int)lround((h + ECART) * e);
        NSMutableData *image = nil;
        if (!rate) {
            f.appearance = [NSAppearance appearanceNamed:[q[@"sombre"] boolValue] ? NSAppearanceNameDarkAqua : NSAppearanceNameAqua];
            [f setFrame:NSMakeRect(ecran.frame.origin.x, ecran.frame.origin.y, w, h + ECART + BANDE) display:YES];
            [f orderFrontRegardless];
            q[@"bande"] = @(BANDE); q[@"ecart"] = @(ECART); q[@"temoin"] = [NSString stringWithFormat:@"%d %d %d", TEMOIN[0], TEMOIN[1], TEMOIN[2]];
            __block BOOL dit = NO;
            [vue callAsyncJavaScript:DESSINER arguments:q inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:^(id r, NSError *x) {
                dit = YES; if (x) rate = [NSString stringWithFormat:@"WebKit : %@", x.localizedDescription]; else if (![r boolValue]) rate = @"ce macOS ne connaît pas cette matière";
            }];
            NSDate *t = NSDate.date;
            while (!dit && -t.timeIntervalSinceNow < PATIENCE) tour(0.005);
            if (!dit) rate = @"la page ne se dessine pas";
            // Prise quand la bande témoin est à sa teinte, et que trois photos de suite sont les mêmes : le verre met un moment à s'adapter.
            NSMutableData *avant = nil; int pareilles = 0; BOOL vue_ = NO;
            for (t = NSDate.date; !rate && !image && -t.timeIntervalSinceNow < PATIENCE; tour(0.04)) {
                NSMutableData *d = points(prendre, f, L, H);
                const uint8_t *o = d.bytes; vue_ = d != nil;
                for (int k = 0; vue_ && k < 3; k++) for (int x = 0; x < L; x += MAX(1, L / 7)) vue_ = vue_ && abs(o[((bas + H) / 2 * L + x) * 4 + k] - TEMOIN[k]) <= 40;   // l'ombre du verre y tombe
                pareilles = vue_ && [d isEqualToData:avant] ? pareilles + 1 : 0;
                avant = d;
                if (pareilles == 2) image = d;
            }
            if (!rate && !image) rate = vue_ ? @"la matière ne se stabilise pas" : @"la fenêtre ne se photographie pas (écran éteint ou verrouillé, ou enregistrement de l'écran refusé à ce programme)";
        }
        NSDictionary *r = @{@"rate": rate ?: @""};
        if (image) {
            NSArray *g = q[@"garde"];
            int gx = (int)lround([g[0] intValue] * e), gy = (int)lround([g[1] intValue] * e), gw = (int)lround([g[2] intValue] * e), gh = (int)lround([g[3] intValue] * e);
            uint8_t *o = (uint8_t *)image.mutableBytes + (gy * L + gx) * 4;
            NSBitmapImageRep *b = [[NSBitmapImageRep alloc] initWithBitmapDataPlanes:&o pixelsWide:gw pixelsHigh:gh bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO
                                                                     colorSpaceName:NSDeviceRGBColorSpace bytesPerRow:L * 4 bitsPerPixel:32];
            b = [b bitmapImageRepByRetaggingWithColorSpace:NSColorSpace.sRGBColorSpace];
            r = @{@"image": [[b representationUsingType:NSBitmapImageFileTypePNG properties:@{}] base64EncodedStringWithOptions:0]};
        }
        NSMutableData *s = [[NSJSONSerialization dataWithJSONObject:r options:0 error:nil] mutableCopy];
        [s appendBytes:"\n" length:1];
        fwrite(s.bytes, 1, s.length, stdout); fflush(stdout);
        [f orderOut:nil];
    }
    return 0;
} }
