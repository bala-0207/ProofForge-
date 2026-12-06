"""Fill the Innodata idea-submission template with ProofForge content. Keeps the template's slides, art and headings."""
from pptx import Presentation
from pptx.util import Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from lxml import etree

ORANGE, BLUE, INK, MUTED = "D9731F", "2D6FB6", "1B1F24", "5A6470"
CARD, ORANGE_T, BLUE_T, LINE = "F3F5F8", "FCEBDD", "E4EDF8", "D5DBE2"
BODY = "Arial"

prs = Presentation("template.pptx")
S = list(prs.slides)
rgb = RGBColor.from_string


def drop_after(shape, keep_paras=1, keep_runs=None):
    """Keep the template heading (first paragraph / first runs), remove the old body text."""
    ps = shape.text_frame.paragraphs
    for p in ps[keep_paras:]:
        p._p.getparent().remove(p._p)
    if keep_runs is not None:
        for r in ps[0].runs[keep_runs:]:
            r._r.getparent().remove(r._r)


def heading(shape, text=None):
    shape.left, shape.top, shape.width, shape.height = Pt(25), Pt(52), Pt(670), Pt(30)
    shape.text_frame.paragraphs[0].space_before = Pt(0)
    if text is not None:
        runs = shape.text_frame.paragraphs[0].runs
        runs[0].text = text
        for r in runs[1:]:
            r._r.getparent().remove(r._r)


def text(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP, align=PP_ALIGN.LEFT):
    """paras: list of paragraphs; a paragraph is a list of (text, size, bold, color) runs."""
    tb = slide.shapes.add_textbox(Pt(x), Pt(y), Pt(w), Pt(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    for i, runs in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(4)
        for t, size, bold, color in runs:
            r = p.add_run()
            r.text = t
            r.font.name, r.font.size, r.font.bold, r.font.color.rgb = BODY, Pt(size), bold, rgb(color)
    return tb


def box(slide, x, y, w, h, fill=CARD, line=None, radius=0.08, label=None, size=11, bold=False, color=INK, align=PP_ALIGN.CENTER):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Pt(x), Pt(y), Pt(w), Pt(h))
    s.adjustments[0] = radius
    s.fill.solid(); s.fill.fore_color.rgb = rgb(fill)
    if line:
        s.line.color.rgb = rgb(line); s.line.width = Pt(1)
    else:
        s.line.fill.background()
    s.shadow.inherit = False
    tf = s.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Pt(6); tf.margin_top = tf.margin_bottom = Pt(3)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    if label is not None:
        lines = label if isinstance(label, list) else [[(label, size, bold, color)]]
        for i, runs in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            for t, sz, b, c in runs:
                r = p.add_run(); r.text = t
                r.font.name, r.font.size, r.font.bold, r.font.color.rgb = BODY, Pt(sz), b, rgb(c)
    return s


def arrow(slide, x1, y1, x2, y2, color=MUTED):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Pt(x1), Pt(y1), Pt(x2), Pt(y2))
    c.line.color.rgb = rgb(color); c.line.width = Pt(1.25)
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd")); tail.set("type", "triangle"); tail.set("w", "med"); tail.set("len", "med")
    return c


def dot(slide, x, y, d=9, color=ORANGE):
    s = slide.shapes.add_shape(MSO_SHAPE.OVAL, Pt(x), Pt(y), Pt(d), Pt(d))
    s.fill.solid(); s.fill.fore_color.rgb = rgb(color); s.line.fill.background(); s.shadow.inherit = False


def shape(slide, sid):
    return next(s for s in slide.shapes if s.shape_id == sid)


# ---- 1 Title ----------------------------------------------------------------------------------
s = S[0]
for sid, value in [(56, "COGNIFORCE   (project: ProofForge)"), (59, "G. Balamurughan")]:
    p = shape(s, sid).text_frame.paragraphs[0]
    r = p.add_run(); r.text = "  " + value
    r.font.name, r.font.size, r.font.bold, r.font.color.rgb = BODY, Pt(17), True, rgb(ORANGE)
ps = shape(s, 57)
ps.height = Pt(60)
p = ps.text_frame.add_paragraph()
r = p.add_run()
r.text = ("Track 1: build an automated factory that turns a real open-source repository (pallets/click) "
          "into validated Harbor feature-development tasks.")
r.font.name, r.font.size, r.font.color.rgb = BODY, Pt(13), rgb(INK)

