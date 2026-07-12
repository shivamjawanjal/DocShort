/// Build script for the renderer crate.
/// Compiles C++ sources for the audio-engine and ffmpeg-engine
/// and links them as static libraries.
fn main() {
    // TODO: Uncomment when C++ sources are ready
    /*
    cc::Build::new()
        .cpp(true)
        .file("../audio-engine/src/audio_engine.cpp")
        .file("../audio-engine/src/mixer.cpp")
        .file("../audio-engine/src/ducking.cpp")
        .include("../audio-engine/include")
        .compile("audio_engine");

    cc::Build::new()
        .cpp(true)
        .file("../ffmpeg-engine/src/ffmpeg_engine.cpp")
        .file("../ffmpeg-engine/src/transcoder.cpp")
        .include("../ffmpeg-engine/include")
        .compile("ffmpeg_engine");
    */
}
