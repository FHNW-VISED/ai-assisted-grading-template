"""Draws the logo and the pixel-art figures used in the README.

    uv run --with pillow python docs/img/make_images.py

Each figure is drawn on a small grid and scaled up 2x without smoothing. Text uses a 5x7 pixel
font with lowercase letters; icons are drawn at double size so they stay chunky.
Colours: FHNW yellow, near-black, white and two light greys.
"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).parent
SCALE = 2
W = 450

K = (20, 20, 20)        # near-black
Y = (253, 231, 14)      # FHNW yellow
WH = (255, 255, 255)
G = (237, 241, 242)     # light grey
B = (199, 213, 216)     # grey-blue
D = (105, 105, 105)     # mid grey for secondary text

# ---------------------------------------------------------------- pixel font
# Capitals, digits and punctuation: 7 rows. Lowercase: 9 rows (2 for descenders).
_UPPER = """
A .XXX. X...X X...X XXXXX X...X X...X X...X
B XXXX. X...X X...X XXXX. X...X X...X XXXX.
C .XXX. X...X X.... X.... X.... X...X .XXX.
D XXXX. X...X X...X X...X X...X X...X XXXX.
E XXXXX X.... X.... XXXX. X.... X.... XXXXX
F XXXXX X.... X.... XXXX. X.... X.... X....
G .XXX. X...X X.... X.XXX X...X X...X .XXXX
H X...X X...X X...X XXXXX X...X X...X X...X
I XXX .X. .X. .X. .X. .X. XXX
J ..XXX ...X. ...X. ...X. ...X. X..X. .XX..
K X...X X..X. X.X.. XX... X.X.. X..X. X...X
L X.... X.... X.... X.... X.... X.... XXXXX
M X...X XX.XX X.X.X X.X.X X...X X...X X...X
N X...X X...X XX..X X.X.X X..XX X...X X...X
O .XXX. X...X X...X X...X X...X X...X .XXX.
P XXXX. X...X X...X XXXX. X.... X.... X....
Q .XXX. X...X X...X X...X X.X.X X..X. .XX.X
R XXXX. X...X X...X XXXX. X.X.. X..X. X...X
S .XXXX X.... X.... .XXX. ....X ....X XXXX.
T XXXXX ..X.. ..X.. ..X.. ..X.. ..X.. ..X..
U X...X X...X X...X X...X X...X X...X .XXX.
V X...X X...X X...X X...X X...X .X.X. ..X..
W X...X X...X X...X X.X.X X.X.X X.X.X .X.X.
X X...X X...X .X.X. ..X.. .X.X. X...X X...X
Y X...X X...X .X.X. ..X.. ..X.. ..X.. ..X..
Z XXXXX ....X ...X. ..X.. .X... X.... XXXXX
0 .XXX. X...X X..XX X.X.X XX..X X...X .XXX.
1 .X. XX. .X. .X. .X. .X. XXX
2 .XXX. X...X ....X ...X. ..X.. .X... XXXXX
3 XXXX. ....X ....X .XXX. ....X ....X XXXX.
4 ...X. ..XX. .X.X. X..X. XXXXX ...X. ...X.
5 XXXXX X.... XXXX. ....X ....X X...X .XXX.
6 ..XX. .X... X.... XXXX. X...X X...X .XXX.
7 XXXXX ....X ...X. ..X.. .X... .X... .X...
8 .XXX. X...X X...X .XXX. X...X X...X .XXX.
9 .XXX. X...X X...X .XXXX ....X ...X. .XX..
. . . . . . . X
, .. .. .. .. .. .X X.
: . X . . . X .
/ ...X ...X ..X. ..X. .X.. .X.. X...
- .... .... .... XXXX .... .... ....
? .XXX. X...X ....X ...X. ..X.. ..... ..X..
! X X X X X . X
+ ..... ..X.. ..X.. XXXXX ..X.. ..X.. .....
( .X X. X. X. X. X. .X
) X. .X .X .X .X .X X.
_ ..... ..... ..... ..... ..... ..... XXXXX
' X X . . . . .
> X... .X.. ..X. ...X ..X. .X.. X...
= .... .... XXXX .... XXXX .... ....
& .XX.. X..X. X.X.. .X... X.X.X X..X. .XX.X
"""
_LOWER = """
a ..... ..... .XXX. ....X .XXXX X...X .XXXX ..... .....
b X.... X.... XXXX. X...X X...X X...X XXXX. ..... .....
c .... .... .XXX X... X... X... .XXX .... ....
d ....X ....X .XXXX X...X X...X X...X .XXXX ..... .....
e ..... ..... .XXX. X...X XXXXX X.... .XXX. ..... .....
f ..XX .X.. XXXX .X.. .X.. .X.. .X.. .... ....
g ..... ..... .XXXX X...X X...X X...X .XXXX ....X .XXX.
h X.... X.... XXXX. X...X X...X X...X X...X ..... .....
i X . X X X X X . .
j ..X ... ..X ..X ..X ..X ..X ..X XX.
k X... X... X..X X.X. XX.. X.X. X..X .... ....
l X. X. X. X. X. X. .X .. ..
m ..... ..... XX.X. X.X.X X.X.X X.X.X X.X.X ..... .....
n .... .... XXX. X..X X..X X..X X..X .... ....
o ..... ..... .XXX. X...X X...X X...X .XXX. ..... .....
p .... .... XXX. X..X X..X X..X XXX. X... X...
q .... .... .XXX X..X X..X X..X .XXX ...X ...X
r .... .... X.XX XX.. X... X... X... .... ....
s .... .... .XXX X... .XX. ...X XXX. .... ....
t .X.. .X.. XXX. .X.. .X.. .X.. ..XX .... ....
u .... .... X..X X..X X..X X..X .XXX .... ....
v ..... ..... X...X X...X X...X .X.X. ..X.. ..... .....
w ..... ..... X...X X...X X.X.X X.X.X .X.X. ..... .....
x ..... ..... X...X .X.X. ..X.. .X.X. X...X ..... .....
y .... .... X..X X..X X..X X..X .XXX ...X .XX.
z .... .... XXXX ...X ..X. .X.. XXXX .... ....
"""
FONT = {}
for block in (_UPPER, _LOWER):
    for row in block.strip().splitlines():
        ch, *rows = row.split(" ")
        FONT[ch] = rows
LINE = 12  # line height in grid pixels


def text_width(s, k=1):
    w = 0
    for ch in s:
        w += 3 if ch == " " else len(FONT[ch][0]) + 1
    return max(w - 1, 0) * k


class Canvas:
    def __init__(self, h, bg=WH, w=W):
        self.img = Image.new("RGB", (w, h), bg)
        self.d = ImageDraw.Draw(self.img)
        self.w, self.h = w, h

    def px(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.img.putpixel((x, y), c)

    def block(self, x, y, k, c):
        for a in range(k):
            for b in range(k):
                self.px(x + a, y + b, c)

    def rect(self, x, y, w, h, fill=None, line=K):
        self.d.rectangle([x, y, x + w - 1, y + h - 1], fill=fill, outline=line)

    def hline(self, x0, x1, y, c=K, dash=False):
        for x in range(min(x0, x1), max(x0, x1) + 1):
            if not dash or (x // 2) % 2 == 0:
                self.px(x, y, c)

    def vline(self, x, y0, y1, c=K, dash=False):
        for y in range(min(y0, y1), max(y0, y1) + 1):
            if not dash or (y // 2) % 2 == 0:
                self.px(x, y, c)

    def text(self, x, y, s, c=K, k=1, bold=False):
        for ch in s:
            if ch == " ":
                x += 3 * k
                continue
            rows = FONT[ch]
            for j, r in enumerate(rows):
                for i, v in enumerate(r):
                    if v == "X":
                        self.block(x + i * k, y + j * k, k, c)
                        if bold:
                            self.block(x + i * k + 1, y + j * k, k, c)
            x += (len(rows[0]) + 1) * k + (1 if bold else 0)
        return x

    def ctext(self, cx, y, s, c=K):
        self.text(cx - text_width(s) // 2, y, s, c)

    def lines(self, x, y, rows, c=K):
        for i, s in enumerate(rows):
            col = c
            if isinstance(s, tuple):
                s, col = s
            self.text(x, y + i * LINE, s, col)

    def arrow_r(self, x0, x1, y, c=K):
        self.hline(x0, x1 - 1, y, c)
        for k in range(4):
            self.vline(x1 - k, y - k, y + k, c)

    def arrow_d(self, x, y0, y1, c=K):
        self.vline(x, y0, y1 - 1, c)
        for k in range(4):
            self.hline(x - k, x + k, y1 - k, c)

    def sprite(self, x, y, art, k=2):
        for j, r in enumerate(art.strip("\n").splitlines()):
            for i, v in enumerate(r):
                if v in PAL:
                    self.block(x + i * k, y + j * k, k, PAL[v])

    def title(self, s):
        self.rect(0, 0, self.w, 22, fill=Y, line=Y)
        self.text(12, 7, s)

    def rule(self, y):
        self.hline(12, self.w - 13, y, B)

    def save(self, name, border=True):
        if border:
            self.rect(0, 0, self.w, self.h, line=K)
        self.img.resize((self.w * SCALE, self.h * SCALE), Image.NEAREST).save(OUT / name, optimize=True)


PAL = {"K": K, "Y": Y, "W": WH, "G": G, "B": B, "D": D}

# ---------------------------------------------------------------- sprites (drawn at 2x)
AGENT = """
.......KK.......
......KYYK......
.......KK.......
..KKKKKKKKKKKK..
..KWWWWWWWWWWK..
.KKWWKKWWKKWWKK.
.KKWWKKWWKKWWKK.
..KWWWWWWWWWWK..
..KWWWKKKKWWWK..
..KWWWWWWWWWWK..
..KKKKKKKKKKKK..
.....KKKKKK.....
...KKYYYYYYKK...
..KYYYYYYYYYYK..
..KYYYKKKKYYYK..
..KKKKKKKKKKKK..
"""

PROF = """
.....KKKKKK.....
....KDDDDDDK....
...KDDDDDDDDK...
...KDWWWWWWDK...
...KKKKWWKKKK...
...KWKKWWKKWK...
...KWWWWWWWWK...
....KWWKKWWK....
.....KWWWWK.....
......KKKK......
...KKKKYYKKKK...
..KKKKKYYKKKKK..
..KKKKKYYKKKKK..
..KKKKKYYKKKKK..
..KKKKKKKKKKKK..
"""

LOCK = """
...KKKK...
..K....K..
..K....K..
.KKKKKKKK.
.KYYYYYYK.
.KYYKKYYK.
.KYYKKYYK.
.KYYYYYYK.
.KKKKKKKK.
"""

LAPTOP = """
..KKKKKKKKKKKK..
..KGGGGGGGGGGK..
..KGGGGGGGGGGK..
..KGGGGGGGGGGK..
..KKKKKKKKKKKK..
.KDDDDDDDDDDDDK.
KKKKKKKKKKKKKKKK
"""

DRIVE = """
KKKKKKKKKKKKKKKK
KGGGGGGGGGGGYYGK
KGGGGGGGGGGGGGGK
KKKKKKKKKKKKKKKK
KGGGGGGGGGGGYYGK
KGGGGGGGGGGGGGGK
KKKKKKKKKKKKKKKK
"""

GIT = """
.KK....KK.
KYYK..KYYK
.KK....KK.
..K....K..
..K...K...
..K.KK....
..KK......
.KK.......
KYYK......
.KK.......
"""

CLOUD = """
.....KKKKK..........
....KWWWWWKKKKK.....
..KKWWWWWWWWWWWK....
.KWWWWWWWWWWWWWWKK..
KWWWWWWWWWWWWWWWWWK.
KWWWWWWWWWWWWWWWWWWK
.KKKKKKKKKKKKKKKKKK.
"""


# ---------------------------------------------------------------- drawn shapes
def page(c, x, y, w=30, h=36, accent=False):
    c.rect(x, y, w, h, fill=WH)
    f = 7
    for k in range(f):
        c.hline(x + w - f + k, x + w - 1, y + k, WH)
        c.px(x + w - f + k, y + k, K)
    c.vline(x + w - f, y, y + f - 1)
    c.hline(x + w - f, x + w - 1, y + f - 1)
    c.rect(x + 4, y + 4, 10, 2, fill=K)
    for i in range(5):
        ly = y + 12 + i * 5
        c.rect(x + 4, ly, w - 8 - (i % 2) * 6, 2, fill=(Y if accent and i == 2 else B),
               line=(Y if accent and i == 2 else B))


def notebook(c, x, y, w=30, h=36):
    c.rect(x, y, w, h, fill=WH)
    c.rect(x, y, w, 7, fill=K)
    for i, lw in enumerate([18, 13, 20]):
        c.rect(x + 4, y + 11 + i * 4, lw, 2, fill=B, line=B)
    c.rect(x + 4, y + 24, w - 8, 9, fill=G, line=B)
    for k in range(7):
        c.rect(x + 6 + 3 * k, y + 30 - k, 2, 2, fill=K, line=K)


def workbook(c, x, y, cols=4, rows=5, cw=10, rh=7):
    w, h = cols * cw + 1, rows * rh + 1
    c.rect(x, y, w, h, fill=WH)
    c.rect(x, y, w, rh + 1, fill=Y)
    for i in range(1, cols):
        c.vline(x + i * cw, y, y + h - 1)
    for j in range(1, rows):
        c.hline(x, x + w - 1, y + j * rh)
    return w, h


def folder(c, x, y, label, note=None):
    c.rect(x, y + 2, 11, 8, fill=WH)
    c.rect(x, y, 5, 3, fill=WH)
    end = c.text(x + 16, y + 1, label)
    if note:
        c.text(end + 6, y + 1, note, D)


def bubble(c, x, y, s, fill):
    w = text_width(s) + 12
    c.rect(x, y, w, 17, fill=fill)
    c.text(x + 6, y + 5, s)


# ---------------------------------------------------------------- 1. what is an LLM-wiki
def fig_llm_wiki():
    c = Canvas(196)
    c.title("What is an LLM-wiki?")
    pos = {"Philosophy": (34, 36), "Criteria": (34, 104), "Assignment": (124, 36),
           "Calibration": (124, 104)}
    c.hline(65, 123, 54, D, dash=True)
    c.hline(65, 123, 122, D, dash=True)
    c.vline(49, 87, 103, D, dash=True)
    c.vline(139, 87, 103, D, dash=True)
    for name, (x, y) in pos.items():
        page(c, x, y, accent=(name == "Calibration"))
        c.ctext(x + 15, y + 40, name)
    c.arrow_r(184, 210, 86)
    c.sprite(216, 70, AGENT)
    c.ctext(232, 106, "Agent")
    c.lines(276, 44, ["Your rubric, written as", "plain text pages that", "link to each other."])
    c.lines(276, 92, ["The agent reads them", "the way a new teaching", "assistant would."])
    c.rule(164)
    c.text(14, 174, "No training and no database: edit a page and the next grade follows it.", D)
    c.save("llm-wiki.png")


# ---------------------------------------------------------------- 2. how one grade is made
def fig_grade():
    c = Canvas(204)
    c.title("How one grade is made")
    page(c, 18, 36)
    c.lines(54, 44, ["Your rubric", ("wiki pages", D)])
    notebook(c, 18, 104)
    c.lines(54, 112, ["Student work", ("notebook or text", D)])
    c.hline(128, 140, 54)
    c.hline(128, 140, 122)
    c.vline(140, 54, 122)
    c.arrow_r(140, 156, 88)
    c.sprite(160, 72, AGENT)
    c.ctext(176, 108, "Agent")
    c.arrow_r(198, 216, 88)
    # score card
    c.rect(220, 58, 100, 64, fill=WH)
    c.rect(220, 58, 100, 16, fill=K)
    c.text(226, 63, "Score 2", Y)
    for i, lw in enumerate([86, 74, 82, 56]):
        c.rect(226, 80 + i * 6, lw, 2, fill=B, line=B)
    c.text(226, 108, "Feedback", D)
    c.ctext(270, 128, "for each item")
    c.ctext(270, 140, "you grade", D)
    c.arrow_r(324, 344, 88)
    w, _ = workbook(c, 350, 70)
    c.ctext(350 + w // 2, 116, "Your workbook")
    c.ctext(350 + w // 2, 128, "final grade", D)
    c.rule(160)
    c.lines(14, 168, [("An item is whatever you grade: a task, a criterion, an exam question.", D),
                      ("You check every score. Your workbook computes the grade.", D)])
    c.save("one-grade.png")


# ---------------------------------------------------------------- 3. the rubric gate
def fig_talk():
    c = Canvas(250)
    c.title("The rubric changes only when you say so")
    chat = [(PROF, "Why a 2 and not a 3 for demo-b?", Y),
            (AGENT, "There is no check that the cleaning worked.", G),
            (PROF, "Methods with no reason given should stay below a 3.", Y),
            (AGENT, "Here is the change I would make to the rubric:", G)]
    for i, (who, line, fill) in enumerate(chat):
        y = 32 + i * 24
        c.sprite(14, y - 4, who, k=1)
        bubble(c, 38, y - 4, line, fill)
    # proposal
    c.rect(38, 134, 206, 44, fill=WH)
    c.text(44, 139, "Proposal for a rubric page", D)
    c.rect(44, 154, 194, 18, fill=G, line=G)
    c.text(48, 159, "+ No reason given: stays below 3")
    # gate
    c.arrow_r(248, 268, 156)
    c.rect(272, 134, 164, 44, fill=K)
    c.text(282, 139, "You decide", Y)
    c.rect(282, 154, 68, 18, fill=Y, line=Y)
    c.ctext(316, 159, "Approve")
    c.rect(358, 154, 68, 18, fill=WH, line=WH)
    c.ctext(392, 159, "Reject")
    c.arrow_d(316, 179, 192)
    c.arrow_d(392, 179, 192)
    c.ctext(316, 196, "Rubric updated")
    c.ctext(316, 208, "on a git branch", D)
    c.ctext(392, 196, "Nothing")
    c.ctext(392, 208, "changes", D)
    c.rule(224)
    c.text(14, 232, "A discussion never changes a stored grade.", D)
    c.save("rubric-gate.png")


# ---------------------------------------------------------------- 4. where things live
def fig_where():
    c = Canvas(282)
    c.title("Where everything lives")
    # template
    c.rect(14, 34, 232, 30, fill=K)
    c.text(130 - text_width("This template") // 2, 39, "This template", Y)
    c.ctext(130, 51, "public", WH)
    c.text(206 - text_width("engine updates"), 78, "engine updates")
    # private repo
    c.rect(14, 96, 232, 152, fill=G)
    c.sprite(20, 101, GIT, k=1)
    c.text(36, 103, "Your private repo")
    c.rect(22, 118, 216, 56, fill=WH)
    c.text(28, 123, "Engine", D)
    folder(c, 28, 136, "grading/", "code")
    folder(c, 28, 148, "skills, PLAYBOOK.md")
    folder(c, 28, 160, "docs/")
    c.rect(22, 180, 216, 60, fill=WH)
    c.text(28, 185, "Your course", D)
    folder(c, 28, 198, "config.json")
    folder(c, 28, 210, "wiki/", "your rubric")
    folder(c, 28, 222, "templates/", "your workbooks")
    for dx in (0, 1):
        c.vline(218 + dx, 65, 110, Y)
    c.arrow_d(218, 106, 117)
    # student data
    c.rect(262, 34, 174, 152, fill=WH)
    c.sprite(270, 40, LOCK, k=1)
    c.text(286, 41, "Student data")
    c.text(286, 53, "not in git", D)
    folder(c, 270, 72, "submissions/")
    folder(c, 270, 86, "generated/", "grades")
    c.hline(268, 430, 104, B)
    c.text(270, 111, "You choose where:", D)
    c.sprite(270, 128, LAPTOP, k=1)
    c.text(292, 129, "this computer")
    c.sprite(270, 145, DRIVE, k=1)
    c.text(292, 146, "a university drive")
    c.sprite(273, 160, GIT, k=1)
    c.text(292, 163, "a private git repo")
    # provider
    c.rect(262, 196, 174, 52, fill=WH)
    c.sprite(270, 212, CLOUD, k=1)
    c.text(298, 204, "AI provider")
    c.lines(298, 218, [("reads the text of", D), ("each submission", D)])
    c.rule(258)
    c.text(14, 266, "Engine updates never touch your course or your student data.", D)
    c.save("where-things-live.png")


# ---------------------------------------------------------------- logo
def draw_icon(c, ox, oy):
    """40x40 mark: a graded page under a graduation cap, with a yellow check."""
    c.rect(ox + 7, oy + 13, 26, 26, fill=WH)
    for i, lw in enumerate([12, 9, 12]):
        c.hline(ox + 11, ox + 11 + lw, oy + 21 + i * 4, B)
    pts = [(18, 31), (19, 32), (20, 33), (21, 34), (22, 33), (23, 32), (24, 31), (25, 30),
           (26, 29), (27, 28), (28, 27)]
    for (x, y) in pts:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1, 2):
                c.px(ox + x + dx, oy + y + dy, K)
    for (x, y) in pts:
        c.px(ox + x, oy + y, Y)
        c.px(ox + x, oy + y + 1, Y)
    cx, cy = ox + 20, oy + 8
    for dy in range(-5, 6):
        half = 15 - abs(dy) * 3
        c.hline(cx - half, cx + half, cy + dy, K)
    c.rect(cx - 8, cy + 3, 17, 5, fill=K)
    c.hline(cx, cx + 12, cy, Y)
    c.vline(cx + 12, cy, cy + 9, Y)
    c.rect(cx + 11, cy + 9, 3, 3, fill=Y, line=Y)


def fig_logo():
    c = Canvas(40, w=40)
    draw_icon(c, 0, 0)
    c.img.resize((320, 320), Image.NEAREST).save(OUT / "icon.png", optimize=True)
    c = Canvas(64, bg=Y)
    c.rect(12, 10, 44, 44, fill=WH, line=WH)
    draw_icon(c, 14, 12)
    c.text(70, 14, "AI-assisted grading", k=2)
    c.text(70, 42, "The agent proposes. You decide.")
    c.save("logo.png", border=False)


def fig_social():
    """1280x640 repo social preview (GitHub: Settings > Social preview)."""
    icon = Canvas(40, w=40)
    draw_icon(icon, 0, 0)
    c = Canvas(160, bg=Y, w=320)
    c.rect(28, 36, 88, 88, fill=WH, line=WH)
    c.img.paste(icon.img.resize((80, 80), Image.NEAREST), (32, 40))
    c.text(134, 58, "AI-assisted", k=2)
    c.text(134, 80, "grading", k=2)
    c.text(134, 108, "The agent proposes. You decide.")
    c.img.resize((1280, 640), Image.NEAREST).save(OUT / "social-preview.png", optimize=True)


if __name__ == "__main__":
    fig_social()
    fig_logo()
    fig_llm_wiki()
    fig_grade()
    fig_talk()
    fig_where()
    print("written to", OUT)
