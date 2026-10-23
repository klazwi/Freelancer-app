"""
Parametry szacunku podatku dochodowego i składek dla jednoosobowej działalności (JDG).

Wszystkie stawki i kwoty w jednym miejscu; widoki i tax_service.py nie zawierają liczb.
Rok obowiązywania: TAX_CONFIG_YEAR. Wartości None oznaczają TODO – parametr wymaga
uzupełnienia z oficjalnego źródła. Endpoint pomija wtedy dany element i zwraca ostrzeżenie
zamiast liczyć na zgadywanych danych.
"""
from decimal import Decimal

TAX_CONFIG_YEAR = 2026

# --- Podatek dochodowy ---------------------------------------------------------------

# Podatek liniowy 19% – art. 30c ust. 1 ustawy o PIT; stawka niezmienna od 2004 r.
PIT_LINIOWY_RATE = Decimal("0.19")

# Ryczałt od przychodów ewidencjonowanych – art. 12 ust. 1 ustawy o zryczałtowanym podatku
# dochodowym. 12% dotyczy m.in. usług programistycznych (PKD 62.01.Z).
# TODO: ustaw stawkę właściwą dla rodzaju działalności (np. 8,5% / 15% / 17%).
RYCZALT_RATE = Decimal("0.12")

# --- Składka zdrowotna (ustawa o świadczeniach opieki zdrowotnej, zasady od 2022 r.) ----

# Podatek liniowy: 4,9% dochodu.
HEALTH_RATE_LINIOWY = Decimal("0.049")

# Ryczałt: 9% podstawy równej przeciętnemu wynagrodzeniu × mnożnik zależny od rocznego przychodu.
HEALTH_RATE_RYCZALT = Decimal("0.09")

# Progi rocznego przychodu (górna granica włącznie, None = bez limitu) i mnożniki
# przeciętnego wynagrodzenia: do 60 000 zł – 60%, do 300 000 zł – 100%, powyżej – 180%.
RYCZALT_HEALTH_THRESHOLDS = (
    (Decimal("60000"), Decimal("0.60")),
    (Decimal("300000"), Decimal("1.00")),
    (None, Decimal("1.80")),
)

# Ryczałt: od przychodu odlicza się 50% zapłaconych składek zdrowotnych (zasada od 2022 r.).
RYCZALT_HEALTH_DEDUCTION_SHARE = Decimal("0.50")

# TODO: przeciętne miesięczne wynagrodzenie w sektorze przedsiębiorstw w IV kwartale 2025 r.
# (komunikat Prezesa GUS ze stycznia 2026 r.) – podstawa składki zdrowotnej na ryczałcie w 2026 r.
RYCZALT_AVERAGE_WAGE = None

# TODO: minimalna miesięczna składka zdrowotna na podatku liniowym w 2026 r.
# (wynika z minimalnego wynagrodzenia na 2026 r. i zasad ustalania minimalnej podstawy).
HEALTH_MIN_MONTHLY_LINIOWY = None

# TODO: roczny limit odliczenia składki zdrowotnej od dochodu na podatku liniowym w 2026 r.
# (art. 30c ust. 2 ustawy o PIT; kwotę ogłasza minister finansów).
HEALTH_DEDUCTION_LIMIT_LINIOWY_YEARLY = None

# --- Składki społeczne ZUS --------------------------------------------------------------

# TODO: miesięczna suma składek społecznych (emerytalna, rentowa, wypadkowa, chorobowa, FP)
# zależna od wariantu: ulga na start / preferencyjny ZUS / Mały ZUS Plus / pełny ZUS.
ZUS_SOCIAL_MONTHLY = None

# Zaokrąglenie podstawy opodatkowania i podatku do pełnych złotych
# (art. 63 § 1 Ordynacji podatkowej: < 50 gr w dół, ≥ 50 gr w górę).
ROUND_TO = Decimal("1")
