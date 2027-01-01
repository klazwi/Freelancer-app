"""
Parametry szacunku podatku dochodowego i składek dla jednoosobowej działalności (JDG).

Wszystkie stawki i kwoty w jednym miejscu; widoki i tax_service.py nie zawierają liczb.
Stawki stałe są zmiennymi modułu, a kwoty zmieniające się co roku – wpisami w TAX_YEARS
(nowy rok = nowy wpis; poprzednie zostają, żeby dało się oglądać dane historyczne).
Parametr ustawiony na None jest pomijany, a endpoint zwraca ostrzeżenie zamiast liczyć
na zgadywanych danych. Wyjątek: brakujące ryczalt_average_wage zastępuje kwota
z poprzedniego roku (też z ostrzeżeniem), bo GUS ogłasza nową dopiero w drugiej połowie stycznia.
"""
from decimal import Decimal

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

# --- Kwoty zależne od roku ---------------------------------------------------------------
#
# ryczalt_average_wage – przeciętne miesięczne wynagrodzenie w sektorze przedsiębiorstw
#   w IV kwartale poprzedniego roku (komunikat Prezesa GUS ze stycznia); podstawa zdrowotnej na ryczałcie.
# health_min_liniowy – minimalna miesięczna składka zdrowotna na liniowym: 9% minimalnego wynagrodzenia.
#   Rok składkowy trwa od 1 lutego do 31 stycznia, więc w styczniu obowiązuje jeszcze
#   kwota z poprzedniego roku (health_min_liniowy_january).
# health_deduction_limit_liniowy – roczny limit odliczenia zdrowotnej (art. 30c ust. 2 ustawy o PIT).
# zus_social – miesięczna suma składek społecznych zależnie od wariantu wybranego przez użytkownika:
#   - pelny: podstawa 60% prognozowanego przeciętnego wynagrodzenia
#     (emerytalna 19,52% + rentowa 8% + chorobowa 2,45% + wypadkowa 1,67% + FP 2,45%),
#   - preferencyjny: podstawa 30% minimalnego wynagrodzenia, te same stawki bez Funduszu Pracy,
#   - ulga_na_start: przez pierwsze 6 miesięcy płacona jest tylko składka zdrowotna.
#   Uproszczenie: z dobrowolną składką chorobową; Mały ZUS Plus pominięto, bo jego podstawa
#   zależy od indywidualnego dochodu z poprzedniego roku.
TAX_YEARS = {
    2026: {
        # Składki 498,35 zł / 830,58 zł / 1495,04 zł dla progów 60% / 100% / 180%.
        "ryczalt_average_wage": Decimal("9228.64"),
        # Od lutego 9% × 4806 zł; w styczniu 9% × 75% × 4666 zł (zasady roku składkowego 2025/2026).
        "health_min_liniowy": Decimal("432.54"),
        "health_min_liniowy_january": Decimal("314.96"),
        # Obwieszczenie Ministra Finansów z grudnia 2025 r.
        "health_deduction_limit_liniowy": Decimal("14100.00"),
        "zus_social": {
            # Podstawa 5652 zł: 1103,27 + 452,16 + 138,47 + 94,39 + 138,47.
            "pelny": Decimal("1926.76"),
            # Podstawa 1441,80 zł: 281,44 + 115,34 + 35,32 + 24,08.
            "preferencyjny": Decimal("456.18"),
            "ulga_na_start": Decimal("0.00"),
        },
    },
    2027: {
        # TODO: wpisać po komunikacie Prezesa GUS (druga połowa stycznia 2027 r.).
        "ryczalt_average_wage": None,
        # Od lutego 9% × 4950 zł (Dz.U. 2026 poz. 1213); w styczniu jeszcze kwota z 2026 r.
        "health_min_liniowy": Decimal("445.50"),
        "health_min_liniowy_january": Decimal("432.54"),
        # M.P. 2026 poz. 1163.
        "health_deduction_limit_liniowy": Decimal("15100.00"),
        "zus_social": {
            # Podstawa 6019,80 zł = 60% × 10 033 zł (M.P. 2026 poz. 1098):
            # 1175,06 + 481,58 + 147,49 + 100,53 + 147,49.
            "pelny": Decimal("2052.15"),
            # Podstawa 1485 zł: 289,87 + 118,80 + 36,38 + 24,80.
            "preferencyjny": Decimal("469.85"),
            "ulga_na_start": Decimal("0.00"),
        },
    },
}

ZUS_VARIANTS = ("pelny", "preferencyjny", "ulga_na_start")

# Wariant przyjmowany, gdy użytkownik nie wskaże innego.
ZUS_DEFAULT_VARIANT = "pelny"

# Zaokrąglenie podstawy opodatkowania i podatku do pełnych złotych
# (art. 63 § 1 Ordynacji podatkowej: < 50 gr w dół, ≥ 50 gr w górę).
ROUND_TO = Decimal("1")
