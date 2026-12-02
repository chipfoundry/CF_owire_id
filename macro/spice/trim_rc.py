"""Trim a Magic-extracted CF_owire_id netlist to the v1.3.2 oscillator.

Kept: nand2_1 enable, 5x clkdlybuf4s50_1 ring, dfrbp_1 divide-by-2, clkbuf_4.
Everything else is dropped; capacitance from kept nodes to dropped nodes is
moved to VGND.

Usage:
  trim_rc.py <magic.spice> <out.sp> [--rser en,d1,d2,d3,d4,r5,divq,divqn]
             [--osc-load-ff F] [--cscale S] [--extra-ff F]

  --rser         series wire R in ohms for each ring net (from the router's
                 SPEF); inserted in front of every input pin on that net.
  --osc-load-ff  lumped flop CLK-pin load added on osc_clk (83 sinks).
  --cscale       scale the extracted wire C (sensitivity runs).
  --extra-ff     extra C on each ring node.

The source netlist is from magic ``extract all`` + ``extresist`` + ``ext2spice
extresist on``. Extracted R elements are not used; the script asserts that none
touch the oscillator nets.
"""
import sys
import argparse


def spval(v):
    m = {"a": 1e-18, "f": 1e-15, "p": 1e-12, "n": 1e-9}
    return float(v[:-1]) * m[v[-1]] if v[-1] in m else float(v)


ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("out")
ap.add_argument("--extra-ff", type=float, default=0.0)
ap.add_argument("--osc-load-ff", type=float, default=0.0, help="lumped flop CLK pin load on osc_clk")
ap.add_argument("--rser", default="", help="series wire R per net, ohms: en,d1,d2,d3,d4,r5,divq,divqn")
ap.add_argument("--cscale", type=float, default=1.0, help="scale kept extracted wire C")
A = ap.parse_args()
src, out, extra_ff = A.src, A.out, A.extra_ff
RSER = dict(zip(["en", "d1", "d2", "d3", "d4", "r5", "divq", "divqn"],
                [float(x) for x in A.rser.split(",")])) if A.rser else {}

txt = open(src).read().replace("\n+ ", " ")
lines = txt.split("\n")
ports = {}
for l in lines:
    if l.startswith(".subckt "):
        t = l.split()
        ports[t[1]] = t[2:]

start = [k for k, l in enumerate(lines) if l.startswith(".subckt CF_owire_id ")][0]
end = [k for k in range(start, len(lines)) if lines[k].startswith(".ends")][0]
body = lines[start + 1:end]
pre = lines[:start]

insts = []
caps = []
for l in body:
    if l.startswith("X"):
        t = l.split()
        if t[-1] not in ports:
            # zero-size dummy device written by extresist for power-rail splits
            assert "w=0" in t and "l=0" in t, "unexpected device line: " + l[:100]
            continue
        cell = t[-1]
        pm = dict(zip(ports[cell], t[1:-1]))
        insts.append((t[0], cell, pm))
    elif l.startswith("C"):
        caps.append(l.split())


def find(prefix, **pins):
    out_ = []
    for name, cell, pm in insts:
        if not cell.startswith(prefix):
            continue
        if all(pm.get(k) == v for k, v in pins.items()):
            out_.append((name, cell, pm))
    return out_


nands = find("sky130_fd_sc_hd__nand2_1")
assert len(nands) == 1, "expected one nand2_1 (enable)"
nand = nands[0]
rb_net = nand[2]["A"]
cur = nand[2]["Y"]
ring_cells = [nand]
ring_nodes = [cur]
for _ in range(5):
    nxt = find("sky130_fd_sc_hd__clkdlybuf4s50_1", A=cur)
    assert len(nxt) == 1, "ring chain broken at " + cur
    ring_cells.append(nxt[0])
    cur = nxt[0][2]["X"]
    ring_nodes.append(cur)
assert cur == nand[2]["B"], "ring does not close back to nand B"
ring_out = cur  # r5, drives nand B and the divider CLK

divs = find("sky130_fd_sc_hd__dfrbp_1", CLK=ring_out)
assert len(divs) == 1, "expected one divider flop on the ring node"
div = divs[0]
assert div[2]["D"] == div[2]["Q_N"], "divider D must be Q_N"
rb_div = div[2]["RESET_B"]
q_net = div[2]["Q"]
clkbuf = find("sky130_fd_sc_hd__clkbuf_4", A=q_net)
assert len(clkbuf) == 1, "expected one clkbuf_4 on divider Q"
osc_net = clkbuf[0][2]["X"]
print("ring_out", ring_out, "osc", osc_net, "divQ", q_net, file=sys.stderr)
print("rb nets", rb_net, rb_div, file=sys.stderr)

