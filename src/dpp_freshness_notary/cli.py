"""
Command-line interface for DPP Freshness Notary.

Commands:
- stamp: Create and sign a new DPP version
- verify: Verify a DPP's authenticity and freshness
- check: Quick verification by UID
- info: Display information about a product's DPP history
"""

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from dpp_freshness_notary import __version__
from dpp_freshness_notary.cosign import check_cosign_installed, get_cosign_version
from dpp_freshness_notary.stamp import stamp_all_pending, stamp_dpp
from dpp_freshness_notary.verify import print_verification_card, quick_check, verify_dpp

app = typer.Typer(
    name="dpp-notary",
    help="DPP Freshness Notary: Rollback-resistant Digital Product Passport verification",
    add_completion=False,
)

console = Console()


def version_callback(value: bool) -> None:
    """Print version and exit."""
    if value:
        console.print(f"DPP Freshness Notary v{__version__}")
        cosign_version = get_cosign_version()
        if cosign_version:
            console.print(f"Cosign: {cosign_version}")
        else:
            console.print("[yellow]Cosign: Not installed[/yellow]")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        callback=version_callback,
        is_eager=True,
        help="Show version and exit",
    ),
) -> None:
    """DPP Freshness Notary - Ensure your DPPs are authentic AND current."""
    pass


@app.command()
def stamp(
    uid: str = typer.Argument(..., help="Product unique identifier"),
    input_file: Path = typer.Argument(..., help="Path to input DPP JSON file"),
    base_dir: Path = typer.Option(
        Path("dpp"), "--base-dir", "-d", help="Base directory for DPP storage"
    ),
    reason: str | None = typer.Option(
        None,
        "--reason",
        "-r",
        help="Reason for this update (e.g., 'Initial release', 'Repair update')",
    ),
    no_sign: bool = typer.Option(False, "--no-sign", help="Skip signing (for testing only)"),
) -> None:
    """
    Stamp a new DPP version: canonicalize, hash, store, and sign.

    This creates a new immutable version of the DPP and updates
    the latest pointer to reference it.

    Example:
        dpp-notary stamp "urn:example:battery:12345" ./my-battery.json
    """
    if not no_sign and not check_cosign_installed():
        console.print("[red]Error: cosign is not installed[/red]")
        console.print("Install from: https://docs.sigstore.dev/cosign/installation/")
        raise typer.Exit(1)

    if not input_file.exists():
        console.print(f"[red]Error: Input file not found: {input_file}[/red]")
        raise typer.Exit(1)

    try:
        result = stamp_dpp(
            uid=uid,
            input_path=input_file,
            base_dir=base_dir,
            reason=reason,
            sign=not no_sign,
        )

        if result.get("error"):
            console.print(f"[red]Error: {result['error']}[/red]")
            raise typer.Exit(1)

    except Exception as e:
        console.print(f"[red]Stamp failed: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def verify(
    dpp_file: Path = typer.Argument(..., help="Path to DPP JSON file"),
    dpp_bundle: Path = typer.Argument(..., help="Path to DPP Sigstore bundle"),
    latest_file: Path = typer.Argument(..., help="Path to latest.json"),
    latest_bundle: Path = typer.Argument(..., help="Path to latest.json Sigstore bundle"),
    issuer: str = typer.Option(
        "https://token.actions.githubusercontent.com",
        "--issuer",
        "-i",
        help="Expected OIDC issuer",
    ),
    identity: str | None = typer.Option(
        None, "--identity", help="Exact signer identity to accept"
    ),
    identity_regexp: str | None = typer.Option(
        None, "--identity-regexp", help="Regex pattern for acceptable identities"
    ),
) -> None:
    """
    Verify a DPP's authenticity and freshness.

    Checks both the signature validity and whether this is the latest version.

    Example:
        dpp-notary verify \\
            dpp/my-product/versions/abc123.dpp.json \\
            dpp/my-product/versions/abc123.dpp.sigstore.json \\
            dpp/my-product/latest.json \\
            dpp/my-product/latest.sigstore.json
    """
    if not identity and not identity_regexp:
        identity_regexp = ".*"
        console.print("[yellow]Warning: No identity specified, accepting any signer[/yellow]")

    result = verify_dpp(
        dpp_path=dpp_file,
        dpp_bundle_path=dpp_bundle,
        latest_path=latest_file,
        latest_bundle_path=latest_bundle,
        issuer=issuer,
        identity=identity,
        identity_regexp=identity_regexp,
    )

    print_verification_card(result)

    if not result.is_ok:
        raise typer.Exit(1)


