/* SPDX-License-Identifier: MIT
 * Apex - the view program on the unit: QtArbiter starts it, it opens a see-through Qt window over the whole screen, answers the HMI, tells
 * qml/main.qml where to draw and how things stand, and has the core (core/, GPL 2) draw CarPlay's picture over that.
 *
 * Adapted from our Dash's host/host.cpp, which is adapted from apps/stopwatch-tile/host/host.cpp of AYastrebov's sensus-slint (MIT, commit
 * 4fe9b8f). Of that file: what the HMI expects was learnt from sls13n's sensus-sdk and sensus-capture and from aaayd's SensusDoom; the code is
 * written anew. No Volvo files and no Qt headers are needed to build it.
 *
 * The window's thread also passes on each picture of CarPlay, so nothing here waits, and nothing is done a hundred times a second. */
#include "qt51.h"
#include "carplay_core.h"
#include "glue.h"
enum { SCREEN_W = 768, SCREEN_H = 1024, HOLE_X = 44, HOLE_Y = 420, HOLE_R = 30 };      /* the hole: as in main.qml */

void operator delete(void *) noexcept {}                 /* Qt objects here live as long as the process */
void operator delete(void *, unsigned int) noexcept {}

static wchar_t g_dir[260], g_base[260], g_data[300];      /* "\HDD3\Qt\0x000000AA\app\", the folder above it, and its data\ */
#include "guard.h"
static const core_app app = { g_data, 0 };                /* the logs stay in data\out: Logs to USB takes them */
static QString text(const wchar_t *s) { return QString::fromWCharArray((const ushort_t *)s, (int)ihu_wcslen(s)); }

/* ---- IVIExtension.dll, the app's side of the HMI. Loaded while running: where it is missing, the log says so. ---- */
static struct {
  void (*construct)(void *);
  void (*will_done)(const void *, int);
  void (*did_done)(const void *, int);
  void (*full_screen)(const void *);
  void (*describe)(void *, void *name, void *spoken, void *icon, int slider, unsigned, unsigned, unsigned, int);
} ivi;
class SystemUi { public: Layout layout() const; };       /* only to get a method call that returns a struct */
typedef Layout (SystemUi::*LayoutFn)() const;
static LayoutFn ivi_layout;
static void *sysui;

static bool load_ivi()
{
  HANDLE dll = LoadLibraryW(L"IVIExtension.dll");
  if (!dll) { LOG("[host] IVIExtension.dll: error %u", GetLastError()); return false; }
  void *layout = 0;
  const struct { void **to; const wchar_t *name; } want[] = {
    { (void **)&ivi.construct, L"??0QIVIBuiltInSystemUI@@QAA@XZ" },
    { &layout, L"?getWidgetAttribute@QIVIBuiltInSystemUI@@QBA?AUSystemUI_LayoutInfo@@XZ" },
    { (void **)&ivi.will_done, L"?reportWillSetWidgetStateCompleted@QIVIBuiltInSystemUI@@QBAXW4PausingResult@1@@Z" },
    { (void **)&ivi.did_done, L"?reportDidSetWidgetStateCompleted@QIVIBuiltInSystemUI@@QBAXW4DrawingResult@1@@Z" },
    { (void **)&ivi.full_screen, L"?requestFullScreenView@QIVIBuiltInSystemUI@@QBAXXZ" },
    { (void **)&ivi.describe, L"?registerAppDescriptions@QIVIBuiltInSystemUI@@QAAXVQString@@00W4SliderType@1@III_N@Z" },
  };
  for (unsigned i = 0; i < sizeof want / sizeof *want; i++)
    if (!(*want[i].to = GetProcAddressW(dll, want[i].name))) { LOG("[host] IVIExtension.dll has no %S", want[i].name); return false; }
  static_assert(sizeof ivi_layout == sizeof layout, "a plain method pointer");
  memcpy(&ivi_layout, &layout, sizeof layout);
  sysui = ihu_alloc(1024);                               /* the real object is far smaller */
  ivi.construct(sysui);
  return true;
}

/* The collapsed tile shows a name and picture that the app gives. The unit would draw them over the open app too, so there they are cleared.
 * The called function takes over the three strings and frees them. */
