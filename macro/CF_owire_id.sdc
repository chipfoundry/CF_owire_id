# CF_owire_id macro timing constraints.
# Instance names are matched with wildcards: yosys flattens them to
# \u_mux.u_ip.<name>.
#
# The oscillator is an internal ring with no clock port (CLOCK_PORT is null),
# so the generic SDC would leave the osc domain untimed.  This file:
#   1. breaks the ring's combinational loop at the enable NAND (B -> Y), which
#      otherwise cannot be timed;
#   2. defines the ring as a clock at its last delay cell (r5), with a nominal
#      period.  The period sets the osc period (2x) for every corner; see below;
#   3. defines the osc output as a divide-by-2 generated clock on the divider
#      flop's Q, so the ~80 osc-domain flops get setup/hold checks;
#   4. the ring and divider are don't-touch for the resizer via RSZ_DONT_TOUCH_RX
#      in config.json (set_dont_touch is not an STA command).

set_disable_timing -from B -to Y [get_cells *u_ring_en]

# One SDC serves every corner, so the ring period is the SLOW-corner estimate
# (ss 1.60 V 100 C, ring ~8 ns, osc ~16 ns).  The osc-domain FSM logic is deep
# (~8 ns of OR/AND chains at ss), so a faster period here fails ss setup.  The
# fast corner (ring ~3.2 ns, osc ~6.4 ns) is checked separately, see README.
create_clock -name ring -period 8.0 [get_pins *u_ring_d5/X]
create_generated_clock -name osc -source [get_pins *u_ring_d5/X] -divide_by 2 [get_pins *u_div/Q]
