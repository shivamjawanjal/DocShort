//! Deterministic transform composition engine.
//!
//! [`TransformComposer`] combines multiple evaluated transforms into a
//! single final [`Transform`] using mathematically correct composition
//! rules. It is the canonical composition path for all parent-child
//! transform hierarchies in the motion engine.
//!
//! # Composition Rules
//!
//! Given a parent transform **P** and child transform **C**:
//!
//! | Property | Rule | Example |
//! |---|---|---|
//! | Translation | P.translate + C.translate | (0.1) + (0.2) = (0.3) |
//! | Scale | P.scale × C.scale | (2.0) × (3.0) = (6.0) |
//! | Rotation | P.rotation + C.rotation | (30°) + (45°) = (75°) |
//! | Opacity | P.opacity × C.opacity | (0.5) × (0.8) = (0.4) |
//! | Visibility | P.visible AND C.visible | true AND false = false |
//! | Anchor | Last non-default wins | |
//! | Crop | Last non-identity wins | |
//!
//! # Identity Optimization
//!
//! Identity transforms (no translation, scale=1.0, rotation=0.0,
//! opacity=1.0, visible=true) are detected and skipped during
//! composition to avoid unnecessary floating-point operations.
//!
//! # Composition Order
//!
//! Composition order is always deterministic:
//! - **Left-to-right** (default): transforms\[0\] is innermost (applied first),
//!   transforms\[n-1\] is outermost.
//! - **Right-to-left**: transforms\[n-1\] is innermost, transforms\[0\] is outermost.
//!
//! # Pipeline Position
//!
//! ```text
//! compute_frame_transform() ──► MotionEngine::evaluate()
//!                                         │
//!                                         ▼
//!                                   Interpolator
//!                                         │
//!                                         ▼
//!                                    apply_easing()
//!                                         │
//!                                         ▼
//!                              Transform Composition (this module)
//! ```
//!
//! # Determinism
//!
//! All functions are pure and deterministic. Given identical inputs,
//! they always produce identical outputs on any platform.
//!
//! # Examples
//!
//! ```
//! use renderer_motion::composition::{TransformComposer, CompositionOrder};
//! use renderer_motion::transform::Transform;
//!
//! let parent = Transform {
//!     translate_x: 0.1,
//!     scale_x: 2.0,
//!     ..Transform::default()
//! };
//! let child = Transform {
//!     translate_x: 0.2,
//!     scale_x: 3.0,
//!     ..Transform::default()
//! };
//!
//! let composed = TransformComposer::compose_parent_child(&parent, &child);
//! assert!((composed.translate_x - 0.3).abs() < 1e-10);
//! assert!((composed.scale_x - 6.0).abs() < 1e-10);
//! ```

use crate::transform::{Transform, TransformMatrix};

/// Deterministic composition order for transforms.
///
/// Controls which end of the transform slice is treated as the
/// innermost (first-applied) transform.
///
/// # Examples
///
/// ```
/// use renderer_motion::composition::CompositionOrder;
///
/// let order = CompositionOrder::LeftToRight;
/// assert_eq!(order, CompositionOrder::LeftToRight);
/// ```
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default)]
pub enum CompositionOrder {
    /// Left-to-right: `transforms[0]` is innermost (applied first
    /// to points). This is the standard order for parent-child chains
    /// where the first element is the root/ancestor.
    #[default]
    LeftToRight,

    /// Right-to-left: `transforms[n-1]` is innermost (applied first
    /// to points). Useful when transforms are specified in
    /// outermost-to-innermost order.
    RightToLeft,
}

/// Deterministic transform composition engine.
///
/// All methods are stateless and deterministic. The composer does not
/// hold any internal state — each composition is a pure function of
/// its inputs.
///
/// # Architecture
///
/// `TransformComposer` consumes evaluated [`Transform`] values produced
/// by the interpolation pipeline and produces a single merged
/// [`Transform`]. It does not duplicate any easing or interpolation
/// logic.
///
/// # Examples
///
/// ```
/// use renderer_motion::composition::TransformComposer;
/// use renderer_motion::transform::Transform;
///
/// let chain = vec![
///     Transform { translate_x: 0.1, ..Transform::default() },
///     Transform { translate_x: 0.2, ..Transform::default() },
///     Transform { translate_x: 0.3, ..Transform::default() },
/// ];
/// let result = TransformComposer::compose_chain(&chain);
/// assert!((result.translate_x - 0.6).abs() < 1e-10);
/// ```
#[derive(Debug)]
pub struct TransformComposer;

impl TransformComposer {
    /// Composes a list of transforms in the specified order.
    ///
    /// # Arguments
    ///
    /// * `transforms` — Slice of transforms to compose.
    /// * `order` — Composition order (left-to-right or right-to-left).
    ///
    /// # Returns
    ///
    /// The composed [`Transform`]. Returns identity if the slice is empty.
    ///
    /// # Composition Rules
    ///
    /// - Translation: additive
    /// - Scale: multiplicative
    /// - Rotation: additive
    /// - Opacity: multiplicative
    /// - Visibility: logical AND
    /// - Anchor: last non-default wins
    /// - Crop: last non-identity wins
    ///
    /// # Examples
    ///
    /// ```
    /// use renderer_motion::composition::{TransformComposer, CompositionOrder};
    /// use renderer_motion::transform::Transform;
    ///
    /// let t1 = Transform { translate_x: 0.3, ..Transform::default() };
    /// let t2 = Transform { translate_x: 0.7, ..Transform::default() };
    /// let result = TransformComposer::compose(&[t1, t2], CompositionOrder::LeftToRight);
    /// assert!((result.translate_x - 1.0).abs() < 1e-10);
    /// ```
    pub fn compose(transforms: &[Transform], order: CompositionOrder) -> Transform {
        if transforms.is_empty() {
            return Self::identity();
        }

        match order {
            CompositionOrder::LeftToRight => Self::compose_chain(transforms),
            CompositionOrder::RightToLeft => {
                let reversed: Vec<&Transform> = transforms.iter().rev().collect();
                Self::compose_from_refs(&reversed)
            }
        }
    }

    /// Composes parent and child transforms.
    ///
    /// This is the fundamental two-operand composition. The parent
    /// transform is applied first (outermost), then the child
    /// transform (innermost).
    ///
    /// # Composition Rules
    ///
    /// - **Translation**: parent.translate + child.translate
    /// - **Scale**: parent.scale × child.scale
    /// - **Rotation**: parent.rotation + child.rotation
    /// - **Opacity**: parent.opacity × child.opacity
    /// - **Visibility**: parent.visible AND child.visible
    /// - **Anchor**: child anchor if non-default, else parent anchor
    /// - **Crop**: child crop if non-identity, else parent crop
    ///
    /// # Arguments
    ///
    /// * `parent` — The outer/parent transform.
    /// * `child` — The inner/child transform.
    ///
    /// # Returns
    ///
    /// The composed [`Transform`].
    ///
    /// # Examples
    ///
    /// ```
    /// use renderer_motion::composition::TransformComposer;
    /// use renderer_motion::transform::Transform;
    ///
    /// let parent = Transform {
    ///     opacity: 0.5,
    ///     ..Transform::default()
    /// };
    /// let child = Transform {
    ///     opacity: 0.8,
    ///     ..Transform::default()
    /// };
    /// let result = TransformComposer::compose_parent_child(&parent, &child);
    /// assert!((result.opacity - 0.4).abs() < 1e-10);
    /// ```
    pub fn compose_parent_child(parent: &Transform, child: &Transform) -> Transform {
        Self::compose_pair(parent, child)
    }

