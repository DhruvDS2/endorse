"""Builds data/seed/policies.json. Same seed, same bytes.

    uv run python data/gen/build_seed.py
"""
import calendar
import json
import random
from datetime import date, timedelta
from pathlib import Path

SEED_FILE = Path(__file__).resolve().parent.parent / "seed" / "policies.json"
RNG_SEED = 2026_12_19
YEAR = 2026

# C-0001 depends on this one; it stays first and unchanged.
FIRST_POLICY = {
    "id": "LSM-2048813",
    "insured_name": "Dana R. Whitcombe",
    "insured_email": "dana.whitcombe@mailbox.example",
    "garaging_street": "4417 Pecan Hollow Dr",
    "garaging_city": "Round Rock",
    "garaging_state": "TX",
    "garaging_zip": "78664",
    "effective_date": "2026-09-01",
    "premium_cents": 74350,
    "status": "active",
    "drivers": [
        {"first": "Dana", "last": "Whitcombe", "suffix": "", "dob": "1984-03-12", "license_no": "31847726",
         "license_state": "TX", "relation": "self"},
        {"first": "Elliot", "last": "Whitcombe", "suffix": "", "dob": "1982-11-05", "license_no": "27610493",
         "license_state": "TX", "relation": "spouse"},
    ],
    "vehicles": [
        {"vin": "4T1B11HKXKU7F0042", "year": 2019, "make": "Toyota", "model": "Camry", "value_cents": 1850000},
    ],
}

# Bound changes already on a policy, dated after the change its case asks for (out-of-sequence cases).
SEED_ENDORSEMENTS = {
    "LSM-9912375": {"id": "END-1187", "type": "add_driver", "effective_date": "2026-12-21",
                    "created_at": "2026-12-02T15:31:07+00:00", "premium_before": 112600},
    "LSM-1525198": {"id": "END-1203", "type": "remove_driver", "effective_date": "2026-12-31",
                    "created_at": "2026-12-04T19:02:44+00:00", "premium_before": 231850},
}

# Written by hand and appended last, so every policy above stays byte-for-byte the same: the hard set's
# household with two drivers named Ava, and one insured who holds two policies.
HARD_POLICIES = [
    {
        "id": "LSM-6630418",
        "insured_name": "Megan Holt",
        "insured_email": "megan.holt@inbox.example",
        "garaging_street": "1418 Sassafras Ln",
        "garaging_city": "Conway",
        "garaging_state": "AR",
        "garaging_zip": "72034",
        "effective_date": "2026-10-28",
        "premium_cents": 135400,
        "status": "active",
        "drivers": [
            {"first": "Megan", "last": "Holt", "suffix": "", "dob": "1975-06-21", "license_no": "948105562",
             "license_state": "AR", "relation": "self"},
            {"first": "Tyler", "last": "Holt", "suffix": "", "dob": "1973-02-08", "license_no": "936620417",
             "license_state": "AR", "relation": "spouse"},
            {"first": "Ava", "last": "Holt", "suffix": "", "dob": "2004-09-30", "license_no": "925183306",
             "license_state": "AR", "relation": "child"},
            {"first": "Ava", "last": "Brennan", "suffix": "", "dob": "2002-04-17", "license_no": "961047728",
             "license_state": "AR", "relation": "other"},
        ],
        "vehicles": [
            {"vin": "2T3VEGSB4KH607844", "year": 2019, "make": "Toyota", "model": "RAV4", "value_cents": 1045000},
            {"vin": "2HGRAX309GW044042", "year": 2016, "make": "Honda", "model": "Civic", "value_cents": 530000},
        ],
    },
    {
        "id": "LSM-5402217",
        "insured_name": "Rhett Calloway",
        "insured_email": "rhett.calloway@homemail.example",
        "garaging_street": "6012 Caliche Ct",
        "garaging_city": "Lubbock",
        "garaging_state": "TX",
        "garaging_zip": "79424",
        "effective_date": "2026-09-14",
        "premium_cents": 78300,
        "status": "active",
        "drivers": [
            {"first": "Rhett", "last": "Calloway", "suffix": "", "dob": "1988-08-02", "license_no": "36620591",
             "license_state": "TX", "relation": "self"},
        ],
        "vehicles": [
            {"vin": "1FTGUM5H0MW502161", "year": 2021, "make": "Ford", "model": "F-150", "value_cents": 2115000},
        ],
    },
    {
        "id": "LSM-5408830",
        "insured_name": "Rhett Calloway",
        "insured_email": "rhett.calloway@homemail.example",
        "garaging_street": "6012 Caliche Ct",
        "garaging_city": "Lubbock",
        "garaging_state": "TX",
        "garaging_zip": "79424",
        "effective_date": "2026-11-02",
        "premium_cents": 56100,
        "status": "active",
        "drivers": [
            {"first": "Rhett", "last": "Calloway", "suffix": "", "dob": "1988-08-02", "license_no": "36620591",
             "license_state": "TX", "relation": "self"},
        ],
        "vehicles": [
            {"vin": "2HG869R19HL650579", "year": 2017, "make": "Honda", "model": "Civic", "value_cents": 620000},
        ],
    },
]