static void describe(bool collapsed)
{
  wchar_t icon[300];
  void *s[3];
  wsprintfW(icon, L"%stile_icon.png", g_dir);
  new (&s[0]) QString(text(collapsed ? L"" APP_NAME : L""));
  new (&s[1]) QString(text(L""));
  new (&s[2]) QString(text(collapsed ? icon : L""));
  ivi.describe(sysui, &s[0], &s[1], &s[2], 0, 0, 0, 0, 0);
}

/* ---- the object that gets Qt's signals ---- */

/* What moc would write for one signal, came(), and seven slots. onDraw and onSwap run on the thread that draws. */
#define NAMES "ApexShell\0came\0\0onWill\0onDid\0onSwap\0onFull\0onCommand\0onDraw\0onPicture"
#define ENTRY(i, at, n) { -1, n, 0, 10 * 16 - i * 16 + at }
static const struct { QByteArrayData d[10]; char s[sizeof NAMES]; } shell_strings = {
  { ENTRY(0, 0, 9), ENTRY(1, 10, 4), ENTRY(2, 15, 0), ENTRY(3, 16, 6), ENTRY(4, 23, 5), ENTRY(5, 29, 6), ENTRY(6, 36, 6), ENTRY(7, 43, 9), ENTRY(8, 53, 6), ENTRY(9, 60, 9) }, NAMES };
static const unsigned shell_data[] = {
  7, 0, 0, 0, 8, 14, 0, 0, 0, 0, 0, 0, 0, 1,             /* revision, class; 8 methods at 14, the first of them a signal */
  1, 0, 54, 2, 0x06,                                     /* name, arguments, where their types are, tag, public signal */
  3, 0, 55, 2, 0x0a,  4, 0, 56, 2, 0x0a,  5, 0, 57, 2, 0x0a,  6, 0, 58, 2, 0x0a,  7, 2, 59, 2, 0x0a,  8, 0, 64, 2, 0x0a,  9, 0, 65, 2, 0x0a,      /* public slots */
  43, 43, 43, 43, 43,                                    /* all return void */
  43, 2, 2, 2, 2,                                        /* onCommand takes two ints, unnamed */
  43, 43,
  0 };
static_assert(sizeof shell_data == (14 + 8 * 5 + 5 + 5 + 2 + 1) * sizeof(unsigned), "the numbers above count on this");
static void shell_metacall(QObject *o, QMetaObject::Call c, int id, void **a);
extern const QMetaObject *const object_meta __asm__("__imp_?staticMetaObject@QObject@@2UQMetaObject@@B");
static QMetaObject shell_meta = { 0, &shell_strings, shell_data, shell_metacall, 0, 0 };

static bool same(const char *a, const char *b) { while (*a && *a == *b) a++, b++; return *a == *b; }

enum { COLLAPSED = 2, TILE = 3, FULL = 4 };              /* Layout.state */

class ApexShell : public QObject {
public:
  explicit ApexShell(QQuickView *v) : QObject(0), view(v), last(), shown(false), changing(false), described(0), swaps(0), beats(0), seen(0), coming(0), height(0), size(0), settle(0), blank(0), drawn_as() {}
  const QMetaObject *metaObject() const override { return &shell_meta; }
  int qt_metacall(QMetaObject::Call c, int id, void **a) override
  {
    id = QObject::qt_metacall(c, id, a);
    if (id >= 0 && c == QMetaObject::InvokeMetaMethod) { if (id < 8) shell_metacall(this, c, id, a); id -= 8; }
    return id;
  }

  /* A change of place begins, or only a swipe: agree, and stay visible until it is known how it ends. */
  void onWill() { changing = true; described = 0; settle = SETTLE; ivi.will_done(sysui, 1 /* no capture */); }
  /* It is done. Answer at once: waiting for a new frame leaves the unit's spinner up. */
  void onDid() { changing = false; look(); ivi.did_done(sysui, 0 /* drawn */); settle = SETTLE; }
  void onFull() { LOG("[host] asking for full screen"); if (sysui) ivi.full_screen(sysui); }
  void onCommand(int what, int value)
  {
    if (what != 3) LOG("[host] the page asks: %d, %d", what, value);
    if (what == 1) carplay_resize();
    else if (what == 2) carplay_show(value);
    else if (what == 3) carplay_press();
    else if (what == 4) dim_map(value);
    else if (what == 5) dim_way(value);
    else if (what == 12) { height = value < 0 ? 0 : value; picture(); }
    else glue_command(what, value);
    tell();
  }