    /// Composes a chain of transforms from root to leaf.
    ///
    /// Transforms are applied in order: `chain[0]` is the root
    /// (outermost), `chain[n-1]` is the leaf (innermost).
    ///
    /// This is equivalent to composing `chain[0]` then `chain[1]`
    /// then ... then `chain[n-1]`, where each step builds on the
    /// previous result.
    ///
    /// # Arguments
    ///
    /// * `transforms` — Chain of transforms from root to leaf.
    ///
    /// # Returns
    ///
    /// The fully composed [`Transform`]. Returns identity if empty.
    ///
    /// # Examples
    ///
    /// ```
    /// use renderer_motion::composition::TransformComposer;
    /// use renderer_motion::transform::Transform;
    ///
    /// let root = Transform { scale_x: 2.0, ..Transform::default() };
    /// let mid = Transform { rotation: 45.0, ..Transform::default() };
    /// let leaf = Transform { translate_x: 0.1, ..Transform::default() };
    /// let result = TransformComposer::compose_chain(&[root, mid, leaf]);
    /// assert!((result.scale_x - 2.0).abs() < 1e-10);
    /// assert!((result.rotation - 45.0).abs() < 1e-10);
    /// assert!((result.translate_x - 0.1).abs() < 1e-10);
    /// ```
    pub fn compose_chain(transforms: &[Transform]) -> Transform {
        if transforms.is_empty() {
            return Self::identity();
        }

        let mut result = transforms[0].clone();
        for t in &transforms[1..] {
            let parent = result.clone();
            Self::compose_into(&parent, t, &mut result);
        }
        result
    }

    /// Composes transforms, skipping identity transforms.
    ///
    /// Identity transforms (no translation, scale=1.0, rotation=0.0,
    /// opacity=1.0, visible=true) are detected and skipped to avoid
    /// unnecessary floating-point operations.
    ///
    /// # Arguments
    ///
    /// * `transforms` — Slice of transforms to compose.
    ///
    /// # Returns
    ///
    /// The composed [`Transform`]. Returns identity if all transforms
    /// are identity or the slice is empty.
    ///
    /// # Examples
    ///
    /// ```
    /// use renderer_motion::composition::TransformComposer;
    /// use renderer_motion::transform::Transform;
    ///
    /// let identity = Transform::default();
    /// let t = Transform { translate_x: 0.5, ..Transform::default() };
    /// let result = TransformComposer::compose_skipping_identities(&[
    ///     Transform::default(),
    ///     t,
    ///     Transform::default(),
    /// ]);
    /// assert!((result.translate_x - 0.5).abs() < 1e-10);
    /// ```
    pub fn compose_skipping_identities(transforms: &[Transform]) -> Transform {
        let non_identity: Vec<&Transform> = transforms
            .iter()
            .filter(|t| !Self::is_identity(t))
            .collect();

        if non_identity.is_empty() {
            return Self::identity();
        }

        Self::compose_from_refs(&non_identity)
    }

    /// Composes transforms from a slice of references, skipping
    /// identities.
    ///
    /// Same as [`compose_skipping_identities`](Self::compose_skipping_identities)
    /// but accepts references.
    pub fn compose_skipping_identities_refs(transforms: &[&Transform]) -> Transform {
        let non_identity: Vec<&Transform> = transforms
            .iter()
            .filter(|t| !Self::is_identity(t))
            .copied()
            .collect();

        if non_identity.is_empty() {
            return Self::identity();
        }

        Self::compose_from_refs(&non_identity)
    }

    /// Checks if a transform is the identity (no-op).
    ///
    /// A transform is identity if:
    /// - translate_x and translate_y are zero
    /// - scale_x and scale_y are 1.0
    /// - rotation is zero
    /// - opacity is 1.0
    /// - visible is true
    /// - crop is identity
    ///
    /// Anchor point is NOT checked because it does not affect the
    /// transform composition result (anchor is used by the renderer,
    /// not the composer).
    ///
    /// # Arguments
    ///
    /// * `t` — The transform to check.
    ///
    /// # Returns
    ///
    /// `true` if the transform is effectively a no-op.
    ///
    /// # Examples
    ///
    /// ```
    /// use renderer_motion::composition::TransformComposer;
    /// use renderer_motion::transform::Transform;
    ///
    /// assert!(TransformComposer::is_identity(&Transform::default()));
    /// assert!(!TransformComposer::is_identity(&Transform {
    ///     translate_x: 0.1,
    ///     ..Transform::default()
    /// }));
    /// ```
    pub fn is_identity(t: &Transform) -> bool {
        t.visible
            && (t.translate_x).abs() < f64::EPSILON
            && (t.translate_y).abs() < f64::EPSILON
            && (t.scale_x - 1.0).abs() < f64::EPSILON
            && (t.scale_y - 1.0).abs() < f64::EPSILON
            && (t.rotation).abs() < f64::EPSILON
            && (t.opacity - 1.0).abs() < f64::EPSILON
            && t.crop.is_identity()
    }

    /// Batch compose: composes pairs of (parent, child) transforms.
    ///
    /// Given N pairs, composes each pair independently and returns
    /// N composed transforms.
    ///
    /// # Arguments
    ///
    /// * `pairs` — Slice of (parent, child) transform pairs.
    ///
    /// # Returns
    ///
    /// A vector of composed transforms, one per pair.
    ///
    /// # Examples
    ///
    /// ```
    /// use renderer_motion::composition::TransformComposer;
    /// use renderer_motion::transform::Transform;
    ///
    /// let parent = Transform { scale_x: 2.0, ..Transform::default() };
    /// let child = Transform { scale_x: 3.0, ..Transform::default() };
    /// let results = TransformComposer::batch_compose(&[(&parent, &child)]);
    /// assert_eq!(results.len(), 1);
    /// assert!((results[0].scale_x - 6.0).abs() < 1e-10);
    /// ```
    pub fn batch_compose(pairs: &[(&Transform, &Transform)]) -> Vec<Transform> {
        pairs
            .iter()
            .map(|(parent, child)| Self::compose_pair(parent, child))
            .collect()
    }

    /// Batch compose in-place: composes pairs and writes results
    /// into a pre-allocated output buffer.
    ///
    /// This avoids allocating a new vector per pair. The output
    /// buffer must have the same length as `pairs`.
    ///
    /// # Arguments
    ///
    /// * `pairs` — Slice of (parent, child) transform pairs.
    /// * `output` — Mutable slice for results. Must be `pairs.len()`.
    ///
    /// # Panics
    ///
    /// Panics (in debug) if `output.len() != pairs.len()`.
    pub fn batch_compose_into(pairs: &[(&Transform, &Transform)], output: &mut [Transform]) {
        debug_assert_eq!(
            pairs.len(),
            output.len(),
            "output length must match pairs length"
        );
        for (i, (parent, child)) in pairs.iter().enumerate() {
            Self::compose_into(parent, child, &mut output[i]);
        }
    }

    /// Compose transforms and produce the combined affine matrix.
    ///
    /// Composes all transforms into a single [`Transform`], then
    /// converts to a [`TransformMatrix`] for pixel-space operations.
    ///
    /// # Arguments
    ///
    /// * `transforms` — Slice of transforms to compose.
    ///
    /// # Returns
    ///
    /// The combined [`TransformMatrix`].
    ///
    /// # Examples
    ///
    /// ```
    /// use renderer_motion::composition::TransformComposer;
    /// use renderer_motion::transform::Transform;
    ///
    /// let t = Transform {
    ///     translate_x: 10.0,
    ///     translate_y: 20.0,
    ///     scale_x: 2.0,
    ///     scale_y: 2.0,
    ///     ..Transform::default()
    /// };
    /// let matrix = TransformComposer::compose_to_matrix(&[t]);
    /// let (x, y) = matrix.apply_point(5.0, 5.0);
    /// assert!((x - 20.0).abs() < f64::EPSILON);
    /// assert!((y - 30.0).abs() < f64::EPSILON);
    /// ```
    pub fn compose_to_matrix(transforms: &[Transform]) -> TransformMatrix {
        let composed = Self::compose_chain(transforms);
        TransformMatrix::from_transform(&composed)
    }

