/// Motion Engine — Ken Burns, pan, zoom, easing.

pub struct FrameTransform {
    pub x: f64,
    pub y: f64,
    pub zoom: f64,
    pub rotation: f64,
}

pub fn compute_frame_transform(
    _motion: &super::ali::CameraMotion,
    _frame: u64,
    _total_frames: u64,
) -> FrameTransform {
    FrameTransform { x: 0.0, y: 0.0, zoom: 1.0, rotation: 0.0 }
}