STATE_COUNTS = {"TX": 19, "OK": 10, "LA": 10, "AR": 10, "NM": 10}
# Drawn after the others so those stay byte-for-byte the same: policies for lane H's buried-rule cases.
EXTRA_STATES = ["TX", "LA", "LA"]

CITIES = {
    "TX": [
        ("Austin", ["78704", "78745", "78748", "78759"]),
        ("Round Rock", ["78664", "78681"]),
        ("Georgetown", ["78626", "78628", "78633"]),
        ("San Antonio", ["78209", "78230", "78249", "78258"]),
        ("Houston", ["77008", "77019", "77055", "77084"]),
        ("Plano", ["75023", "75024", "75093"]),
        ("Fort Worth", ["76107", "76116", "76132"]),
        ("Waco", ["76706", "76710", "76712"]),
        ("Lubbock", ["79407", "79413", "79424"]),
        ("Corpus Christi", ["78411", "78413", "78414"]),
        ("McKinney", ["75069", "75070", "75071"]),
        ("Tyler", ["75701", "75703"]),
    ],
    "OK": [
        ("Oklahoma City", ["73112", "73118", "73120", "73132", "73162"]),
        ("Tulsa", ["74104", "74105", "74133", "74136"]),
        ("Norman", ["73069", "73071", "73072"]),
        ("Edmond", ["73003", "73013", "73034"]),
        ("Broken Arrow", ["74011", "74012", "74014"]),
        ("Stillwater", ["74074", "74075"]),
        ("Lawton", ["73505", "73507"]),
    ],
    "LA": [
        ("Baton Rouge", ["70808", "70809", "70810", "70816"]),
        ("New Orleans", ["70115", "70118", "70119", "70122"]),
        ("Lafayette", ["70503", "70506", "70508"]),
        ("Shreveport", ["71105", "71106", "71118"]),
        ("Metairie", ["70001", "70002", "70005", "70006"]),
        ("Lake Charles", ["70605", "70607"]),
        ("Monroe", ["71201", "71203"]),
    ],
    "AR": [
        ("Little Rock", ["72205", "72207", "72211", "72212", "72223"]),
        ("Fayetteville", ["72701", "72703", "72704"]),
        ("Rogers", ["72756", "72758"]),
        ("Fort Smith", ["72901", "72903", "72908"]),
        ("Conway", ["72032", "72034"]),
        ("Jonesboro", ["72401", "72404"]),
        ("Springdale", ["72762", "72764"]),
    ],
    "NM": [
        ("Albuquerque", ["87108", "87109", "87110", "87111", "87112", "87114", "87120", "87122"]),
        ("Santa Fe", ["87501", "87505", "87507", "87508"]),
        ("Las Cruces", ["88001", "88005", "88007", "88011"]),
        ("Rio Rancho", ["87124", "87144"]),
        ("Roswell", ["88201", "88203"]),
        ("Farmington", ["87401", "87402"]),
    ],
}

