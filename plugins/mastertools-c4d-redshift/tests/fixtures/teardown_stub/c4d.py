"""A tiny fake of the c4d module: just enough for the teardown scripts to load a 'scene' and look up names.
Used by tests/test_teardown.py to check argument handling and the wrong-name exit without Cinema 4D."""
import os

SCENEFILTER_OBJECTS, SCENEFILTER_MATERIALS = 1, 2
Ocamera, Onull, Olight, Ttexture = 5103, 5140, 5102, 5616


class BaseObject:
    def __init__(self, name, kind=Onull, children=()):
        self.name, self.kind, self.up, self.nxt = name, kind, None, None
        self.kids = list(children)
        for i, c in enumerate(self.kids):
            c.up = self
            c.nxt = self.kids[i + 1] if i + 1 < len(self.kids) else None

    def GetName(self): return self.name
    def GetType(self): return self.kind
    def GetUp(self): return self.up
    def GetNext(self): return self.nxt
    def GetDown(self): return self.kids[0] if self.kids else None
    def GetChildren(self): return list(self.kids)


class _Doc:
    def __init__(self, root):
        self.root = root
    def GetFirstObject(self): return self.root
    def GetFps(self): return 60
    def GetActiveRenderData(self): return {}
    def GetMinTime(self): return _Time(0)
    def GetMaxTime(self): return _Time(35)


class _Time:
    def __init__(self, f): self.f = f
    def GetFrame(self, fps): return self.f


class documents:
    @staticmethod
    def LoadDocument(path, flags):
        # the 'scene': a hero null with two parts, a camera beside it
        cam = BaseObject("Camera", Ocamera)
        hero = BaseObject("LOGO-Badge", Onull, [BaseObject("Fill"), BaseObject("Fill Yellow")])
        hero.nxt = cam
        cam.up = None
        return _Doc(hero)

    @staticmethod
    def InsertBaseDocument(doc): pass

    @staticmethod
    def SetActiveDocument(doc): pass
