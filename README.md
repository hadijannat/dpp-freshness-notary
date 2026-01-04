# DPP Freshness Notary

[![CI](https://github.com/hadijannat/dpp-freshness-notary/actions/workflows/notary.yml/badge.svg)](https://github.com/hadijannat/dpp-freshness-notary/actions/workflows/notary.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)

**Rollback-resistant Digital Product Passport verification using Sigstore keyless signing and Rekor transparency logs.**

> DPP authenticity is not enough—you need DPP freshness.

## The Problem

Under the EU Ecodesign for Sustainable Products Regulation (ESPR), DPP data must be accurate, complete, and **up to date**. Most DPP implementations verify *authenticity* (the DPP was signed by the issuer), but fail to verify *freshness* (this is the issuer's latest version).

Without freshness verification, a malicious actor can serve a valid-but-stale DPP—a **rollback attack**.

## The Solution

DPP Freshness Notary implements a two-artifact model:

1. **Versioned DPP**: Immutable, content-addressed file
2. **Latest Pointer**: Signed declaration of the current version

Both are signed with [Sigstore](https://sigstore.dev) keyless signing and recorded in the [Rekor](https://docs.sigstore.dev/logging/overview/) transparency log.

```
┌─────────────────┐         ┌─────────────────┐
│  Versioned DPP  │◄────────│  latest.json    │
│  <sha256>.json  │ points  │  (signed)       │
│  (signed)       │ to      │                 │
└────────┬────────┘         └────────┬────────┘
         │                           │
         └───────────┬───────────────┘
                     ▼
         ┌─────────────────────┐
         │   Rekor Log         │
         │   (public, tamper-  │
         │    evident)         │
         └─────────────────────┘
```

## Quick Start

### Installation

```bash
# Clone the repository
git clone https://github.com/hadijannat/dpp-freshness-notary.git
cd dpp-freshness-notary

# Install
pip install -e .

# Verify installation
dpp-notary --version
```

### Prerequisites

- Python 3.11+
- [cosign](https://docs.sigstore.dev/cosign/installation/) CLI

### 30-Second Demo

```bash
# 1. Create a sample DPP
cat > my-battery.json << 'EOF'
{
  "product": {"name": "Battery Module", "model": "BT-001"},
  "battery": {"chemistry": "NMC", "capacity_wh": 5000}
}
EOF

# 2. Stamp and sign (opens browser for OIDC auth)
dpp-notary stamp "urn:example:battery:BT-001" my-battery.json

# 3. Verify
dpp-notary check "urn:example:battery:BT-001"
# Output: ✓ VERIFIED - CURRENT

# 4. Update the DPP
cat > my-battery.json << 'EOF'
{
  "product": {"name": "Battery Module", "model": "BT-001"},
  "battery": {"chemistry": "NMC", "capacity_wh": 5500}
}
EOF

dpp-notary stamp "urn:example:battery:BT-001" my-battery.json --reason "Capacity update"

# 5. Try verifying an old version
OLD_HASH=$(cat dpp/urn_example_battery_BT-001/chain.json | jq -r '.versions[1].sha256')
dpp-notary verify \
  "dpp/urn_example_battery_BT-001/versions/${OLD_HASH}.dpp.json" \
  "dpp/urn_example_battery_BT-001/versions/${OLD_HASH}.dpp.sigstore.json" \
  "dpp/urn_example_battery_BT-001/latest.json" \
  "dpp/urn_example_battery_BT-001/latest.sigstore.json"
# Output: ⚠ STALE - ROLLBACK DETECTED
```

## CLI Commands

| Command | Description |
|---------|-------------|
| `stamp <uid> <file>` | Create and sign a new DPP version |
| `verify <files...>` | Verify DPP authenticity and freshness |
| `check <uid>` | Quick verification by product UID |
| `stamp-all` | Stamp all pending DPPs (for CI) |
| `info <uid>` | Display version history |

### Stamp Options

```bash
dpp-notary stamp "urn:example:product:123" input.json \
    --reason "Initial release" \
    --base-dir ./dpp \
    --no-sign  # Skip signing (for testing only)
```

### Verify Options

```bash
dpp-notary verify \
    dpp/product/versions/abc123.dpp.json \
    dpp/product/versions/abc123.dpp.sigstore.json \
    dpp/product/latest.json \
    dpp/product/latest.sigstore.json \
    --issuer "https://token.actions.githubusercontent.com" \
    --identity-regexp "https://github.com/myorg/myrepo/.*"
```

## CI Integration

Enable automatic stamping in GitHub Actions:

```yaml
# .github/workflows/notary.yml
permissions:
  contents: write
  id-token: write  # Required for keyless signing
```

The workflow will:
1. Detect new DPPs in `pending/<uid>/dpp.json`
2. Stamp and sign using GitHub OIDC tokens
3. Store versioned files in `dpp/<uid>/`
4. Commit signed artifacts back to the repository

See [`.github/workflows/notary.yml`](.github/workflows/notary.yml) for the complete workflow.

## How It Works

### Stamp Flow

1. **Canonicalize**: RFC 8785 JSON Canonicalization Scheme ensures deterministic hashing
2. **Hash**: SHA-256 of canonical bytes
3. **Store**: Content-addressed file at `versions/<sha256>.dpp.json`
4. **Update Pointer**: `latest.json` declares the current hash
5. **Sign**: Sigstore keyless signing with OIDC identity
6. **Log**: Signatures recorded in Rekor transparency log

### Verify Flow

1. **Hash Check**: Re-canonicalize and hash the presented DPP
2. **Signature Check**: Verify both DPP and pointer signatures
3. **Freshness Check**: Compare presented hash to `latest.json`

## Security Properties

| Property | Mechanism |
|----------|-----------|
| **Authenticity** | Sigstore keyless signature with OIDC identity |
| **Freshness** | Signed `latest.json` pointer |
| **Non-repudiation** | Rekor transparency log |
| **Zero key management** | GitHub OIDC tokens |

## Project Structure

```
dpp/
  <uid>/
    versions/
      <sha256>.dpp.json
      <sha256>.dpp.sigstore.json
    latest.json
    latest.sigstore.json
    chain.json
```

### Key Files

- **`<sha256>.dpp.json`**: Immutable, content-addressed DPP version
- **`<sha256>.dpp.sigstore.json`**: Sigstore bundle (signature + certificate + Rekor proof)
- **`latest.json`**: Pointer declaring which version is current
- **`latest.sigstore.json`**: Signed latest pointer
- **`chain.json`**: Human-readable version history (not used for verification)

## Development

### Setup

```bash
# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install with dev dependencies
pip install -e ".[dev]"

# Install pre-commit hooks
pre-commit install
```

### Testing

```bash
# Run tests
pytest

# Run with coverage
pytest --cov=dpp_freshness_notary --cov-report=term-missing

# Run linter
ruff check src/ tests/

# Run type checker
mypy src/
```

## Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Run tests and linting
5. Submit a pull request

## License

Apache-2.0 - see [LICENSE](LICENSE)

## Acknowledgments

- [Sigstore](https://sigstore.dev) for keyless signing infrastructure
- [RFC 8785](https://datatracker.ietf.org/doc/html/rfc8785) for JSON canonicalization
- EU ESPR for motivating DPP standardization