STREETS = {
    "TX": ["Bluebonnet", "Live Oak", "Mesquite Ridge", "Pecan Grove", "Cedar Elm", "Lantana", "Brazos Bend",
           "Hill Country", "Agarita", "Prairie Dawn", "Longhorn", "Caliche", "Indian Paintbrush", "Red Bud"],
    "OK": ["Redbud", "Cimarron", "Prairie Wind", "Sooner Ridge", "Blackjack Oak", "Canadian River", "Bison",
           "Wheatfield", "Turner Falls", "Osage Hills"],
    "LA": ["Magnolia", "Bayou Vista", "Cypress Point", "Pelican", "Azalea", "Spanish Moss", "Crepe Myrtle",
           "Levee", "Belle Grove", "Atchafalaya"],
    "AR": ["Dogwood", "Ozark View", "Hickory Hollow", "Mockingbird", "Chinquapin", "White River", "Sassafras",
           "Ridgecrest", "Persimmon", "Buffalo Gap"],
    "NM": ["Desert Willow", "Juniper Hill", "Camino Alto", "Sandia Vista", "Chamisa", "Mesa Del Sol", "Arroyo Seco",
           "Calle Cielo", "Turquoise Trail", "Rio Bravo"],
}
SUFFIXES = ["Dr", "Ln", "St", "Ave", "Rd", "Ct", "Trl", "Cir", "Way", "Pl", "Blvd"]

FIRST_F = ["Amanda", "Brianna", "Carmen", "Denise", "Erica", "Felicia", "Gabriela", "Heather", "Imani", "Jolene",
           "Kendra", "Lorena", "Marisol", "Natalie", "Odessa", "Paige", "Renata", "Shelby", "Tamara", "Valerie",
           "Whitney", "Yesenia", "Brooke", "Kayla", "Lacey", "Mackenzie", "Rosalind", "Tessa", "Audra", "Celeste",
           "Bethany", "Danielle", "Georgia", "Hannah", "Janelle", "Krista", "Leticia", "Monique", "Priscilla",
           "Raquel", "Savannah", "Trina", "Wendy", "Adriana", "Darlene", "Josie", "Maribel", "Noelle"]
FIRST_M = ["Aaron", "Brent", "Cody", "Darnell", "Emilio", "Garrett", "Hector", "Isaac", "Jared", "Kurt",
           "Landon", "Marcus", "Nolan", "Orlando", "Preston", "Quentin", "Reggie", "Silas", "Travis", "Wade",
           "Xavier", "Colby", "Dustin", "Gideon", "Jasper", "Rhett", "Tobias", "Wyatt", "Beau", "Ramon",
           "Alonzo", "Bradley", "Clint", "Dante", "Ellis", "Floyd", "Grant", "Hollis", "Ivan", "Jerome", "Kirby",
           "Lowell", "Mateo", "Neil", "Owen", "Porter", "Rafael", "Spencer", "Terrence", "Vernon"]