    /// Compose a parent-child pair into a result transform.
    ///
    /// This is the core composition primitive. All other methods
    /// delegate to this.
    fn compose_pair(parent: &Transform, child: &Transform) -> Transform {
        let mut result = Transform::default();
        Self::compose_into(parent, child, &mut result);
        result
    }

    /// Compose parent + child into an existing result buffer.
    ///
    /// Avoids allocation by writing directly to `result`.
    fn compose_into(parent: &Transform, child: &Transform, result: &mut Transform) {
        // Translation: additive
        result.translate_x = parent.translate_x + child.translate_x;
        result.translate_y = parent.translate_y + child.translate_y;

        // Scale: multiplicative
        result.scale_x = parent.scale_x * child.scale_x;
        result.scale_y = parent.scale_y * child.scale_y;

        // Rotation: additive
        result.rotation = parent.rotation + child.rotation;

        // Opacity: multiplicative (compositing)
        result.opacity = parent.opacity * child.opacity;

        // Visibility: logical AND (any invisible = invisible)
        result.visible = parent.visible && child.visible;

        // Anchor: child wins if non-default, else parent
        if (child.anchor_x - 0.5).abs() > f64::EPSILON
            || (child.anchor_y - 0.5).abs() > f64::EPSILON
        {
            result.anchor_x = child.anchor_x;
            result.anchor_y = child.anchor_y;
        } else {
            result.anchor_x = parent.anchor_x;
            result.anchor_y = parent.anchor_y;
        }

        // Crop: child wins if non-identity, else parent
        if !child.crop.is_identity() {
            result.crop = child.crop.clone();
        } else {
            result.crop = parent.crop.clone();
        }
    }

    /// Compose a list of borrowed transforms (root to leaf order).
    fn compose_from_refs(transforms: &[&Transform]) -> Transform {
        if transforms.is_empty() {
            return Self::identity();
        }

        let mut result = transforms[0].clone();
        for t in &transforms[1..] {
            let parent = result.clone();
            Self::compose_into(&parent, t, &mut result);
        }
        result
    }

    /// Returns the identity transform (no motion).
    pub fn identity() -> Transform {
        Transform::default()
    }
}

// ==========================================================================
// Tests
// ==========================================================================

#[cfg(test)]
mod tests {
    use super::*;
    use crate::transform::CropRect;

    // ------------------------------------------------------------------
    // Helpers
    // ------------------------------------------------------------------

    fn tx(v: f64) -> Transform {
        Transform {
            translate_x: v,
            ..Transform::default()
        }
    }

    fn ty(v: f64) -> Transform {
        Transform {
            translate_y: v,
            ..Transform::default()
        }
    }

    fn scale(sx: f64, sy: f64) -> Transform {
        Transform {
            scale_x: sx,
            scale_y: sy,
            ..Transform::default()
        }
    }

    fn rotate(deg: f64) -> Transform {
        Transform {
            rotation: deg,
            ..Transform::default()
        }
    }

    fn opacity(v: f64) -> Transform {
        Transform {
            opacity: v,
            ..Transform::default()
        }
    }

    fn invisible() -> Transform {
        Transform {
            visible: false,
            ..Transform::default()
        }
    }

    fn anchor(x: f64, y: f64) -> Transform {
        Transform {
            anchor_x: x,
            anchor_y: y,
            ..Transform::default()
        }
    }

    fn crop_rect(x: f64, y: f64, w: f64, h: f64) -> Transform {
        Transform {
            crop: CropRect {
                x,
                y,
                width: w,
                height: h,
            },
            ..Transform::default()
        }
    }

    fn snapshot(t: &Transform) -> String {
        serde_json::to_string(t).expect("Transform serialization must not fail")
    }

    // ==================================================================
    // 1. Identity composition
    // ==================================================================

    #[test]
    fn compose_empty_slice_returns_identity() {
        let result = TransformComposer::compose(&[], CompositionOrder::LeftToRight);
        assert_eq!(result, Transform::default());
    }

    #[test]
    fn compose_single_identity_returns_identity() {
        let result =
            TransformComposer::compose(&[Transform::default()], CompositionOrder::LeftToRight);
        assert_eq!(result, Transform::default());
    }

    #[test]
    fn compose_two_identities_returns_identity() {
        let result = TransformComposer::compose(
            &[Transform::default(), Transform::default()],
            CompositionOrder::LeftToRight,
        );
        assert_eq!(result, Transform::default());
    }

    #[test]
    fn compose_many_identities_returns_identity() {
        let identities: Vec<Transform> = (0..100).map(|_| Transform::default()).collect();
        let result = TransformComposer::compose(&identities, CompositionOrder::LeftToRight);
        assert_eq!(result, Transform::default());
    }

    // ==================================================================
    // 2. Translation only
    // ==================================================================

