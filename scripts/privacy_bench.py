"""Benchmark local privacy redaction recall over the synthetic corpus.

Loads ``data/synthetic/*.csv`` with ``bond.ingest.pipeline.load_files``, runs
``bond.privacy.pipeline.redact_transactions`` both without LLM
(``use_llm=False``) and with LLM (``use_llm=True``), compares token counts
against ``expected.json``, scans every resulting description for any surviving
planted PII values, and prints a summary table (type / planted / redacted /
recall). Never prints raw PII values.

Exits with code 0 when fixed-format regex recall is 100 % and every output
description passes ``bond.privacy.verify``; exits with code 1 otherwise.

Usage::

    python scripts/privacy_bench.py

Example output (latest run over ``data/synthetic/``)::

    === Sin LLM (use_llm=False) ===
    tipo       token        plantados  conteo tachados   recall
    -----------------------------------------------------------
    name       [NOMBRE]             3       0        0     0.0%
    clabe      [CLABE]              1       1        1   100.0%
    card       [TARJETA]            1       1        1   100.0%
    email      [EMAIL]              1       1        1   100.0%
    phone      [TEL]                1       1        1   100.0%
    rfc        [RFC]                1       1        1   100.0%
    -----------------------------------------------------------
    violaciones verify: 0

    === Con LLM (use_llm=True) ===
    tipo       token        plantados  conteo tachados   recall
    -----------------------------------------------------------
    name       [NOMBRE]             3       0        0     0.0%
    clabe      [CLABE]              1       1        1   100.0%
    card       [TARJETA]            1       1        1   100.0%
    email      [EMAIL]              1       1        1   100.0%
    phone      [TEL]                1       1        1   100.0%
    rfc        [RFC]                1       1        1   100.0%
    -----------------------------------------------------------
    violaciones verify: 0
    Ollama no disponible: se conservaron descripciones sin tachar nombres (recall regex intacto).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from bond.ingest.pipeline import load_files  # noqa: E402
from bond.privacy import verify  # noqa: E402
from bond.privacy.pipeline import PrivacyResult, redact_transactions  # noqa: E402

TYPE_TO_TOKEN: dict[str, str] = {
    "clabe": "[CLABE]",
    "card": "[TARJETA]",
    "email": "[EMAIL]",
    "phone": "[TEL]",
    "rfc": "[RFC]",
    "curp": "[CURP]",
    "iban": "[IBAN]",
    "account": "[CUENTA]",
    "name": "[NOMBRE]",
    "address": "[DIRECCION]",
}

REGEX_TYPES = frozenset({"clabe", "card", "email", "phone", "rfc", "curp", "iban", "account"})


def _evaluate(
    result: PrivacyResult,
    expected_counts: dict[str, int],
    planted_values: dict[str, list[str]],
) -> tuple[list[dict], bool, int]:
    """Compare result counts and scan descriptions for planted PII values."""
    descriptions_lower = [tx.description.lower() for tx in result.transactions]
    verify_failures = sum(1 for tx in result.transactions if not verify.verify(tx.description)[0])

    rows: list[dict] = []
    regex_ok = verify_failures == 0

    for pii_type, values in planted_values.items():
        token = TYPE_TO_TOKEN.get(pii_type, f"[{pii_type.upper()}]")
        planted = len(values)
        expected_n = expected_counts.get(pii_type, planted)
        count_reported = result.counts.get(token, 0)
        surviving = sum(
            1 for value in values if any(value.lower() in desc for desc in descriptions_lower)
        )
        redacted = planted - surviving
        recall = (redacted / planted * 100.0) if planted > 0 else 100.0
        is_regex = pii_type in REGEX_TYPES
        if is_regex and (recall < 100.0 or count_reported != expected_n):
            regex_ok = False
        rows.append(
            {
                "type": pii_type,
                "token": token,
                "planted": planted,
                "expected": expected_n,
                "count": count_reported,
                "redacted": redacted,
                "recall": recall,
                "is_regex": is_regex,
            }
        )

    return rows, regex_ok, verify_failures


def _format_table(title: str, rows: list[dict], verify_failures: int, note: str | None = None) -> str:
    lines = [
        f"=== {title} ===",
        f"{'tipo':<10} {'token':<12} {'plantados':>9} {'conteo':>7} {'tachados':>8} {'recall':>8}",
        "-" * 59,
    ]
    for row in rows:
        lines.append(
            f"{row['type']:<10} {row['token']:<12} {row['planted']:>9} "
            f"{row['count']:>7} {row['redacted']:>8} {row['recall']:>7.1f}%"
        )
    lines.append("-" * 59)
    lines.append(f"violaciones verify: {verify_failures}")
    if note:
        lines.append(note)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark de recall de privacidad en Bond.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=ROOT / "data" / "synthetic",
        help="Directorio con CSVs sintéticos y expected.json.",
    )
    args = parser.parse_args(argv)

    csv_paths = sorted(args.data_dir.glob("*.csv"))
    if not csv_paths:
        print(f"No se encontraron archivos CSV en {args.data_dir}", file=sys.stderr)
        return 1

    expected_path = args.data_dir / "expected.json"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    expected_counts: dict[str, int] = expected["pii"]
    planted_values: dict[str, list[str]] = expected["pii_values"]

    ingest = load_files(csv_paths)
    if ingest.errors:
        print(f"Errores de ingesta: {ingest.errors}", file=sys.stderr)
        return 1

    res_no_llm = redact_transactions(ingest.transactions, use_llm=False)
    rows_no_llm, ok_no_llm, vf_no_llm = _evaluate(res_no_llm, expected_counts, planted_values)
    print(_format_table("Sin LLM (use_llm=False)", rows_no_llm, vf_no_llm))
    print()

    res_llm = redact_transactions(ingest.transactions, use_llm=True)
    rows_llm, ok_llm, vf_llm = _evaluate(res_llm, expected_counts, planted_values)
    if res_llm.llm_used:
        name_row = next((r for r in rows_llm if r["type"] == "name"), None)
        llm_note = (
            f"Ollama disponible: recall de nombres = {name_row['recall']:.1f}%"
            if name_row is not None
            else "Ollama disponible."
        )
    else:
        llm_note = "Ollama no disponible: se conservaron descripciones sin tachar nombres (recall regex intacto)."
    print(_format_table("Con LLM (use_llm=True)", rows_llm, vf_llm, note=llm_note))

    return 0 if (ok_no_llm and ok_llm) else 1


if __name__ == "__main__":
    raise SystemExit(main())
