"""Post-check invariants for basket comparison tool results.

The calculator in `basket.py` already computes totals. This module audits a
finished `BasketComparison` so regressions cannot silently corrupt answers.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.agent_platform.grocery.records import (
    PRICE_PRECISION,
    BasketComparison,
    BasketLineComparison,
    percent,
)


@dataclass(frozen=True)
class BasketValidationFinding:
    """One invariant failure or warning on a basket comparison result."""

    code: str
    message: str
    severity: str  # "error" or "warning"


@dataclass(frozen=True)
class BasketValidationReport:
    """Collected findings from one or more basket validation checks."""

    findings: list[BasketValidationFinding] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(finding.severity == "error" for finding in self.findings)


def _line_price_for_chain(
    line: BasketLineComparison, chain: str
) -> float | None:
    """Return the line total for `chain`, or None if absent / unpriced."""

    return next(
        (entry.price for entry in line.line_totals if entry.chain == chain),
        None,
    )


def validate_line_totals(
    result: BasketComparison,
) -> list[BasketValidationFinding]:
    """Check each line_total equals quantity × unit_price (or both None)."""

    findings: list[BasketValidationFinding] = []

    for line in result.lines:
        if len(line.unit_prices) != len(line.line_totals):
            findings.append(
                BasketValidationFinding(
                    code="line_price_length_mismatch",
                    message=(
                        f"item_code {line.item_code}: unit_prices has "
                        f"{len(line.unit_prices)} entries but line_totals has "
                        f"{len(line.line_totals)}"
                    ),
                    severity="error",
                )
            )
            continue

        for unit, total in zip(line.unit_prices, line.line_totals, strict=True):
            if unit.chain != total.chain:
                findings.append(
                    BasketValidationFinding(
                        code="line_chain_mismatch",
                        message=(
                            f"item_code {line.item_code}: unit chain "
                            f"{unit.chain!r} does not match line-total chain "
                            f"{total.chain!r}"
                        ),
                        severity="error",
                    )
                )
                continue

            unit_price = unit.price
            line_total = total.price

            if unit_price is None and line_total is None:
                continue

            if unit_price is None or line_total is None:
                findings.append(
                    BasketValidationFinding(
                        code="line_total_null_mismatch",
                        message=(
                            f"item_code {line.item_code}, chain {unit.chain}: "
                            f"unit_price={unit_price!r}, line_total={line_total!r}"
                        ),
                        severity="error",
                    )
                )
                continue

            expected = round(line.quantity * unit_price, PRICE_PRECISION)
            if line_total != expected:
                findings.append(
                    BasketValidationFinding(
                        code="line_total_mismatch",
                        message=(
                            f"item_code {line.item_code}, chain {unit.chain}: "
                            f"line_total={line_total} but "
                            f"quantity×unit_price={expected} "
                            f"(qty={line.quantity}, unit={unit_price})"
                        ),
                        severity="error",
                    )
                )

    return findings


def validate_chain_totals(
    result: BasketComparison,
) -> list[BasketValidationFinding]:
    """Check each chain total equals the sum of that chain's priced line totals."""

    findings: list[BasketValidationFinding] = []

    for chain_total in result.single_chain_totals:
        running = 0.0
        priced_lines = 0
        for line in result.lines:
            line_price = _line_price_for_chain(line, chain_total.chain)
            if line_price is None:
                continue
            running += line_price
            priced_lines += 1

        expected = round(running, PRICE_PRECISION) if priced_lines > 0 else None
        if chain_total.total != expected:
            findings.append(
                BasketValidationFinding(
                    code="chain_total_mismatch",
                    message=(
                        f"chain {chain_total.chain}: total={chain_total.total!r} "
                        f"but sum of priced line_totals={expected!r}"
                    ),
                    severity="error",
                )
            )

    return findings


