"""
Entry point for running the package as a module.

Usage:
    python -m dpp_freshness_notary <command> [options]
"""

from dpp_freshness_notary.cli import app

if __name__ == "__main__":
    app()
