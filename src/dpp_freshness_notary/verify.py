"""
Verification logic for DPP authenticity and freshness.

Verification answers two questions:
1. AUTHENTICITY: Was this DPP signed by the expected issuer?
2. FRESHNESS: Is this the current version, or a stale rollback?

Both checks are required for a complete verification.
"""

import json
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from dpp_freshness_notary.canonicalize import canonicalize_file
from dpp_freshness_notary.cosign import parse_bundle, verify_blob
from dpp_freshness_notary.hashing import sha256_hex
from dpp_freshness_notary.models import LatestPointer, VerificationResult, VerificationStatus

console = Console()


def verify_dpp(
    dpp_path: str | Path,
    dpp_bundle_path: str | Path,
    latest_path: str | Path,
    latest_bundle_path: str | Path,
    issuer: str = "https://token.actions.githubusercontent.com",
    identity: str | None = None,
    identity_regexp: str | None = None,
) -> VerificationResult:
    """
    Verify a DPP for both authenticity and freshness.

    This is the core verification function. It performs:
    1. Hash computation and comparison
    2. DPP signature verification
    3. Latest pointer signature verification
    4. Freshness check (is presented DPP the latest?)

    Args:
        dpp_path: Path to the DPP JSON file
        dpp_bundle_path: Path to the DPP's Sigstore bundle
        latest_path: Path to latest.json
        latest_bundle_path: Path to latest.json's Sigstore bundle
        issuer: Expected OIDC issuer
        identity: Exact identity to accept
        identity_regexp: Regex pattern for acceptable identities

    Returns:
        VerificationResult with detailed status
    """
    dpp_path = Path(dpp_path)
    dpp_bundle_path = Path(dpp_bundle_path)
    latest_path = Path(latest_path)
    latest_bundle_path = Path(latest_bundle_path)

    # Check files exist
    for path, name in [
        (dpp_path, "DPP file"),
        (dpp_bundle_path, "DPP bundle"),
        (latest_path, "Latest pointer"),
        (latest_bundle_path, "Latest bundle"),
    ]:
        if not path.exists():
            return VerificationResult(
                status=VerificationStatus.FILE_NOT_FOUND,
                error_message=f"{name} not found: {path}",
            )

    # Step 1: Compute hash of presented DPP
    console.print("[dim]Step 1: Computing DPP hash...[/dim]")
    try:
        canonical_bytes = canonicalize_file(dpp_path)
        presented_hash = sha256_hex(canonical_bytes)
        console.print(f"  Presented hash: {presented_hash[:16]}...")
    except Exception as e:
        return VerificationResult(
            status=VerificationStatus.HASH_MISMATCH,
            error_message=f"Failed to hash DPP: {e}",
        )

    # Step 2: Verify DPP signature
    console.print("[dim]Step 2: Verifying DPP signature...[/dim]")
    dpp_verify = verify_blob(
        file_path=dpp_path,
        bundle_path=dpp_bundle_path,
        issuer=issuer,
        identity=identity,
        identity_regexp=identity_regexp,
    )

    if not dpp_verify.success:
        return VerificationResult(
            status=VerificationStatus.SIGNATURE_INVALID,
            presented_hash=presented_hash,
            error_message=f"DPP signature invalid: {dpp_verify.error_message}",
        )
    console.print("  [green]✓ DPP signature valid[/green]")

    # Step 3: Verify latest pointer signature
    console.print("[dim]Step 3: Verifying latest pointer signature...[/dim]")
    latest_verify = verify_blob(
        file_path=latest_path,
        bundle_path=latest_bundle_path,
        issuer=issuer,
        identity=identity,
        identity_regexp=identity_regexp,
    )

    if not latest_verify.success:
        return VerificationResult(
            status=VerificationStatus.POINTER_SIGNATURE_INVALID,
            presented_hash=presented_hash,
            error_message=f"Latest pointer signature invalid: {latest_verify.error_message}",
        )
    console.print("  [green]✓ Latest pointer signature valid[/green]")

    # Step 4: Parse latest pointer and check freshness
    console.print("[dim]Step 4: Checking freshness...[/dim]")
    try:
        with latest_path.open("r") as f:
            latest_data = json.load(f)
        latest = LatestPointer.model_validate(latest_data)
    except Exception as e:
        return VerificationResult(
            status=VerificationStatus.COSIGN_ERROR,
            presented_hash=presented_hash,
            error_message=f"Failed to parse latest.json: {e}",
        )

    console.print(f"  Latest hash: {latest.latest_sha256[:16]}...")

    # Extract signer info from bundle
    bundle_info = parse_bundle(dpp_bundle_path)

    # Freshness check
    if presented_hash.lower() == latest.latest_sha256.lower():
        console.print("  [green]✓ DPP is CURRENT[/green]")
        return VerificationResult(
            status=VerificationStatus.CURRENT_OK,
            uid=latest.uid,
            presented_hash=presented_hash,
            latest_hash=latest.latest_sha256,
            latest_path=latest.latest_path,
            signer_issuer=issuer,
            rekor_log_index=bundle_info.rekor_log_index,
        )
    else:
        console.print("  [yellow]⚠ DPP is STALE (rollback detected)[/yellow]")
        return VerificationResult(
            status=VerificationStatus.STALE,
            uid=latest.uid,
            presented_hash=presented_hash,
            latest_hash=latest.latest_sha256,
            latest_path=latest.latest_path,
            signer_issuer=issuer,
            rekor_log_index=bundle_info.rekor_log_index,
            error_message=(
                f"Presented DPP ({presented_hash[:16]}...) "
                f"is not the latest ({latest.latest_sha256[:16]}...)"
            ),
        )