# ---- 2 Brief ----------------------------------------------------------------------------------
s = S[1]
heading(shape(s, 65))
shape(s, 65).width = Pt(670)
el = shape(s, 67)._element; el.getparent().remove(el)
text(s, 25, 92, 670, 120, [
    [("ProofForge", 20, True, ORANGE), (" is an automated factory that turns a real open-source repository into coding tasks, and proves every task is valid.", 15, True, INK)],
    [("It starts from pallets/click 8.5.1 at a pinned commit. Eleven AI agents propose new features, write a precise spec, "
      "then write the solution and the hidden tests independently. A candidate ships as a Harbor 0.25 task only after it "
      "passes a 10-check gauntlet, including Harbor nop = 0.0 and oracle = 1.0.", 13, False, MUTED)],
])
for i, (n, lab) in enumerate([("11", "AI agents, each with one job"), ("10", "automated checks, G0 to G9"), ("2,434", "click tests guard every task")]):
    x = 25 + i * 230
    box(s, x, 262, 210, 108, fill=CARD, label=[[(n, 34, True, ORANGE)], [(lab, 12, False, INK)]])

# ---- 3 Opportunity ----------------------------------------------------------------------------
s = S[2]
h = shape(s, 73); drop_after(h); heading(h, "Opportunity")
cols = [
    ("How is it different?", "Benchmarks are usually written by hand and rarely proven valid. ProofForge generates the tasks and proves each one: "
     "the tests are written blind from the spec, and a second AI from another model family must solve the task too."),
    ("How does it solve the problem?", "Every attempt runs in Docker. On a failure an adjudicator decides whether the code or the tests are wrong, "
     "and the repair builds on the last attempt. Only tasks that score nop 0.0 and oracle 1.0, kill mutants and stay stable ship."),
    ("USP", "Proof, not promises. Each task ships with its evidence: logs, mutation results and novelty verdicts. "
     "Every model answer is cached, so judges can replay the whole run with no API keys."),
]
for i, (t, body) in enumerate(cols):
    x = 25 + i * 228
    box(s, x, 92, 212, 250, fill=CARD)
    dot(s, x + 14, 108, 12, ORANGE if i != 1 else BLUE)
    text(s, x + 34, 104, 168, 40, [[(t, 14, True, INK)]])
    text(s, x + 14, 150, 186, 186, [[(body, 13, False, INK)]])

