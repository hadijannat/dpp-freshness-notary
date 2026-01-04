"""
RFC 8785 JSON Canonicalization Scheme (JCS) implementation.

Why canonicalization is critical:
Two semantically identical JSON documents can have different byte representations
due to whitespace, key ordering, number formatting, etc. Without canonicalization,
hashing JSON is non-deterministic.

RFC 8785 defines a canonical form that ensures:
1. Deterministic key ordering (lexicographic by UTF-16 code units)
2. No insignificant whitespace
3. Predictable number serialization
4. Consistent Unicode normalization

Reference: https://datatracker.ietf.org/doc/html/rfc8785
"""

import json
from pathlib import Path
from typing import Any

import rfc8785


def canonicalize(data: dict[str, Any] | list[Any]) -> bytes:
    """
    Canonicalize a Python object to RFC 8785 compliant bytes.

    This is the primary function for preparing JSON for hashing.
    ALWAYS use this before computing hashes of JSON data.

    Args:
        data: A Python dict or list representing JSON data

    Returns:
        UTF-8 encoded bytes in RFC 8785 canonical form

    Example:
        >>> obj = {"z": 1, "a": 2}
        >>> canonicalize(obj)
        b'{"a":2,"z":1}'  # Keys are sorted
    """
    # rfc8785.dumps returns bytes in canonical form
    return rfc8785.dumps(data)


def canonicalize_file(file_path: str | Path) -> bytes:
    """
    Read a JSON file and return its canonical form.

    This handles the common workflow of:
    1. Load JSON from file (allowing any valid formatting)
    2. Parse to Python objects
    3. Canonicalize for hashing

    Args:
        file_path: Path to the JSON file

    Returns:
        UTF-8 encoded bytes in RFC 8785 canonical form

    Raises:
        FileNotFoundError: If the file doesn't exist
        json.JSONDecodeError: If the file contains invalid JSON
    """
    path = Path(file_path)

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    return canonicalize(data)


def canonicalize_string(json_string: str) -> bytes:
    """
    Parse a JSON string and return its canonical form.

    Useful when you have JSON as a string (e.g., from an HTTP response)
    rather than a file.

    Args:
        json_string: A string containing valid JSON

    Returns:
        UTF-8 encoded bytes in RFC 8785 canonical form
    """
    data = json.loads(json_string)
    return canonicalize(data)


def load_and_canonicalize(file_path: str | Path) -> tuple[dict[str, Any], bytes]:
    """
    Load JSON file and return both the parsed object and canonical bytes.

    This is efficient when you need both the data structure (for inspection)
    and the canonical form (for hashing).

    Args:
        file_path: Path to the JSON file

    Returns:
        Tuple of (parsed_data, canonical_bytes)
    """
    path = Path(file_path)

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    canonical = canonicalize(data)

    return data, canonical


def write_canonical(data: dict[str, Any] | list[Any], file_path: str | Path) -> int:
    """
    Write data to a file in canonical form.

    Use this when creating DPP version files to ensure the stored
    content exactly matches what will be hashed.

    Args:
        data: Python dict or list to write
        file_path: Destination path

    Returns:
        Number of bytes written
    """
    path = Path(file_path)
    canonical = canonicalize(data)

    # Ensure parent directories exist
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("wb") as f:
        return f.write(canonical)