  /* On the decoder's thread. One signal at a time is on its way: where the window is slower than the iPhone, it draws the newest picture. */
  void came() { if (!__atomic_exchange_n(&coming, 1, __ATOMIC_SEQ_CST)) QMetaObject::activate(this, &shell_meta, 0, 0); }
  /* On the window's: draw again. The mark goes first, so that a picture which comes meanwhile gives a signal of its own. */
  void onPicture()
  {
    __atomic_store_n(&coming, 0, __ATOMIC_SEQ_CST);
    if (size && shown && seen != video_pictures) { seen = video_pictures; view->as<QQuickWindow>()->update(); }
  }
  /* On the thread that draws */
  void onDraw() { screen_draw(); }
  void onSwap() { screen_swapped(); if (!swaps++) LOG("[host] first frame"); }

  void begin()
  {
    if (sysui) look();
    else { Layout all = { 10, 56, 748, 856, 10, 56, FULL }; put(all); }
    tell();
    settle = SETTLE;
    startTimer(BEAT, Qt::CoarseTimer);
  }

protected:
  void timerEvent(QTimerEvent *) override
  {
    beats++;
    if (settle > 0) {                                    /* the unit may settle the place a little after its signal */
      settle--;
      if (settle % 6 == 0 && sysui) look();
      if (shown && !swaps && ++blank % 50 == 0) {        /* shown for two seconds, nothing drawn: show it again */
        LOG("[host] nothing drawn yet, showing the window again");
        view->as<QWindow>()->hide();
        view->as<QWindow>()->show();
        if (blank < 250) settle = SETTLE;
      }
    }
    glue_beat();
    if (size != (carplay_live == LIVE_YES && shown ? carplay_w * 4096 + carplay_h : 0)) picture();
    if (beats % 5 == 0) tell();
    if (beats % 25 == 0) guard_beat();
  }

private:
  enum { BEAT = 40, SETTLE = 6000 / BEAT };

  /* How things stand, five times a second; main.qml hears only of what is new */
  void tell()
  {
    set("car", carplay_link); set("size", carplay_size); set("live", carplay_live); set("lent", carplay_lent); set("route", carplay_route);
    set("dim", dim_state); set("dimRate", dim_rate); set("dimChip", dim_chip);
    set("show", glue_show); set("page", glue_page); set("button", glue_button); set("now", dim_shown); set("bad", dim_bad != 0);
    set("lineState", glue_line); set("laps", glue_laps);
    set("came", (int)carplay_came); set("drawn", (int)carplay_drawn); set("delay", (int)carplay_delay);
  }
  void set(const char *name, int v)
  {
    static struct { const char *name; int v; } told[32];
    unsigned i = 0;
    for (; i < 32 && told[i].name && told[i].name != name; i++) ;                                  /* mostly the very same text in memory */
    if (i < 32 && !told[i].name) for (i = 0; i < 32 && told[i].name && !same(told[i].name, name); i++) ;
    if (i < 32 && told[i].name && told[i].v == v) return;
    QObject *root = reinterpret_cast<QObject *>(view->rootObject());
    if (!root) return;
    if (i < 32) { told[i].name = name; told[i].v = v; }
    root->setProperty(name, QVariant(v));
  }

  void look()
  {
    SystemUi *ui = reinterpret_cast<SystemUi *>(sysui);
    Layout l = (ui->*ivi_layout)();
    int now = l.state == COLLAPSED ? 1 : 2;
    if (described != now) { described = now; describe(now == 1); }
    if (changing && l.state != TILE && l.state != FULL) return;
    put(l);
  }