LAST = ["Abernathy", "Ballard", "Castellanos", "Delacroix", "Easterling", "Fontenot", "Galindo", "Hartsell",
        "Ingram", "Jaramillo", "Kowalczyk", "Lindqvist", "Marchetti", "Nakamura", "Okafor", "Pruitt", "Quintero",
        "Rasmussen", "Stroud", "Thibodeaux", "Underhill", "Villarreal", "Whitlock", "Yarbrough", "Zamora",
        "Boudreaux", "Chavarria", "Dunaway", "Escobedo", "Fairbanks", "Gutierrez", "Holloway", "Kincaid",
        "Ledoux", "McAllister", "Navarro", "Ostrander", "Pickens", "Rutledge", "Sandoval", "Tillman", "Vance",
        "Wainwright", "Arceneaux", "Birdsong", "Corrigan", "Duplantis", "Embry", "Flanagan", "Grissom", "Ashby",
        "Benavides", "Cormier", "Dowling", "Ellsworth", "Ferrell", "Guidry", "Haskins", "Iverson", "Jessup",
        "Keener", "Landry", "Mabry", "Nunley", "Ochoa", "Pettigrew", "Renfro", "Sutter", "Trevino", "Upshaw",
        "Varner", "Whitfield", "Yates", "Zelinski", "Archuleta", "Broussard", "Cantu", "Delgado", "Esparza",
        "Fuqua", "Gentry", "Hebert", "Lovato", "Montoya", "Oakes", "Purcell", "Romero", "Salinas", "Tapia"]
EMAIL_DOMAINS = ["mailbox.example", "inbox.example", "postbox.example", "webmail.example", "homemail.example",
                 "netmail.example"]

# make, model, WMI, rough MSRP new in dollars, first model year we use
CARS = [
    ("Toyota", "Camry", "4T1", 27000, 2008),
    ("Toyota", "Corolla", "2T1", 22000, 2008),
    ("Toyota", "RAV4", "2T3", 30000, 2010),
    ("Toyota", "Tacoma", "3TM", 33000, 2008),
    ("Toyota", "Highlander", "5TD", 40000, 2010),
    ("Toyota", "Tundra", "5TF", 45000, 2010),
    ("Honda", "Accord", "1HG", 28000, 2008),
    ("Honda", "Civic", "2HG", 24000, 2008),
    ("Honda", "CR-V", "5J6", 31000, 2010),
    ("Honda", "Pilot", "5FN", 40000, 2012),
    ("Ford", "F-150", "1FT", 45000, 2008),
    ("Ford", "Escape", "1FM", 29000, 2012),
    ("Ford", "Explorer", "1FM", 38000, 2012),
    ("Ford", "Mustang", "1FA", 32000, 2010),
    ("Chevrolet", "Silverado 1500", "1GC", 44000, 2008),
    ("Chevrolet", "Equinox", "2GN", 28000, 2012),
    ("Chevrolet", "Malibu", "1G1", 25000, 2010),
    ("Chevrolet", "Tahoe", "1GN", 55000, 2012),
    ("Nissan", "Altima", "1N4", 26000, 2008),
    ("Nissan", "Rogue", "JN8", 29000, 2012),
    ("Nissan", "Frontier", "1N6", 31000, 2010),
    ("Hyundai", "Elantra", "5NP", 21000, 2012),
    ("Hyundai", "Tucson", "KM8", 28000, 2014),
    ("Kia", "Sorento", "5XY", 31000, 2014),
    ("Kia", "Forte", "3KP", 20000, 2014),
    ("Subaru", "Outback", "4S4", 30000, 2012),
    ("Subaru", "Forester", "JF2", 29000, 2012),
    ("Jeep", "Grand Cherokee", "1C4", 42000, 2012),
    ("Jeep", "Wrangler", "1C4", 36000, 2010),
    ("Ram", "1500", "1C6", 45000, 2012),
    ("GMC", "Sierra 1500", "3GT", 47000, 2012),
    ("Mazda", "CX-5", "JM3", 29000, 2014),
    ("Dodge", "Charger", "2C3", 33000, 2012),
    ("Volkswagen", "Jetta", "3VW", 22000, 2010),
    ("Tesla", "Model 3", "5YJ", 42000, 2018),
]

BASE_PREMIUM = {"TX": 580, "OK": 530, "LA": 700, "AR": 490, "NM": 510}

