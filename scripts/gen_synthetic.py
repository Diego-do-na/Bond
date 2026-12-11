"""Generate the synthetic bank corpus described in SPEC 5.11 (deterministic).

Everything here is invented: account holder, balances and the planted PII.
Usage: python scripts/gen_synthetic.py --months 6 --seed 42 --out data/synthetic/ --start 2026-06
"""

import argparse
import calendar
import csv
import json
import random
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HEADER_ROWS = [
    ["Titular: LUCIA FERNANDA ROBLES FICTICIA"],
    ["Domicilio: CALLE INVENTADA 100, COL. EJEMPLO, GUADALAJARA, JAL."],
    ["No. de cliente: 00000000"],
    [],
]
COLUMNS = ["Fecha", "Concepto", "Cargo", "Abono", "Saldo"]

OPENING_BALANCE = Decimal("25000.00")
PAYROLL = Decimal("12500.00")

# (merchant, concept, day of month, amount)
SUBSCRIPTIONS = [
    ("Netflix", "NETFLIX.COM", 3, "219.00"),
    ("Spotify", "SPOTIFY PREMIUM", 5, "115.00"),
    ("Disney+", "DISNEY PLUS", 8, "159.00"),
    ("HBO Max", "HBO MAX", 11, "149.00"),
    ("Canva", "CANVA PRO", 14, "149.00"),
    ("Microsoft 365", "MICROSOFT*365", 17, "129.00"),
    ("Sports World", "SPORTS WORLD MENSUALIDAD", 2, "1099.00"),
    ("Telcel", "TELCEL PLAN POSTPAGO", 20, "499.00"),
]
SPOTIFY_NEW_PRICE = "129.00"
SPOTIFY_INCREASE_MONTH = 4  # 1-based
TELCEL_DUPLICATE_MONTH = 5
ANNUAL_FEE_MONTH = 2
ANNUAL_FEE = "950.00"
ACCOUNT_FEE = "120.00"

# (concept, min, max). Each one appears at least twice a month so that none of
# them looks like a monthly recurring charge.
VARIABLE = [
    ("WALMART SUPERCENTER", 250, 1400),
    ("SORIANA HIPER", 180, 900),
    ("GASOLINERA PEMEX", 400, 900),
    ("OXXO", 35, 260),
]

# (month index, day, concept, charge, credit, {pii type: value})
PII_ROWS = [
    (0, 9, "SPEI A MARIA GOMEZ RUIZ CLABE 012180001234567897", "1850.00", None,
     {"name": "MARIA GOMEZ RUIZ", "clabe": "012180001234567897"}),
    (1, 18, "PAGO TDC 4152313412345678", "2300.00", None, {"card": "4152313412345678"}),
    (2, 12, "TRANSF DE JUAN PEREZ LOPEZ", None, "750.00", {"name": "JUAN PEREZ LOPEZ"}),
    (2, 23, "REF maria.gomez@example.com", "340.00", None, {"email": "maria.gomez@example.com"}),
    (3, 7, "TEL 3312345678", "200.00", None, {"phone": "3312345678"}),
    (4, 24, "RFC GORM900101AB3", "1160.00", None, {"rfc": "GORM900101AB3"}),
    (5, 10, "DEPOSITO ANA LUISA TORRES", None, "600.00", {"name": "ANA LUISA TORRES"}),
]


def money(value: Decimal) -> str:
    return f"{value:,.2f}"


def month_list(start: str, months: int) -> list[tuple[int, int]]:
    year, month = (int(part) for part in start.split("-"))
    date(year, month, 1)  # validates the month
    out = []
    for offset in range(months):
        extra_years, zero_month = divmod(month - 1 + offset, 12)
        out.append((year + extra_years, zero_month + 1))
    return out


def variable_rows(rng: random.Random, last_day: int, used: set[Decimal]) -> list[tuple]:
    concepts = [v for v in VARIABLE for _ in range(2)]
    concepts += [rng.choice(VARIABLE) for _ in range(rng.randint(10, 14) - len(concepts))]
    rows = []
    for concept, low, high in concepts:
        # Amounts never repeat, so no accidental duplicate charges.
        while True:
            amount = Decimal(rng.randint(low * 100, high * 100)) / 100
            if amount not in used:
                break
        used.add(amount)
        rows.append((rng.randint(1, last_day), concept, amount, None))
    return rows


def month_rows(index: int, months: int, last_day: int, rng: random.Random, used: set[Decimal]) -> list[tuple]:
    """Rows of one month as (day, concept, charge, credit)."""
    number = index + 1
    rows: list[tuple] = [(day, "NOMINA QUINCENAL", None, PAYROLL) for day in (15, last_day)]
    for merchant, concept, day, amount in SUBSCRIPTIONS:
        if merchant == "Spotify" and number >= SPOTIFY_INCREASE_MONTH:
            amount = SPOTIFY_NEW_PRICE
        if merchant == "Telcel":
            rows.append((day, f"{concept} REF {48000 + number}", Decimal(amount), None))
            if number == TELCEL_DUPLICATE_MONTH:
                rows.append((day, f"{concept} REF {48900 + number}", Decimal(amount), None))
        else:
            rows.append((day, concept, Decimal(amount), None))
    rows.append((28, "COMISION MANEJO DE CUENTA", Decimal(ACCOUNT_FEE), None))
    if number == ANNUAL_FEE_MONTH:
        rows.append((21, "ANUALIDAD TARJETA", Decimal(ANNUAL_FEE), None))
    for pii_month, day, concept, charge, credit, _ in PII_ROWS:
        # Wraps around when fewer than 6 months, so all PII is always planted.
        if pii_month % months == index:
            rows.append((day, concept, Decimal(charge) if charge else None, Decimal(credit) if credit else None))
    rows += variable_rows(rng, last_day, used)
    return sorted(rows, key=lambda row: row[0])  # stable: ties keep insertion order


