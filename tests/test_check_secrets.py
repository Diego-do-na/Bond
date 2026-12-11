import subprocess
import sys
from pathlib import Path

from scripts.check_secrets import scan_paths

ROOT = Path(__file__).resolve().parents[1]


def test_fixture_cli_detects_fake_key_and_accepts_clean_text():
    bad = subprocess.run(
        [sys.executable, "scripts/check_secrets.py", "tests/fixtures_secrets/bad.txt"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    good = subprocess.run(
        [sys.executable, "scripts/check_secrets.py", "tests/fixtures_secrets/good.txt"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert bad.returncode == 1
    assert "Anthropic API key" in bad.stdout
    assert "DO-NOT-USE" not in bad.stdout
    assert good.returncode == 0
    assert good.stdout == ""


def test_financial_patterns_are_scoped_and_credentials_are_not(tmp_path):
    outside = tmp_path / "scripts" / "temporary-secret-scan.txt"
    exempt = tmp_path / "tests" / "temporary-secret-scan.txt"
    outside.parent.mkdir()
    exempt.parent.mkdir()
    outside.write_text("ID 123456789012345678; card 4111 1111 1111 1111", encoding="utf-8")
    exempt.write_text("ID 123456789012345678; card 4111 1111 1111 1111", encoding="utf-8")
    try:
        outside_findings = scan_paths([outside], root=tmp_path)
        exempt_findings = scan_paths([exempt], root=tmp_path)
    finally:
        outside.unlink()
        exempt.unlink()

    assert {finding.reason for finding in outside_findings} == {
        "18-digit financial identifier",
        "Luhn-valid card number",
    }
    assert exempt_findings == []


def test_credential_patterns_and_env_filename_are_reported(tmp_path):
    source = tmp_path / "source.txt"
    env_file = tmp_path / ".env"
    credential_lines = [
        "token re" + "_" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "AWS AKIA" + "1234567890ABCDEF",
        "pass" + 'word = "fakepass123"',
    ]
    source.write_text("\n".join(credential_lines), encoding="utf-8")
    env_file.write_text("synthetic placeholder", encoding="utf-8")

    findings = scan_paths([source, env_file], root=tmp_path)

    assert {finding.reason for finding in findings} == {
        "API token",
        "AWS access key",
        "password assignment",
        "environment file",
    }
