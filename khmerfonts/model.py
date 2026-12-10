"""Shared dataclasses for khmerfonts."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

Severity = Literal["error", "warning", "info"]
CoverageSeverity = Literal["required", "recommended", "optional"]


@dataclass(frozen=True)
class InstanceConfig:
    """One static instance target to produce from a variable font."""

    name: str
    axes: dict[str, float]


@dataclass(frozen=True)
class VerificationConfig:
    """Verification configuration."""

    corpus: str


@dataclass(frozen=True)
class InstallConfig:
    """Installation configuration."""

    scope: Literal["user"]
    strategy: Literal["auto", "shell", "manual"]


@dataclass(frozen=True)
class Config:
    """Validated application configuration."""

    schema_version: int
    source: str | None
    output_directory: str
    family_name: str | None
    instances: tuple[InstanceConfig, ...]
    keep_scripts: tuple[str, ...]
    verification: VerificationConfig
    install: InstallConfig

    def to_dict(self) -> dict[str, Any]:
        """Serialize configuration to a plain dictionary."""
        return asdict(self)


@dataclass(frozen=True)
class Issue:
    """A single validation or inspection finding."""

    severity: Severity
    code: str
    message: str
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize issue to a plain dictionary."""
        return asdict(self)


@dataclass
class ValidationReport:
    """Collection of validation issues across inspection gates."""

    issues: list[Issue] = field(default_factory=list)

    def add(
        self,
        severity: Severity,
        code: str,
        message: str,
        detail: str | None = None,
    ) -> None:
        """Append a new issue to the report."""
        self.issues.append(
            Issue(severity=severity, code=code, message=message, detail=detail)
        )

    def extend(self, other: ValidationReport) -> None:
        """Append all issues from another ValidationReport."""
        self.issues.extend(other.issues)

    @property
    def errors(self) -> list[Issue]:
        """Return all error-severity issues."""
        return [issue for issue in self.issues if issue.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        """Return all warning-severity issues."""
        return [issue for issue in self.issues if issue.severity == "warning"]

    @property
    def infos(self) -> list[Issue]:
        """Return all info-severity issues."""
        return [issue for issue in self.issues if issue.severity == "info"]

    @property
    def is_valid(self) -> bool:
        """Return True when no error-severity issues exist."""
        return len(self.errors) == 0

    def to_dict(self) -> dict[str, Any]:
        """Serialize report to a plain dictionary."""
        return {
            "is_valid": self.is_valid,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "info_count": len(self.infos),
            "issues": [issue.to_dict() for issue in self.issues],
        }


@dataclass(frozen=True)
class AxisInfo:
    """Variable font design axis metadata."""

    tag: str
    name: str
    min_value: float
    default_value: float
    max_value: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class FontInfo:
    """Extracted metadata and structural summary of a loaded font."""

    path: str
    font_index: int | None
    tables: list[str]
    outline_format: str
    units_per_em: int | None
    glyph_count: int | None
    axes: list[AxisInfo]
    names: dict[str, str]
    weight_class: int | None
    width_class: int | None
    selection_flags: int | None
    embedding_permissions: int | None

    @property
    def is_variable(self) -> bool:
        """Return True if the font defines variation axes."""
        return len(self.axes) > 0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["is_variable"] = self.is_variable
        return data


@dataclass(frozen=True)
class CoverageGroupReport:
    """Unicode coverage result for one severity group."""

    severity: CoverageSeverity
    expected_count: int
    present: list[int]
    missing: list[int]
    notdef_mapped: list[int]

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "expected_count": self.expected_count,
            "present_count": len(self.present),
            "missing_count": len(self.missing),
            "notdef_mapped_count": len(self.notdef_mapped),
            "present": [f"U+{cp:04X}" for cp in self.present],
            "missing": [f"U+{cp:04X}" for cp in self.missing],
            "notdef_mapped": [f"U+{cp:04X}" for cp in self.notdef_mapped],
        }


