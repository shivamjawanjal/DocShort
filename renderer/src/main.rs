use clap::Parser;

#[derive(Parser)]
#[command(name = "renderer", about = "DocShort AI rendering engine")]
struct Args {
    /// Path to input AITL JSON file
    #[arg(long)]
    input: String,

    /// Path to output MP4 file
    #[arg(long)]
    output: String,
}

fn main() {
    let args = Args::parse();
    eprintln!("renderer: input={}, output={}", args.input, args.output);
    // TODO: Parse AITL, dispatch to sub-engines, render frames, encode output
}
