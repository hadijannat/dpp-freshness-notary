"""
Stamping logic for creating and signing DPP versions.

The stamp operation:
1. Canonicalizes the input DPP
2. Computes its content hash
3. Stores it in a content-addressed location
4. Updates the latest pointer
5. Signs both artifacts

This creates the two-artifact model that enables freshness verification.
"""

import json
from pathlib import Path
from typing import Any

from rich.console import Console

from dpp_freshness_notary.canonicalize import canonicalize, load_and_canonicalize
from dpp_freshness_notary.cosign import sign_blob
from dpp_freshness_notary.hashing import sha256_hex
from dpp_freshness_notary.models import ChainFile, LatestPointer

console = Console()


def get_dpp_root(base_dir: str | Path = "dpp") -> Path:
    """Get the root directory for DPP storage."""
    return Path(base_dir)


def get_product_dir(uid: str, base_dir: str | Path = "dpp") -> Path:
    """
    Get the directory for a specific product's DPP data.

    Args:
        uid: Product unique identifier
        base_dir: Root DPP directory

    Returns:
        Path like dpp/<uid>/

    Note:
        UID is sanitized to be filesystem-safe.
    """
    # Sanitize UID for filesystem safety
    safe_uid = uid.replace("/", "_").replace(":", "_").replace(" ", "_")
    return get_dpp_root(base_dir) / safe_uid


def stamp_dpp(
    uid: str,
    input_path: str | Path,
    base_dir: str | Path = "dpp",
    reason: str | None = None,
    sign: bool = True,
) -> dict[str, Any]:
    """
    Stamp a new DPP version: canonicalize, hash, store, and sign.

    This is the main entry point for creating a new DPP version.
    It implements the complete stamp flow.

    Args:
        uid: Product unique identifier
        input_path: Path to the source DPP JSON file
        base_dir: Root directory for DPP storage
        reason: Optional reason for this update
        sign: Whether to sign the artifacts (set False for testing)

    Returns:
        Dict with stamp results including paths and hashes

    Example:
        >>> result = stamp_dpp(
        ...     uid="urn:example:battery:12345",
        ...     input_path="raw_dpp.json",
        ...     reason="Initial release"
        ... )
        >>> print(result["sha256"])
        'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'
    """
    input_path = Path(input_path)
    product_dir = get_product_dir(uid, base_dir)
    versions_dir = product_dir / "versions"

    console.print("\n[bold blue]Stamping DPP[/bold blue]")
    console.print(f"  UID: {uid}")
    console.print(f"  Input: {input_path}")

    # Step 1: Load and canonicalize the input DPP
    console.print("\n[dim]Step 1: Canonicalizing...[/dim]")
    dpp_data, canonical_bytes = load_and_canonicalize(input_path)

    # Step 2: Compute content hash
    console.print("[dim]Step 2: Computing hash...[/dim]")
    sha256_hash = sha256_hex(canonical_bytes)
    console.print(f"  SHA-256: {sha256_hash}")

    # Step 3: Create versioned DPP file
    console.print("[dim]Step 3: Writing versioned file...[/dim]")
    versions_dir.mkdir(parents=True, exist_ok=True)

    dpp_filename = f"{sha256_hash}.dpp.json"
    dpp_path = versions_dir / dpp_filename
    dpp_relative_path = f"versions/{dpp_filename}"

    # Write canonical bytes (ensures hash reproducibility)
    with dpp_path.open("wb") as f:
        f.write(canonical_bytes)
    console.print(f"  Written: {dpp_path}")

    # Step 4: Load existing chain or create new
    console.print("[dim]Step 4: Updating chain...[/dim]")
    chain_path = product_dir / "chain.json"
    latest_path = product_dir / "latest.json"

    prev_sha256: str | None = None

    if chain_path.exists():
        with chain_path.open("r") as f:
            chain = ChainFile.model_validate(json.load(f))
        latest_entry = chain.get_latest()
        if latest_entry:
            prev_sha256 = latest_entry.sha256
            console.print(f"  Previous version: {prev_sha256[:16]}...")
    else:
        chain = ChainFile(uid=uid)
        console.print("  Creating new chain")

    # Check if this exact version already exists
    if prev_sha256 == sha256_hash:
        console.print("[yellow]⚠ This exact DPP version is already the latest[/yellow]")
        return {
            "uid": uid,
            "sha256": sha256_hash,
            "dpp_path": str(dpp_path),
            "latest_path": str(latest_path),
            "chain_path": str(chain_path),
            "is_duplicate": True,
            "signed": False,
        }

    # Add to chain
    bundle_filename = f"{sha256_hash}.dpp.sigstore.json"
    chain.add_version(
        sha256=sha256_hash,
        path=dpp_relative_path,
        bundle=f"versions/{bundle_filename}",
        supersedes=prev_sha256,
    )

    # Write updated chain
    with chain_path.open("w") as f:
        json.dump(chain.model_dump(mode="json"), f, indent=2, default=str)

    # Step 5: Create latest pointer
    console.print("[dim]Step 5: Creating latest pointer...[/dim]")
    latest = LatestPointer(
        uid=uid,
        latest_sha256=sha256_hash,
        latest_path=dpp_relative_path,
        prev_sha256=prev_sha256,
        reason=reason,
    )

    # Write latest.json as canonical JSON for consistent hashing
    latest_canonical = canonicalize(latest.model_dump(mode="json", exclude_none=True))
    with latest_path.open("wb") as f:
        f.write(latest_canonical)

    result: dict[str, Any] = {
        "uid": uid,
        "sha256": sha256_hash,
        "dpp_path": str(dpp_path),
        "latest_path": str(latest_path),
        "chain_path": str(chain_path),
        "is_duplicate": False,
        "signed": False,
        "dpp_bundle": None,
        "latest_bundle": None,
    }

    # Step 6: Sign artifacts
    if sign:
        console.print("\n[dim]Step 6: Signing artifacts...[/dim]")

        # Sign the versioned DPP
        dpp_bundle_path = versions_dir / bundle_filename
        dpp_sign_result = sign_blob(dpp_path, dpp_bundle_path)

        # Sign the latest pointer
        latest_bundle_path = product_dir / "latest.sigstore.json"
        latest_sign_result = sign_blob(latest_path, latest_bundle_path)

        result["signed"] = dpp_sign_result.success and latest_sign_result.success
        result["dpp_bundle"] = str(dpp_bundle_path) if dpp_sign_result.success else None
        result["latest_bundle"] = str(latest_bundle_path) if latest_sign_result.success else None

    console.print("\n[bold green]✓ Stamp complete[/bold green]")
    console.print(f"  DPP: {result['dpp_path']}")
    console.print(f"  Latest: {result['latest_path']}")
    if result["signed"]:
        console.print("  Signed: ✓")

    return result