  void put(const Layout &l)
  {
    bool visible = (l.state == TILE || l.state == FULL) && l.w > 0 && l.h > 0;
    if (memcmp(&l, &last, sizeof l)) {
      last = l;
      LOG("[host] place %d,%d %d x %d, free from %d,%d, state %u", l.x, l.y, l.w, l.h, l.free_x, l.free_y, l.state);
      if (visible) {
        int free_y = l.state == TILE && l.free_y > l.y && l.free_y < l.y + l.h - 100 ? l.free_y : l.y;
        set("safeX", l.x); set("safeY", l.y); set("safeWidth", l.w); set("safeHeight", l.h); set("freeY", free_y);
      }
      set("layoutState", (int)l.state);
    }
    if (visible != shown) {
      shown = visible;
      LOG(shown ? "[host] shown" : "[host] hidden");
      if (shown) { view->as<QWindow>()->show(); view->as<QWindow>()->requestActivate(); }
      else view->as<QWindow>()->hide();
    }
    picture();
  }

  /* CarPlay's picture: whole in full view. In the tile, and in full view while the chooser is open under it, the lower part of it that fits: there are
   * the dock and, in a map, the car. The iPhone has one size for each connection, and touches are passed on only where the picture is whole. */
  void picture()
  {
    int place = !shown ? PLACE_NONE : last.state == FULL && !height ? PLACE_FULL : PLACE_TILE, h = height && height < last.h ? height : last.h;
    bool there = carplay_place(place, last.x, last.y, last.w, h);
    size = there ? carplay_w * 4096 + carplay_h : 0;
    screen_hole(HOLE_X, HOLE_Y, place == PLACE_FULL && glue_button ? HOLE_R : 0);
    set("live", carplay_live);
    set("pictureHeight", there ? carplay_h : 0);
    int now[] = { place, last.x, last.y, last.w, h, size, glue_button, carplay_live };
    if (memcmp(now, drawn_as, sizeof now)) { memcpy(drawn_as, now, sizeof now); view->as<QQuickWindow>()->update(); }      /* called often, and mostly nothing is new */
  }

  QQuickView *view;
  Layout last;
  bool shown, changing;
  int described;                                         /* the tile's text: 0 to be given, 1 given, 2 cleared */
  unsigned swaps, beats, seen;
  int coming;                                            /* 1: the signal of a new picture is on its way */
  int height, size;                                      /* what main.qml leaves for the picture, 0: all; the picture that is on the screen, 0: none */
  int settle, blank;
  int drawn_as[8];                                       /* see picture() */
};

static ApexShell *g_shell;
static void picture_came() { g_shell->came(); }

static void shell_metacall(QObject *o, QMetaObject::Call c, int id, void **a)
{
  ApexShell *t = static_cast<ApexShell *>(o);
  if (c != QMetaObject::InvokeMetaMethod) return;
  switch (id) {
    case 0: t->came(); break;
    case 1: t->onWill(); break;
    case 2: t->onDid(); break;
    case 3: t->onSwap(); break;
    case 4: t->onFull(); break;
    case 5: t->onCommand(*(int *)a[1], *(int *)a[2]); break;
    case 6: t->onDraw(); break;
    case 7: t->onPicture(); break;
  }
}

static bool link(void *from, const char *signal, QObject *to, const char *slot, Qt::ConnectionType how = Qt::AutoConnection)
{
  /* "2" and "1" are what Qt's SIGNAL and SLOT macros put in front */
  QMetaObject::Connection c = QObject::connect(reinterpret_cast<QObject *>(from), signal, to, slot, how);
  if (!c.d) LOGE("[host] NOT connected: %s", signal);
  return c.d != 0;
}

static void on_qt_message(QtMsgType kind, const QMessageLogContext &, const QString &s) { LOG("[qt %d] %S", (int)kind, (const wchar_t *)s.utf16()); }

/* ---- start ---- */

/* QtArbiter passes the ID of this run and the package ID. Qt reads them to register the process with the unit, so they must reach it; CE leaves the
 * program's name out of the command line, and it is put back in front. */
