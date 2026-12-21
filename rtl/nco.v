module nco #(
    parameter N = 16,  // phase accumulator width
    parameter P = 5,   // lookup table address width
    parameter D = 8    // output width
) (
    input  wire        clk,
    input  wire        rst,
    input  wire [N-1:0] tuning_word,
    output reg  [D-1:0] sinewave_output
);

    reg  [N-1:0] phase;
    wire [P-1:0] phase_idx;
    wire [D-1:0] lookup_table_out;

    // N-bit Phase Accumulator Core
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            phase <= {N{1'b0}};
        end else begin
            phase <= phase + tuning_word;
        end
    end

    // Extract top P bits of phase for a 2^P-sample Lookup Table
    assign phase_idx = phase[N-1:N-P];

    // Sine Look-Up Table (LUT), one full 2*pi cycle, D-bit unsigned, calculated at time zero:
    // round(MIDSCALE + AMPLITUDE*sin(2*pi*k/2^P)), i.e. round(128 + 125*sin(2*pi*k/32)) by default
    localparam MIDSCALE  = 1 << (D-1);
    localparam AMPLITUDE = MIDSCALE - 3;
    localparam real PI   = 3.14159265358979323846;

    reg [D-1:0] sine_table [0:(1<<P)-1];
    integer k;
    initial begin
        for (k = 0; k < (1<<P); k = k + 1)
            sine_table[k] = $rtoi($floor(MIDSCALE + AMPLITUDE*$sin(2.0*PI*k/(1<<P)) + 0.5));
    end

    assign lookup_table_out = sine_table[phase_idx];

    // Pipeline register stage to isolate memory lookup delay from system paths
    always @(posedge clk) begin 
        sinewave_output <= lookup_table_out;
    end

endmodule