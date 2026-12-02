#!/usr/bin/env python3
"""Make the gate-level netlist with a timed ring oscillator.

The hardened netlist contains the ring as sky130 cells: nand2_1 enable and five
clkdlybuf4s50_1 delay cells. Icarus does not run those cells correctly with SDF
back-annotation (the ring hangs or runs at the wrong period), so the gate-level
run replaces only those six cells with continuous assignments that carry the
per-edge delays from the flow's SDF. Everything else stays as cell instances:
the divide-by-2 dfrbp_1, the clkbuf_4 output buffer, and the full FSM, CRC and
pad logic.

The NAND has zero delay on its B input (the ring feedback path). The SDF says
the same (IOPATH B Y = 0), and the ring period comes from the five buffers.

Usage:
  gen_gl_ring.py <CF_owire_id.nl.v> <out.v> <corner.sdf> [--ring-period-ns P]

  Without --ring-period-ns the SDF cell delays are used as they are. With it,
  every stage delay is scaled so the ring period equals P (used to match the
  post-layout RC SPICE period, which includes wire R and C that the SDF
  omits; SDF interconnect delays are all zero).
"""
import argparse
import re
import sys

ap = argparse.ArgumentParser()
ap.add_argument("netlist")
ap.add_argument("out")
ap.add_argument("sdf")
ap.add_argument("--ring-period-ns", type=float, default=None)
A = ap.parse_args()

STAGES = ["u_ring_d1", "u_ring_d2", "u_ring_d3", "u_ring_d4", "u_ring_d5"]
ENABLE = "u_ring_en"
ALL = [ENABLE] + STAGES

# ---- delays from the SDF (IOPATH A X / A Y rise and fall) ----------------
sdf = open(A.sdf).read()
delay = {}
for n in ALL:
    m = re.search(r"\(INSTANCE u_mux\\\.u_ip\\\.%s\)" % n, sdf)
    if not m:
        sys.exit("instance %s not in SDF" % n)
    block = sdf[m.end():sdf.index("(INSTANCE", m.end()) if "(INSTANCE" in sdf[m.end():] else len(sdf)]
    io = re.search(r"\(IOPATH A (X|Y) \(([-\d.]+):[-\d.]+:[-\d.]+\) \(([-\d.]+):", block)
    if not io:
        sys.exit("no A->X/Y IOPATH for %s" % n)
    delay[n] = (float(io.group(2)), float(io.group(3)))

period_sdf = sum(delay[n][0] + delay[n][1] for n in STAGES)
scale = 1.0
if A.ring_period_ns is not None:
    scale = A.ring_period_ns / period_sdf
period = period_sdf * scale
print("ring period from SDF: %.3f ns; scale %.4f; used period %.3f ns"
      % (period_sdf, scale, period), file=sys.stderr)

# ---- rewrite the netlist -------------------------------------------------
src = open(A.netlist).read()
pat = re.compile(
    r"^\s*sky130_fd_sc_hd__\w+\s+\\u_mux\.u_ip\.(?:%s)\s+\(.*?\);\n" % "|".join(ALL),
    re.S | re.M)
src, n = pat.subn("", src)
if n != len(ALL):
    sys.exit("expected to remove %d ring cells, removed %d" % (len(ALL), n))

RB = "\\u_mux.id_rst_n "
R = ["\\u_mux.u_ip.r%d " % i for i in range(6)]
lines = ["  // ring oscillator: timed from the SDF (%s), period %.3f ns" % (A.sdf.split("/")[-1], period)]
lines.append("  assign %s = ~(%s & %s);" % (R[0], RB, R[5]))
for i, n_ in enumerate(STAGES):
    rise, fall = delay[n_]
    lines.append("  assign #(%.4f, %.4f) %s = %s;" % (rise * scale, fall * scale, R[i + 1], R[i]))
block = "\n".join(lines) + "\n"

# insert before the first instance that uses the ring nets (the divider)
idx = src.index("sky130_fd_sc_hd__dfrbp_1 \\u_mux.u_ip.u_div")
src = src[:idx] + block + src[idx:]
open(A.out, "w").write(src)
print("wrote %s (%d ring cells replaced)" % (A.out, n), file=sys.stderr)