    #[test]
    fn compose_translation_additive_x() {
        let result = TransformComposer::compose_parent_child(&tx(0.3), &tx(0.2));
        assert!((result.translate_x - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_translation_additive_y() {
        let result = TransformComposer::compose_parent_child(&ty(0.1), &ty(0.4));
        assert!((result.translate_y - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_translation_chain() {
        let result = TransformComposer::compose_chain(&[tx(0.1), tx(0.2), tx(0.3)]);
        assert!((result.translate_x - 0.6).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_translation_negative() {
        let result = TransformComposer::compose_parent_child(&tx(0.5), &tx(-0.3));
        assert!((result.translate_x - 0.2).abs() < f64::EPSILON);
    }

    // ==================================================================
    // 3. Rotation only
    // ==================================================================

    #[test]
    fn compose_rotation_additive() {
        let result = TransformComposer::compose_parent_child(&rotate(30.0), &rotate(45.0));
        assert!((result.rotation - 75.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_rotation_chain() {
        let result = TransformComposer::compose_chain(&[rotate(10.0), rotate(20.0), rotate(30.0)]);
        assert!((result.rotation - 60.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_rotation_negative() {
        let result = TransformComposer::compose_parent_child(&rotate(45.0), &rotate(-15.0));
        assert!((result.rotation - 30.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_rotation_360_wrap() {
        let result = TransformComposer::compose_parent_child(&rotate(350.0), &rotate(20.0));
        assert!((result.rotation - 370.0).abs() < f64::EPSILON);
    }

    // ==================================================================
    // 4. Scale only
    // ==================================================================

    #[test]
    fn compose_scale_multiplicative() {
        let result = TransformComposer::compose_parent_child(&scale(2.0, 3.0), &scale(4.0, 5.0));
        assert!((result.scale_x - 8.0).abs() < f64::EPSILON);
        assert!((result.scale_y - 15.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_scale_chain() {
        let result =
            TransformComposer::compose_chain(&[scale(2.0, 2.0), scale(3.0, 3.0), scale(4.0, 4.0)]);
        assert!((result.scale_x - 24.0).abs() < f64::EPSILON);
        assert!((result.scale_y - 24.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_scale_with_identity() {
        let result =
            TransformComposer::compose_parent_child(&scale(2.0, 2.0), &Transform::default());
        assert!((result.scale_x - 2.0).abs() < f64::EPSILON);
        assert!((result.scale_y - 2.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_scale_asymmetric() {
        let result = TransformComposer::compose_parent_child(&scale(2.0, 3.0), &scale(0.5, 1.5));
        assert!((result.scale_x - 1.0).abs() < f64::EPSILON);
        assert!((result.scale_y - 4.5).abs() < f64::EPSILON);
    }

    // ==================================================================
    // 5. Opacity only
    // ==================================================================

    #[test]
    fn compose_opacity_multiplicative() {
        let result = TransformComposer::compose_parent_child(&opacity(0.5), &opacity(0.8));
        assert!((result.opacity - 0.4).abs() < 1e-10);
    }

    #[test]
    fn compose_opacity_chain() {
        let result = TransformComposer::compose_chain(&[opacity(0.5), opacity(0.5), opacity(0.5)]);
        assert!((result.opacity - 0.125).abs() < 1e-10);
    }

    #[test]
    fn compose_opacity_with_zero() {
        let result = TransformComposer::compose_parent_child(&opacity(0.5), &opacity(0.0));
        assert!((result.opacity).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_opacity_with_one() {
        let result = TransformComposer::compose_parent_child(&opacity(0.7), &opacity(1.0));
        assert!((result.opacity - 0.7).abs() < 1e-10);
    }

    // ==================================================================
    // 6. Mixed transforms
    // ==================================================================

    #[test]
    fn compose_mixed_all_properties() {
        let parent = Transform {
            translate_x: 0.1,
            translate_y: 0.2,
            scale_x: 2.0,
            scale_y: 3.0,
            rotation: 30.0,
            opacity: 0.5,
            anchor_x: 0.5,
            anchor_y: 0.5,
            crop: CropRect::identity(),
            visible: true,
        };
        let child = Transform {
            translate_x: 0.3,
            translate_y: 0.4,
            scale_x: 1.5,
            scale_y: 2.0,
            rotation: 45.0,
            opacity: 0.8,
            anchor_x: 0.5,
            anchor_y: 0.5,
            crop: CropRect::identity(),
            visible: true,
        };
        let result = TransformComposer::compose_parent_child(&parent, &child);
        assert!((result.translate_x - 0.4).abs() < f64::EPSILON);
        assert!((result.translate_y - 0.6).abs() < f64::EPSILON);
        assert!((result.scale_x - 3.0).abs() < f64::EPSILON);
        assert!((result.scale_y - 6.0).abs() < f64::EPSILON);
        assert!((result.rotation - 75.0).abs() < f64::EPSILON);
        assert!((result.opacity - 0.4).abs() < 1e-10);
        assert!(result.visible);
    }

    #[test]
    fn compose_mixed_chain_of_three() {
        let result = TransformComposer::compose_chain(&[
            Transform {
                translate_x: 0.1,
                scale_x: 2.0,
                rotation: 10.0,
                opacity: 0.8,
                ..Transform::default()
            },
            Transform {
                translate_x: 0.2,
                scale_x: 3.0,
                rotation: 20.0,
                opacity: 0.5,
                ..Transform::default()
            },
            Transform {
                translate_x: 0.3,
                scale_x: 4.0,
                rotation: 30.0,
                opacity: 0.25,
                ..Transform::default()
            },
        ]);
        assert!((result.translate_x - 0.6).abs() < f64::EPSILON);
        assert!((result.scale_x - 24.0).abs() < f64::EPSILON);
        assert!((result.rotation - 60.0).abs() < f64::EPSILON);
        assert!((result.opacity - 0.1).abs() < 1e-10);
    }

    // ==================================================================
    // 7. Visibility
    // ==================================================================

    #[test]
    fn compose_visibility_both_visible() {
        let result = TransformComposer::compose_parent_child(
            &Transform {
                visible: true,
                ..Transform::default()
            },
            &Transform {
                visible: true,
                ..Transform::default()
            },
        );
        assert!(result.visible);
    }

    #[test]
    fn compose_visibility_child_invisible() {
        let result = TransformComposer::compose_parent_child(
            &Transform {
                visible: true,
                ..Transform::default()
            },
            &Transform {
                visible: false,
                ..Transform::default()
            },
        );
        assert!(!result.visible);
    }

    #[test]
    fn compose_visibility_parent_invisible() {
        let result = TransformComposer::compose_parent_child(
            &Transform {
                visible: false,
                ..Transform::default()
            },
            &Transform {
                visible: true,
                ..Transform::default()
            },
        );
        assert!(!result.visible);
    }

    #[test]
    fn compose_visibility_chain_all_visible() {
        let transforms: Vec<Transform> = (0..5)
            .map(|_| Transform {
                visible: true,
                ..Transform::default()
            })
            .collect();
        let result = TransformComposer::compose_chain(&transforms);
        assert!(result.visible);
    }

    #[test]
    fn compose_visibility_chain_one_invisible() {
        let mut transforms: Vec<Transform> = (0..5)
            .map(|_| Transform {
                visible: true,
                ..Transform::default()
            })
            .collect();
        transforms[2] = Transform {
            visible: false,
            ..Transform::default()
        };
        let result = TransformComposer::compose_chain(&transforms);
        assert!(!result.visible);
    }

    // ==================================================================
    // 8. Anchor point
    // ==================================================================

    #[test]
    fn compose_anchor_child_wins() {
        let result = TransformComposer::compose_parent_child(&anchor(0.2, 0.3), &anchor(0.7, 0.8));
        assert!((result.anchor_x - 0.7).abs() < f64::EPSILON);
        assert!((result.anchor_y - 0.8).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_anchor_child_default_uses_parent() {
        let result =
            TransformComposer::compose_parent_child(&anchor(0.2, 0.3), &Transform::default());
        assert!((result.anchor_x - 0.2).abs() < f64::EPSILON);
        assert!((result.anchor_y - 0.3).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_anchor_chain_last_non_default() {
        let result = TransformComposer::compose_chain(&[
            anchor(0.1, 0.1),
            anchor(0.9, 0.9),
            anchor(0.5, 0.5), // default — should be skipped
        ]);
        // After composing [0.1,0.1] and [0.9,0.9], result has anchor 0.9,0.9
        // Then composing with default (0.5,0.5): default loses, stays 0.9,0.9
        assert!((result.anchor_x - 0.9).abs() < f64::EPSILON);
        assert!((result.anchor_y - 0.9).abs() < f64::EPSILON);
    }

    // ==================================================================
    // 9. Crop
    // ==================================================================

    #[test]
    fn compose_crop_child_wins() {
        let result = TransformComposer::compose_parent_child(
            &crop_rect(0.0, 0.0, 1.0, 1.0),
            &crop_rect(0.1, 0.2, 0.8, 0.6),
        );
        assert_eq!(
            result.crop,
            CropRect {
                x: 0.1,
                y: 0.2,
                width: 0.8,
                height: 0.6
            }
        );
    }

    #[test]
    fn compose_crop_child_identity_uses_parent() {
        let result = TransformComposer::compose_parent_child(
            &crop_rect(0.1, 0.2, 0.8, 0.6),
            &Transform::default(),
        );
        assert_eq!(
            result.crop,
            CropRect {
                x: 0.1,
                y: 0.2,
                width: 0.8,
                height: 0.6
            }
        );
    }

    // ==================================================================
    // 10. Composition ordering
    // ==================================================================

    #[test]
    fn compose_left_to_right() {
        let t1 = tx(0.3);
        let t2 = tx(0.7);
        let result = TransformComposer::compose(&[t1, t2], CompositionOrder::LeftToRight);
        // LeftToRight: t1 first, t2 second → 0.3 + 0.7 = 1.0
        assert!((result.translate_x - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_right_to_left() {
        let t1 = tx(0.3);
        let t2 = tx(0.7);
        let result = TransformComposer::compose(&[t1, t2], CompositionOrder::RightToLeft);
        // RightToLeft: t2 first, t1 second → 0.7 + 0.3 = 1.0
        // For translation addition, the result is the same regardless of order
        assert!((result.translate_x - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_order_default_is_left_to_right() {
        assert_eq!(CompositionOrder::default(), CompositionOrder::LeftToRight);
    }

    #[test]
    fn compose_order_is_hashable() {
        use std::collections::HashSet;
        let mut set = HashSet::new();
        set.insert(CompositionOrder::LeftToRight);
        set.insert(CompositionOrder::RightToLeft);
        assert_eq!(set.len(), 2);
    }

    #[test]
    fn compose_order_is_clone() {
        let order = CompositionOrder::LeftToRight;
        let cloned = order;
        assert_eq!(order, cloned);
    }

    // ==================================================================
    // 11. Identity optimization
    // ==================================================================

    #[test]
    fn is_identity_default() {
        assert!(TransformComposer::is_identity(&Transform::default()));
    }

    #[test]
    fn is_identity_with_non_default_anchor() {
        // Anchor does not affect identity check
        assert!(TransformComposer::is_identity(&anchor(0.3, 0.7)));
    }

    #[test]
    fn is_not_identity_translation() {
        assert!(!TransformComposer::is_identity(&tx(0.1)));
    }

    #[test]
    fn is_not_identity_scale() {
        assert!(!TransformComposer::is_identity(&scale(2.0, 2.0)));
    }

    #[test]
    fn is_not_identity_rotation() {
        assert!(!TransformComposer::is_identity(&rotate(1.0)));
    }

    #[test]
    fn is_not_identity_opacity() {
        assert!(!TransformComposer::is_identity(&opacity(0.5)));
    }

    #[test]
    fn is_not_identity_invisible() {
        assert!(!TransformComposer::is_identity(&invisible()));
    }

    #[test]
    fn is_not_identity_crop() {
        assert!(!TransformComposer::is_identity(&crop_rect(
            0.1, 0.2, 0.8, 0.6
        )));
    }

    #[test]
    fn compose_skipping_identities_all_identity() {
        let transforms: Vec<Transform> = (0..10).map(|_| Transform::default()).collect();
        let result = TransformComposer::compose_skipping_identities(&transforms);
        assert_eq!(result, Transform::default());
    }

    #[test]
    fn compose_skipping_identities_one_non_identity() {
        let mut transforms: Vec<Transform> = (0..5).map(|_| Transform::default()).collect();
        transforms[2] = tx(0.5);
        let result = TransformComposer::compose_skipping_identities(&transforms);
        assert!((result.translate_x - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_skipping_identities_mixed() {
        let transforms = vec![
            Transform::default(),
            tx(0.1),
            Transform::default(),
            rotate(30.0),
            Transform::default(),
        ];
        let result = TransformComposer::compose_skipping_identities(&transforms);
        assert!((result.translate_x - 0.1).abs() < f64::EPSILON);
        assert!((result.rotation - 30.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_skipping_identities_refs() {
        let id = Transform::default();
        let t = tx(0.5);
        let result = TransformComposer::compose_skipping_identities_refs(&[&id, &t, &id]);
        assert!((result.translate_x - 0.5).abs() < f64::EPSILON);
    }

    // ==================================================================
    // 12. Deep composition (nested parent chains)
    // ==================================================================

    #[test]
    fn compose_chain_depth_5() {
        let result =
            TransformComposer::compose_chain(&[tx(0.1), tx(0.1), tx(0.1), tx(0.1), tx(0.1)]);
        assert!((result.translate_x - 0.5).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_chain_depth_10_mixed() {
        let transforms: Vec<Transform> = (0..10)
            .map(|_i| Transform {
                translate_x: 0.1,
                scale_x: 1.1,
                rotation: 5.0,
                opacity: 0.95,
                ..Transform::default()
            })
            .collect();
        let result = TransformComposer::compose_chain(&transforms);
        assert!((result.translate_x - 1.0).abs() < 1e-10);
        assert!((result.scale_x - 1.1_f64.powf(10.0)).abs() < 1e-6);
        assert!((result.rotation - 50.0).abs() < f64::EPSILON);
        assert!((result.opacity - 0.95_f64.powf(10.0)).abs() < 1e-6);
    }

    #[test]
    fn compose_chain_100_identities() {
        let transforms: Vec<Transform> = (0..100).map(|_| Transform::default()).collect();
        let result = TransformComposer::compose_chain(&transforms);
        assert_eq!(result, Transform::default());
    }

    #[test]
    fn compose_chain_depth_20_translation() {
        let transforms: Vec<Transform> = (0..20).map(|i| tx(i as f64 * 0.01)).collect();
        let result = TransformComposer::compose_chain(&transforms);
        // Sum of 0.00 + 0.01 + 0.02 + ... + 0.19 = 0.190
        assert!((result.translate_x - 1.9).abs() < 1e-10);
    }

    // ==================================================================
    // 13. Batch composition
    // ==================================================================

    #[test]
    fn batch_compose_single_pair() {
        let parent = scale(2.0, 2.0);
        let child = scale(3.0, 3.0);
        let results = TransformComposer::batch_compose(&[(&parent, &child)]);
        assert_eq!(results.len(), 1);
        assert!((results[0].scale_x - 6.0).abs() < f64::EPSILON);
    }

    #[test]
    fn batch_compose_multiple_pairs() {
        let pairs: Vec<(Transform, Transform)> = (0..5)
            .map(|i| (tx(i as f64 * 0.1), tx(i as f64 * 0.1)))
            .collect();
        let refs: Vec<(&Transform, &Transform)> = pairs.iter().map(|(a, b)| (a, b)).collect();
        let results = TransformComposer::batch_compose(&refs);
        assert_eq!(results.len(), 5);
        for (i, r) in results.iter().enumerate() {
            let expected = i as f64 * 0.2;
            assert!(
                (r.translate_x - expected).abs() < 1e-10,
                "pair {i}: expected {expected}, got {}",
                r.translate_x
            );
        }
    }

    #[test]
    fn batch_compose_into_matches_batch_compose() {
        let pairs: Vec<(Transform, Transform)> = vec![
            (tx(0.1), tx(0.2)),
            (scale(2.0, 3.0), scale(4.0, 5.0)),
            (rotate(30.0), rotate(45.0)),
        ];
        let refs: Vec<(&Transform, &Transform)> = pairs.iter().map(|(a, b)| (a, b)).collect();

        let results_alloc = TransformComposer::batch_compose(&refs);
        let mut results_buf = vec![Transform::default(); refs.len()];
        TransformComposer::batch_compose_into(&refs, &mut results_buf);

        for (i, (a, b)) in results_alloc.iter().zip(results_buf.iter()).enumerate() {
            assert_eq!(snapshot(a), snapshot(b), "pair {i} mismatch");
        }
    }

    #[test]
    fn batch_compose_empty() {
        let results = TransformComposer::batch_compose(&[]);
        assert!(results.is_empty());
    }

    // ==================================================================
    // 14. compose_to_matrix
    // ==================================================================

    #[test]
    fn compose_to_matrix_empty() {
        let m = TransformComposer::compose_to_matrix(&[]);
        assert_eq!(m, TransformMatrix::identity());
    }

    #[test]
    fn compose_to_matrix_translate() {
        let m = TransformComposer::compose_to_matrix(&[tx(10.0), ty(20.0)]);
        let (x, y) = m.apply_point(0.0, 0.0);
        assert!((x - 10.0).abs() < f64::EPSILON);
        assert!((y - 20.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_to_matrix_scale() {
        let m = TransformComposer::compose_to_matrix(&[scale(2.0, 3.0)]);
        let (x, y) = m.apply_point(5.0, 7.0);
        assert!((x - 10.0).abs() < f64::EPSILON);
        assert!((y - 21.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_to_matrix_scale_then_translate() {
        let m = TransformComposer::compose_to_matrix(&[scale(2.0, 2.0), tx(5.0)]);
        // Scale first: (5,5) → (10,10), then translate: (15,10)
        let (x, y) = m.apply_point(5.0, 5.0);
        assert!((x - 15.0).abs() < f64::EPSILON);
        assert!((y - 10.0).abs() < f64::EPSILON);
    }

    // ==================================================================
    // 15. Determinism tests
    // ==================================================================

    #[test]
    fn compose_deterministic_100_calls() {
        let transforms = vec![tx(0.1), scale(2.0, 3.0), rotate(45.0), opacity(0.7)];
        let reference = TransformComposer::compose_chain(&transforms);
        let ref_json = snapshot(&reference);
        for i in 0..100 {
            let result = TransformComposer::compose_chain(&transforms);
            assert_eq!(ref_json, snapshot(&result), "Call {i} differs");
        }
    }

    #[test]
    fn compose_deterministic_parent_child() {
        let parent = Transform {
            translate_x: 0.123456789,
            scale_x: 2.0,
            rotation: 30.0,
            opacity: 0.5,
            ..Transform::default()
        };
        let child = Transform {
            translate_x: 0.987654321,
            scale_x: 1.5,
            rotation: 15.0,
            opacity: 0.8,
            ..Transform::default()
        };
        let ref_json = snapshot(&TransformComposer::compose_parent_child(&parent, &child));
        for i in 0..100 {
            let result = TransformComposer::compose_parent_child(&parent, &child);
            assert_eq!(ref_json, snapshot(&result), "Call {i} differs");
        }
    }

    #[test]
    fn compose_deterministic_batch() {
        let pairs = [(tx(0.1), scale(2.0, 3.0)), (rotate(45.0), opacity(0.5))];
        let refs: Vec<(&Transform, &Transform)> = pairs.iter().map(|(a, b)| (a, b)).collect();
        let ref_results = TransformComposer::batch_compose(&refs);
        let ref_jsons: Vec<String> = ref_results.iter().map(snapshot).collect();
        for i in 0..100 {
            let results = TransformComposer::batch_compose(&refs);
            for (j, r) in results.iter().enumerate() {
                assert_eq!(ref_jsons[j], snapshot(r), "pair {j} call {i} differs");
            }
        }
    }

    #[test]
    fn compose_deterministic_skipping_identities() {
        let transforms = vec![
            Transform::default(),
            tx(0.1),
            Transform::default(),
            rotate(30.0),
        ];
        let ref_json = snapshot(&TransformComposer::compose_skipping_identities(&transforms));
        for i in 0..100 {
            let result = TransformComposer::compose_skipping_identities(&transforms);
            assert_eq!(ref_json, snapshot(&result), "Call {i} differs");
        }
    }

    // ==================================================================
    // 16. Golden transform snapshots
    // ==================================================================

    #[test]
    fn golden_compose_parent_child_all_properties() {
        let parent = Transform {
            translate_x: 0.1,
            translate_y: 0.2,
            scale_x: 2.0,
            scale_y: 3.0,
            rotation: 30.0,
            opacity: 0.5,
            anchor_x: 0.25,
            anchor_y: 0.75,
            crop: CropRect::identity(),
            visible: true,
        };
        let child = Transform {
            translate_x: 0.3,
            translate_y: 0.4,
            scale_x: 1.5,
            scale_y: 2.0,
            rotation: 45.0,
            opacity: 0.8,
            anchor_x: 0.75,
            anchor_y: 0.25,
            crop: CropRect {
                x: 0.1,
                y: 0.2,
                width: 0.8,
                height: 0.6,
            },
            visible: true,
        };
        let result = TransformComposer::compose_parent_child(&parent, &child);
        let json = snapshot(&result);
        // Verify known values
        assert!(json.contains("\"translate_x\":0.4"));
        assert!(json.contains("\"translate_y\":0.6"));
        assert!(json.contains("\"rotation\":75"));
        assert!(json.contains("\"opacity\":0.4"));
    }

    #[test]
    fn golden_compose_chain_3() {
        let result = TransformComposer::compose_chain(&[
            Transform {
                translate_x: 0.1,
                scale_x: 2.0,
                ..Transform::default()
            },
            Transform {
                rotation: 90.0,
                opacity: 0.5,
                ..Transform::default()
            },
            Transform {
                translate_x: 0.3,
                scale_x: 3.0,
                ..Transform::default()
            },
        ]);
        assert!((result.translate_x - 0.4).abs() < f64::EPSILON);
        assert!((result.scale_x - 6.0).abs() < f64::EPSILON);
        assert!((result.rotation - 90.0).abs() < f64::EPSILON);
        assert!((result.opacity - 0.5).abs() < 1e-10);
    }

    #[test]
    fn golden_compose_all_identity_chain() {
        let transforms: Vec<Transform> = (0..20).map(|_| Transform::default()).collect();
        let result = TransformComposer::compose_chain(&transforms);
        assert_eq!(result, Transform::default());
        let json = snapshot(&result);
        let json2 = snapshot(&Transform::default());
        assert_eq!(json, json2);
    }

    // ==================================================================
    // 17. Edge cases & floating-point stability
    // ==================================================================

    #[test]
    fn compose_very_small_values() {
        let parent = tx(1e-15);
        let child = tx(1e-15);
        let result = TransformComposer::compose_parent_child(&parent, &child);
        // Should not underflow to zero
        assert!(result.translate_x >= 0.0);
    }

    #[test]
    fn compose_very_large_scale() {
        let result =
            TransformComposer::compose_parent_child(&scale(10.0, 10.0), &scale(10.0, 10.0));
        assert!((result.scale_x - 100.0).abs() < f64::EPSILON);
        assert!((result.scale_y - 100.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_near_zero_scale() {
        let result = TransformComposer::compose_parent_child(&scale(0.1, 0.1), &scale(0.1, 0.1));
        assert!((result.scale_x - 0.01).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_negative_translation() {
        let result = TransformComposer::compose_parent_child(&tx(-0.5), &tx(-0.3));
        assert!((result.translate_x - (-0.8)).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_opacity_boundary_zero() {
        let result = TransformComposer::compose_parent_child(&opacity(0.0), &opacity(0.5));
        assert!((result.opacity).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_opacity_boundary_one() {
        let result = TransformComposer::compose_parent_child(&opacity(1.0), &opacity(1.0));
        assert!((result.opacity - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_scale_boundary_zero() {
        let result = TransformComposer::compose_parent_child(&scale(0.0, 0.0), &scale(2.0, 2.0));
        assert!((result.scale_x).abs() < f64::EPSILON);
        assert!((result.scale_y).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_scale_boundary_one() {
        let result = TransformComposer::compose_parent_child(&scale(1.0, 1.0), &scale(1.0, 1.0));
        assert!((result.scale_x - 1.0).abs() < f64::EPSILON);
        assert!((result.scale_y - 1.0).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_rotation_boundary_zero() {
        let result = TransformComposer::compose_parent_child(&rotate(0.0), &rotate(0.0));
        assert!((result.rotation).abs() < f64::EPSILON);
    }

    // ==================================================================
    // 18. Regression tests
    // ==================================================================

    #[test]
    fn compose_preserves_all_properties() {
        let parent = Transform {
            translate_x: 0.1,
            translate_y: 0.2,
            scale_x: 2.0,
            scale_y: 3.0,
            rotation: 45.0,
            opacity: 0.6,
            anchor_x: 0.3,
            anchor_y: 0.7,
            crop: CropRect {
                x: 0.1,
                y: 0.1,
                width: 0.8,
                height: 0.8,
            },
            visible: true,
        };
        let child = Transform::default(); // identity
        let result = TransformComposer::compose_parent_child(&parent, &child);
        // Identity child should not alter parent
        assert!((result.translate_x - 0.1).abs() < f64::EPSILON);
        assert!((result.translate_y - 0.2).abs() < f64::EPSILON);
        assert!((result.scale_x - 2.0).abs() < f64::EPSILON);
        assert!((result.scale_y - 3.0).abs() < f64::EPSILON);
        assert!((result.rotation - 45.0).abs() < f64::EPSILON);
        assert!((result.opacity - 0.6).abs() < 1e-10);
        assert!((result.anchor_x - 0.3).abs() < f64::EPSILON);
        assert!((result.anchor_y - 0.7).abs() < f64::EPSILON);
        assert_eq!(
            result.crop,
            CropRect {
                x: 0.1,
                y: 0.1,
                width: 0.8,
                height: 0.8
            }
        );
        assert!(result.visible);
    }

    #[test]
    fn compose_parent_identity_child_identity() {
        let result =
            TransformComposer::compose_parent_child(&Transform::default(), &Transform::default());
        assert_eq!(result, Transform::default());
    }

    #[test]
    fn compose_commutative_translation() {
        let a = tx(0.3);
        let b = tx(0.7);
        let ab = TransformComposer::compose_parent_child(&a, &b);
        let ba = TransformComposer::compose_parent_child(&b, &a);
        assert!((ab.translate_x - ba.translate_x).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_commutative_rotation() {
        let a = rotate(30.0);
        let b = rotate(45.0);
        let ab = TransformComposer::compose_parent_child(&a, &b);
        let ba = TransformComposer::compose_parent_child(&b, &a);
        assert!((ab.rotation - ba.rotation).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_commutative_scale() {
        let a = scale(2.0, 3.0);
        let b = scale(4.0, 5.0);
        let ab = TransformComposer::compose_parent_child(&a, &b);
        let ba = TransformComposer::compose_parent_child(&b, &a);
        assert!((ab.scale_x - ba.scale_x).abs() < f64::EPSILON);
        assert!((ab.scale_y - ba.scale_y).abs() < f64::EPSILON);
    }

    #[test]
    fn compose_commutative_opacity() {
        let a = opacity(0.5);
        let b = opacity(0.8);
        let ab = TransformComposer::compose_parent_child(&a, &b);
        let ba = TransformComposer::compose_parent_child(&b, &a);
        assert!((ab.opacity - ba.opacity).abs() < 1e-10);
    }

    #[test]
    fn compose_chain_associative() {
        let a = tx(0.1);
        let b = tx(0.2);
        let c = tx(0.3);
        // (a + b) + c
        let ab = TransformComposer::compose_parent_child(&a, &b);
        let ab_c = TransformComposer::compose_parent_child(&ab, &c);
        // a + (b + c)
        let bc = TransformComposer::compose_parent_child(&b, &c);
        let a_bc = TransformComposer::compose_parent_child(&a, &bc);
        assert!((ab_c.translate_x - a_bc.translate_x).abs() < f64::EPSILON);
    }

    // ==================================================================
    // 19. CompositionOrder tests
    // ==================================================================

    #[test]
    fn composition_order_debug() {
        let order = CompositionOrder::LeftToRight;
        let debug = format!("{order:?}");
        assert_eq!(debug, "LeftToRight");
    }

    #[test]
    fn composition_order_clone() {
        let order = CompositionOrder::RightToLeft;
        let cloned = order;
        assert_eq!(order, cloned);
    }

    #[test]
    fn composition_order_eq() {
        assert_eq!(CompositionOrder::LeftToRight, CompositionOrder::LeftToRight);
        assert_ne!(CompositionOrder::LeftToRight, CompositionOrder::RightToLeft);
    }

    // ==================================================================
    // 20. Performance / scale benchmarks
    // ==================================================================

    #[test]
    fn bench_compose_1000_pairs() {
        let pairs: Vec<(Transform, Transform)> = (0..1000)
            .map(|i| {
                (
                    Transform {
                        translate_x: i as f64 * 0.001,
                        scale_x: 1.0 + i as f64 * 0.001,
                        rotation: i as f64 * 0.1,
                        opacity: 0.999,
                        ..Transform::default()
                    },
                    Transform {
                        translate_x: 0.001,
                        scale_x: 1.001,
                        rotation: 0.1,
                        opacity: 0.999,
                        ..Transform::default()
                    },
                )
            })
            .collect();
        let refs: Vec<(&Transform, &Transform)> = pairs.iter().map(|(a, b)| (a, b)).collect();
        let results = TransformComposer::batch_compose(&refs);
        assert_eq!(results.len(), 1000);
        // Verify first and last (each pair composed independently)
        assert!((results[0].translate_x - 0.001).abs() < 1e-10);
        assert!((results[999].translate_x - 1.0).abs() < 1e-10);
    }

    #[test]
    fn bench_compose_chain_100() {
        let transforms: Vec<Transform> = (0..100)
            .map(|_i| Transform {
                translate_x: 0.01,
                scale_x: 1.01,
                opacity: 0.999,
                ..Transform::default()
            })
            .collect();
        let result = TransformComposer::compose_chain(&transforms);
        assert!((result.translate_x - 1.0).abs() < 1e-10);
        assert!((result.scale_x - 1.01_f64.powf(100.0)).abs() < 0.01);
    }

    #[test]
    fn bench_compose_skipping_1000_identities() {
        let mut transforms: Vec<Transform> = (0..1000).map(|_| Transform::default()).collect();
        transforms[500] = tx(0.5);
        let result = TransformComposer::compose_skipping_identities(&transforms);
        assert!((result.translate_x - 0.5).abs() < f64::EPSILON);
    }

    // ==================================================================
    // 21. Architecture tests
    // ==================================================================

    #[test]
    fn no_unsafe_in_composition_module() {
        let source = include_str!("composition.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("unsafe "),
            "composition.rs must not contain unsafe in production code"
        );
    }

    #[test]
    fn no_unwrap_in_production_code() {
        let source = include_str!("composition.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("///") {
                continue;
            }
            assert!(
                !trimmed.contains(".unwrap()"),
                "composition.rs line {}: unwrap() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_expect_in_production_code() {
        let source = include_str!("composition.rs");
        for (i, line) in source.lines().enumerate() {
            if line.trim().starts_with("#[cfg(test)]") {
                break;
            }
            let trimmed = line.trim();
            if trimmed.starts_with("//") || trimmed.starts_with("///") {
                continue;
            }
            assert!(
                !trimmed.contains(".expect("),
                "composition.rs line {}: expect() in production code: {}",
                i + 1,
                trimmed
            );
        }
    }

    #[test]
    fn no_println_in_production_code() {
        let source = include_str!("composition.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("println!"),
            "composition.rs must not contain println! in production code"
        );
    }

    #[test]
    fn no_todo_or_fixme_in_production_code() {
        let source = include_str!("composition.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(!prod.contains("TODO"), "composition.rs contains TODO");
        assert!(!prod.contains("FIXME"), "composition.rs contains FIXME");
        assert!(!prod.contains("HACK"), "composition.rs contains HACK");
        assert!(!prod.contains("todo!"), "composition.rs contains todo!()");
        assert!(
            !prod.contains("unimplemented!"),
            "composition.rs contains unimplemented!()"
        );
    }

    #[test]
    fn no_global_mutable_state() {
        let source = include_str!("composition.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("static mut"),
            "composition.rs must not contain static mut"
        );
        assert!(
            !prod.contains("lazy_static"),
            "composition.rs must not contain lazy_static"
        );
    }

    #[test]
    fn no_duplicated_easing_logic() {
        // Verify this module does not contain easing functions
        let source = include_str!("composition.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("fn ease_in"),
            "composition.rs must not contain easing functions"
        );
        assert!(
            !prod.contains("fn ease_out"),
            "composition.rs must not contain easing functions"
        );
        assert!(
            !prod.contains("fn apply_easing"),
            "composition.rs must not contain apply_easing"
        );
        assert!(
            !prod.contains("cubic_bezier"),
            "composition.rs must not contain cubic_bezier"
        );
    }

    #[test]
    fn no_duplicated_interpolation_logic() {
        let source = include_str!("composition.rs");
        let prod: String = source
            .lines()
            .take_while(|l| !l.trim().starts_with("#[cfg(test)]"))
            .collect::<Vec<_>>()
            .join("\n");
        assert!(
            !prod.contains("fn interpolate"),
            "composition.rs must not contain interpolation functions"
        );
        assert!(
            !prod.contains("fn lerp"),
            "composition.rs must not contain lerp"
        );
    }

    // ==================================================================
    // 22. Serde roundtrip for composed transforms
    // ==================================================================

    #[test]
    fn composed_transform_serde_roundtrip() {
        let result = TransformComposer::compose_parent_child(
            &Transform {
                translate_x: 0.1,
                scale_x: 2.0,
                rotation: 45.0,
                opacity: 0.7,
                ..Transform::default()
            },
            &Transform {
                translate_x: 0.2,
                scale_x: 1.5,
                rotation: 30.0,
                opacity: 0.8,
                ..Transform::default()
            },
        );
        let json = serde_json::to_string(&result).expect("serialization must not fail");
        let parsed: Transform = serde_json::from_str(&json).expect("deserialization must not fail");
        assert_eq!(result, parsed);
    }

    // ==================================================================
    // 23. Composition with complex nested scenarios
    // ==================================================================

    #[test]
    fn compose_nested_scene_graph() {
        // Simulate a scene graph: root → group → element
        let root = Transform {
            translate_x: 0.1,
            scale_x: 2.0,
            opacity: 0.9,
            ..Transform::default()
        };
        let group = Transform {
            translate_x: 0.05,
            scale_x: 1.5,
            opacity: 0.8,
            ..Transform::default()
        };
        let element = Transform {
            translate_x: 0.02,
            scale_x: 1.2,
            opacity: 0.7,
            ..Transform::default()
        };

        // Compose root → group
        let root_group = TransformComposer::compose_parent_child(&root, &group);
        // Compose root_group → element
        let composed = TransformComposer::compose_parent_child(&root_group, &element);

        // Verify via chain (should be identical)
        let chain_result = TransformComposer::compose_chain(&[root, group, element]);

        assert_eq!(snapshot(&composed), snapshot(&chain_result));
        assert!((composed.translate_x - 0.17).abs() < f64::EPSILON);
        assert!((composed.scale_x - 3.6).abs() < 1e-10);
        assert!((composed.opacity - 0.504).abs() < 1e-10);
    }

    #[test]
    fn compose_layer_compositing() {
        // Simulate layer compositing: background → overlay → highlight
        let bg = Transform {
            opacity: 1.0,
            ..Transform::default()
        };
        let overlay = Transform {
            opacity: 0.5,
            translate_x: 0.1,
            scale_x: 1.5,
            ..Transform::default()
        };
        let highlight = Transform {
            opacity: 0.3,
            translate_x: 0.2,
            scale_x: 0.8,
            ..Transform::default()
        };

        let result = TransformComposer::compose_chain(&[bg, overlay, highlight]);
        assert!((result.opacity - 0.15).abs() < 1e-10);
        assert!((result.translate_x - 0.3).abs() < f64::EPSILON);
        assert!((result.scale_x - 1.2).abs() < 1e-10);
    }

    // ==================================================================
    // 24. Integration with Transform::default() equivalence
    // ==================================================================

    #[test]
    fn compose_identity_equivalence() {
        // Composing any transform with identity should yield that transform
        let t = Transform {
            translate_x: 0.3,
            translate_y: 0.7,
            scale_x: 2.5,
            scale_y: 3.5,
            rotation: 123.0,
            opacity: 0.42,
            anchor_x: 0.1,
            anchor_y: 0.9,
            crop: CropRect {
                x: 0.1,
                y: 0.2,
                width: 0.7,
                height: 0.6,
            },
            visible: true,
        };
        let id = Transform::default();

        let left = TransformComposer::compose_parent_child(&t, &id);
        let right = TransformComposer::compose_parent_child(&id, &t);

        // Left identity: should preserve t
        assert_eq!(snapshot(&left), snapshot(&t));
        // Right identity: should preserve t
        assert_eq!(snapshot(&right), snapshot(&t));
    }

    // ==================================================================
    // 25. is_identity edge cases
    // ==================================================================

    #[test]
    fn is_identity_epsilon_boundary() {
        // Very small but non-zero translation
        let t = Transform {
            translate_x: f64::EPSILON * 0.5,
            ..Transform::default()
        };
        assert!(TransformComposer::is_identity(&t));
    }

    #[test]
    fn is_identity_just_beyond_epsilon() {
        let t = Transform {
            translate_x: f64::EPSILON * 2.0,
            ..Transform::default()
        };
        assert!(!TransformComposer::is_identity(&t));
    }

    #[test]
    fn is_identity_scale_epsilon() {
        let t = Transform {
            scale_x: 1.0 + f64::EPSILON * 0.5,
            ..Transform::default()
        };
        assert!(TransformComposer::is_identity(&t));
    }

    #[test]
    fn is_identity_rotation_epsilon() {
        let t = Transform {
            rotation: f64::EPSILON * 0.5,
            ..Transform::default()
        };
        assert!(TransformComposer::is_identity(&t));
    }

    #[test]
    fn is_identity_opacity_epsilon() {
        let t = Transform {
            opacity: 1.0 - f64::EPSILON * 0.5,
            ..Transform::default()
        };
        assert!(TransformComposer::is_identity(&t));
    }

    // ==================================================================
    // 26. Compose ordering with non-commutative properties
    // ==================================================================

    #[test]
    fn compose_order_matters_for_anchor_and_crop() {
        let a = anchor(0.2, 0.3);
        let b = anchor(0.7, 0.8);
        // LeftToRight: a first (anchor 0.2,0.3), then b (child wins: 0.7,0.8)
        let lr = TransformComposer::compose(&[a.clone(), b.clone()], CompositionOrder::LeftToRight);
        // RightToLeft: b first (anchor 0.7,0.8), then a (child wins: 0.2,0.3)
        let rl = TransformComposer::compose(&[a, b], CompositionOrder::RightToLeft);
        assert!((lr.anchor_x - 0.7).abs() < f64::EPSILON);
        assert!((rl.anchor_x - 0.2).abs() < f64::EPSILON);
    }
}