@dataclass(frozen=True)
class CoverageReport:
    """Khmer Unicode coverage summary grouped by severity."""

    required: CoverageGroupReport
    recommended: CoverageGroupReport
    optional: CoverageGroupReport
    khmer_block_present_count: int
    khmer_symbols_present_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "khmer_block_present_count": self.khmer_block_present_count,
            "khmer_symbols_present_count": self.khmer_symbols_present_count,
            "required": self.required.to_dict(),
            "recommended": self.recommended.to_dict(),
            "optional": self.optional.to_dict(),
        }


@dataclass(frozen=True)
class TableLayoutSummary:
    """OpenType script, language, feature, and lookup summary for GSUB or GPOS."""

    present: bool
    scripts: dict[str, dict[str, list[str]]]
    features: list[str]
    lookup_types: list[int]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GdefSummary:
    """Summary of the GDEF table."""

    present: bool
    glyph_class_counts: dict[str, int]
    has_mark_attach_class_def: bool
    mark_glyph_set_count: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class InvalidGlyphReference:
    """A reference to a glyph name/ID that does not exist in the font."""

    table: str
    location: str
    glyph: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class LayoutReport:
    """Inspection summary of GSUB, GPOS, and GDEF tables."""

    gsub: TableLayoutSummary
    gpos: TableLayoutSummary
    gdef: GdefSummary
    invalid_glyph_references: list[InvalidGlyphReference]
    unclassified_mark_glyphs: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "gsub": self.gsub.to_dict(),
            "gpos": self.gpos.to_dict(),
            "gdef": self.gdef.to_dict(),
            "invalid_glyph_references": [
                ref.to_dict() for ref in self.invalid_glyph_references
            ],
            "unclassified_mark_glyphs": list(self.unclassified_mark_glyphs),
        }


@dataclass(frozen=True)
class InspectionReport:
    """Combined read-only inspection and validation output for a font file."""

    font_info: FontInfo
    coverage: CoverageReport
    layout: LayoutReport
    validation: ValidationReport

    def to_dict(self) -> dict[str, Any]:
        return {
            "font_info": self.font_info.to_dict(),
            "coverage": self.coverage.to_dict(),
            "layout": self.layout.to_dict(),
            "validation": self.validation.to_dict(),
        }


@dataclass(frozen=True)
class ProcessSpec:
    """Input of the processing pipeline (architecture.md, section 7.5).

    ``axes`` pins every design axis of a variable source font. ``keep_scripts``
    enables optional subsetting (``None`` means no subsetting). ``license_files``
    are the licence texts that accompany the source font. ``reserved_family_names``
    extends the built-in list of Windows family names that must not be reused.
    """

    family_name: str
    style_name: str = "Regular"
    axes: Mapping[str, float] | None = None
    keep_scripts: tuple[str, ...] | None = None
    license_files: tuple[Path, ...] = ()
    reserved_family_names: frozenset[str] = frozenset()
    postscript_family: str | None = None
    font_number: int | None = None


@dataclass(frozen=True)
class StepRecord:
    """The changes one pipeline operation made."""

    operation: str
    changes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"operation": self.operation, "changes": list(self.changes)}


@dataclass(frozen=True)
class ProcessReport:
    """Everything the pipeline did to one source font (no timestamps: deterministic)."""

    source_path: str
    source_sha256: str
    operations: tuple[str, ...]
    steps: tuple[StepRecord, ...]
    license: dict[str, Any]
    names: dict[str, Any]
    source_validation: ValidationReport
    output_validation: ValidationReport
    output_sha256: str
    output_glyph_count: int
    tool_versions: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_path": self.source_path,
            "source_sha256": self.source_sha256,
            "operations": list(self.operations),
            "steps": [step.to_dict() for step in self.steps],
            "license": self.license,
            "names": self.names,
            "source_validation": self.source_validation.to_dict(),
            "output_validation": self.output_validation.to_dict(),
            "output_sha256": self.output_sha256,
            "output_glyph_count": self.output_glyph_count,
            "tool_versions": dict(self.tool_versions),
        }


