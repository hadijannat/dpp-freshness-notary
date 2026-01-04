"""
Utility functions for path handling and configuration.
"""

import os
from pathlib import Path


def get_project_root() -> Path:
    """
    Find the project root directory.

    Looks for pyproject.toml or .git directory to identify root.
    """
    current = Path.cwd()

    for parent in [current, *list(current.parents)]:
        if (parent / "pyproject.toml").exists():
            return parent
        if (parent / ".git").exists():
            return parent

    return current


def get_dpp_base_dir() -> Path:
    """Get the DPP storage base directory."""
    env_path = os.environ.get("DPP_BASE_DIR")
    if env_path:
        return Path(env_path)
    return get_project_root() / "dpp"


def sanitize_uid(uid: str) -> str:
    """
    Sanitize a UID for use in filesystem paths.

    Replaces characters that are problematic in paths.
    """
    replacements = [
        ("/", "_"),
        (":", "_"),
        (" ", "_"),
        ("\\", "_"),
        ("<", "_"),
        (">", "_"),
        ('"', "_"),
        ("|", "_"),
        ("?", "_"),
        ("*", "_"),
    ]

    result = uid
    for old, new in replacements:
        result = result.replace(old, new)

    return result


def is_running_in_ci() -> bool:
    """Check if we're running in a CI environment."""
    ci_env_vars = [
        "CI",
        "GITHUB_ACTIONS",
        "GITLAB_CI",
        "CIRCLECI",
        "TRAVIS",
        "JENKINS_URL",
    ]

    return any(os.environ.get(var) for var in ci_env_vars)


def get_github_workflow_identity() -> str | None:
    """
    Get the GitHub Actions workflow identity string.

    This is the subject identity that will appear in Sigstore certificates
    when signing in GitHub Actions.

    Format: https://github.com/<owner>/<repo>/.github/workflows/<workflow>.yml@<ref>
    """
    repo = os.environ.get("GITHUB_REPOSITORY")
    workflow = os.environ.get("GITHUB_WORKFLOW_REF")

    if repo and workflow:
        return workflow

    return None