def discover_pending_stamps(
    input_dir: str | Path = "pending",
) -> list[tuple[str, Path]]:
    """
    Discover DPP files waiting to be stamped.

    Expects structure:
        pending/<uid>/dpp.json

    Returns:
        List of (uid, input_path) tuples
    """
    input_dir = Path(input_dir)

    if not input_dir.exists():
        return []

    pending = []

    for uid_dir in input_dir.iterdir():
        if uid_dir.is_dir():
            dpp_file = uid_dir / "dpp.json"
            if dpp_file.exists():
                pending.append((uid_dir.name, dpp_file))

    return pending


def stamp_all_pending(
    base_dir: str | Path = "dpp",
    input_dir: str | Path = "pending",
    sign: bool = True,
) -> list[dict[str, Any]]:
    """
    Stamp all pending DPP files.

    This is designed for CI workflows where multiple DPPs may need updating.

    Args:
        base_dir: Root DPP storage directory
        input_dir: Directory containing pending DPPs
        sign: Whether to sign artifacts

    Returns:
        List of stamp results
    """
    pending = discover_pending_stamps(input_dir)

    if not pending:
        console.print("[yellow]No pending DPPs found[/yellow]")
        return []

    results = []

    for uid, input_path in pending:
        try:
            result = stamp_dpp(
                uid=uid,
                input_path=input_path,
                base_dir=base_dir,
                sign=sign,
            )
            results.append(result)
        except Exception as e:
            console.print(f"[red]Error stamping {uid}: {e}[/red]")
            results.append({"uid": uid, "error": str(e)})

    return results
