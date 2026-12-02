#!/bin/bash
# Gate-level clock-window check for the hardened CF_owire_id macro.
#
# Usage: run_gl_window.sh <CF_owire_id.nl.v> <sky130_fd_sc_hd verilog dir> [work dir]
#
# Removes the ring oscillator and divider from the hardened netlist (their
# zero-delay model cannot oscillate), drives osc_clk from macro/tb_gl_window.v
# at k = osc_clk / 100 MHz, and reads the ROM with a standard 1-Wire master.
# k values inside the FSM window should PASS; the two outside values show where
# the window ends.
set -euo pipefail

NL=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
MODELS=$(cd "$2" && pwd)
WORK=${3:-/tmp/gl_window}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$WORK"

python3 - "$NL" "$WORK/CF_owire_id.gl.v" <<'EOF'
import re, sys
src = open(sys.argv[1]).read()
pat = re.compile(
    r"^\s*sky130_fd_sc_hd__\w+\s+\\u_mux\.u_ip\.(?:u_div|u_osc_buf|u_ring_d[1-5]|u_ring_en)\s+\(.*?\);\n",
    re.S | re.M)
out, n = pat.subn("", src)
if n != 8:
    sys.exit("expected to remove 8 oscillator instances, removed %d" % n)
open(sys.argv[2], "w").write(out)
print("removed", n, "oscillator instances")
EOF

iverilog -g2012 -DFUNCTIONAL -DUNIT_DELAY= -o "$WORK/gl.vvp" \
    "$MODELS/primitives.v" "$MODELS/sky130_fd_sc_hd.v" \
    "$WORK/CF_owire_id.gl.v" "$HERE/tb_gl_window.v"

# k values; period = 10 ns / k
KS=${KS:-"0.40 0.46 0.52 0.70 1.00 1.48 1.80 2.00"}
W0S=${W0S:-"60 120"}
JOBS=${JOBS:-4}
for k in $KS; do for w in $W0S; do echo "$k $w"; done; done | \
    xargs -P "$JOBS" -L1 bash -c '
        k=$0; w=$1
        p=$(python3 -c "print(\"%.4f\" % (10.0/$k))")
        vvp -n "'"$WORK"'/gl.vvp" +OSC_PERIOD_NS=$p +W0_LOW_US=$w 2>&1 | grep GLRESULT || echo "GLRESULT FAIL: no result k=$k w0=$w"
    ' | sort
