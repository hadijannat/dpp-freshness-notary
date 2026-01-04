"""
Pydantic models for DPP Freshness Notary data structures.

These models define the schema for:
- latest.json (the anti-rollback pointer)
- chain.json (version history)
- Verification results
"""

from datetime import UTC, datetime
from enum import Enum

from pydantic import BaseModel, Field, field_validator


class LatestPointer(BaseModel):
    """
    The latest.json file structure.

    This is the critical anti-rollback artifact. It declares which DPP hash
    is currently valid. When signed and logged to Rekor, it provides
    verifiable freshness guarantees.

    Design notes:
    - No timestamp field: Rekor entry time is the authoritative timestamp
    - prev_sha256 enables local chain validation without querying Rekor
    - reason is for human audit trails, not verification logic
    """

    uid: str = Field(
        ...,
        description="Unique product identifier (e.g., URN, GS1 Digital Link)",
        min_length=1,
        examples=["urn:example:product:01/09506000134352/21/ABC123"],
    )

    latest_sha256: str = Field(
        ...,
        description="SHA-256 hash (lowercase hex) of the current DPP version",
        pattern=r"^[a-f0-9]{64}$",
        examples=["e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],
    )

    latest_path: str = Field(
        ...,
        description="Relative path to the DPP file within the product directory",
        examples=[
            "versions/e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855.dpp.json"
        ],
    )

    prev_sha256: str | None = Field(
        default=None,
        description="SHA-256 hash of the previous DPP version (null for first version)",
        pattern=r"^[a-f0-9]{64}$",
    )

    reason: str | None = Field(
        default=None,
        description="Human-readable reason for this update",
        max_length=500,
        examples=[
            "Initial release",
            "Repair record update",
            "Ownership transfer",
            "Data correction",
        ],
    )

    @field_validator("latest_sha256", "prev_sha256", mode="before")
    @classmethod
    def lowercase_hash(cls, v: str | None) -> str | None:
        """Ensure hashes are always lowercase for consistent comparison."""
        return v.lower() if v else v


class ChainEntry(BaseModel):
    """A single entry in the version chain."""

    sha256: str = Field(..., pattern=r"^[a-f0-9]{64}$")

    path: str = Field(..., description="Relative path to the DPP file")

    bundle: str = Field(..., description="Relative path to the Sigstore bundle")

    supersedes: str | None = Field(
        default=None,
        description="SHA-256 hash of the version this supersedes",
        pattern=r"^[a-f0-9]{64}$",
    )

    timestamp: datetime | None = Field(
        default=None,
        description="Local timestamp when this version was created (informational only)",
    )


class ChainFile(BaseModel):
    """
    The chain.json file structure.

    This provides a human-readable history of all DPP versions.
    It is NOT used for verification (use Rekor for that), but aids debugging
    and audit processes.
    """

    uid: str = Field(...)

    versions: list[ChainEntry] = Field(
        default_factory=list, description="Ordered list of versions, newest first"
    )

    def get_latest(self) -> ChainEntry | None:
        """Return the most recent version entry."""
        return self.versions[0] if self.versions else None

    def add_version(
        self,
        sha256: str,
        path: str,
        bundle: str,
        supersedes: str | None = None,
    ) -> None:
        """Add a new version at the beginning of the chain."""
        entry = ChainEntry(
            sha256=sha256,
            path=path,
            bundle=bundle,
            supersedes=supersedes,
            timestamp=datetime.now(UTC),
        )
        self.versions.insert(0, entry)


class VerificationStatus(str, Enum):
    """Possible outcomes of DPP verification."""

    CURRENT_OK = "CURRENT_OK"
    """DPP is authentic and matches the latest pointer."""

    STALE = "STALE"
    """DPP is authentic but outdated (rollback detected)."""

    SIGNATURE_INVALID = "SIGNATURE_INVALID"
    """DPP signature verification failed."""

    POINTER_SIGNATURE_INVALID = "POINTER_SIGNATURE_INVALID"
    """latest.json signature verification failed."""

    HASH_MISMATCH = "HASH_MISMATCH"
    """Computed hash does not match expected hash."""

    FILE_NOT_FOUND = "FILE_NOT_FOUND"
    """Required file is missing."""

    COSIGN_ERROR = "COSIGN_ERROR"
    """Cosign command failed unexpectedly."""


class VerificationResult(BaseModel):
    """Complete verification result with details."""

    status: VerificationStatus

    uid: str | None = None

    presented_hash: str | None = Field(default=None, description="Hash of the presented DPP")

    latest_hash: str | None = Field(default=None, description="Hash declared in latest.json")

    latest_path: str | None = Field(
        default=None, description="Path to the latest DPP version"
    )

    signer_issuer: str | None = Field(default=None, description="OIDC issuer from certificate")

    signer_identity: str | None = Field(
        default=None, description="Subject identity from certificate"
    )

    rekor_log_index: int | None = Field(
        default=None, description="Rekor transparency log index"
    )

    error_message: str | None = Field(
        default=None, description="Detailed error message if verification failed"
    )

    @property
    def is_ok(self) -> bool:
        """Check if verification passed."""
        return self.status == VerificationStatus.CURRENT_OK

    @property
    def is_stale(self) -> bool:
        """Check if a rollback was detected."""
        return self.status == VerificationStatus.STALE


class SigningConfig(BaseModel):
    """Configuration for Sigstore signing operations."""

    issuer: str = Field(
        default="https://token.actions.githubusercontent.com",
        description="Expected OIDC issuer for verification",
    )

    identity: str | None = Field(
        default=None, description="Exact identity (workflow path) to accept"
    )

    identity_regexp: str | None = Field(
        default=None, description="Regex pattern for acceptable identities"
    )

    rekor_url: str = Field(
        default="https://rekor.sigstore.dev", description="Rekor transparency log URL"
    )
