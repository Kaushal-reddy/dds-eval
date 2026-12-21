// Runs the parameterised core and the original fixed-width core side by side.
module equivalence_top (
    input  wire        clk,
    input  wire        rst,
    input  wire [15:0] tuning_word,
    output wire [7:0]  output_new,
    output wire [7:0]  output_original
);

    nco dut (
        .clk(clk), .rst(rst), .tuning_word(tuning_word), .sinewave_output(output_new)
    );

    nco_original reference (
        .clk(clk), .rst(rst), .tuning_word(tuning_word), .sinewave_output(output_original)
    );

endmodule
