"""
Cryptographic hashing for DPP content addressing.

The DPP Freshness Notary uses content-addressed storage: each DPP version
is stored at a path derived from its hash. This provides:

1. Immutability: The content at a path cannot change without changing the path
2. Deduplication: Identical content always has the same path
3. Integrity: Any modification is immediately detectable

We use SHA-256 because:
- It's the de facto standard for content addressing
- 256 bits provides sufficient collision resistance
- Sigstore/Rekor use SHA-256 internally
"""

import hashlib
from pathlib import Path

from dpp_freshness_notary.canonicalize import canonicalize_file


def sha256_hex(data: bytes) -> str:
    """
    Compute SHA-256 hash and return as lowercase hex string.

    Args:
        data: Raw bytes to hash

    Returns:
        64-character lowercase hexadecimal string

    Example:
        >>> sha256_hex(b"hello")
        '2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824'
    """
    return hashlib.sha256(data).hexdigest().lower()


def hash_canonical_json(file_path: str | Path) -> str:
    """
    Hash a JSON file using RFC 8785 canonicalization.

    This is the PRIMARY hashing function for DPP documents.
    It ensures that semantically equivalent JSON always produces
    the same hash, regardless of formatting differences.

    Args:
        file_path: Path to JSON file

    Returns:
        SHA-256 hash as lowercase hex string

    Note:
        Always use this function (not sha256_file) for JSON documents.
        Direct file hashing would produce different results for
        whitespace/formatting variations.
    """
    canonical_bytes = canonicalize_file(file_path)
    return sha256_hex(canonical_bytes)


def sha256_file(file_path: str | Path) -> str:
    """
    Hash a file's raw bytes (without canonicalization).

    Use this ONLY for non-JSON files or when you explicitly need
    the hash of the exact byte content.

    For JSON/DPP files, use hash_canonical_json() instead.

    Args:
        file_path: Path to file

    Returns:
        SHA-256 hash as lowercase hex string
    """
    path = Path(file_path)

    hasher = hashlib.sha256()

    with path.open("rb") as f:
        # Read in chunks for memory efficiency with large files
        for chunk in iter(lambda: f.read(8192), b""):
            hasher.update(chunk)

    return hasher.hexdigest().lower()


def verify_hash(file_path: str | Path, expected_hash: str) -> bool:
    """
    Verify that a JSON file's canonical hash matches an expected value.

    Args:
        file_path: Path to JSON file
        expected_hash: Expected SHA-256 hash (hex string)

    Returns:
        True if hashes match, False otherwise
    """
    actual_hash = hash_canonical_json(file_path)
    return actual_hash.lower() == expected_hash.lower()


def content_address_path(sha256_hash: str, extension: str = ".dpp.json") -> str:
    """
    Generate a content-addressed filename from a hash.

    Args:
        sha256_hash: SHA-256 hash (hex string)
        extension: File extension including dot

    Returns:
        Filename like 'e3b0c44298fc...855.dpp.json'
    """
    return f"{sha256_hash.lower()}{extension}"