VIN_CHARS = "ABCDEFGHJKLMNPRSTUVWXYZ0123456789"
VIN_VALUES = dict(zip("ABCDEFGHJKLMNPRSTUVWXYZ", [1, 2, 3, 4, 5, 6, 7, 8, 1, 2, 3, 4, 5, 7, 9, 2, 3, 4, 5, 6, 7, 8, 9]))
VIN_WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]
YEAR_CODES = "ABCDEFGHJKLMNPRSTVWXY123456789"  # 2010, 2011, ... 2039


def vin_check_digit(vin):
    total = sum((int(c) if c.isdigit() else VIN_VALUES[c]) * w for c, w in zip(vin, VIN_WEIGHTS))
    return "X" if total % 11 == 10 else str(total % 11)


def year_code(year):
    return str(year - 2000) if year < 2010 else YEAR_CODES[year - 2010]


def make_vin(rng, wmi, year):
    vds = "".join(rng.choice(VIN_CHARS) for _ in range(5))
    tail = year_code(year) + rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") + f"{rng.randrange(10**6):06d}"
    vin = wmi + vds + "0" + tail
    return vin[:8] + vin_check_digit(vin) + vin[9:]


def license_no(rng, state):
    if state == "TX":
        return str(rng.randint(10000000, 49999999))
    if state == "OK":
        return rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") + f"{rng.randrange(10**9):09d}"
    if state == "LA":
        return f"00{rng.randrange(10**7):07d}"
    if state == "AR":
        return f"9{rng.randrange(10**8):08d}"
    return f"0{rng.randrange(10**8):08d}"


def dob_for_age(rng, age):
    return (date(YEAR - age, 1, 1) + timedelta(days=rng.randrange(365))).isoformat()


def driver(rng, first, last, age, state, relation):
    if relation in ("spouse", "other") and rng.random() < 0.15:
        state = rng.choice(sorted(STATE_COUNTS))
    return {
        "first": first,
        "last": last,
        "suffix": "",
        "dob": dob_for_age(rng, age),
        "license_no": license_no(rng, state),
        "license_state": state,
        "relation": relation,
    }


def household(rng, state):
    female = rng.random() < 0.5
    first = rng.choice(FIRST_F if female else FIRST_M)
    last = rng.choice(LAST)
    age = rng.choice([22, 23, 24] + list(range(27, 75)))
    drivers = [driver(rng, first, last, age, state, "self")]

    shape = rng.random()
    if age >= 25 and shape < 0.7:
        spouse_first = rng.choice(FIRST_M if female else FIRST_F)
        spouse_last = last if rng.random() < 0.8 else rng.choice(LAST)
        spouse_age = max(21, age + rng.randint(-6, 6))
        drivers.append(driver(rng, spouse_first, spouse_last, spouse_age, state, "spouse"))
    if age >= 38 and shape < 0.55:
        for _ in range(rng.choice([1, 1, 2])):
            kid_age = rng.randint(16, min(25, age - 22))
            kid_first = rng.choice(FIRST_F if rng.random() < 0.5 else FIRST_M)
            if kid_first not in (d["first"] for d in drivers):
                drivers.append(driver(rng, kid_first, last, kid_age, state, "child"))
    elif shape > 0.82 and len(drivers) < 4:
        other_first = rng.choice(FIRST_F + FIRST_M)
        drivers.append(driver(rng, other_first, rng.choice(LAST), rng.randint(19, 78), state, "other"))
    return drivers


def insured_name(rng, first, last):
    if rng.random() < 0.35:
        return f"{first} {rng.choice('ABCDEJKLMRST')}. {last}"
    return f"{first} {last}"


def insured_email(rng, first, last):
    first, last = first.lower(), last.lower()
    user = rng.choice([
        f"{first}.{last}",
        f"{first}{last}{rng.randint(10, 99)}",
        f"{first[0]}{last}",
        f"{first}_{last}",
        f"{last}.{first[0]}",
        f"{first}.{last[0]}{rng.randint(1, 9)}",
    ])
    return f"{user}@{rng.choice(EMAIL_DOMAINS)}"