@dataclass(frozen=True)
class ShapedGlyph:
    """Single shaped glyph output from HarfBuzz."""

    glyph_id: int
    glyph_name: str
    cluster: int
    x_advance: int
    y_advance: int
    x_offset: int
    y_offset: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ShapedRun:
    """Shaped glyph sequence for one text string."""

    text: str
    upem: int
    glyphs: tuple[ShapedGlyph, ...]
    has_notdef: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "upem": self.upem,
            "has_notdef": self.has_notdef,
            "glyphs": [g.to_dict() for g in self.glyphs],
        }


@dataclass(frozen=True)
class ShapingCaseComparison:
    """Comparison between source and produced font shaping for one corpus case."""

    case_id: str
    category: str
    text: str
    matched: bool
    reason: str | None
    max_position_delta: float
    source_run: ShapedRun
    target_run: ShapedRun

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "category": self.category,
            "text": self.text,
            "matched": self.matched,
            "reason": self.reason,
            "max_position_delta": self.max_position_delta,
            "source_run": self.source_run.to_dict(),
            "target_run": self.target_run.to_dict(),
        }


@dataclass(frozen=True)
class ShapingReport:
    """Complete HarfBuzz shaping verification report (architecture.md, section 7.6)."""

    uharfbuzz_version: str
    corpus_name: str
    corpus_reviewed: bool
    position_tolerance_units: int
    total_cases: int
    passed_cases: int
    failed_cases: int
    passed: bool
    cases: tuple[ShapingCaseComparison, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "uharfbuzz_version": self.uharfbuzz_version,
            "corpus_name": self.corpus_name,
            "corpus_reviewed": self.corpus_reviewed,
            "position_tolerance_units": self.position_tolerance_units,
            "total_cases": self.total_cases,
            "passed_cases": self.passed_cases,
            "failed_cases": self.failed_cases,
            "passed": self.passed,
            "cases": [c.to_dict() for c in self.cases],
        }


@dataclass(frozen=True)
class BuildArtifact:
    """One exported font file and its validation/shaping reports."""

    style: str
    output_path: str
    output_sha256: str
    font_info: FontInfo
    process: ProcessReport
    shaping: ShapingReport

    def to_dict(self) -> dict[str, Any]:
        return {
            "style": self.style,
            "output_path": self.output_path,
            "output_sha256": self.output_sha256,
            "font_info": self.font_info.to_dict(),
            "process": self.process.to_dict(),
            "shaping": self.shaping.to_dict(),
        }


@dataclass(frozen=True)
class BuildReport:
    """Complete build-report.json payload (architecture.md, section 7.7)."""

    status: Literal["ok", "failed"]
    source_path: str
    source_sha256: str
    source_info: FontInfo | None
    family_name: str
    output_directory: str
    operations: tuple[str, ...]
    artifacts: tuple[BuildArtifact, ...]
    report_path: str
    tool_versions: dict[str, str]
    error: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "source_path": self.source_path,
            "source_sha256": self.source_sha256,
            "source_info": self.source_info.to_dict() if self.source_info else None,
            "family_name": self.family_name,
            "output_directory": self.output_directory,
            "operations": list(self.operations),
            "artifacts": [artifact.to_dict() for artifact in self.artifacts],
            "report_path": self.report_path,
            "tool_versions": dict(self.tool_versions),
            "error": self.error,
        }


@dataclass(frozen=True)
class EnvironmentInfo:
    """Windows and PowerShell runtime environment metadata."""

    os_name: str
    os_version: str
    build_number: int
    display_version: str
    powershell_version: str
    execution_policy: str
    is_elevated: bool
    local_appdata: str
    user_fonts_dir: str
    user_fonts_dir_exists: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class InstalledFontRecord:
    """One font registration observed in HKLM or HKCU."""

    scope: Literal["machine", "user"]
    registry_name: str
    family_name: str
    file_path: str
    file_exists: bool
    extracted_family: str | None = None
    extracted_subfamily: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class InventoryReport:
    """Read-only inventory of system and per-user Windows fonts."""

    system_font_dir: str
    user_font_dir: str
    system_font_files: tuple[str, ...]
    user_font_files: tuple[str, ...]
    registrations: tuple[InstalledFontRecord, ...]
    khmer_fonts: tuple[InstalledFontRecord, ...]
    duplicate_families: dict[str, tuple[str, ...]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "system_font_dir": self.system_font_dir,
            "user_font_dir": self.user_font_dir,
            "system_font_files": list(self.system_font_files),
            "user_font_files": list(self.user_font_files),
            "registrations": [r.to_dict() for r in self.registrations],
            "khmer_fonts": [k.to_dict() for k in self.khmer_fonts],
            "duplicate_families": {
                k: list(v) for k, v in self.duplicate_families.items()
            },
        }


