"""Joins both exported boards, at their spacing, with the four spacers: hardware/step/parasynth_boards.step.
Frame: control-board mm, x right, y towards the rear is positive (0 at the rear edge), z = 0 at the control board's front face.
Needs CadQuery, like gen_models.py; it works on the CAD kernel directly to keep part names, colours and shared shapes."""
import os
import cadquery as cq
from OCP.gp import gp_Trsf, gp_Vec
from OCP.IFSelect import IFSelect_RetDone
from OCP.Interface import Interface_Static
from OCP.Quantity import Quantity_Color, Quantity_TOC_sRGB
from OCP.STEPCAFControl import STEPCAFControl_Reader, STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.TopLoc import TopLoc_Location
from OCP.XCAFDoc import XCAFDoc_ColorSurf, XCAFDoc_DocumentTool
from paths import HW

STEP = os.path.join(HW, "step")
PCB_T = 1.6
GAP = 8.5+2.54                           # as in check_fit.py
MAIN_AT = (58.5, 17.0)                   # placement_control.MAIN_AT
SPACERS = [(MAIN_AT[0]+x, MAIN_AT[1]+y) for x in (4, 96) for y in (4, 96)]
FILES = {"control": (0, 0, 0), "main": (MAIN_AT[0], -MAIN_AT[1], -PCB_T-GAP)}        # where each board's front face goes


def board_top(shape):
    """Height of the bare board's front face in its own file: the widest body is the board."""
    size = lambda s: s.BoundingBox().xlen*s.BoundingBox().ylen
    return max(shape.Solids(), key=size).BoundingBox().zmax


def load(name):
    """The board as one plain shape, in the joined frame (for the case's fit check)."""
    s = cq.Compound.makeCompound(cq.importers.importStep(os.path.join(STEP, f"parasynth_{name}.step")).vals())
    x, y, z = FILES[name]
    return s.moved(cq.Location((x, y, z-board_top(s))))


def spacer(x, y):
    return cq.Workplane("XY").polygon(6, 5.5/0.866).circle(1.5).extrude(GAP).translate((x, -y, -PCB_T-GAP)).val()


def main():
    doc = TDocStd_Document(TCollection_ExtendedString("XDE"))
    shapes, colors = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main()), XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    roots = []
    for name in FILES:
        r = STEPCAFControl_Reader(); r.SetNameMode(True); r.SetColorMode(True)
        assert r.ReadFile(os.path.join(STEP, f"parasynth_{name}.step")) == IFSelect_RetDone and r.Transfer(doc)
        free = TDF_LabelSequence(); shapes.GetFreeShapes(free)
        roots.append(free.Value(free.Length()))
        TDataStd_Name.Set_s(roots[-1], TCollection_ExtendedString(name+" board"))
    top = shapes.NewShape(); TDataStd_Name.Set_s(top, TCollection_ExtendedString("paraSynth One boards"))
    for name, label in zip(FILES, roots):
        x, y, z = FILES[name]
        t = gp_Trsf(); t.SetTranslation(gp_Vec(x, y, z-board_top(cq.Shape.cast(shapes.GetShape_s(label)))))
        shapes.AddComponent(top, label, TopLoc_Location(t))
    for i, at in enumerate(SPACERS):
        l = shapes.AddShape(spacer(*at).wrapped, False); TDataStd_Name.Set_s(l, TCollection_ExtendedString(f"spacer {i+1}"))
        colors.SetColor(l, Quantity_Color(.8, .7, .35, Quantity_TOC_sRGB), XCAFDoc_ColorSurf)
        shapes.AddComponent(top, l, TopLoc_Location())
    shapes.UpdateAssemblies()
    w = STEPCAFControl_Writer(); w.SetNameMode(True); w.SetColorMode(True)
    Interface_Static.SetIVal_s("write.surfacecurve.mode", 0)
    out = os.path.join(STEP, "parasynth_boards.step")
    assert w.Transfer(top, STEPControl_AsIs) and w.Write(out) == IFSelect_RetDone
    s = cq.Shape.cast(shapes.GetShape_s(top)); b = s.BoundingBox()
    print(f"joined boards: {len(s.Solids())} bodies, x {b.xmin:.1f}..{b.xmax:.1f}, y {b.ymin:.1f}..{b.ymax:.1f}, z {b.zmin:.2f}..{b.zmax:.2f}; {os.path.getsize(out)/1e6:.1f} MB")


if __name__ == "__main__":
    main()