keep_cells = ring_cells + [div] + clkbuf
PWR = {"VPWR", "VGND"}
sub = {rb_net: "RB", rb_div: "RB", ring_out: "RING", osc_net: "OSC", q_net: "DIVQ"}
used = set(PWR) | set(sub.keys())
for name, cell, pm in keep_cells:
    used.update(pm.values())
_rs = [l.split() for l in body if l.startswith("R")]
_bad = [r for r in _rs if (r[1] in used and r[1] not in PWR) or (r[2] in used and r[2] not in PWR)]
print("extracted R elements:", len(_rs), "touching oscillator nets:", len(_bad), file=sys.stderr)
assert not _bad, "oscillator nets have extracted R; trimmer must handle them: %s" % _bad[:3]
ring_like = set(ring_nodes) | {div[2]["Q_N"], q_net, osc_net}

need = {c for _, c, _ in keep_cells}
defs, cur_def, nm = [], None, None
for l in pre:
    if l.startswith(".subckt "):
        cur_def = [l]
        nm = l.split()[1]
    elif cur_def is not None:
        cur_def.append(l)
        if l.startswith(".ends"):
            if nm in need:
                defs.extend(cur_def)
                defs.append("")
            cur_def = None

o = ["* trimmed v1.3.2 oscillator (ring + divide-by-2 + osc buffer), C-extracted",
     *defs,
     ".subckt RINGPL VGND VPWR RB RING OSC DIVQ"]
# series-R node roles: net -> role
roles = {ring_nodes[0]: "en", ring_nodes[1]: "d1", ring_nodes[2]: "d2",
         ring_nodes[3]: "d3", ring_nodes[4]: "d4", ring_out: "r5",
         q_net: "divq", div[2]["Q_N"]: "divqn"}
# input pins of kept cells; the driver pin of each net keeps the node name
INPUT_PINS = {"nand2_1": {"A", "B"}, "clkdlybuf4s50_1": {"A"}, "dfrbp_1": {"CLK", "D", "RESET_B"}, "clkbuf_4": {"A"}}
rlines = []
for name, cell, pm in keep_cells:
    # keep every pin, renaming mapped nets
    order = ports[cell]
    ctype = cell.replace("sky130_fd_sc_hd__", "")
    conn = []
    for p in order:
        n = pm[p]
        nn = sub.get(n, n)
        if RSER and n in roles and p in INPUT_PINS.get(ctype, ()) and not (ctype == "dfrbp_1" and p == "D" and False):
            role = roles[n]
            sink = "%s_%s_%s" % (nn.replace("/", "_"), name.replace("/", "_"), p)
            rlines.append("Rw_%s %s %s %g" % (sink, nn, sink, RSER[role]))
            nn = sink
        conn.append(nn)
    o.append("%s %s %s" % (name, " ".join(conn), cell))
o.extend(rlines)
if A.osc_load_ff:
    o.append("Cosc_load OSC VGND %gf" % A.osc_load_ff)

nk = nd = 0
for t in caps:
    name, a, b, val = t[0], t[1], t[2], t[3]
    if A.cscale != 1.0:
        _f = spval(val)
        val = "%g" % (_f * A.cscale)
    ka, kb = a in used, b in used
    ra, rb = sub.get(a, a), sub.get(b, b)
    if ka and kb:
        if ra == rb:
            continue
        o.append("%s %s %s %s" % (name, ra, rb, val)); nk += 1
    elif ka and not kb and a not in PWR:
        o.append("%s %s VGND %s" % (name, ra, val)); nk += 1
    elif kb and not ka and b not in PWR:
        o.append("%s %s VGND %s" % (name, rb, val)); nk += 1
    else:
        nd += 1
if extra_ff:
    for n in sorted(set(ring_nodes + [div[2]["Q_N"], q_net, osc_net])):
        o.append("Cextra_%s %s VGND %gf" % (sub.get(n, n).replace("/", "_"), sub.get(n, n), extra_ff))
o.append(".ends RINGPL")
o.append("")
open(out, "w").write("\n".join(o))
print("caps kept", nk, "dropped", nd, file=sys.stderr)