@app.command()
def check(
    uid: str = typer.Argument(..., help="Product unique identifier"),
    base_dir: Path = typer.Option(
        Path("dpp"), "--base-dir", "-d", help="Base directory for DPP storage"
    ),
    issuer: str = typer.Option(
        "https://token.actions.githubusercontent.com",
        "--issuer",
        "-i",
        help="Expected OIDC issuer",
    ),
    identity_regexp: str = typer.Option(
        ".*", "--identity-regexp", help="Regex pattern for acceptable identities"
    ),
) -> None:
    """
    Quick verification of a product's current DPP.

    Locates the latest DPP for the given UID and verifies it.

    Example:
        dpp-notary check "urn:example:battery:12345"
    """
    result = quick_check(
        uid=uid,
        base_dir=base_dir,
        issuer=issuer,
        identity_regexp=identity_regexp,
    )

    print_verification_card(result)

    if not result.is_ok:
        raise typer.Exit(1)


@app.command(name="stamp-all")
def stamp_all(
    base_dir: Path = typer.Option(
        Path("dpp"), "--base-dir", "-d", help="Base directory for DPP storage"
    ),
    input_dir: Path = typer.Option(
        Path("pending"), "--input-dir", "-i", help="Directory containing pending DPPs"
    ),
    no_sign: bool = typer.Option(False, "--no-sign", help="Skip signing (for testing only)"),
) -> None:
    """
    Stamp all pending DPP files.

    Expects structure: pending/<uid>/dpp.json

    This is designed for CI workflows.
    """
    if not no_sign and not check_cosign_installed():
        console.print("[red]Error: cosign is not installed[/red]")
        raise typer.Exit(1)

    results = stamp_all_pending(
        base_dir=base_dir,
        input_dir=input_dir,
        sign=not no_sign,
    )

    # Summary
    console.print("\n[bold]Summary:[/bold]")
    success_count = sum(1 for r in results if not r.get("error"))
    console.print(f"  Processed: {len(results)}")
    console.print(f"  Successful: {success_count}")
    console.print(f"  Failed: {len(results) - success_count}")


@app.command()
def info(
    uid: str = typer.Argument(..., help="Product unique identifier"),
    base_dir: Path = typer.Option(
        Path("dpp"), "--base-dir", "-d", help="Base directory for DPP storage"
    ),
) -> None:
    """
    Display information about a product's DPP history.

    Shows the version chain and current status.
    """
    from dpp_freshness_notary.models import ChainFile
    from dpp_freshness_notary.utils import sanitize_uid

    safe_uid = sanitize_uid(uid)
    product_dir = base_dir / safe_uid

    if not product_dir.exists():
        console.print(f"[red]Product not found: {uid}[/red]")
        raise typer.Exit(1)

    chain_path = product_dir / "chain.json"
    if not chain_path.exists():
        console.print(f"[yellow]No version history found for: {uid}[/yellow]")
        raise typer.Exit(1)

    with chain_path.open("r") as f:
        chain = ChainFile.model_validate(json.load(f))

    console.print(f"\n[bold]DPP History: {uid}[/bold]\n")

    table = Table(show_header=True)
    table.add_column("#", style="dim")
    table.add_column("SHA-256 (short)")
    table.add_column("Supersedes")
    table.add_column("Timestamp")

    for i, version in enumerate(chain.versions):
        is_latest = i == 0
        sha_display = version.sha256[:16] + "..."
        if is_latest:
            sha_display = f"[green]{sha_display} (latest)[/green]"

        supersedes = version.supersedes[:16] + "..." if version.supersedes else "-"
        timestamp = version.timestamp.isoformat() if version.timestamp else "-"

        table.add_row(str(i + 1), sha_display, supersedes, timestamp)

    console.print(table)
    console.print(f"\nTotal versions: {len(chain.versions)}")


if __name__ == "__main__":
    app()
