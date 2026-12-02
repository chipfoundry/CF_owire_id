"""Osc edge metrics from a wrdata file (cols: t ring t osc t divq).

Usage: oscedge.py <data.dat> <vdd>
Prints osc 10-90 rise/fall time, divq->osc propagation delay, osc duty.
"""
import sys

fn, vdd = sys.argv[1], float(sys.argv[2])
t, osc, divq = [], [], []
for l in open(fn):
    a = l.split()
    if len(a) < 6:
        continue
    t.append(float(a[0])); osc.append(float(a[3])); divq.append(float(a[5]))
i0 = int(len(t) * 0.4)


def cross(v, th, rising, start):
    out = []
    for i in range(max(start, 1), len(t)):
        a, b = v[i - 1], v[i]
        if (rising and a < th <= b) or (not rising and a > th >= b):
            out.append(t[i - 1] + (th - a) / (b - a) * (t[i] - t[i - 1]))
    return out


def edge_time(rising):
    lo = cross(osc, 0.1 * vdd, rising, i0)
    hi = cross(osc, 0.9 * vdd, rising, i0)
    d = []
    for x in (lo if rising else hi):
        y = [h for h in (hi if rising else lo) if h > x]
        if y:
            d.append(y[0] - x)
    return sum(d) / len(d) if d else None


half = vdd / 2
q_r = cross(divq, half, True, i0)
o_r = cross(osc, half, True, i0)
dl = []
for x in q_r:
    y = [h for h in o_r if h > x]
    if y:
        dl.append(y[0] - x)
tr, tf = edge_time(True), edge_time(False)
hi_t = 0.0
r = cross(osc, half, True, i0)
f = cross(osc, half, False, i0)
duties = []
for x in r:
    y = [h for h in f if h > x]
    z = [h for h in r if h > x]
    if y and z:
        duties.append((y[0] - x) / (z[0] - x))
print("%s: osc rise10-90=%.0f ps fall=%.0f ps  divq->osc delay=%.0f ps  duty=%.1f%%" % (
    fn, tr * 1e12, tf * 1e12, sum(dl) / len(dl) * 1e12, 100 * sum(duties) / len(duties)))
