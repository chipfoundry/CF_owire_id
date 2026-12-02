"""Analyse the v1.3.2 oscillator waveform: ring period, osc period, ratio, swing.

Usage: ana_osc.py <data.dat> [skip_fraction]
wrdata columns: t ring t osc t divq
"""
import sys

fn = sys.argv[1]
skip = float(sys.argv[2]) if len(sys.argv) > 2 else 0.25
t, ring, osc, divq = [], [], [], []
for l in open(fn):
    a = l.split()
    if len(a) < 6:
        continue
    t.append(float(a[0])); ring.append(float(a[1])); osc.append(float(a[3])); divq.append(float(a[5]))
i0 = int(len(t) * skip)


def rises(v, th=0.9):
    o = []
    for i in range(max(i0, 1), len(t)):
        if v[i - 1] < th <= v[i]:
            f = (th - v[i - 1]) / (v[i] - v[i - 1])
            o.append(t[i - 1] + f * (t[i] - t[i - 1]))
    return o


def period(e):
    if len(e) < 4:
        return None, len(e)
    return (e[-1] - e[0]) / (len(e) - 1), len(e)


rp, rn = period(rises(ring))
op, on = period(rises(osc))
dp, dn = period(rises(divq))
if rp is None or op is None:
    print("%s: too few edges (ring %d, osc %d)" % (fn, rn, on))
    sys.exit(0)
ratio = op / rp
print("%s: ring T=%.0f ps (%.1f MHz)  osc T=%.3f ns  osc f=%.1f MHz  osc/ring=%.3f  edges ring/osc=%d/%d  swing ring %.2f..%.2f osc %.2f..%.2f" % (
    fn, rp * 1e12, 1e-6 / rp, op * 1e9, 1e-6 / op, ratio, rn, on,
    min(ring[i0:]), max(ring[i0:]), min(osc[i0:]), max(osc[i0:])))
