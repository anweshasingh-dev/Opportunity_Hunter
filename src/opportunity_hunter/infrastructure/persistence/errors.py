"""Explicit persistence conflicts for callers to surface or recover from."""


class VersionConflictError(ValueError):
    """An existing profile version was changed without increasing its version."""


class SnapshotConflictError(ValueError):
    """A snapshot identity was reused for different opportunity content."""


class DuplicateOpportunityError(ValueError):
    """Another opportunity already owns this canonical source URL."""
