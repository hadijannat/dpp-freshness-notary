"""
Tests for DPP stamping logic.
"""

import json
from pathlib import Path

from dpp_freshness_notary.hashing import hash_canonical_json
from dpp_freshness_notary.models import ChainFile, LatestPointer
from dpp_freshness_notary.stamp import get_product_dir, stamp_dpp


class TestGetProductDir:
    """Tests for product directory path generation."""

    def test_simple_uid(self):
        """Simple UID should be preserved."""
        result = get_product_dir("simple-uid")
        assert result == Path("dpp/simple-uid")

    def test_uid_with_slashes(self):
        """Slashes should be replaced."""
        result = get_product_dir("urn:example:product/123")
        assert "/" not in result.name
        assert "_" in result.name

    def test_uid_with_colons(self):
        """Colons should be replaced."""
        result = get_product_dir("urn:example:product:123")
        assert ":" not in result.name

    def test_custom_base_dir(self):
        """Should respect custom base directory."""
        result = get_product_dir("uid", base_dir="custom")
        assert result.parent == Path("custom")


class TestStampDpp:
    """Tests for the stamp operation."""

    def test_basic_stamp(self, temp_dir: Path, sample_dpp_file: Path):
        """Basic stamp should create all required files."""
        result = stamp_dpp(
            uid="test-product",
            input_path=sample_dpp_file,
            base_dir=temp_dir,
            sign=False,  # Skip signing for unit tests
        )

        assert result["sha256"] is not None
        assert result["is_duplicate"] is False

        # Check files were created
        product_dir = temp_dir / "test-product"
        assert product_dir.exists()
        assert (product_dir / "latest.json").exists()
        assert (product_dir / "chain.json").exists()
        assert (product_dir / "versions").exists()

    def test_stamp_creates_versioned_file(self, temp_dir: Path, sample_dpp_file: Path):
        """Stamp should create content-addressed versioned file."""
        result = stamp_dpp(
            uid="test-product",
            input_path=sample_dpp_file,
            base_dir=temp_dir,
            sign=False,
        )

        sha = result["sha256"]
        versioned_path = temp_dir / "test-product" / "versions" / f"{sha}.dpp.json"
        assert versioned_path.exists()

        # Verify content hash matches
        assert hash_canonical_json(versioned_path) == sha

    def test_stamp_creates_latest_pointer(self, temp_dir: Path, sample_dpp_file: Path):
        """Stamp should create valid latest.json."""
        result = stamp_dpp(
            uid="test-product",
            input_path=sample_dpp_file,
            base_dir=temp_dir,
            sign=False,
        )

        latest_path = temp_dir / "test-product" / "latest.json"
        with latest_path.open() as f:
            latest = LatestPointer.model_validate(json.load(f))

        assert latest.uid == "test-product"
        assert latest.latest_sha256 == result["sha256"]
        assert latest.prev_sha256 is None  # First version

    def test_stamp_creates_chain(self, temp_dir: Path, sample_dpp_file: Path):
        """Stamp should create valid chain.json."""
        result = stamp_dpp(
            uid="test-product",
            input_path=sample_dpp_file,
            base_dir=temp_dir,
            sign=False,
        )

        chain_path = temp_dir / "test-product" / "chain.json"
        with chain_path.open() as f:
            chain = ChainFile.model_validate(json.load(f))

        assert chain.uid == "test-product"
        assert len(chain.versions) == 1
        assert chain.versions[0].sha256 == result["sha256"]

    def test_stamp_updates_existing(
        self, temp_dir: Path, sample_dpp_file: Path, sample_dpp_alt: dict
    ):
        """Second stamp should update pointer and chain."""
        # First stamp
        result1 = stamp_dpp(
            uid="test-product",
            input_path=sample_dpp_file,
            base_dir=temp_dir,
            sign=False,
        )

        # Create alternate DPP
        alt_file = temp_dir / "alt.json"
        with alt_file.open("w") as f:
            json.dump(sample_dpp_alt, f)

        # Second stamp
        result2 = stamp_dpp(
            uid="test-product",
            input_path=alt_file,
            base_dir=temp_dir,
            sign=False,
        )

        assert result1["sha256"] != result2["sha256"]

        # Check latest points to new version
        latest_path = temp_dir / "test-product" / "latest.json"
        with latest_path.open() as f:
            latest = LatestPointer.model_validate(json.load(f))

        assert latest.latest_sha256 == result2["sha256"]
        assert latest.prev_sha256 == result1["sha256"]

        # Check chain has both versions
        chain_path = temp_dir / "test-product" / "chain.json"
        with chain_path.open() as f:
            chain = ChainFile.model_validate(json.load(f))

        assert len(chain.versions) == 2
        assert chain.versions[0].sha256 == result2["sha256"]
        assert chain.versions[0].supersedes == result1["sha256"]

    def test_stamp_detects_duplicate(self, temp_dir: Path, sample_dpp_file: Path):
        """Re-stamping identical content should be detected."""
        # First stamp
        stamp_dpp(
            uid="test-product",
            input_path=sample_dpp_file,
            base_dir=temp_dir,
            sign=False,
        )

        # Second stamp with same content
        result = stamp_dpp(
            uid="test-product",
            input_path=sample_dpp_file,
            base_dir=temp_dir,
            sign=False,
        )

        assert result["is_duplicate"] is True

    def test_stamp_with_reason(self, temp_dir: Path, sample_dpp_file: Path):
        """Reason should be stored in latest.json."""
        stamp_dpp(
            uid="test-product",
            input_path=sample_dpp_file,
            base_dir=temp_dir,
            reason="Test reason",
            sign=False,
        )

        latest_path = temp_dir / "test-product" / "latest.json"
        with latest_path.open() as f:
            latest = LatestPointer.model_validate(json.load(f))

        assert latest.reason == "Test reason"