def leak(kind: str, merchant: str, monthly: str, annual: str | None = None, **extra) -> dict:
    cents = Decimal("0.01")
    yearly = Decimal(annual) if annual else Decimal(monthly) * 12
    return {
        "kind": kind,
        "merchant": merchant,
        "monthly": str(Decimal(monthly).quantize(cents, ROUND_HALF_UP)),
        "annual": str(yearly.quantize(cents, ROUND_HALF_UP)),
        **extra,
    }


def expected_leaks(months: int) -> list[dict]:
    leaks = []
    if months >= 3:
        leaks += [
            leak("ghost_subscription", "Sports World", "1099.00"),
            leak("ghost_subscription", "Disney+", "159.00"),
            leak("ghost_subscription", "Canva", "149.00"),
        ]
    if months >= SPOTIFY_INCREASE_MONTH + 1:  # the new price must hold for 2 periods
        leaks.append(leak("price_increase", "Spotify", "14.00"))
    if months >= TELCEL_DUPLICATE_MONTH:  # one-off: not annualized
        leaks.append(leak("duplicate_charge", "Telcel", "499.00", "499.00"))
    leaks.append(leak("avoidable_fee", "Comisión bancaria", ACCOUNT_FEE, fee_type="account_maintenance"))
    if months >= ANNUAL_FEE_MONTH:
        monthly = str(Decimal(ANNUAL_FEE) / 12)
        leaks.append(leak("avoidable_fee", "Comisión bancaria", monthly, ANNUAL_FEE, fee_type="annual_fee"))
    return leaks


def rule_candidates(months: int) -> list[dict]:
    """Optional services not planted as ghosts that the SPEC 5.4 rule also matches."""
    if months < 3:
        return []
    spotify = SPOTIFY_NEW_PRICE if months >= SPOTIFY_INCREASE_MONTH else "115.00"
    return [
        leak("ghost_subscription", merchant, amount)
        for merchant, amount in [
            ("Netflix", "219.00"),
            ("Spotify", spotify),
            ("HBO Max", "149.00"),
            ("Microsoft 365", "129.00"),
        ]
    ]


def generate(out: Path, months: int = 6, seed: int = 42, start: str = "2026-06") -> dict:
    """Write one CSV per month plus expected.json into `out`; return the expected data."""
    if months < 1:
        raise ValueError("months must be at least 1")
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=True)
    balance = OPENING_BALANCE
    used: set[Decimal] = set()
    counts, charges, credits = {}, {}, {}
    for index, (year, month) in enumerate(month_list(start, months)):
        last_day = calendar.monthrange(year, month)[1]
        rows = month_rows(index, months, last_day, rng, used)
        name = f"{year}-{month:02d}.csv"
        with (out / name).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerows(HEADER_ROWS)
            writer.writerow(COLUMNS)
            for day, concept, charge, credit in rows:
                balance += (credit or 0) - (charge or 0)
                writer.writerow([
                    date(year, month, day).strftime("%d/%m/%Y"),
                    concept,
                    money(charge) if charge else "",
                    money(credit) if credit else "",
                    money(balance),
                ])
        counts[name] = len(rows)
        charges[name] = f"{sum(row[2] for row in rows if row[2]):.2f}"
        credits[name] = f"{sum(row[3] for row in rows if row[3]):.2f}"

    pii_values: dict[str, list[str]] = {}
    for *_, planted in PII_ROWS:
        for kind, value in planted.items():
            pii_values.setdefault(kind, []).append(value)

    expected = {
        "seed": seed,
        "start": start,
        "months": months,
        "transactions_per_file": counts,
        "total_transactions": sum(counts.values()),
        "charges_per_file": charges,
        "credits_per_file": credits,
        "leaks": expected_leaks(months),
        "rule_candidates": rule_candidates(months),
        "pii": {kind: len(values) for kind, values in pii_values.items()},
        "pii_values": pii_values,
    }
    text = json.dumps(expected, indent=2, ensure_ascii=False) + "\n"
    (out / "expected.json").write_text(text, encoding="utf-8", newline="\n")
    return expected


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Generate Bond's synthetic bank statements.")
    parser.add_argument("--months", type=int, default=6)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--start", default="2026-06", help="first month, YYYY-MM")
    args = parser.parse_args(argv)
    expected = generate(args.out, args.months, args.seed, args.start)
    print(f"{len(expected['transactions_per_file'])} files, {expected['total_transactions']} transactions -> {args.out}")


if __name__ == "__main__":
    main()