def validate_chain_completeness(
    result: BasketComparison,
) -> list[BasketValidationFinding]:
    """Check priced_lines, missing_item_codes, and is_complete per chain."""

    findings: list[BasketValidationFinding] = []
    line_count = len(result.lines)

    for chain_total in result.single_chain_totals:
        expected_missing = [
            line.item_code
            for line in result.lines
            if _line_price_for_chain(line, chain_total.chain) is None
        ]
        expected_priced = line_count - len(expected_missing)
        expected_complete = expected_priced == line_count and line_count > 0

        if chain_total.priced_lines != expected_priced:
            findings.append(
                BasketValidationFinding(
                    code="chain_priced_lines_mismatch",
                    message=(
                        f"chain {chain_total.chain}: priced_lines="
                        f"{chain_total.priced_lines} but expected {expected_priced}"
                    ),
                    severity="error",
                )
            )

        if chain_total.missing_item_codes != expected_missing:
            findings.append(
                BasketValidationFinding(
                    code="chain_missing_codes_mismatch",
                    message=(
                        f"chain {chain_total.chain}: missing_item_codes="
                        f"{chain_total.missing_item_codes} but expected "
                        f"{expected_missing}"
                    ),
                    severity="error",
                )
            )

        if chain_total.is_complete != expected_complete:
            findings.append(
                BasketValidationFinding(
                    code="chain_is_complete_mismatch",
                    message=(
                        f"chain {chain_total.chain}: is_complete="
                        f"{chain_total.is_complete} but expected "
                        f"{expected_complete}"
                    ),
                    severity="error",
                )
            )

    return findings


def validate_counts(result: BasketComparison) -> list[BasketValidationFinding]:
    """Check requested/compared/missing counts stay coherent."""

    findings: list[BasketValidationFinding] = []

    if result.compared_lines != len(result.lines):
        findings.append(
            BasketValidationFinding(
                code="compared_lines_mismatch",
                message=(
                    f"compared_lines={result.compared_lines} but "
                    f"len(lines)={len(result.lines)}"
                ),
                severity="error",
            )
        )

    expected_requested = result.compared_lines + len(result.missing_item_codes)
    if result.requested_lines != expected_requested:
        findings.append(
            BasketValidationFinding(
                code="requested_lines_mismatch",
                message=(
                    f"requested_lines={result.requested_lines} but "
                    f"compared_lines + missing_item_codes = {expected_requested}"
                ),
                severity="error",
            )
        )

    compared_codes = {line.item_code for line in result.lines}
    overlap = compared_codes.intersection(result.missing_item_codes)
    if overlap:
        findings.append(
            BasketValidationFinding(
                code="missing_codes_overlap",
                message=(
                    f"missing_item_codes overlap compared lines: "
                    f"{sorted(overlap)}"
                ),
                severity="error",
            )
        )

    return findings


def validate_mixed_store_total(
    result: BasketComparison,
) -> list[BasketValidationFinding]:
    """Check mixed_store_total equals the sum of each line's cheapest total."""

    findings: list[BasketValidationFinding] = []
    parts = [
        line.cheapest_line_total
        for line in result.lines
        if line.cheapest_line_total is not None
    ]
    expected = round(sum(parts), PRICE_PRECISION) if parts else None
    if result.mixed_store_total != expected:
        findings.append(
            BasketValidationFinding(
                code="mixed_store_total_mismatch",
                message=(
                    f"mixed_store_total={result.mixed_store_total!r} but "
                    f"sum of cheapest_line_total={expected!r}"
                ),
                severity="error",
            )
        )
    return findings