@dataclass(frozen=True)
class CompatibilityFinding:
    """Single blocking or non-blocking compatibility finding."""

    blocking: bool
    code: str
    message: str
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CompatibilityReport:
    """Read-only Windows compatibility check result."""

    compatible: bool
    environment: EnvironmentInfo
    findings: tuple[CompatibilityFinding, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "compatible": self.compatible,
            "environment": self.environment.to_dict(),
            "findings": [f.to_dict() for f in self.findings],
        }


@dataclass(frozen=True)
class SystemStatusReport:
    """Combined read-only status report for the Windows font environment."""

    environment: EnvironmentInfo
    inventory: InventoryReport
    compatibility: CompatibilityReport

    def to_dict(self) -> dict[str, Any]:
        return {
            "environment": self.environment.to_dict(),
            "inventory": self.inventory.to_dict(),
            "compatibility": self.compatibility.to_dict(),
        }


@dataclass(frozen=True)
class ManifestEntry:
    """One per-user font installed and owned by khmerfonts."""

    entry_id: str
    family: str
    style: str
    file_path: str
    sha256: str
    registry_hive: str
    registry_key: str
    registry_value_name: str
    install_time: str
    backup_path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class JournalEntry:
    """Durable operation journal entry written before mutating system state."""

    operation_id: str
    operation: Literal["install", "remove", "backup", "restore"]
    state: Literal["planned", "completed", "rolled_back", "needs_attention"]
    timestamp: str
    target_family: str
    planned_changes: tuple[str, ...]
    completed_changes: tuple[str, ...]
    errors: tuple[str, ...]
    target_entries: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "operation_id": self.operation_id,
            "operation": self.operation,
            "state": self.state,
            "timestamp": self.timestamp,
            "target_family": self.target_family,
            "planned_changes": list(self.planned_changes),
            "completed_changes": list(self.completed_changes),
            "errors": list(self.errors),
            "target_entries": [dict(item) for item in self.target_entries],
        }


@dataclass(frozen=True)
class OperationResult:
    """Outcome of a planned or executed install/remove operation."""

    status: Literal["ok", "failed", "cancelled", "what_if"]
    operation: Literal["install", "remove", "backup", "restore"]
    dry_run: bool
    planned_changes: tuple[str, ...]
    completed_changes: tuple[str, ...]
    issues: tuple[str, ...]
    manifest_entries: tuple[ManifestEntry, ...]
    journal_entry: JournalEntry | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "operation": self.operation,
            "dry_run": self.dry_run,
            "planned_changes": list(self.planned_changes),
            "completed_changes": list(self.completed_changes),
            "issues": list(self.issues),
            "manifest_entries": [entry.to_dict() for entry in self.manifest_entries],
            "journal_entry": (
                self.journal_entry.to_dict() if self.journal_entry is not None else None
            ),
        }


@dataclass(frozen=True)
class BackupEntry:
    """One font entry recorded in a backup manifest."""

    entry_id: str
    family: str
    style: str
    backup_file: str
    original_path: str
    sha256: str
    registry_hive: str
    registry_key: str
    registry_value_name: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BackupManifest:
    """Manifest stored inside a backup directory."""

    schema_version: int
    backup_id: str
    created_at: str
    backup_dir: str
    entries: tuple[BackupEntry, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": self.schema_version,
            "backup_id": self.backup_id,
            "created_at": self.created_at,
            "backup_dir": self.backup_dir,
            "entries": [entry.to_dict() for entry in self.entries],
        }
