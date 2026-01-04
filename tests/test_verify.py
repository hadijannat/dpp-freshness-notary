"""
Tests for verification helpers.
"""

import json

from dpp_freshness_notary import verify as verify_module
from dpp_freshness_notary.models import LatestPointer, VerificationResult, VerificationStatus


def test_quick_check_uses_bundle_path(tmp_path, monkeypatch):
    uid = "urn:example:battery:BT-2024-001"
    safe_uid = uid.replace("/", "_").replace(":", "_").replace(" ", "_")
    product_dir = tmp_path / safe_uid
    versions_dir = product_dir / "versions"
    versions_dir.mkdir(parents=True)

    sha256_hash = "a" * 64
    dpp_path = versions_dir / f"{sha256_hash}.dpp.json"
    dpp_path.write_text('{"a": 1}')

    latest = LatestPointer(
        uid=uid,
        latest_sha256=sha256_hash,
        latest_path=f"versions/{sha256_hash}.dpp.json",
    )
    latest_path = product_dir / "latest.json"
    latest_path.write_text(json.dumps(latest.model_dump(mode="json", exclude_none=True)))

    captured = {}

    def fake_verify_dpp(**kwargs):
        captured.update(kwargs)
        return VerificationResult(status=VerificationStatus.CURRENT_OK, uid=uid)

    monkeypatch.setattr(verify_module, "verify_dpp", fake_verify_dpp)

    result = verify_module.quick_check(
        uid=uid,
        base_dir=tmp_path,
        issuer="issuer",
        identity_regexp=".*",
    )

    assert result.status == VerificationStatus.CURRENT_OK
    assert captured["dpp_path"] == dpp_path
    assert captured["dpp_bundle_path"] == dpp_path.with_suffix(".sigstore.json")
    assert captured["latest_path"] == latest_path
    assert captured["latest_bundle_path"] == product_dir / "latest.sigstore.json"
