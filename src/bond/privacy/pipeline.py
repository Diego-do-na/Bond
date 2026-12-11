"""Full local privacy redaction pipeline: header_strip -> regex -> llm -> verify -> audit.

Every transaction returned by ``redact_transactions`` has passed the full local
redaction chain and is marked with private attribute ``_redacted = True`` (and
tracked via ``is_redacted``) so callers know it is safe to send to cloud LLM
calls with ``already_redacted=True``.

Logging rule: nothing here logs transaction descriptions or redacted values.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from bond.core.models import Transaction
from bond.privacy import header_strip, llm_redact, regex_redact, verify
from bond.privacy.audit import AuditLog

__all__ = ["PrivacyResult", "is_redacted", "redact_transactions"]

_MAX_SAMPLE = 3
_VERIFIED_TOKEN = "[DESCRIPCION_TACHADA]"
_REDACTED_IDS: set[str] = set()


@dataclass
class PrivacyResult:
    """Output of ``redact_transactions``."""

    transactions: list[Transaction]
    counts: dict[str, int] = field(default_factory=dict)
    sample: list[tuple[str, str]] = field(default_factory=list)
    llm_used: bool = False


def is_redacted(transaction: Transaction) -> bool:
    """Return True if ``transaction`` was produced by ``redact_transactions``."""
    return bool(getattr(transaction, "_redacted", False)) or transaction.id in _REDACTED_IDS


def _mark_redacted(transaction: Transaction) -> Transaction:
    """Mark a transaction copy with private attribute ``_redacted = True``."""
    object.__setattr__(transaction, "_redacted", True)
    _REDACTED_IDS.add(transaction.id)
    return transaction


def _build_sample(
    after_regex: list[str],
    final_descriptions: list[str],
    regex_touched: list[bool],
) -> list[tuple[str, str]]:
    """Select up to 3 ``(after_regex, final)`` pairs for the UI.

    The first element is NEVER the raw line: it is always post-regex and
    enforced through ``verify.enforce`` so no unverified fixed-format PII can
    appear even if regex missed it.
    """
    sample: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def _add(before: str, after: str) -> None:
        safe_before = verify.enforce(before)
        pair = (safe_before, after)
        if pair not in seen and len(sample) < _MAX_SAMPLE:
            seen.add(pair)
            sample.append(pair)

    # First priority: lines further modified by llm_redact or verify.
    for before, after in zip(after_regex, final_descriptions):
        if before != after:
            _add(before, after)
            if len(sample) >= _MAX_SAMPLE:
                return sample

    # Second priority: lines where regex_redact replaced fixed-format PII.
    for before, after, touched in zip(after_regex, final_descriptions, regex_touched):
        if touched:
            _add(before, after)
            if len(sample) >= _MAX_SAMPLE:
                return sample

    return sample


def redact_transactions(
    transactions: Sequence[Transaction],
    *,
    use_llm: bool = True,
    run_id: str | None = None,
    audit_log: AuditLog | None = None,
) -> PrivacyResult:
    """Run ``header_strip -> regex_redact -> llm_redact -> verify`` on transactions.

    Does not mutate the caller's ``Transaction`` instances. Every returned
    transaction carries ``_redacted = True``.
    """
    tx_list = list(transactions)
    stripped = header_strip.strip_transactions(tx_list)
    stripped_count = len(tx_list) - len(stripped)

    counts: Counter[str] = Counter()
    after_regex: list[str] = []
    regex_touched: list[bool] = []

    # Step 2: deterministic regex redaction.
    for tx in stripped:
        redacted_desc, tx_counts = regex_redact.redact(tx.description)
        after_regex.append(redacted_desc)
        regex_touched.append(bool(tx_counts))
        counts.update(tx_counts)

    # Step 3: optional local-LLM redaction for descriptions that may contain names/addresses.
    after_llm = list(after_regex)
    llm_used = False
    if use_llm:
        llm_indices = [i for i, desc in enumerate(after_regex) if llm_redact.needs_llm(desc)]
        if llm_indices:
            batch_input = [after_regex[i] for i in llm_indices]
            batch_result = llm_redact.redact_batch(batch_input)
            llm_used = batch_result.llm_used
            counts.update(batch_result.counts)
            for idx, new_desc in zip(llm_indices, batch_result):
                after_llm[idx] = new_desc

    # Build fresh Transaction copies so input objects are never mutated.
    pre_verify = [
        tx.model_copy(update={"description": desc})
        for tx, desc in zip(stripped, after_llm)
    ]

    # Step 4: final verification barrier.
    verified = verify.assert_clean(pre_verify)

    final_descriptions: list[str] = []
    final_transactions: list[Transaction] = []
    for before_tx, after_tx in zip(pre_verify, verified):
        if after_tx.description == _VERIFIED_TOKEN and before_tx.description != _VERIFIED_TOKEN:
            counts[_VERIFIED_TOKEN] += 1
        final_descriptions.append(after_tx.description)
        final_transactions.append(_mark_redacted(after_tx))

    final_counts = {token: n for token, n in counts.items() if n > 0}
    sample = _build_sample(after_regex, final_descriptions, regex_touched)

    # Step 5: audit logging (counts only, never values).
    if run_id is not None:
        target_log = audit_log if audit_log is not None else AuditLog.get()
        target_log.record(
            run_id,
            final_counts,
            llm_used=llm_used,
            transactions_count=len(final_transactions),
            stripped_headers=stripped_count,
        )

    return PrivacyResult(
        transactions=final_transactions,
        counts=final_counts,
        sample=sample,
        llm_used=llm_used,
    )