static char *g_argv[18];
static int g_argc;
static void read_arguments()
{
  static char buf[1200];
  int o = 0;
  bool quoted = false;
  g_argv[g_argc++] = buf;
  const char *name = "apex.exe";
  while ((buf[o++] = *name++)) {}
  for (const wchar_t *c = ihu_cmdline; c && *c && g_argc < 17 && o < 1190;) {
    if (*c == ' ' || *c == '\t') { c++; continue; }
    g_argv[g_argc++] = buf + o;
    for (; *c && o < 1190 && (quoted || (*c != ' ' && *c != '\t')); c++) {
      if (*c == '"') quoted = !quoted;
      else buf[o++] = *c < 128 ? (char)*c : '?';
    }
    buf[o++] = 0;
  }
}

extern "C" int ihu_main(void)
{
  wchar_t path[320];
  int n = (int)GetModuleFileNameW(0, g_dir, 260);
  while (n > 0 && g_dir[n - 1] != L'\\') n--;
  g_dir[n] = 0;
  for (n--; n > 0 && g_dir[n - 1] != L'\\'; n--) {}
  for (int i = 0; i < n; i++) g_base[i] = g_dir[i];
  wsprintfW(path, L"%sdata", g_base);
  CreateDirectoryW(path, 0);
  wsprintfW(g_data, L"%sdata\\", g_base);
  bool held = guard_holds();                             /* before anything that could fail */
  core_start(&app);
  if (held) {
    LOGE("[guard] the last %d starts right after the unit's own ended early: staying out of the way until the unit has run for five minutes", (int)GUARD_TRIES);
    log_sync();
    return guard_wait();
  }
  LOG("[host] " APP_NAME " " APP_VERSION " in %S, arguments: %S", g_dir, ihu_cmdline ? ihu_cmdline : L"");
  read_arguments();
  carplay_start();                                       /* before Qt, which takes up to ten seconds while the unit starts: the iPhone may connect meanwhile */
  glue_start(g_data);

  qInstallMessageHandler(on_qt_message);
  new (ihu_alloc(1024)) QGuiApplication(g_argc, g_argv, 0x050100);
  QQuickView *view = new (ihu_alloc(1024)) QQuickView(0);
  view->setResizeMode(QQuickView::SizeRootObjectToView);
  view->as<QWindow>()->resize(SCREEN_W, SCREEN_H);       /* no anti-aliasing is asked for: our apps came up without it in a car, and there is less to draw */
  view->as<QQuickWindow>()->setColor(QColor(Qt::transparent));

  bool hmi = load_ivi();
  shell_meta.superdata = object_meta;
  g_shell = new (ihu_alloc(sizeof(ApexShell) + 64)) ApexShell(view);
  if (link(g_shell, "2came()", g_shell, "1onPicture()", Qt::QueuedConnection)) video_came = picture_came;      /* queued: from the decoder's thread to the window's */
  link(view, "2frameSwapped()", g_shell, "1onSwap()", Qt::DirectConnection);
  if (screen_start()) link(view, "2afterRendering()", g_shell, "1onDraw()", Qt::DirectConnection);      /* at once, on the thread that draws, with its OpenGL */
  if (hmi) {
    link(sysui, "2notifyWillSetWidgetState()", g_shell, "1onWill()");
    link(sysui, "2notifyDidSetWidgetState()", g_shell, "1onDid()");
  } else sysui = 0;
  wsprintfW(path, L"%sqml\\main.qml", g_dir);
  view->setSource(QUrl::fromLocalFile(text(path)));
  if (view->rootObject()) {
    QObject *root = reinterpret_cast<QObject *>(view->rootObject());
    root->setProperty("appVersion", QVariant(text(L"" APP_VERSION)));
    link(root, "2fullScreenAsked()", g_shell, "1onFull()");
    link(root, "2command(int,int)", g_shell, "1onCommand(int,int)");
  } else LOGE("[host] main.qml did not load");
  g_shell->begin();
  LOG("[host] running");
  int code = QGuiApplication::exec();
  glue_end();
  carplay_end();
  LOG("[host] closed, exit %d", code);
  log_sync();
  guard_clear();                                         /* the unit has closed the app, or it has closed itself: no failure */
  return code;
}
