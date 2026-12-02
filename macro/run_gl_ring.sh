#!/bin/bash
# Gate-level Read-ROM check of the hardened CF_owire_id macro with a timed ring.
#
# Usage: run_gl_ring.sh <CF_owire_id.nl.v> <sky130_fd_sc_hd verilog dir> <sdf dir> [work dir]
#
# For each variant, macro/gen_gl_ring.py replaces the six ring cells with
# assignments carrying the ring's per-edge delays. The netlist is then run
# with the standard 1-Wire master in macro/tb_gl_ring.v. Variants:
#   sdf   the flow's SDF cell delays as they are (no wire delay)
#   rc    ring scaled to the RC SPICE period at that corner (includes wire R/C)
#   edge  rc-tt scaled to a ring period 5/k ns, to probe the window edges
set -euo pipefail

NL=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
MODELS=$(cd "$2" && pwd)
SDF=$(cd "$3" && pwd)
WORK=${4:-/tmp/gl_ring}
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$WORK"
cd "$WORK"

# name | sdf file | ring period override (ns, empty = SDF as is)
# rc periods are the post-layout RC SPICE ring periods (README "Clock window")
VARIANTS=(
  "sdf_tt|nom_tt_025C_1v80.sdf|"
  "sdf_ss|nom_ss_100C_1v60.sdf|"
  "sdf_ff|nom_ff_n40C_1v95.sdf|"
  "rc_tt|nom_tt_025C_1v80.sdf|5.193"
  "rc_ss|nom_ss_100C_1v60.sdf|9.688"
  "rc_ff|nom_ff_n40C_1v95.sdf|3.386"
)
for k in 0.44 0.46 1.80 1.90 2.20; do
  p=$(python3 -c "print('%.4f' % (5.0/$k))")
  VARIANTS+=("edge_k${k}|nom_tt_025C_1v80.sdf|$p")
done

for v in "${VARIANTS[@]}"; do
  IFS='|' read -r name sdf per <<<"$v"
  if [ -n "$per" ]; then
    python3 "$HERE/gen_gl_ring.py" "$NL" "$name.v" "$SDF/$sdf" --ring-period-ns "$per" 2>"$name.gen.log"
  else
    python3 "$HERE/gen_gl_ring.py" "$NL" "$name.v" "$SDF/$sdf" 2>"$name.gen.log"
  fi
  iverilog -g2012 -DFUNCTIONAL -o "$name.vvp" \
      "$MODELS/primitives.v" "$MODELS/sky130_fd_sc_hd.v" "$name.v" "$HERE/tb_gl_ring.v"
done

JOBS=${JOBS:-6}
for v in "${VARIANTS[@]}"; do
  IFS='|' read -r name _ _ <<<"$v"
  for w in 60 120; do echo "$name $w"; done
done | xargs -P "$JOBS" -L1 bash -c '
    name=$0; w=$1
    out=$(vvp -n "'"$WORK"'/$name.vvp" +W0_LOW_US=$w 2>&1 | grep GLRING || true)
    echo "$name w0=$w ${out:-GLRING FAIL: no result}"
  ' | sort
