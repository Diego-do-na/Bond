"""Reject likely credentials and payment details in files before they are committed."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRET_PATTERNS = (
    # A key needs a token after the prefix; the bare prefix in docs describing the rule is not a key.
    ("Anthropic API key", re.compile("sk-ant" + r"-[A-Za-z0-9_\-]{10,}")),
    ("API token", re.compile(r"re_[A-Za-z0-9]{20,}")),
    ("AWS access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("password assignment", re.compile(r"""password\s*=\s*["'][^"']{6,}""", re.IGNORECASE)),
)
FINANCIAL_PATTERN = re.compile(r"(?<!\d)(?:\d[ -]?){15}\d(?!\d)|(?<!\d)\d{18}(?!\d)")
# Fictitious values planted in the synthetic corpus (listed in data/synthetic/expected.json
# under pii_values); docs and generators quote them on purpose.
SYNTHETIC_FINANCIAL_VALUES = frozenset({"012180001234567897", "4152313412345678"})
# Marks a line whose financial-looking number is a documented fake example. It never
# silences credential patterns.
ALLOW_MARKER = "check-secrets: allow"
IGNORED_DIRS = {".git", ".venv", "__pycache__", "dist", "node_modules"}


@dataclass(frozen=True)
class Finding:
    path: Path
    line: int
    reason: str


def _is_financial_exempt(path: Path, root: Path) -> bool:
    try:
        relative = path.relative_to(root)
    except ValueError:
        return False
    parts = relative.parts
    # `.agents/` holds vendored third-party agent skills (see skills-lock.json); their demo
    # assets ship sample card-like numbers. Credential patterns are still checked there.
    return bool(
        parts and (parts[0] in {"tests", ".agents"} or parts[:2] == ("data", "synthetic"))
    )


def _has_luhn_checksum(value: str) -> bool:
    digits = [int(digit) for digit in value if digit.isdigit()]
    if len(digits) != 16:
        return False
    checksum = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def scan_paths(paths: Iterable[str | Path], root: Path = ROOT) -> list[Finding]:
    """Scan repository paths and return generic findings without exposing matched text."""
    root = root.resolve()
    findings: list[Finding] = []
    seen: set[Path] = set()

    for item in paths:
        path = Path(item)
        if not path.is_absolute():
            path = root / path
        path = path.resolve()
        if path in seen:
            continue
        seen.add(path)

        try:
            relative = path.relative_to(root)
        except ValueError:
            findings.append(Finding(Path(str(item)), 0, "path outside repository"))
            continue

        if path.name == ".env":
            findings.append(Finding(relative, 0, "environment file"))
        if not path.is_file():
            continue

        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        except OSError:
            findings.append(Finding(relative, 0, "unreadable file"))
            continue
        financial_exempt = _is_financial_exempt(path, root)
        for line_number, line in enumerate(text.splitlines(), start=1):
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append(Finding(relative, line_number, label))
            if not financial_exempt and ALLOW_MARKER not in line:
                for match in FINANCIAL_PATTERN.finditer(line):
                    digits = "".join(character for character in match.group() if character.isdigit())
                    if digits in SYNTHETIC_FINANCIAL_VALUES or len(set(digits)) == 1:
                        continue
                    if len(digits) == 18:
                        findings.append(Finding(relative, line_number, "18-digit financial identifier"))
                    elif _has_luhn_checksum(digits):
                        findings.append(Finding(relative, line_number, "Luhn-valid card number"))

    return findings


def _git_paths(*args: str) -> list[str]:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError):
        print("check_secrets: unable to list repository files with git", file=sys.stderr)
        raise SystemExit(1)
    return [entry.decode("utf-8", errors="surrogateescape") for entry in result.stdout.split(b"\0") if entry]


def _all_paths() -> list[str]:
    paths = _git_paths("ls-files", "--cached", "--others", "--exclude-standard", "-z")
    # This fixture is scanned explicitly by its test and intentionally contains a fake key.
    paths = [path for path in paths if path != "tests/fixtures_secrets/bad.txt"]
    for current, directories, filenames in os.walk(ROOT):
        directories[:] = sorted(directory for directory in directories if directory not in IGNORED_DIRS)
        if ".env" in filenames:
            path = str((Path(current) / ".env").relative_to(ROOT))
            if path not in paths:
                paths.append(path)
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="scan tracked and non-ignored repository files")
    parser.add_argument("paths", nargs="*", help="paths to scan (defaults to staged files)")
    args = parser.parse_args(argv)
    if args.all and args.paths:
        parser.error("--all cannot be combined with paths")

    if args.all:
        paths = _all_paths()
    elif args.paths:
        paths = args.paths
    else:
        paths = _git_paths("diff", "--cached", "--name-only", "-z")

    findings = scan_paths(paths)
    for finding in findings:
        print(f"{finding.path}:{finding.line}: possible {finding.reason}")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
