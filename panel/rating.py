from datetime import date

BASE_CENTS = 52000
RATING_YEAR = 2026


def _zip3_table():
    table = {}
    for lo, hi, factor in (
        (750, 799, 1.05),
        (730, 749, 0.95),
        (700, 714, 1.35),
        (716, 729, 0.90),
        (870, 884, 1.00),
        (885, 885, 1.05),
    ):
        for z in range(lo, hi + 1):
            table[str(z)] = factor
    table.update({"750": 1.25, "752": 1.25, "770": 1.30, "772": 1.30, "775": 1.30, "786": 1.10, "787": 1.15,
                  "780": 1.15, "782": 1.15, "700": 1.45, "701": 1.45})
    return table


TERRITORY = _zip3_table()

MAKE_FACTOR = {"toyota": 1.0, "honda": 1.0, "ford": 1.05, "chevrolet": 1.0, "nissan": 0.95, "subaru": 1.05,
               "bmw": 1.6, "mercedes": 1.7, "audi": 1.5, "tesla": 1.8, "porsche": 3.0, "land rover": 2.8}


def age_on(dob, on):
    born, today = date.fromisoformat(dob), date.fromisoformat(on)
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


def driver_factor(age):
    if age < 21:
        return 1.9
    if age < 25:
        return 1.4
    if age < 30:
        return 1.1
    return 1.0


def vehicle_value(year, make, model):
    age = max(0, RATING_YEAR - int(year))
    value = 3_000_000 * MAKE_FACTOR.get(make.strip().lower(), 1.0) * 0.85**age
    return max(50_000, round(value))


def rate(policy, drivers, vehicles):
    territory = TERRITORY.get(str(policy["garaging_zip"])[:3], 1.0)
    ages = [age_on(d["dob"], policy["effective_date"]) for d in drivers]
    youngest = driver_factor(min(ages)) if ages else 1.0
    top_value = max((v["value_cents"] for v in vehicles), default=0)
    value_factor = 0.8 + min(top_value, 8_000_000) / 10_000_000
    return round(BASE_CENTS * territory * youngest * value_factor)