def quick_check(
    uid: str,
    base_dir: str | Path = "dpp",
    issuer: str = "https://token.actions.githubusercontent.com",
    identity_regexp: str = ".*",
) -> VerificationResult:
    """
    Quick verification of a product's current DPP state.

    This is a convenience function that locates the latest DPP
    and verifies it against the pointer.

    Args:
        uid: Product unique identifier
        base_dir: Root DPP directory
        issuer: Expected OIDC issuer
        identity_regexp: Pattern for acceptable identities

    Returns:
        VerificationResult
    """
    safe_uid = uid.replace("/", "_").replace(":", "_").replace(" ", "_")
    product_dir = Path(base_dir) / safe_uid

    if not product_dir.exists():
        return VerificationResult(
            status=VerificationStatus.FILE_NOT_FOUND,
            uid=uid,
            error_message=f"Product directory not found: {product_dir}",
        )

    latest_path = product_dir / "latest.json"
    latest_bundle_path = product_dir / "latest.sigstore.json"

    if not latest_path.exists():
        return VerificationResult(
            status=VerificationStatus.FILE_NOT_FOUND,
            uid=uid,
            error_message="No latest.json found for this product",
        )

    # Load latest to find the DPP path
    with latest_path.open("r") as f:
        latest_data = json.load(f)
    latest = LatestPointer.model_validate(latest_data)

    dpp_path = product_dir / latest.latest_path
    # Replace only the final suffix (.json) so "<hash>.dpp.json" -> "<hash>.dpp.sigstore.json".
    dpp_bundle_path = dpp_path.with_suffix(".sigstore.json")

    return verify_dpp(
        dpp_path=dpp_path,
        dpp_bundle_path=dpp_bundle_path,
        latest_path=latest_path,
        latest_bundle_path=latest_bundle_path,
        issuer=issuer,
        identity_regexp=identity_regexp,
    )


def print_verification_card(result: VerificationResult) -> None:
    """
    Print a formatted verification result card.

    This provides a clear visual summary of verification status.
    """
    if result.is_ok:
        status_style = "bold green"
        status_text = "✓ VERIFIED - CURRENT"
    elif result.is_stale:
        status_style = "bold yellow"
        status_text = "⚠ STALE - ROLLBACK DETECTED"
    else:
        status_style = "bold red"
        status_text = f"✗ FAILED - {result.status.value}"

    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Field", style="dim")
    table.add_column("Value")

    if result.uid:
        table.add_row("UID", result.uid)
    if result.presented_hash:
        table.add_row("Presented Hash", result.presented_hash)
    if result.latest_hash:
        table.add_row("Latest Hash", result.latest_hash)
    if result.latest_path:
        table.add_row("Latest Path", result.latest_path)
    if result.signer_issuer:
        table.add_row("Signer (Issuer)", result.signer_issuer)
    if result.signer_identity:
        table.add_row("Signer (Identity)", result.signer_identity)
    if result.rekor_log_index is not None:
        table.add_row("Rekor Log Index", str(result.rekor_log_index))
    if result.error_message and not result.is_ok:
        table.add_row("Error", f"[red]{result.error_message}[/red]")

    panel = Panel(
        table,
        title=f"[{status_style}]{status_text}[/{status_style}]",
        border_style=status_style.split()[1] if " " in status_style else status_style,
    )

    console.print(panel)
