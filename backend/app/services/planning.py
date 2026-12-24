"""Stateless educational comparisons. Monetary inputs are INR, exposures are percentages."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from app.services.risk import CAP, capped_amount, simulate_amount

Amount = Annotated[float, Field(strict=True, ge=0, le=1e12)]
Percent = Annotated[float, Field(strict=True, ge=0, le=100)]
Preference = Literal["conservative", "balanced", "aggressive"]
DISCLAIMER = "Educational research guidance only. Not personalised investment advice."
PAUSE = "Do not allocate currently."
RESEARCH = "May be suitable for further research."
LESS = "Less suitable for the stated risk profile."
UNKNOWN = "Insufficient evidence"
RULES = dict(
    reserve_months=6,
    debt_warning_percent=40,
    sector_warning_percent=25,
    allocation_cap_percent=CAP * 100,
    minimum_timeline_months=12,
)


class Profile(
    BaseModel, extra="forbid", allow_inf_nan=False, str_strip_whitespace=True
):
    monthly_income: Amount
    monthly_expenses: Amount
    emi: Amount
    liabilities_due: Amount | None = None
    savings: Amount
    emergency_fund: Amount
    financial_goal: str = Field(min_length=1, max_length=100)
    goal_remaining: Amount
    timeline_months: int = Field(strict=True, ge=1, le=1200)
    monthly_investable: Amount
    risk_preference: Preference
    stock_exposure: Percent
    mutual_fund_exposure: Percent
    sector_exposure: Percent
    loss_budget_percent: float = Field(strict=True, ge=0.01, le=100)

    @model_validator(mode="after")
    def exposure(self):
        if self.stock_exposure + self.mutual_fund_exposure > 100:
            raise ValueError("Combined holdings exceed capital")
        return self


def fit(level: int | None) -> dict[str, str]:
    """Common 1..6 scale for screening. These are illustrative thresholds."""
    return {
        name: UNKNOWN if level is None else RESEARCH if level <= maximum else LESS
        for name, maximum in (("conservative", 2), ("balanced", 4), ("aggressive", 6))
    }


def assess(p: Profile):
    expenses = round(p.monthly_expenses + p.emi, 2)
    surplus = round(p.monthly_income - expenses, 2)
    ratio = p.emi / p.monthly_income if p.monthly_income else None
    debt = (
        ratio >= RULES["debt_warning_percent"] / 100 if ratio is not None else p.emi > 0
    )
    target = round(expenses * RULES["reserve_months"], 2)
    gap = max(0, round(target - p.emergency_fund, 2))
    contribution = round(p.goal_remaining / p.timeline_months, 2)
    liquid = capped_amount(
        p.savings, max(0, 100 - p.stock_exposure - p.mutual_fund_exposure) / 100
    )
    liquid = max(0, round(liquid - (p.liabilities_due or 0), 2))
    short = p.timeline_months < RULES["minimum_timeline_months"]
    warnings = []
    if surplus <= 0:
        warnings.append(
            (
                "Restore positive monthly cash flow.",
                "Pehle mahine ka cash flow positive karein.",
            )
        )
    if debt:
        warnings.append(
            (
                "Debt first. Review EMI pressure before taking investment risk.",
                "Pehle EMI ka bojh kam karne par dhyaan dein.",
            )
        )
    if gap:
        warnings.append(
            (
                "Prioritise the emergency savings gap.",
                "Pehle emergency fund ki kami poori karein.",
            )
        )
    if short:
        warnings.append(
            (
                "Keep near-term goal money liquid.",
                "Nazdeeki goal ke liye paisa liquid rakhein.",
            )
        )
    limit = min(
        max(0, surplus),
        p.monthly_investable,
        liquid,
        capped_amount(p.savings, CAP),
        capped_amount(p.savings, p.loss_budget_percent / 10),
        capped_amount(p.savings, (100 - p.sector_exposure) / 100),
    )
    if not limit:
        warnings.append(
            (
                "Review available cash and the monthly budget.",
                "Uplabdh cash aur monthly budget dobara dekhein.",
            )
        )
    ready = not warnings
    maximum = limit if ready else 0
    # A single illustrative stress scenario, not an allocation per investment.
    scenario = None
    if maximum:
        scenario = simulate_amount(p.savings, maximum, p.sector_exposure / 100, None)
    sector_after = p.sector_exposure + (100 * maximum / p.savings if p.savings else 0)
    priority = " ".join(w[0] for w in warnings)
    return dict(
        ready=ready,
        readiness="Ready for research" if ready else "Prioritise resilience",
        guidance=RESEARCH if ready else PAUSE,
        english=priority
        or "Compare evidence and risk before considering a hypothetical allocation.",
        hinglish=" ".join(w[1] for w in warnings)
        or "Research ke liye risk aur evidence compare karein.",
        monthly_surplus=surplus,
        emergency_coverage_months=p.emergency_fund / expenses if expenses else None,
        information_warnings=(
            ["Near-term liabilities unknown. Cash capacity may be overstated."]
            if p.liabilities_due is None
            else []
        )
        + (["No positive income for debt ratio."] if ratio is None else [])
        + (
            ["Goal funding exceeds available monthly budget."]
            if contribution > min(surplus, p.monthly_investable)
            else []
        ),
        remaining_liquid_savings=round(liquid - maximum, 2),
        risk_capacity_inr=min(
            capped_amount(p.savings, p.loss_budget_percent / 100), liquid
        )
        if ready
        else 0,
        stress=[
            dict(
                decline=d,
                loss_inr=round(maximum * d, 2),
                exceeds_budget=round(maximum * d, 2)
                > capped_amount(p.savings, p.loss_budget_percent / 100),
                goal_extra_per_month=round(maximum * d / p.timeline_months, 2),
            )
            for d in (0.05, 0.1, 0.15, 0.2, 0.3, 0.5)
        ],
        debt_to_income=ratio,
        emergency_target=target,
        emergency_gap=gap,
        debt_warning=debt,
        liquidity_warning=bool(gap or short or not liquid or surplus <= 0),
        sector_warning=sector_after > RULES["sector_warning_percent"],
        sector_after_percent=sector_after,
        maximum_monthly_allocation=maximum,
        goal_monthly_contribution=contribution,
        goal_shortfall=max(
            0, round(contribution - max(0, min(surplus, p.monthly_investable)), 2)
        ),
        loss_budget_inr=capped_amount(p.savings, p.loss_budget_percent / 100),
        hypothetical=True,
        scenario=scenario,
        disclaimer=DISCLAIMER,
    )
