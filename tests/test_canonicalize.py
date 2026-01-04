"""
Tests for RFC 8785 canonicalization.
"""

import json
from pathlib import Path

import pytest

from dpp_freshness_notary.canonicalize import (
    canonicalize,
    canonicalize_file,
    canonicalize_string,
)


class TestCanonicalize:
    """Tests for the canonicalize function."""

    def test_key_ordering(self):
        """Keys should be sorted lexicographically."""
        data = {"z": 1, "a": 2, "m": 3}
        result = canonicalize(data)
        # RFC 8785 sorts by UTF-16 code units, which for ASCII is alphabetical
        assert result == b'{"a":2,"m":3,"z":1}'

    def test_no_whitespace(self):
        """Canonical form has no insignificant whitespace."""
        data = {"key": "value", "nested": {"inner": 42}}
        result = canonicalize(data)
        # No spaces after colons or commas
        assert b" " not in result

    def test_unicode_handling(self):
        """Unicode should be preserved correctly."""
        data = {"name": "Battérie", "symbol": "⚡"}
        result = canonicalize(data)
        # Should be valid UTF-8
        decoded = result.decode("utf-8")
        assert "Battérie" in decoded
        assert "⚡" in decoded

    def test_number_formatting(self):
        """Numbers should follow RFC 8785 rules."""
        data = {"integer": 42, "float": 3.14, "zero": 0}
        result = canonicalize(data)
        # RFC 8785 has specific number formatting rules
        assert b'"integer":42' in result
        assert b'"zero":0' in result

    def test_nested_objects(self):
        """Nested objects should be canonicalized recursively."""
        data = {"outer": {"z": 1, "a": 2}}
        result = canonicalize(data)
        # Inner object should also be sorted
        assert result == b'{"outer":{"a":2,"z":1}}'

    def test_arrays(self):
        """Arrays should preserve order."""
        data = {"items": [3, 1, 2]}
        result = canonicalize(data)
        # Array order is preserved
        assert b'"items":[3,1,2]' in result


class TestCanonicalizeFile:
    """Tests for file-based canonicalization."""

    def test_file_canonicalization(self, temp_dir: Path):
        """File should be loaded and canonicalized."""
        # Create a file with non-canonical formatting
        test_file = temp_dir / "test.json"
        with test_file.open("w") as f:
            f.write('{\n  "z": 1,\n  "a": 2\n}')

        result = canonicalize_file(test_file)
        assert result == b'{"a":2,"z":1}'

    def test_missing_file(self, temp_dir: Path):
        """Should raise FileNotFoundError for missing files."""
        with pytest.raises(FileNotFoundError):
            canonicalize_file(temp_dir / "nonexistent.json")

    def test_invalid_json(self, temp_dir: Path):
        """Should raise JSONDecodeError for invalid JSON."""
        test_file = temp_dir / "invalid.json"
        test_file.write_text("not valid json")

        with pytest.raises(json.JSONDecodeError):
            canonicalize_file(test_file)


class TestCanonicalizeString:
    """Tests for string-based canonicalization."""

    def test_string_canonicalization(self):
        """JSON string should be parsed and canonicalized."""
        json_str = '{"z": 1, "a": 2}'
        result = canonicalize_string(json_str)
        assert result == b'{"a":2,"z":1}'

    def test_whitespace_variations(self):
        """Different whitespace should produce same canonical form."""
        compact = '{"z":1,"a":2}'
        spaced = '{ "z" : 1 , "a" : 2 }'
        multiline = '{\n  "z": 1,\n  "a": 2\n}'

        assert canonicalize_string(compact) == canonicalize_string(spaced)
        assert canonicalize_string(compact) == canonicalize_string(multiline)
