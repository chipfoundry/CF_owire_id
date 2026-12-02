"""Build a ngspice deck for the trimmed RC-extracted v1.3.2 oscillator.

Usage: gen_rc.py <trimmed.sp> <corner> <temp_C> <vdd> <tstop_ns> <out.sp> <data.dat> [ramp_ns]

Without ramp_ns: supply is constant and rb (reset) is released at 0.5 ns.
With ramp_ns: the supply ramps 0 -> vdd over ramp_ns with rb tied to the supply
(power-up with reset already released; checks the ring starts by itself).
"""
import sys

net, corner, temp, vdd, tstop, out, data = sys.argv[1:8]
ramp = sys.argv[8] if len(sys.argv) > 8 else None
PDK = "/mnt/shuttle/ci2605/pdks/sky130A"
if ramp:
    vdd_src = "Vdd VPWR 0 PWL(0 0 %sn %s)" % (ramp, vdd)
    rb_src = "Erb rb 0 VPWR 0 1"
else:
    vdd_src = "Vdd VPWR 0 %s" % vdd
    rb_src = "Vrb rb 0 PWL(0 0 0.5n 0 0.55n %s)" % vdd
s = """* v1.3.2 oscillator, post-layout RC, corner %(corner)s %(temp)s C  Vdd=%(vdd)s
.lib %(PDK)s/libs.tech/ngspice/sky130.lib.spice %(corner)s
.include %(net)s
.temp %(temp)s
%(vdd_src)s
Vss VGND 0 0
%(rb_src)s
Xdut VGND VPWR rb ring osc divq RINGPL
.option method=gear
.tran 2p %(tstop)sn 0 5p
.control
run
wrdata %(data)s v(ring) v(osc) v(divq)
.endc
.end
""" % dict(PDK=PDK, corner=corner, net=net, temp=temp, vdd=vdd, tstop=tstop, data=data, vdd_src=vdd_src, rb_src=rb_src)
open(out, "w").write(s)
