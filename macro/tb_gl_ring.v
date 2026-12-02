// SPDX-FileCopyrightText: 2026 ChipFoundry, a DBA of Umbralogic Technologies LLC
// SPDX-License-Identifier: Apache-2.0
//
// Gate-level Read-ROM check of the hardened CF_owire_id macro with a
// self-timed ring oscillator.
//
// The netlist is made by macro/gen_gl_ring.py: the ring (nand2_1 enable and
// five clkdlybuf4s50_1 delay cells) is replaced by assignments with the
// per-edge delays from the flow's SDF (optionally scaled to the RC SPICE
// period). The divide-by-2 dfrbp_1, the clkbuf_4 output buffer and all FSM,
// CRC and pad logic stay as gate-level cells. Nothing here drives osc_clk.
//
// The master uses standard 1-Wire timing in real microseconds (see
// tb_gl_window.v). The measured osc_clk period is printed, so the result
// gives the actual k of the run.
//
// Plusargs:
//   +W0_LOW_US=<us>        master write-0 low time (default 120)
//   +READ_SAMPLE_US=<us>   master read sample time (default 12)
//
// Prints one "GLRING" line with the outcome.

`default_nettype none
`timescale 1ns / 1ps

module tb_gl_ring;

    localparam [7:0]  FAMILY_CODE = 8'hCF;
    localparam [15:0] SERIAL_HIGH = 16'hCF1D;

    localparam real T_RESET_US     = 480.0;
    localparam real T_PRES_SAMP_US = 70.0;
    localparam real T_RECOVERY_US  = 480.0;
    localparam real T_W1_LOW_US    = 6.0;
    localparam real T_W1_SLOT_US   = 70.0;
    localparam real T_RD_LOW_US    = 6.0;
    localparam real T_RD_SLOT_US   = 70.0;
    localparam real T_GAP_US       = 2.0;

    real w0_low_us;
    real read_sample_us;

    reg         chip_reset_n;
    reg  [31:0] mask_rev;
    reg         master_drive_low;

    reg         gpio_out_user, gpio_oeb_user, gpio_inp_dis_user;
    reg         gpio_ib_mode_sel_user, gpio_vtrip_sel_user, gpio_slow_sel_user;
    reg         gpio_holdover_user, gpio_analog_en_user, gpio_analog_sel_user;
    reg         gpio_analog_pol_user, gpio_dm0_user, gpio_dm1_user, gpio_dm2_user;

    wire gpio_out_pin, gpio_oeb_pin, gpio_inp_dis_pin, gpio_ib_mode_sel_pin;
    wire gpio_vtrip_sel_pin, gpio_slow_sel_pin, gpio_holdover_pin;
    wire gpio_analog_en_pin, gpio_analog_sel_pin, gpio_analog_pol_pin;
    wire gpio_dm0_pin, gpio_dm1_pin, gpio_dm2_pin;

    // Pad model: open-drain pull-low when enabled and driven low.
    wire pad_pull_low = (gpio_oeb_pin == 1'b0) && (gpio_out_pin == 1'b0);
    wire owire_wire   = ~master_drive_low & ~pad_pull_low;
    wire gpio_in_pin  = owire_wire;

    CF_owire_id dut (
        .chip_reset_n        (chip_reset_n),
        .mask_rev            (mask_rev),
        .gpio_in_pin         (gpio_in_pin),
        .gpio_out_user       (gpio_out_user),       .gpio_out_pin        (gpio_out_pin),
        .gpio_oeb_user       (gpio_oeb_user),       .gpio_oeb_pin        (gpio_oeb_pin),
        .gpio_inp_dis_user   (gpio_inp_dis_user),   .gpio_inp_dis_pin    (gpio_inp_dis_pin),
        .gpio_ib_mode_sel_user(gpio_ib_mode_sel_user), .gpio_ib_mode_sel_pin(gpio_ib_mode_sel_pin),
        .gpio_vtrip_sel_user (gpio_vtrip_sel_user), .gpio_vtrip_sel_pin  (gpio_vtrip_sel_pin),
        .gpio_slow_sel_user  (gpio_slow_sel_user),  .gpio_slow_sel_pin   (gpio_slow_sel_pin),
        .gpio_holdover_user  (gpio_holdover_user),  .gpio_holdover_pin   (gpio_holdover_pin),
        .gpio_analog_en_user (gpio_analog_en_user), .gpio_analog_en_pin  (gpio_analog_en_pin),
        .gpio_analog_sel_user(gpio_analog_sel_user), .gpio_analog_sel_pin(gpio_analog_sel_pin),
        .gpio_analog_pol_user(gpio_analog_pol_user), .gpio_analog_pol_pin(gpio_analog_pol_pin),
        .gpio_dm0_user       (gpio_dm0_user),       .gpio_dm0_pin        (gpio_dm0_pin),
        .gpio_dm1_user       (gpio_dm1_user),       .gpio_dm1_pin        (gpio_dm1_pin),
        .gpio_dm2_user       (gpio_dm2_user),       .gpio_dm2_pin        (gpio_dm2_pin)
    );

    initial begin
        if (!$value$plusargs("W0_LOW_US=%f", w0_low_us)) w0_low_us = 120.0;
        if (!$value$plusargs("READ_SAMPLE_US=%f", read_sample_us)) read_sample_us = 12.0;
    end

    // Measure the real osc_clk period (after the ring has started).
    real t_last_edge, t_sum, t_first_meas;
    integer n_edges;
    reg measuring;
    initial begin
        t_last_edge = -1.0; t_sum = 0.0; n_edges = 0; measuring = 1'b0; t_first_meas = -1.0;
    end
    always @(posedge dut.\u_mux.u_ip.osc_net ) begin
        if (measuring) begin
            if (t_last_edge >= 0.0) begin
                t_sum = t_sum + ($realtime - t_last_edge);
                n_edges = n_edges + 1;
            end
            t_last_edge = $realtime;
        end
    end

    function [7:0] crc8_dallas;
        input [55:0] data;
        integer i;
        reg [7:0] c;
        reg fb;
        begin
            c = 8'h00;
            for (i = 0; i < 56; i = i + 1) begin
                fb = c[0] ^ data[i];
                c  = {1'b0, c[7:1]};
                if (fb) c = c ^ 8'h8C;
            end
            crc8_dallas = c;
        end
    endfunction

    task wait_us(input real us);
        begin
            #(us * 1000.0);
        end
    endtask

    real t_release, t_pres_start, t_pres_end;
    reg  watch_presence;
    always @(negedge owire_wire)
        if (watch_presence && t_pres_start < 0.0) t_pres_start = $realtime;
    always @(posedge owire_wire)
        if (watch_presence && t_pres_start >= 0.0 && t_pres_end < 0.0) t_pres_end = $realtime;

    reg saw_presence;
    task master_reset_and_presence;
        begin
            master_drive_low = 1'b1;
            wait_us(T_RESET_US);
            t_pres_start = -1.0;
            t_pres_end   = -1.0;
            watch_presence = 1'b1;
            master_drive_low = 1'b0;
            t_release = $realtime;
            wait_us(T_PRES_SAMP_US);
            saw_presence = (owire_wire === 1'b0);
            wait_us(T_RECOVERY_US - T_PRES_SAMP_US);
            watch_presence = 1'b0;
        end
    endtask

    task master_write_bit(input integer bit_val);
        real low_us, slot_us;
        begin
            low_us  = bit_val ? T_W1_LOW_US  : w0_low_us;
            slot_us = bit_val ? T_W1_SLOT_US : (w0_low_us + 5.0);
            master_drive_low = 1'b1;
            wait_us(low_us);
            master_drive_low = 1'b0;
            wait_us(slot_us - low_us);
            wait_us(T_GAP_US);
        end
    endtask

    task master_write_byte(input [7:0] byte_val);
        integer i;
        begin
            for (i = 0; i < 8; i = i + 1) master_write_bit((byte_val >> i) & 1);
        end
    endtask

    task master_read_bit(output integer bit_val);
        begin
            master_drive_low = 1'b1;
            wait_us(T_RD_LOW_US);
            master_drive_low = 1'b0;
            wait_us(read_sample_us - T_RD_LOW_US);
            bit_val = (owire_wire === 1'b0) ? 0 : 1;
            wait_us(T_RD_SLOT_US - read_sample_us);
            wait_us(T_GAP_US);
        end
    endtask

    reg [7:0] rom_bytes [0:7];
    task master_read_byte(output [7:0] byte_val);
        integer i, bit_val;
        begin
            byte_val = 8'h00;
            for (i = 0; i < 8; i = i + 1) begin
                master_read_bit(bit_val);
                byte_val[i] = bit_val[0];
            end
        end
    endtask

    integer i;
    real k_meas, osc_period_ns;
    reg [63:0] rom, expected_rom;
    reg [55:0] rom_low;
    initial begin
        watch_presence = 1'b0;
        t_pres_start = -1.0; t_pres_end = -1.0;
        chip_reset_n = 1'b1;           // user owns the pin: slave held in reset, ring parked
        master_drive_low = 1'b0;
        mask_rev = 32'hCAFEBABE;
        gpio_out_user = 1; gpio_oeb_user = 1; gpio_inp_dis_user = 0;
        gpio_ib_mode_sel_user = 0; gpio_vtrip_sel_user = 0; gpio_slow_sel_user = 0;
        gpio_holdover_user = 0; gpio_analog_en_user = 0; gpio_analog_sel_user = 0;
        gpio_analog_pol_user = 0; gpio_dm0_user = 0; gpio_dm1_user = 1; gpio_dm2_user = 0;
        #20_000;
        chip_reset_n = 1'b0;           // ID active: ring enable released
        measuring = 1'b1;
        wait_us(20.0);

        master_reset_and_presence;
        wait_us(10.0);
        master_write_byte(8'h33);      // Read ROM
        wait_us(10.0);
        for (i = 0; i < 8; i = i + 1) master_read_byte(rom_bytes[i]);
        rom = {rom_bytes[7], rom_bytes[6], rom_bytes[5], rom_bytes[4],
               rom_bytes[3], rom_bytes[2], rom_bytes[1], rom_bytes[0]};
        rom_low      = {SERIAL_HIGH, mask_rev, FAMILY_CODE};
        expected_rom = {crc8_dallas(rom_low), rom_low};

        osc_period_ns = (n_edges > 0) ? (t_sum / n_edges) : 0.0;
        k_meas        = (osc_period_ns > 0.0) ? 10.0 / osc_period_ns : 0.0;
        $display("GLRING %0s osc_period=%0.3fns (k=%0.3f, %0d edges) w0_low=%0.0fus read_sample=%0.0fus presence=%0d (%0.1f..%0.1f us after release) rom=0x%016x expected=0x%016x",
                 (saw_presence && rom === expected_rom) ? "PASS" : "FAIL",
                 osc_period_ns, k_meas, n_edges, w0_low_us, read_sample_us,
                 saw_presence, (t_pres_start - t_release) / 1000.0,
                 (t_pres_end - t_release) / 1000.0, rom, expected_rom);
        if (saw_presence && rom === expected_rom) $finish;
        else $finish(1);
    end

    initial begin
        #40_000_000;
        $display("GLRING FAIL: timeout (sim time limit)");
        $finish(1);
    end

endmodule

`default_nettype wire
