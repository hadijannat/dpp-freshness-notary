"""
Wrapper for Sigstore cosign CLI operations.

Cosign provides keyless signing using short-lived certificates from Fulcio,
with signatures recorded in the Rekor transparency log. This module wraps
the cosign CLI for signing and verification operations.

Key concepts:
- Keyless signing: No static keys to manage. Identity comes from OIDC.
- Sigstore bundle: A JSON file containing signature + certificate + Rekor proof.
- Transparency log: Public, append-only log providing timestamp and auditability.

Signing modes:
1. Interactive (local): Opens browser for OIDC authentication
2. CI (GitHub Actions): Uses ambient GITHUB_TOKEN for OIDC
"""

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console

console = Console()


@dataclass
class CosignResult:
    """Result of a cosign operation."""

    success: bool
    stdout: str
    stderr: str
    bundle_path: Path | None = None

    @property
    def error_message(self) -> str:
        """Extract meaningful error from stderr."""
        if self.success:
            return ""
        # Cosign error messages are usually in stderr
        return self.stderr.strip() or "Unknown cosign error"


@dataclass
class BundleInfo:
    """Parsed information from a Sigstore bundle."""

    rekor_log_index: int | None = None
    integrated_time: int | None = None
    issuer: str | None = None
    subject: str | None = None


def check_cosign_installed() -> bool:
    """
    Verify that cosign is installed and accessible.

    Returns:
        True if cosign is available, False otherwise
    """
    return shutil.which("cosign") is not None


def get_cosign_version() -> str | None:
    """
    Get the installed cosign version.

    Returns:
        Version string or None if cosign is not installed
    """
    if not check_cosign_installed():
        return None

    result = subprocess.run(["cosign", "version"], capture_output=True, text=True)

    if result.returncode == 0:
        # Parse version from output (format varies)
        for line in result.stdout.splitlines():
            if "cosign" in line.lower():
                return line.strip()

    return None


def sign_blob(
    file_path: str | Path,
    bundle_path: str | Path | None = None,
    yes: bool = True,
) -> CosignResult:
    """
    Sign a file using cosign keyless signing.

    This is the core signing operation. It will:
    1. Generate an ephemeral key pair
    2. Request a certificate from Fulcio (via OIDC)
    3. Sign the file
    4. Record the signature in Rekor
    5. Output a Sigstore bundle containing all verification material

    Args:
        file_path: Path to the file to sign
        bundle_path: Path for the output bundle. Defaults to <file>.sigstore.json
        yes: Skip confirmation prompts (required for CI)

    Returns:
        CosignResult with success status and bundle path

    Note:
        In interactive mode, this will open a browser for OIDC auth.
        In GitHub Actions, it uses the ambient OIDC token automatically.
    """
    file_path = Path(file_path)

    if bundle_path is None:
        bundle_path = file_path.with_suffix(file_path.suffix + ".sigstore.json")
    else:
        bundle_path = Path(bundle_path)

    cmd = [
        "cosign",
        "sign-blob",
        str(file_path),
        "--bundle",
        str(bundle_path),
    ]

    if yes:
        cmd.append("--yes")

    console.print(f"[blue]Signing:[/blue] {file_path}")
    console.print(f"[blue]Bundle:[/blue] {bundle_path}")

    result = subprocess.run(cmd, capture_output=True, text=True)

    success = result.returncode == 0

    if success:
        console.print("[green]✓ Signed successfully[/green]")
    else:
        console.print(f"[red]✗ Signing failed:[/red] {result.stderr}")

    return CosignResult(
        success=success,
        stdout=result.stdout,
        stderr=result.stderr,
        bundle_path=bundle_path if success else None,
    )


def verify_blob(
    file_path: str | Path,
    bundle_path: str | Path,
    issuer: str,
    identity: str | None = None,
    identity_regexp: str | None = None,
) -> CosignResult:
    """
    Verify a signed file using cosign.

    This verifies:
    1. Signature validity (cryptographic check)
    2. Certificate chain (traces to Fulcio root)
    3. OIDC issuer matches expected value
    4. Subject identity matches expected value or pattern
    5. Rekor inclusion (signature is in the transparency log)

    Args:
        file_path: Path to the signed file
        bundle_path: Path to the Sigstore bundle
        issuer: Expected OIDC issuer (e.g., GitHub Actions issuer)
        identity: Exact subject identity to accept (mutually exclusive with regexp)
        identity_regexp: Regex pattern for acceptable identities

    Returns:
        CosignResult with verification status

    Raises:
        ValueError: If neither identity nor identity_regexp is provided
    """
    file_path = Path(file_path)
    bundle_path = Path(bundle_path)

    if identity is None and identity_regexp is None:
        raise ValueError("Must provide either identity or identity_regexp")

    cmd = [
        "cosign",
        "verify-blob",
        str(file_path),
        "--bundle",
        str(bundle_path),
        "--certificate-oidc-issuer",
        issuer,
    ]

    if identity:
        cmd.extend(["--certificate-identity", identity])
    elif identity_regexp:
        cmd.extend(["--certificate-identity-regexp", identity_regexp])

    result = subprocess.run(cmd, capture_output=True, text=True)

    return CosignResult(
        success=result.returncode == 0,
        stdout=result.stdout,
        stderr=result.stderr,
        bundle_path=bundle_path,
    )


def parse_bundle(bundle_path: str | Path) -> BundleInfo:
    """
    Extract useful information from a Sigstore bundle.

    The bundle contains:
    - Signature (base64)
    - Certificate (base64 DER)
    - Rekor transparency log entry

    This function extracts commonly needed fields for display/audit.

    Args:
        bundle_path: Path to the .sigstore.json bundle

    Returns:
        BundleInfo with extracted fields
    """
    bundle_path = Path(bundle_path)

    with bundle_path.open("r") as f:
        bundle = json.load(f)

    info = BundleInfo()

    # Navigate the bundle structure to extract Rekor info
    # Bundle format: https://github.com/sigstore/protobuf-specs
    try:
        verification_material = bundle.get("verificationMaterial", {})
        tlog_entries = verification_material.get("tlogEntries", [])

        if tlog_entries:
            entry = tlog_entries[0]
            info.rekor_log_index = entry.get("logIndex")
            info.integrated_time = entry.get("integratedTime")

        # Certificate contains OIDC claims
        # Full parsing requires x509 library, so we just note presence
        cert = verification_material.get("certificate", {})
        if cert:
            # Certificate is base64 DER, would need cryptography lib to parse
            pass

    except (KeyError, IndexError, TypeError):
        # Bundle format may vary; return partial info
        pass

    return info


def sign_multiple(
    files: list[str | Path], yes: bool = True
) -> dict[Path, CosignResult]:
    """
    Sign multiple files in sequence.

    Args:
        files: List of file paths to sign
        yes: Skip confirmation prompts

    Returns:
        Dict mapping file paths to their signing results
    """
    results = {}

    for file_path in files:
        file_path = Path(file_path)
        results[file_path] = sign_blob(file_path, yes=yes)

    return results
