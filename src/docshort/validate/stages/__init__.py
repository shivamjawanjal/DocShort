"""Validation stage implementations for the AITL Validator.

Each stage is one domain of validation. Stages are composed into a
``ValidationPipeline`` and executed in deterministic order.

Stages implemented:

- **ProjectStage** (stage 1) - ``aitl_schema`` version, top-level field presence
- **StructureStage** (stage 2) - required keys, schema version, root layout,
  duplicate IDs, malformed collections
- **WorkflowStage** (stage 3) - workflow stage output completeness, dependency ordering
- **ScriptStage** (stage 4) - scene narration text, minimum scene count, duration bounds
- **SceneStage** (stage 5) - scene duration validity, track presence, transitions
- **TimelineStage** (stage 6) - segment type compatibility, bounds, duplicate IDs
- **NarrationStage** (stage 7) - word count vs duration, narration completeness,
  subtitle length
- **AssetStage** (stage 8) - asset references, URI validity, checksums
- **RendererStage** (stage 9) - renderer configuration, codec, resolution
- **CrossReferenceStage** (stage 10) - cross-module reference integrity
- **ExportStage** (stage 11) - export readiness, metadata, renderability

All 11 built-in stages are now implemented.  SummaryStage (stage 12)
is handled by the pipeline orchestrator.
"""

from docshort.validate.stages.asset_stage import AssetStage
from docshort.validate.stages.cross_reference_stage import CrossReferenceStage
from docshort.validate.stages.export_stage import ExportStage
from docshort.validate.stages.narration_stage import NarrationStage
from docshort.validate.stages.project_stage import ProjectStage
from docshort.validate.stages.renderer_stage import RendererStage
from docshort.validate.stages.scene_stage import SceneStage
from docshort.validate.stages.script_stage import ScriptStage
from docshort.validate.stages.structure_stage import StructureStage
from docshort.validate.stages.timeline_stage import TimelineStage
from docshort.validate.stages.workflow_stage import WorkflowStage

__all__ = [
    "AssetStage",
    "CrossReferenceStage",
    "ExportStage",
    "NarrationStage",
    "ProjectStage",
    "RendererStage",
    "SceneStage",
    "ScriptStage",
    "StructureStage",
    "TimelineStage",
    "WorkflowStage",
]
