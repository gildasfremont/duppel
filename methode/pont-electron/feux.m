// Les feux d'une fenêtre d'Electron, mesurés sur la vraie fenêtre de macOS : Electron ne dit pas où ils sont. Un module de Node,
// compilé une fois par poste par `index.js` ; il ne connaît de Node que les quelques fonctions de N-API qu'il appelle, résolues à son
// chargement par Electron.
//
//     feux(w.getNativeWindowHandle())   [gauche, haut, droite, bas] depuis le coin haut gauche de l'interface, ou null
#import <AppKit/AppKit.h>

typedef struct napi_env__ *napi_env;
typedef struct napi_value__ *napi_value;
typedef struct napi_callback_info__ *napi_callback_info;
typedef napi_value (*napi_callback)(napi_env, napi_callback_info);
extern int napi_get_cb_info(napi_env, napi_callback_info, size_t *, napi_value *, napi_value *, void **);
extern int napi_get_buffer_info(napi_env, napi_value, void **, size_t *);
extern int napi_get_null(napi_env, napi_value *);
extern int napi_create_int64(napi_env, int64_t, napi_value *);
extern int napi_create_array_with_length(napi_env, size_t, napi_value *);
extern int napi_set_element(napi_env, napi_value, uint32_t, napi_value);
extern int napi_create_function(napi_env, const char *, size_t, napi_callback, void *, napi_value *);
extern int napi_set_named_property(napi_env, napi_value, const char *, napi_value);

static napi_value feux(napi_env env, napi_callback_info info) {
  size_t n = 1;
  napi_value a[1], r;
  void *d = NULL;
  size_t l = 0;
  napi_get_null(env, &r);
  if (napi_get_cb_info(env, info, &n, a, NULL, NULL) || n < 1 || napi_get_buffer_info(env, a[0], &d, &l) || l < sizeof(void *)) return r;
  // Ce que donne Electron sur macOS : la vue de la fenêtre.
  NSWindow *w = ((__bridge NSView *)*(void **)d).window;
  if (!w) return r;
  CGFloat t = w.contentView.bounds.size.height, g = CGFLOAT_MAX, b = CGFLOAT_MAX, dr = -CGFLOAT_MAX, h = -CGFLOAT_MAX;
  for (NSNumber *x in @[@(NSWindowCloseButton), @(NSWindowMiniaturizeButton), @(NSWindowZoomButton)]) {
    NSButton *f = [w standardWindowButton:x.integerValue];
    if (!f) continue;
    NSRect c = [f convertRect:f.bounds toView:nil];
    g = MIN(g, c.origin.x), b = MIN(b, c.origin.y), dr = MAX(dr, NSMaxX(c)), h = MAX(h, NSMaxY(c));
  }
  if (g == CGFLOAT_MAX) return r;
  int64_t v[4] = {(int64_t)floor(g), (int64_t)floor(t - h), (int64_t)ceil(dr), (int64_t)ceil(t - b)};
  napi_create_array_with_length(env, 4, &r);
  for (uint32_t i = 0; i < 4; i++) {
    napi_value e;
    napi_create_int64(env, v[i], &e);
    napi_set_element(env, r, i, e);
  }
  return r;
}

napi_value napi_register_module_v1(napi_env env, napi_value exports) {
  napi_value f;
  napi_create_function(env, "feux", SIZE_MAX, feux, NULL, &f);
  napi_set_named_property(env, exports, "feux", f);
  return exports;
}
