"""Write a copy of the board for the full-size paper drawing (carrier_1to1.pdf).

    python3 make_1to1.py carrier.kicad_pcb copy.kicad_pcb

The copy is the same board on a US Letter sheet, with two check lines drawn
beside it on a layer that is not manufactured: one 50 mm long, one 2 inches.
The board file's own sheet is A4, and a print dialog shrinks an A4 page to fit
Letter paper (to about 94 %) unless it is told not to; even a Letter page is
shrunk a little by "fit to page". The check lines are what says whether a
print is really full size. The copy is only for drawing: nothing is made
from it.
"""
import sys

import pcbnew

src, dst = sys.argv[1], sys.argv[2]
board = pcbnew.LoadBoard(src)
LAYER = pcbnew.Cmts_User
mm = pcbnew.FromMM
edges = board.GetBoardEdgesBoundingBox()
cx = pcbnew.ToMM(edges.GetCenter().x)
bottom = pcbnew.ToMM(edges.GetBottom())


def line(x1, y1, x2, y2, width=0.15):
    g = pcbnew.PCB_SHAPE(board)
    g.SetShape(pcbnew.SHAPE_T_SEGMENT)
    g.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    g.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
    g.SetLayer(LAYER)
    g.SetWidth(mm(width))
    board.Add(g)


def text(s, x, y, size=2.0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    t.SetLayer(LAYER)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(size * 0.15))
    t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
    board.Add(t)


def ruler(y, length, every, label):
    x1, x2 = cx - length / 2, cx + length / 2
    line(x1, y, x2, y)
    n = round(length / every)
    for k in range(n + 1):
        x = x1 + k * every
        tall = 3.0 if k in (0, n) else 1.5
        line(x, y - tall, x, y)
    text(label, cx, y + 3.0)


ruler(bottom + 14.0, 50.0, 10.0, "This line is 50 mm long, end tick to end tick.")
ruler(bottom + 28.0, 50.8, 25.4, "This one is 2 inches.")
text("Measure one before trusting the drawing. If it is short, print again at 100 % (Actual size), not Fit to page.",
     cx, bottom + 38.0, 1.6)
board.Save(dst)

saved = open(dst).read()
if saved.count('(paper "A4")') != 1:
    sys.exit("make_1to1.py: the board's sheet is not the A4 it was when this was written; look at its (paper ...) line")
open(dst, "w").write(saved.replace('(paper "A4")', '(paper "USLetter")'))
