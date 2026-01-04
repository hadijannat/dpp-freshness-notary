"""
Tests for content hashing.
"""

import json
from pathlib import Path

from dpp_freshness_notary.hashing import (
    content_address_path,
    hash_canonical_json,
    sha256_hex,
    verify_hash,
)


class TestSha256Hex:
    """Tests for basic SHA-256 hashing."""

    def test_known_hash(self):
        """Test against known SHA-256 hash."""
        # SHA-256 of empty string
        assert (
            sha256_hex(b"")
            == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        )

        # SHA-256 of "hello"
        assert (
            sha256_hex(b"hello")
            == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
        )

    def test_lowercase_output(self):
        """Hash should always be lowercase."""
        result = sha256_hex(b"test")
        assert result == result.lower()
        assert len(result) == 64

    def test_deterministic(self):
        """Same input should always produce same hash."""
        data = b"deterministic test"
        assert sha256_hex(data) == sha256_hex(data)


class TestHashCanonicalJson:
    """Tests for JSON-aware hashing."""

    def test_canonical_hashing(self, temp_dir: Path):
        """Different formatting should produce same hash."""
        data = {"b": 2, "a": 1}

        # Write with different formatting
        file1 = temp_dir / "compact.json"
        file1.write_text(json.dumps(data, separators=(",", ":")))

        file2 = temp_dir / "pretty.json"
        file2.write_text(json.dumps(data, indent=2))

        file3 = temp_dir / "sorted.json"
        file3.write_text(json.dumps(data, sort_keys=True))

        # All should produce the same hash
        hash1 = hash_canonical_json(file1)
        hash2 = hash_canonical_json(file2)
        hash3 = hash_canonical_json(file3)

        assert hash1 == hash2 == hash3

    def test_content_change_changes_hash(self, temp_dir: Path):
        """Changing content should change the hash."""
        file1 = temp_dir / "v1.json"
        file1.write_text(json.dumps({"version": 1}))

        file2 = temp_dir / "v2.json"
        file2.write_text(json.dumps({"version": 2}))

        assert hash_canonical_json(file1) != hash_canonical_json(file2)


class TestVerifyHash:
    """Tests for hash verification."""

    def test_valid_hash(self, temp_dir: Path):
        """Should return True for matching hash."""
        test_file = temp_dir / "test.json"
        test_file.write_text(json.dumps({"key": "value"}))

        actual_hash = hash_canonical_json(test_file)
        assert verify_hash(test_file, actual_hash) is True

    def test_invalid_hash(self, temp_dir: Path):
        """Should return False for non-matching hash."""
        test_file = temp_dir / "test.json"
        test_file.write_text(json.dumps({"key": "value"}))

        wrong_hash = "0" * 64
        assert verify_hash(test_file, wrong_hash) is False

    def test_case_insensitive(self, temp_dir: Path):
        """Hash comparison should be case-insensitive."""
        test_file = temp_dir / "test.json"
        test_file.write_text(json.dumps({"key": "value"}))

        actual_hash = hash_canonical_json(test_file)
        assert verify_hash(test_file, actual_hash.upper()) is True


class TestContentAddressPath:
    """Tests for content-addressed path generation."""

    def test_path_format(self):
        """Path should be hash + extension."""
        hash_val = "abc123" + "0" * 58  # 64 chars
        path = content_address_path(hash_val)
        assert path == f"{hash_val}.dpp.json"

    def test_custom_extension(self):
        """Should support custom extensions."""
        hash_val = "abc123" + "0" * 58
        path = content_address_path(hash_val, extension=".bundle.json")
        assert path.endswith(".bundle.json")

    def test_lowercase_hash(self):
        """Hash in path should be lowercase."""
        hash_val = "ABC123" + "0" * 58
        path = content_address_path(hash_val)
        assert path == path.lower()
