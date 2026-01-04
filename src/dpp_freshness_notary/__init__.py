"""
DPP Freshness Notary: Rollback-resistant Digital Product Passport verification.

This package provides tools for:
- Signing DPP documents with Sigstore keyless signatures
- Recording signatures in the Rekor transparency log
- Verifying DPP authenticity AND freshness (anti-rollback)

The core insight is that DPP authenticity alone is insufficient.
A verifier needs to know that the presented DPP is not just valid,
but also CURRENT - the issuer's latest published version.
"""

__version__ = "0.1.0"
__author__ = "Your Name"

from dpp_freshness_notary.models import (
    ChainEntry,
    ChainFile,
    LatestPointer,
    VerificationResult,
    VerificationStatus,
)

__all__ = [
    "__version__",
    "LatestPointer",
    "ChainEntry",
    "ChainFile",
    "VerificationResult",
    "VerificationStatus",
]