def validate_savings(result: BasketComparison) -> list[BasketValidationFinding]:
    """Check single-chain ranking, savings, and extra_cost_vs_cheapest."""

    findings: list[BasketValidationFinding] = []

    complete_totals = [
        total.total
        for total in result.single_chain_totals
        if total.is_complete and total.total is not None
    ]
    ranked_totals = complete_totals or [
        total.total
        for total in result.single_chain_totals
        if total.total is not None
    ]
    expected_cheapest = min(ranked_totals) if ranked_totals else None
    expected_most_expensive = max(ranked_totals) if ranked_totals else None

    if result.cheapest_single_total != expected_cheapest:
        findings.append(
            BasketValidationFinding(
                code="cheapest_single_total_mismatch",
                message=(
                    f"cheapest_single_total={result.cheapest_single_total!r} "
                    f"but expected {expected_cheapest!r}"
                ),
                severity="error",
            )
        )

    if result.most_expensive_single_total != expected_most_expensive:
        findings.append(
            BasketValidationFinding(
                code="most_expensive_single_total_mismatch",
                message=(
                    f"most_expensive_single_total="
                    f"{result.most_expensive_single_total!r} but expected "
                    f"{expected_most_expensive!r}"
                ),
                severity="error",
            )
        )

    expected_saving = None
    expected_percent = None
    if expected_cheapest is not None and expected_most_expensive is not None:
        expected_saving = round(
            expected_most_expensive - expected_cheapest, PRICE_PRECISION
        )
        expected_percent = percent(expected_saving, expected_most_expensive)

    if result.single_chain_absolute_saving != expected_saving:
        findings.append(
            BasketValidationFinding(
                code="single_chain_absolute_saving_mismatch",
                message=(
                    f"single_chain_absolute_saving="
                    f"{result.single_chain_absolute_saving!r} but expected "
                    f"{expected_saving!r}"
                ),
                severity="error",
            )
        )

    if result.single_chain_percent_saving != expected_percent:
        findings.append(
            BasketValidationFinding(
                code="single_chain_percent_saving_mismatch",
                message=(
                    f"single_chain_percent_saving="
                    f"{result.single_chain_percent_saving!r} but expected "
                    f"{expected_percent!r}"
                ),
                severity="error",
            )
        )

    source_totals = (
        [total for total in result.single_chain_totals if total.is_complete]
        if complete_totals
        else [
            total
            for total in result.single_chain_totals
            if total.total is not None
        ]
    )
    expected_cheapest_chains = [
        total.chain
        for total in source_totals
        if total.total == expected_cheapest
    ]
    if result.cheapest_single_chains != expected_cheapest_chains:
        findings.append(
            BasketValidationFinding(
                code="cheapest_single_chains_mismatch",
                message=(
                    f"cheapest_single_chains={result.cheapest_single_chains} "
                    f"but expected {expected_cheapest_chains}"
                ),
                severity="error",
            )
        )

    for chain_total in result.single_chain_totals:
        expected_extra = (
            round(chain_total.total - expected_cheapest, PRICE_PRECISION)
            if chain_total.total is not None and expected_cheapest is not None
            else None
        )
        if chain_total.extra_cost_vs_cheapest != expected_extra:
            findings.append(
                BasketValidationFinding(
                    code="extra_cost_vs_cheapest_mismatch",
                    message=(
                        f"chain {chain_total.chain}: extra_cost_vs_cheapest="
                        f"{chain_total.extra_cost_vs_cheapest!r} but expected "
                        f"{expected_extra!r}"
                    ),
                    severity="error",
                )
            )

    expected_mixed_saving = None
    expected_mixed_percent = None
    if (
        result.mixed_store_total is not None
        and expected_cheapest is not None
    ):
        expected_mixed_saving = round(
            expected_cheapest - result.mixed_store_total, PRICE_PRECISION
        )
        expected_mixed_percent = percent(
            expected_mixed_saving, expected_cheapest
        )

    if result.mixed_vs_cheapest_single_absolute_saving != expected_mixed_saving:
        findings.append(
            BasketValidationFinding(
                code="mixed_vs_cheapest_absolute_saving_mismatch",
                message=(
                    f"mixed_vs_cheapest_single_absolute_saving="
                    f"{result.mixed_vs_cheapest_single_absolute_saving!r} "
                    f"but expected {expected_mixed_saving!r}"
                ),
                severity="error",
            )
        )

    if result.mixed_vs_cheapest_single_percent_saving != expected_mixed_percent:
        findings.append(
            BasketValidationFinding(
                code="mixed_vs_cheapest_percent_saving_mismatch",
                message=(
                    f"mixed_vs_cheapest_single_percent_saving="
                    f"{result.mixed_vs_cheapest_single_percent_saving!r} "
                    f"but expected {expected_mixed_percent!r}"
                ),
                severity="error",
            )
        )

    return findings


def validate_basket_comparison(
    result: BasketComparison,
) -> BasketValidationReport:
    """Run every basket invariant check and return one report."""

    findings: list[BasketValidationFinding] = []
    findings.extend(validate_line_totals(result))
    findings.extend(validate_chain_totals(result))
    findings.extend(validate_chain_completeness(result))
    findings.extend(validate_counts(result))
    findings.extend(validate_mixed_store_total(result))
    findings.extend(validate_savings(result))
    return BasketValidationReport(findings=findings)


def ensure_basket_comparison_valid(result: BasketComparison) -> BasketComparison:
    """Return `result` unchanged, or raise if any error-level invariant fails.

    Used by `compare_basket_prices` so a corrupt basket never reaches the model.
    """

    report = validate_basket_comparison(result)
    if report.ok:
        return result

    details = "; ".join(
        finding.message
        for finding in report.findings
        if finding.severity == "error"
    )
    raise ValueError(f"Basket comparison failed validation: {details}")
