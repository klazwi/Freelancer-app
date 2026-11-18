from decimal import ROUND_HALF_UP, Decimal

from . import tax_config

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def _round_zl(value):
    return value.quantize(tax_config.ROUND_TO, rounding=ROUND_HALF_UP)


def _round_gr(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _social(warnings, zus=None):
    # Jawnie wybrany wariant ZUS ma pierwszeństwo przed kwotą domyślną
    if zus is not None:
        return tax_config.ZUS_SOCIAL_VARIANTS[zus]
    if tax_config.ZUS_SOCIAL_MONTHLY is None:
        warnings.append("Brak kwoty składek społecznych ZUS (TODO w tax_config.py) – przyjęto 0 zł.")
        return ZERO
    return tax_config.ZUS_SOCIAL_MONTHLY


def _estimate_liniowy(revenue, costs, warnings, zus=None):
    social = _social(warnings, zus)
    income = max(ZERO, revenue - costs - social)

    health = _round_gr(income * tax_config.HEALTH_RATE_LINIOWY)
    if tax_config.HEALTH_MIN_MONTHLY_LINIOWY is None:
        warnings.append("Brak minimalnej składki zdrowotnej (TODO w tax_config.py) – liczono samo 4,9% dochodu.")
    else:
        health = max(health, tax_config.HEALTH_MIN_MONTHLY_LINIOWY)

    if tax_config.HEALTH_DEDUCTION_LIMIT_LINIOWY_YEARLY is None:
        warnings.append("Brak limitu odliczenia składki zdrowotnej (TODO w tax_config.py) – pominięto odliczenie.")
        health_deduction = ZERO
    else:
        monthly_limit = _round_gr(tax_config.HEALTH_DEDUCTION_LIMIT_LINIOWY_YEARLY / 12)
        health_deduction = min(health, monthly_limit)

    tax_base = _round_zl(max(ZERO, income - health_deduction))
    return {
        "social_contributions": social,
        "income": income,
        "health_contribution": health,
        "health_deduction": health_deduction,
        "tax_base": tax_base,
        "tax_rate": tax_config.PIT_LINIOWY_RATE,
        "tax": _round_zl(tax_base * tax_config.PIT_LINIOWY_RATE),
    }


def _ryczalt_health(ytd_revenue, warnings):
    if tax_config.RYCZALT_AVERAGE_WAGE is None:
        warnings.append(
            "Brak przeciętnego wynagrodzenia dla składki zdrowotnej na ryczałcie (TODO w tax_config.py) "
            "– składka nie została policzona."
        )
        return None
    for limit, multiplier in tax_config.RYCZALT_HEALTH_THRESHOLDS:
        if limit is None or ytd_revenue <= limit:
            return _round_gr(
                tax_config.RYCZALT_AVERAGE_WAGE * multiplier * tax_config.HEALTH_RATE_RYCZALT
            )


def _estimate_ryczalt(revenue, ytd_revenue, warnings, zus=None):
    social = _social(warnings, zus)
    health = _ryczalt_health(ytd_revenue, warnings)
    health_deduction = (
        _round_gr(health * tax_config.RYCZALT_HEALTH_DEDUCTION_SHARE) if health is not None else ZERO
    )
    tax_base = _round_zl(max(ZERO, revenue - social - health_deduction))
    return {
        "social_contributions": social,
        "income": None,
        "health_contribution": health,
        "health_deduction": health_deduction,
        "tax_base": tax_base,
        "tax_rate": tax_config.RYCZALT_RATE,
        "tax": _round_zl(tax_base * tax_config.RYCZALT_RATE),
    }


def estimate_tax(form, revenue, costs, ytd_revenue, year, zus=None):
    """
    Uproszczony miesięczny szacunek podatku i składek.
    revenue/costs – netto za miesiąc; ytd_revenue – przychód od początku roku (próg zdrowotnej na ryczałcie).
    zus – klucz z tax_config.ZUS_SOCIAL_VARIANTS (None = kwota domyślna ZUS_SOCIAL_MONTHLY).
    Nie uwzględnia m.in. metody narastającej zaliczek, strat z lat ubiegłych ani ulg.
    """
    warnings = []
    if year != tax_config.TAX_CONFIG_YEAR:
        warnings.append(
            f"Parametry w tax_config.py dotyczą roku {tax_config.TAX_CONFIG_YEAR}, a nie {year}."
        )

    if form == "liniowy":
        result = _estimate_liniowy(revenue, costs, warnings, zus)
    else:
        result = _estimate_ryczalt(revenue, ytd_revenue, warnings, zus)

    burden = result["tax"] + result["social_contributions"] + (result["health_contribution"] or ZERO)
    result.update(
        revenue_net=revenue,
        costs_net=costs,
        total_burden=burden,
        config_year=tax_config.TAX_CONFIG_YEAR,
        warnings=warnings,
    )
    return result