# ---- 4 Features -------------------------------------------------------------------------------
s = S[3]
h = shape(s, 80); drop_after(h); heading(h)
feats = [
    ("11 specialised AI agents", "Feature scout, spec writer, implementer, test author, adjudicator, novelty judge, second implementer and more."),
    ("Blind test author", "Writes the hidden tests from instruction.md only. It never sees the solution code."),
    ("Self-repairing build loop", "Failures in Docker go back with the traceback. Each repair builds on the previous attempt."),
    ("10-check gauntlet", "Baseline, Harbor nop and oracle, mutation, flakiness, novelty, second AI, spec lint, scope, variation."),
    ("Replayable by judges", "A sha256 cache stores every model answer. make demo re-runs the whole pipeline with no API keys."),
    ("Live board + proof report", "Watch the agents work in the browser. report.html shows every check's evidence."),
]
for i, (t, d) in enumerate(feats):
    x, y = 25 + (i % 3) * 228, 92 + (i // 3) * 146
    box(s, x, y, 212, 132, fill=ORANGE_T if i % 2 == 0 else BLUE_T)
    text(s, x + 14, y + 14, 184, 34, [[(t, 14, True, INK)]])
    text(s, x + 14, y + 52, 184, 74, [[(d, 12, False, INK)]])

# ---- 5 Process flow ---------------------------------------------------------------------------
s = S[4]
h = shape(s, 87); drop_after(h); heading(h, "Process flow diagram")
AG, CK, IO = (ORANGE_T, ORANGE), (BLUE_T, BLUE), (CARD, "9AA5B1")
def node(x, y, w, hh, title, sub, kind):
    return box(s, x, y, w, hh, fill=kind[0], line=kind[1], label=[[(title, 11, True, INK)], [(sub, 9.5, False, MUTED)]])
W, H = 148, 50
X = [25, 199, 373, 547]
# row 1, left to right
node(X[0], 92, W, H, "pallets/click 8.5.1", "pinned base commit", IO)
node(X[1], 92, W, H, "S0 Baseline", "2,434 tests green in Docker", CK)
node(X[2], 92, W, H, "S3 Feature scout", "proposes new features", AG)
node(X[3], 92, W, H, "S4 Spec writer", "instruction.md, R1..Rn", AG)
for a in range(3):
    arrow(s, X[a] + W, 117, X[a + 1], 117)
# row 2, right to left
node(X[3], 172, W, 40, "S5 Implementer", "sees spec + source", AG)
node(X[3], 220, W, 40, "S6 Test author", "sees spec only", AG)
arrow(s, X[3] + W / 2, 142, X[3] + W / 2, 172)
node(X[2], 186, W, H, "S7 Runner + Adjudicator", "Docker, repair loop", CK)
arrow(s, X[3], 192, X[2] + W, 205); arrow(s, X[3], 240, X[2] + W, 220)
node(X[1], 186, W, H, "S8 Packager", "Harbor 0.25 task folder", IO)
arrow(s, X[2], 211, X[1] + W, 211)
node(X[0], 186, W, H, "Gauntlet G0 to G8", "mutation, flakiness, novelty, second AI", CK)
arrow(s, X[1], 211, X[0] + W, 211)
# row 3, left to right
node(X[0], 300, W, H, "S10 Selector (G9)", "5 most different tasks", CK)
arrow(s, X[0] + W / 2, 236, X[0] + W / 2, 300)
node(X[1], 300, W, H, "Official Harbor run", "nop = 0.0, oracle = 1.0", CK)
node(X[2], 300, W, H, "dataset/", "5 validated tasks", IO)
node(X[3], 300, W, H, "evidence/ + report.html", "every check's proof", IO)
for a in range(3):
    arrow(s, X[a] + W, 325, X[a + 1], 325)
text(s, X[0] + W / 2 + 8, 252, 120, 30, [[("any failure: rejected/ with the reason", 9.5, False, "B4462F")]])
for i, (lab, kind) in enumerate([("AI agent", AG), ("Docker / Harbor check", CK), ("files", IO)]):
    x = 340 + i * 130
    box(s, x, 364, 12, 12, fill=kind[0], line=kind[1], radius=0.2)
    text(s, x + 18, 363, 112, 14, [[(lab, 10, False, MUTED)]])

# ---- 6 Wireframe ------------------------------------------------------------------------------
s = S[5]
h = shape(s, 94); drop_after(h, keep_runs=1); heading(h, "Screens of the solution: the live agent board")
pic = s.shapes.add_picture("board.jpg", Pt(25), Pt(92), width=Pt(440))
pic.line.color.rgb = rgb(LINE); pic.line.width = Pt(0.75)
text(s, 480, 92, 215, 290, [
    [("Real screenshot, real run", 13, True, INK)], [("(code name in the UI: TaskForge)", 10.5, False, MUTED)],
    [("Each agent is a station on the line. It glows while it thinks.", 11.5, False, INK)],
    [("Glowing ingots travel on every hand-off. Red ones go back for repair.", 11.5, False, INK)],
    [("The ledger has one row per task and a hallmark for every check.", 11.5, False, INK)],
    [("Read-only: it follows pipeline.log. Add ?speed=30 to replay a finished run.", 11.5, False, INK)],
    [("Command line: taskforge run-all, board, report, doctor.", 11.5, False, MUTED)],
])

# ---- 7 Architecture ---------------------------------------------------------------------------
s = S[6]
h = shape(s, 101); drop_after(h); heading(h)
tiers = [
    ("Interface", 92, 62, [("taskforge CLI", "built with click"), ("Live agent board", "read-only, stdlib HTTP"), ("Proof report", "jinja2 HTML, summary.md")]),
    ("Core", 166, 92, [("Pipeline stages S0 to S12", "resumable via per-stage input hashes"),
                       ("LLM client", "gen, second, fallback roles; pydantic-checked JSON; sha256 cache: live, record, replay"),
                       ("Gauntlet G0 to G9", "mutation, flakiness, novelty, spec lint, scope, variation")]),
    ("Platform", 270, 108, [("AI models", "Gemini 3.5 Flash (AI Studio), Nemotron 3 Ultra (OpenRouter)"),
                                  ("Docker + Harbor 0.25", "--network none inner loop; official nop/oracle"),
                                  ("Repository", "pallets/click at cf19179, upstream main for novelty"),
                                  ("Outputs", "dataset/, evidence/, rejected/")]),
]
for name, y, hh, items in tiers:
    box(s, 25, y, 670, hh, fill=CARD, radius=0.05)
    text(s, 37, y, 80, hh, [[(name, 12, True, ORANGE)]], anchor=MSO_ANCHOR.MIDDLE)
    n = len(items); gap = 8; w = (570 - gap * (n - 1)) / n
    for i, (t, sub) in enumerate(items):
        box(s, 117 + i * (w + gap), y + 8, w, hh - 16, fill="FFFFFF", line=LINE,
            label=[[(t, 11, True, INK)], [(sub, 9.5, False, MUTED)]])

# ---- 8 Technologies ---------------------------------------------------------------------------
s = S[7]
h = shape(s, 108); drop_after(h, keep_runs=1); heading(h)
groups = [
    ("Pipeline", "Python 3.12, click (CLI), pydantic v2, jinja2, PyYAML, python-dotenv, uv", ORANGE),
    ("Evaluation", "Docker, Harbor 0.25, pytest 9, git, our own AST mutation tester, TF-IDF similarity", BLUE),
    ("AI models", "Gemini 3.5 Flash via Google AI Studio (writer). NVIDIA Nemotron 3 Ultra via OpenRouter (second implementer and backup). "
                  "One openai SDK client for OpenAI-compatible endpoints.", ORANGE),
    ("Development and demo", "Claude Code (Anthropic) to write the pipeline, never inside it. WSL2 Ubuntu. "
                             "Kokoro TTS, headless Chrome and ffmpeg for the demo video.", BLUE),
]
for i, (t, d, c) in enumerate(groups):
    x, y = 25 + (i % 2) * 342, 92 + (i // 2) * 146
    box(s, x, y, 328, 132, fill=CARD)
    dot(s, x + 14, y + 18, 12, c)
    text(s, x + 34, y + 14, 280, 22, [[(t, 14, True, INK)]])
    text(s, x + 14, y + 44, 300, 82, [[(d, 13, False, INK)]])

# ---- 9 Cost -----------------------------------------------------------------------------------
s = S[8]
h = shape(s, 115); drop_after(h, keep_runs=2); heading(h, "Estimated implementation cost")
for i, (n, lab) in enumerate([("$0", "API spend: free tiers only (AI Studio, OpenRouter :free)"),
                              ("1 laptop", "runs everything: Docker on WSL2"),
                              ("0 keys", "needed to replay: make demo uses the committed cache")]):
    box(s, 25 + i * 230, 92, 210, 112, fill=ORANGE_T if i != 1 else BLUE_T,
        label=[[(n, 30, True, ORANGE if i != 1 else BLUE)], [(lab, 11.5, False, INK)]])
rows = ["Free tiers set the pace: OpenRouter's free models allow 50 requests a day, so the budget is about 10 to 15 model calls per candidate.",
        "Re-running is free: each stage stores a hash of its inputs, so unchanged work is skipped.",
        "Quota running out is safe: the run exits with code 75 and the same command resumes it."]
for i, r in enumerate(rows):
    y = [228, 276, 312][i]
    dot(s, 29, y + 4, 9, BLUE if i == 1 else ORANGE)
    text(s, 48, y, 640, 44, [[(r, 12.5, False, INK)]])

# ---- 10 Deliverables --------------------------------------------------------------------------
s = S[9]
h = shape(s, 122); drop_after(h, keep_runs=2); heading(h, "Hackathon deliverables")
items = [
    ("dataset/", "5 Harbor 0.25 tasks: base_commit, instruction.md, solution patch, hidden tests"),
    ("Official proof", "harbor run nop = 0.0 and oracle = 1.0 for every task"),
    ("evidence/", "per-task logs, mutation results, novelty verdicts, report.html"),
    ("rejected/", "every failed candidate and the reason it failed"),
    ("TECHNICAL.md", "design, assumptions, reused tools, every model declared"),
    ("Reproducible", "Dockerfile.pipeline and make demo: full replay, no API keys"),
    ("Exact reward", "any regression scores 0, otherwise the share of feature tests that pass"),
    ("Demo video", "2-minute walkthrough with narration and subtitles"),
]
for i, (t, d) in enumerate(items):
    x, y = 25 + (i % 2) * 342, 92 + (i // 2) * 72
    box(s, x, y, 328, 62, fill=CARD)
    dot(s, x + 12, y + 14, 10, ORANGE if i % 2 == 0 else BLUE)
    text(s, x + 30, y + 9, 290, 48, [[(t, 12.5, True, INK)], [(d, 10.5, False, MUTED)]])

prs.save("ProofForge_Idea_Submission.pptx")
print("saved")
