from decimal import ROUND_HALF_UP, Decimal

from . import tax_config

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def _round_zl(value):
    return value.quantize(tax_config.ROUND_TO, rounding=ROUND_HALF_UP)


def _round_gr(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _config_year(year):
    """Rok z TAX_YEARS najbliższy żądanemu (dokładny, jeśli jest skonfigurowany)."""
    return min(tax_config.TAX_YEARS, key=lambda y: abs(y - year))


def _social(params, warnings, zus=None):
    social = params["zus_social"]
    if social is None:
        warnings.append("Brak kwoty składek społecznych ZUS – przyjęto 0 zł.")
        return ZERO
    return social[zus or tax_config.ZUS_DEFAULT_VARIANT]


def _estimate_liniowy(params, revenue, costs, month, warnings, zus=None):
    social = _social(params, warnings, zus)
    income = max(ZERO, revenue - costs - social)

    health = _round_gr(income * tax_config.HEALTH_RATE_LINIOWY)
    health_min = params["health_min_liniowy_january" if month == 1 else "health_min_liniowy"]
    if health_min is None:
        warnings.append("Brak minimalnej składki zdrowotnej – liczono samo 4,9% dochodu.")
    else:
        health = max(health, health_min)

    yearly_limit = params["health_deduction_limit_liniowy"]
    if yearly_limit is None:
        warnings.append("Brak limitu odliczenia składki zdrowotnej – pominięto odliczenie.")
        health_deduction = ZERO
    else:
        health_deduction = min(health, _round_gr(yearly_limit / 12))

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


def _ryczalt_health(config_year, ytd_revenue, warnings):
    wage = tax_config.TAX_YEARS[config_year]["ryczalt_average_wage"]
    if wage is None:
        # GUS ogłasza wskaźnik dopiero w styczniu – do tego czasu kwota z poprzedniego roku
        wage = tax_config.TAX_YEARS.get(config_year - 1, {}).get("ryczalt_average_wage")
        if wage is None:
            warnings.append(
                "Brak przeciętnego wynagrodzenia dla składki zdrowotnej na ryczałcie "
                "– składka nie została policzona."
            )
            return None
        warnings.append(
            f"Składka zdrowotna na ryczałcie jest tymczasowo liczona według kwot z {config_year - 1} r. "
            f"– wskaźnik na {config_year} r. GUS ogłasza w drugiej połowie stycznia."
        )
    for limit, multiplier in tax_config.RYCZALT_HEALTH_THRESHOLDS:
        if limit is None or ytd_revenue <= limit:
            return _round_gr(
                wage * multiplier * tax_config.HEALTH_RATE_RYCZALT
            )


def _estimate_ryczalt(config_year, revenue, ytd_revenue, warnings, zus=None):
    social = _social(tax_config.TAX_YEARS[config_year], warnings, zus)
    health = _ryczalt_health(config_year, ytd_revenue, warnings)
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


def estimate_tax(form, revenue, costs, ytd_revenue, year, month, zus=None):
    """
    Uproszczony miesięczny szacunek podatku i składek.
    revenue/costs – netto za miesiąc; ytd_revenue – przychód od początku roku (próg zdrowotnej na ryczałcie).
    zus – jeden z tax_config.ZUS_VARIANTS (None = ZUS_DEFAULT_VARIANT).
    Składki są należne za każdy miesiąc prowadzenia działalności, także bez przychodu.
    Nie uwzględnia m.in. metody narastającej zaliczek, strat z lat ubiegłych ani ulg.
    """
    warnings = []
    config_year = _config_year(year)
    if config_year != year:
        warnings.append(f"Brak stawek na {year} r. – szacunek policzono według stawek z {config_year} r.")

    if form == "liniowy":
        result = _estimate_liniowy(tax_config.TAX_YEARS[config_year], revenue, costs, month, warnings, zus)
    else:
        result = _estimate_ryczalt(config_year, revenue, ytd_revenue, warnings, zus)

    burden = result["tax"] + result["social_contributions"] + (result["health_contribution"] or ZERO)
    result.update(
        revenue_net=revenue,
        costs_net=costs,
        total_burden=burden,
        config_year=config_year,
        warnings=warnings,
    )
    return result
