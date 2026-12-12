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

# --- v2 additions (docs/spec-v2.md section 7). They use their own RNG so the v1 stream is untouched.
V2_SEED_SALT = "v2"
ALEGRA = ("ALEGRA SUSCRIPCION", 6, "699.00")  # concept, day, monthly amount
APPLE_MUSIC = ("APPLE MUSIC", 10, "129.00")
DUOLINGO_TRIAL = ("DUOLINGO PLUS", 9, "1.00")  # trial charge in month 1, day 9
DUOLINGO_PRICE = "229.00"  # 14 days later, then monthly on that day
DUOLINGO_TRIAL_DAYS = 14
AWS_MONTHS = (4, 5, 6)  # 1-based
AWS_DAY = 12
AWS_USD = "12.40"
AWS_CHARGES = {4: "214.52", 5: "216.38", 6: "218.24"}  # MXN for USD 12.40 at a drifting rate
FX_FEE = "8.90"
PAYROLL_V2 = ("NOMINA ACME SA", "18500.00")  # days 15 and last of every month
FREELANCE = {2: (10, "8500.00"), 5: (21, "12300.00")}  # 1-based month -> (day, amount)
FREELANCE_CONCEPT = "SPEI RECIBIDO CLIENTE"
CFE_BILLS = {2: "478.20", 4: "484.70", 6: "1350.00"}  # bimonthly receipt; month 6 is the anomaly
CFE_DAY = 18
# (concept, how many per month, min, max)
V2_VARIABLE = [
    ("STARBUCKS", 2, 45, 140),
    ("DOMINOS PIZZA", 1, 180, 420),
    ("FARMACIA GUADALAJARA", 2, 90, 650),
    ("UBER TRIP", 2, 60, 220),
    ("CHEDRAUI", 1, 300, 1100),
    ("LA COMER", 1, 250, 900),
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


def v2_rows(number: int, last_day: int, rng: random.Random, used: set[Decimal]) -> list[tuple]:
    """v2 rows of one month (1-based `number`) as (day, concept, charge, credit)."""
    rows: list[tuple] = [(day, PAYROLL_V2[0], None, Decimal(PAYROLL_V2[1])) for day in (15, last_day)]
    rows.append((ALEGRA[1], ALEGRA[0], Decimal(ALEGRA[2]), None))
    rows.append((APPLE_MUSIC[1], APPLE_MUSIC[0], Decimal(APPLE_MUSIC[2]), None))
    if number == 1:
        rows.append((DUOLINGO_TRIAL[1], DUOLINGO_TRIAL[0], Decimal(DUOLINGO_TRIAL[2]), None))
    rows.append((DUOLINGO_TRIAL[1] + DUOLINGO_TRIAL_DAYS, DUOLINGO_TRIAL[0], Decimal(DUOLINGO_PRICE), None))
    if number in AWS_MONTHS:
        rows.append((AWS_DAY, f"AWS EMEA USD {AWS_USD}", Decimal(AWS_CHARGES[number]), None))
        rows.append((AWS_DAY, "COMISION POR CONVERSION DIVISAS", Decimal(FX_FEE), None))
    if number in FREELANCE:
        day, amount = FREELANCE[number]
        rows.append((day, FREELANCE_CONCEPT, None, Decimal(amount)))
    if number in CFE_BILLS:
        rows.append((CFE_DAY, "CFE SUMINISTRADOR", Decimal(CFE_BILLS[number]), None))
    for concept, times, low, high in V2_VARIABLE:
        for _ in range(times):
            while True:  # unique amounts with cents, so no accidental duplicates
                amount = Decimal(rng.randint(low * 100, high * 100)) / 100
                if amount not in used and amount % 1 != 0:
                    break
            used.add(amount)
            rows.append((rng.randint(1, last_day), concept, amount, None))
    return rows


def month_rows(index: int, months: int, last_day: int, rng: random.Random, used: set[Decimal],
               rng_v2: random.Random | None = None) -> list[tuple]:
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
    if rng_v2 is not None:
        rows += v2_rows(number, last_day, rng_v2, used)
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


def expected_v2(months: int, start: str, rows_by_file: dict[str, list[tuple]]) -> dict:
    """Expectations for the v2 plants, derived from the same constants that generate the rows."""
    cents = Decimal("0.01")
    ym = {n: f"{y}-{m:02d}" for n, (y, m) in enumerate(month_list(start, months), start=1)}

    def day(n: int, d: int) -> str:
        return f"{ym[n]}-{d:02d}"

    leaks = [
        leak("ghost_subscription", "Alegra", ALEGRA[2], category="software", replaceable_family="cotizaciones"),
        leak("free_trial_converted", "Duolingo", DUOLINGO_PRICE, trial_amount=DUOLINGO_TRIAL[2],
             trial_date=day(1, DUOLINGO_TRIAL[1]), converted_date=day(1, DUOLINGO_TRIAL[1] + DUOLINGO_TRIAL_DAYS)),
        leak("overlapping_service", "Apple Music", APPLE_MUSIC[2], category="music",
             overlaps_with=["Spotify", "Apple Music"]),
    ]
    aws = [n for n in AWS_MONTHS if n in ym]
    if aws:
        total = Decimal(FX_FEE) * len(aws)
        leaks.append(leak("fx_fee", "AWS", str((total / months).quantize(cents, ROUND_HALF_UP)),
                          str((total * 12 / months).quantize(cents, ROUND_HALF_UP)),
                          fee_each=FX_FEE, occurrences=len(aws), usd_amount=AWS_USD,
                          dates=[day(n, AWS_DAY) for n in aws]))

    def total_of(rows: list[tuple], concept: str | None = None) -> str:
        return f"{sum((r[3] for r in rows if r[3] and (concept is None or r[1] == concept)), Decimal('0.00')):.2f}"

    income = {
        name[:7]: {
            "nomina_acme": total_of(rows, PAYROLL_V2[0]),
            "nomina_quincenal": total_of(rows, "NOMINA QUINCENAL"),
            "freelance": total_of(rows, FREELANCE_CONCEPT),
            "total_credits": total_of(rows),
        }
        for name, rows in rows_by_file.items()
    }
    candidates = [
        leak("ghost_subscription", "Duolingo", DUOLINGO_PRICE),
        leak("ghost_subscription", "Apple Music", APPLE_MUSIC[2]),
    ] if months >= 3 else []
    if len(aws) >= 3:
        # The SPEC 5.4 rule (optional service charged >= 3 months) also reaches AWS; it is
        # reported at its latest monthly charge.
        candidates.append(leak("ghost_subscription", "AWS", AWS_CHARGES[aws[-1]]))
    # Detectors that only run the v1 rules (bond.leaks.report) see the FX commission as a
    # generic bank fee; the Auditor replaces it with the fx_fee leak above.
    v1_rules_only = [
        leak("avoidable_fee", "Comisión bancaria", str((Decimal(FX_FEE) * len(aws) / months).quantize(cents, ROUND_HALF_UP)),
             str((Decimal(FX_FEE) * len(aws) * 12 / months).quantize(cents, ROUND_HALF_UP)), fee_type="comision"),
    ] if aws else []
    out = {
        "leaks": leaks,
        "rule_candidates": candidates,
        "v1_rules_only": v1_rules_only,
        "income_per_month": income,
        "freelance": [{"date": day(n, d), "amount": a} for n, (d, a) in sorted(FREELANCE.items()) if n in ym],
        "payroll": {"concept": PAYROLL_V2[0], "amount": PAYROLL_V2[1], "days": "15 and last day of the month"},
        "music_services": {"active": ["Spotify", "Apple Music"], "duplicate": "Apple Music"},
    }
    bills = [n for n in sorted(CFE_BILLS) if n in ym]
    if len(bills) == len(CFE_BILLS):
        normal = [Decimal(CFE_BILLS[n]) for n in bills[:-1]]
        out["anomaly"] = {
            "merchant": "CFE", "kind": "spike", "date": day(bills[-1], CFE_DAY),
            "amount": CFE_BILLS[bills[-1]],
            "typical": str((sum(normal) / len(normal)).quantize(cents, ROUND_HALF_UP)),
            "previous": [{"date": day(n, CFE_DAY), "amount": CFE_BILLS[n]} for n in bills[:-1]],
        }
    return out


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
    rng_v2 = random.Random(f"{seed}:{V2_SEED_SALT}")
    rows_by_file: dict[str, list[tuple]] = {}
    out.mkdir(parents=True, exist_ok=True)
    balance = OPENING_BALANCE
    used: set[Decimal] = set()
    counts, charges, credits = {}, {}, {}
    for index, (year, month) in enumerate(month_list(start, months)):
        last_day = calendar.monthrange(year, month)[1]
        rows = month_rows(index, months, last_day, rng, used, rng_v2)
        name = f"{year}-{month:02d}.csv"
        rows_by_file[name] = rows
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
        "expected_v2": expected_v2(months, start, rows_by_file),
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
