/// C++ FFI bridge — Audio Engine and FFmpeg Engine bindings.
///
/// # Safety
///
/// All functions in this module are `unsafe` because they call
/// into C ABIs via shared libraries (.so / .dll). Callers must
/// ensure:
/// - The shared library is loaded before any function is called.
/// - All pointers are valid, non-null, and correctly aligned.
/// - All buffers are the correct size as documented.
