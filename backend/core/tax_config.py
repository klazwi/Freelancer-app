"""
Parametry szacunku podatku dochodowego i składek dla jednoosobowej działalności (JDG).

Wszystkie stawki i kwoty w jednym miejscu; widoki i tax_service.py nie zawierają liczb.
Rok obowiązywania: TAX_CONFIG_YEAR – przy zmianie roku kwoty trzeba zaktualizować.
Parametr ustawiony na None jest pomijany, a endpoint zwraca ostrzeżenie zamiast liczyć
na zgadywanych danych.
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

# Przeciętne miesięczne wynagrodzenie w sektorze przedsiębiorstw w IV kwartale 2025 r.
# (komunikat Prezesa GUS ze stycznia 2026 r.) – podstawa składki zdrowotnej na ryczałcie w 2026 r.
# Daje składki 498,35 zł / 830,58 zł / 1495,04 zł dla progów 60% / 100% / 180%.
RYCZALT_AVERAGE_WAGE = Decimal("9228.64")

# Minimalna miesięczna składka zdrowotna na podatku liniowym w 2026 r.:
# 9% minimalnego wynagrodzenia (4806 zł) = 432,54 zł.
HEALTH_MIN_MONTHLY_LINIOWY = Decimal("432.54")

# Roczny limit odliczenia składki zdrowotnej od dochodu na podatku liniowym w 2026 r.
# (art. 30c ust. 2 ustawy o PIT; obwieszczenie Ministra Finansów z grudnia 2025 r.).
HEALTH_DEDUCTION_LIMIT_LINIOWY_YEARLY = Decimal("14100.00")

# --- Składki społeczne ZUS --------------------------------------------------------------

# Miesięczna suma składek społecznych w 2026 r. zależnie od wariantu wybranego przez użytkownika.
# - pelny: podstawa 5652 zł (60% prognozowanego przeciętnego wynagrodzenia 9420 zł):
#   emerytalna 1103,27 + rentowa 452,16 + chorobowa 138,47 + wypadkowa 94,39 + FP 138,47.
# - preferencyjny: podstawa 1441,80 zł (30% minimalnego wynagrodzenia), bez Funduszu Pracy:
#   emerytalna 281,44 + rentowa 115,34 + chorobowa 35,32 + wypadkowa 24,08.
# - ulga_na_start: przez pierwsze 6 miesięcy płacona jest tylko składka zdrowotna.
# Uproszczenie: z dobrowolną składką chorobową; Mały ZUS Plus pominięto, bo jego podstawa
# zależy od indywidualnego dochodu z poprzedniego roku.
ZUS_SOCIAL_VARIANTS = {
    "pelny": Decimal("1926.76"),
    "preferencyjny": Decimal("456.18"),
    "ulga_na_start": Decimal("0.00"),
}

# Wariant przyjmowany, gdy użytkownik nie wskaże innego.
ZUS_SOCIAL_MONTHLY = ZUS_SOCIAL_VARIANTS["pelny"]

# Zaokrąglenie podstawy opodatkowania i podatku do pełnych złotych
# (art. 63 § 1 Ordynacji podatkowej: < 50 gr w dół, ≥ 50 gr w górę).
ROUND_TO = Decimal("1")