def vehicles(rng, count):
    cars = []
    for _ in range(count):
        make, model, wmi, msrp, first_year = rng.choice(CARS)
        year = rng.randint(2008, YEAR) if rng.random() < 0.3 else rng.randint(2014, 2025)
        year = max(year, first_year)
        value = max(2500, msrp * 0.86 ** (YEAR - year))
        cars.append({
            "vin": make_vin(rng, wmi, year),
            "year": year,
            "make": make,
            "model": model,
            "value_cents": int(round(value / 50) * 50 * 100),
        })
    return cars


def premium_cents(rng, state, drivers, cars):
    youngest = min(YEAR - int(d["dob"][:4]) for d in drivers)
    young = 1.45 if youngest < 21 else 1.2 if youngest < 25 else 1.0
    per_car = sum(0.8 + min(car["value_cents"], 6_000_000) / 6_000_000 * 0.6 for car in cars)
    dollars = BASE_PREMIUM[state] * per_car * young * (1 + 0.05 * (len(drivers) - 1)) * rng.uniform(0.92, 1.08)
    dollars = min(2500, max(450, dollars))
    return int(round(dollars * 2)) * 50


def policy(rng, policy_id, state):
    drivers = household(rng, state)
    me = drivers[0]
    city, zips = rng.choice(CITIES[state])
    street = f"{rng.randint(100, 9899)} {rng.choice(STREETS[state])} {rng.choice(SUFFIXES)}"
    cars = vehicles(rng, min(len(drivers) + 1, rng.choice([1, 1, 2, 2, 2, 3])))
    return {
        "id": policy_id,
        "insured_name": insured_name(rng, me["first"], me["last"]),
        "insured_email": insured_email(rng, me["first"], me["last"]),
        "garaging_street": street,
        "garaging_city": city,
        "garaging_state": state,
        "garaging_zip": rng.choice(zips),
        "effective_date": (date(YEAR, 8, 1) + timedelta(days=rng.randrange(122))).isoformat(),
        "premium_cents": premium_cents(rng, state, drivers, cars),
        "status": "active",
        "drivers": drivers,
        "vehicles": cars,
    }


def add_months(day, months):
    year, month = divmod(day.month - 1 + months, 12)
    year, month = day.year + year, month + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def with_term(policy):
    out = {}
    for key, value in policy.items():
        out[key] = value
        if key == "effective_date":
            out["term_start"] = value
            out["term_end"] = add_months(date.fromisoformat(value), 6).isoformat()
    return out


def seed_endorsement(policy, e):
    start, end = date.fromisoformat(policy["term_start"]), date.fromisoformat(policy["term_end"])
    left = (end - date.fromisoformat(e["effective_date"])).days
    delta = policy["premium_cents"] - e["premium_before"]
    return {**e, "premium_after": policy["premium_cents"], "status": "bound",
            "prorated_delta_cents": round(delta * left / (end - start).days), "is_rating": 1}


def build():
    rng = random.Random(RNG_SEED)
    states = [state for state, count in STATE_COUNTS.items() for _ in range(count)]
    rng.shuffle(states)
    ids = {FIRST_POLICY["id"]}
    policies = [FIRST_POLICY]
    for state in states + EXTRA_STATES:
        policy_id = FIRST_POLICY["id"]
        while policy_id in ids:
            policy_id = f"LSM-{rng.randint(1000000, 9999999)}"
        ids.add(policy_id)
        policies.append(policy(rng, policy_id, state))
    policies = [with_term(p) for p in policies + HARD_POLICIES]
    for p in policies:
        if p["id"] in SEED_ENDORSEMENTS:
            p["endorsements"] = [seed_endorsement(p, SEED_ENDORSEMENTS[p["id"]])]
    return json.dumps(policies, indent=2) + "\n"


if __name__ == "__main__":
    SEED_FILE.write_text(build())
    print(f"wrote {SEED_FILE}")
