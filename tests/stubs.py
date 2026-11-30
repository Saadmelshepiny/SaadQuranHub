# -*- coding: utf-8 -*-
"""Minimal stand-ins for enigma2 so plugin.py imports and its screens can be built in tests."""
import sys
import types
import time


class Dummy(object):
    def __init__(self, *a, **k):
        self._a = a
        self.log = []

    def __call__(self, *a, **k):
        return Dummy()

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return Dummy()

    def __iter__(self):
        return iter([])

    def __bool__(self):
        return True

    def __int__(self):
        return 0

    def __or__(self, o):
        return 0

    __ror__ = __or__


class Inst(object):
    def __init__(self):
        self.log = []

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)

        def f(*a):
            self.log.append((n,) + a)
            return 0
        return f


class Comp(object):
    def __init__(self, *a, **k):
        self.text = a[0] if a and isinstance(a[0], str) else u""
        self.visible = True
        self.instance = Inst()
        self.list = a[0] if a and isinstance(a[0], list) else []
        self.index = 0
        self.l = Dummy()

    def setText(self, t):
        self.text = t

    def getText(self):
        return self.text

    def hide(self):
        self.visible = False

    def show(self):
        self.visible = True

    def setList(self, l):
        self.list = l

    def moveToIndex(self, i):
        self.index = i

    def getSelectionIndex(self):
        return self.index

    def getCurrent(self):
        return self.list[self.index] if self.list else None

    def setValue(self, v):
        self.value = v


class Screen(dict):
    def __init__(self, session, *a):
        dict.__init__(self)
        self.session = session
        self.onLayoutFinish = []
        self.onClose = []
        self.onShown = []
        self.onHide = []
        self.onExecBegin = []
        self.closed = None

    def close(self, *a):
        self.closed = a
        for f in self.onClose:
            f()

    def layout(self):
        for f in self.onLayoutFinish:
            f()

    def setTitle(self, t):
        pass

    def show(self):
        pass

    def hide(self):
        pass


class eTimer(object):
    all = []

    def __init__(self):
        self.callback = []
        self.running = False
        self.timeout = self
        eTimer.all.append(self)

    def connect(self, f):
        self.callback.append(f)
        return f

    def start(self, ms, once=False):
        self.running = True
        self.once = once

    def stop(self):
        self.running = False

    def isActive(self):
        return self.running

    def fire(self):
        if self.once:
            self.running = False
        for f in list(self.callback):
            f()


class Session(object):
    def __init__(self):
        self.opened = []
        self.nav = Dummy()
        self.screen = Dummy()

    def open(self, cls, *a, **k):
        self.opened.append((cls, a, k))
        return Dummy()

    def openWithCallback(self, cb, cls, *a, **k):
        self.opened.append((cls, a, k, cb))
        return Dummy()


class Mod(types.ModuleType):
    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return Dummy


def install():
    names = ["enigma", "skin", "Components", "Components.ActionMap", "Components.Label", "Components.MenuList",
             "Components.MultiContent", "Components.ProgressBar", "Components.Pixmap", "Components.config",
             "Components.ServiceEventTracker", "Components.Sources", "Components.Sources.StaticText",
             "Components.Harddisk", "Components.Console", "Components.PluginComponent", "Components.SystemInfo",
             "Screens", "Screens.Screen", "Screens.VirtualKeyBoard", "Screens.ChoiceBox", "Screens.MessageBox",
             "Screens.Standby", "Screens.InfoBar", "Screens.Console", "Screens.InputBox",
             "Tools", "Tools.Directories", "Tools.LoadPixmap", "Tools.BoundFunction", "Tools.Notifications",
             "Plugins", "Plugins.Plugin", "Navigation", "ServiceReference", "RecordTimer", "timer", "NavigationInstance"]
    for n in names:
        m = Mod(n)
        m.__path__ = []
        sys.modules[n] = m
    E = sys.modules["enigma"]
    E.eTimer = eTimer
    class _Sz(object):
        def width(self): return 1920
        def height(self): return 1080
    class _Desk(object):
        def size(self): return _Sz()
    E.getDesktop = lambda i: _Desk()
    E.eSize = lambda *a: a
    E.ePoint = lambda *a: a
    E.gFont = lambda *a: a
    E.addFont = lambda *a: None
    E.RT_HALIGN_LEFT, E.RT_HALIGN_RIGHT, E.RT_HALIGN_CENTER, E.RT_VALIGN_CENTER, E.RT_WRAP = 0, 1, 2, 4, 8
    E.eListboxPythonMultiContent = Dummy
    sys.modules["skin"].parseColor = lambda c: c
    sys.modules["Screens.Screen"].Screen = Screen
    for m, cls in (("Components.Label", "Label"), ("Components.MenuList", "MenuList"), ("Components.Pixmap", "Pixmap"),
                   ("Components.ProgressBar", "ProgressBar")):
        setattr(sys.modules[m], cls, Comp)
    sys.modules["Components.ActionMap"].ActionMap = lambda ctx, acts, prio=0: {"ctx": ctx, "acts": acts}
    sys.modules["Components.MultiContent"].MultiContentEntryText = lambda **k: dict(k, text=k.get("text"))
    sys.modules["Components.MultiContent"].MultiContentEntryPixmapAlphaBlend = lambda **k: dict(k, pix=True)
    sys.modules["Screens.MessageBox"].MessageBox = type("MessageBox", (), {"TYPE_INFO": 1, "TYPE_YESNO": 0, "TYPE_ERROR": 3})
    sys.modules["Screens.ChoiceBox"].ChoiceBox = type("ChoiceBox", (), {})
