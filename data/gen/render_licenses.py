"""Renders the fake license images that add-driver cases attach.

    uv run python data/gen/render_licenses.py [case ...]

Writes data/cases/<case>/attachments/license_<first>.png, for every card or only the named
cases. The cards are generic specimens, not modeled on any real state's design.
"""
import sys
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

CASES = Path(__file__).resolve().parent.parent / "cases"

STATE_NAMES = {"TX": "Texas", "OK": "Oklahoma", "LA": "Louisiana", "AR": "Arkansas", "NM": "New Mexico"}
LICENSE_CLASS = {"TX": "C", "OK": "D", "LA": "E", "AR": "D", "NM": "D"}

# blur: "" readable, "card" whole photo out of focus, "number" glare over the license number
LICENSES = [
    dict(case="C-0002", first="Josie", last="Gentry", dob="04/03/1990", number="26114857", state="TX",
         street="2409 Bluebonnet Cir", city="Tyler, TX 75703", sex="F", height="5-06", eyes="BRO",
         issued="12/07/2026", expires="04/03/2034", blur=""),
    dict(case="C-0005", first="Julian", last="Batiste", dob="02/19/1986", number="007351986", state="LA",
         street="622 Pelican Ave Apt B", city="New Orleans, LA 70114", sex="M", height="5-11", eyes="BRO",
         issued="02/11/2022", expires="02/19/2028", blur="card"),
    dict(case="C-0007", first="Ramona", last="Tafoya", dob="07/21/1949", number="019284537", state="NM",
         street="88 County Rd 6100", city="Kirtland, NM 87417", sex="F", height="5-02", eyes="BRO",
         issued="06/30/2023", expires="07/21/2027", blur=""),
    dict(case="C-0013", first="Rochelle", last="Dyer", dob="10/30/1969", number="942615708", state="AR",
         street="1702 Sunset Ln", city="Rogers, AR 72756", sex="F", height="5-07", eyes="GRN",
         issued="10/14/2025", expires="10/30/2033", blur=""),
    dict(case="C-0014", first="Adriana", last="Navarro", dob="05/09/1984", number="061937482", state="NM",
         street="9155 Juniper Hill Ct", city="Santa Fe, NM 87507", sex="F", height="5-04", eyes="BRO",
         issued="04/22/2024", expires="05/09/2032", blur="number"),
    dict(case="C-0022", first="Hector", last="Lucero", dob="08/03/1998", number="074529183", state="NM",
         street="415 Sonoma Ranch Blvd", city="Las Cruces, NM 88011", sex="M", height="5-09", eyes="BRO",
         issued="07/19/2022", expires="08/03/2030", blur=""),
    dict(case="C-0029", first="Mateo", last="Delgado", dob="10/02/2009", number="009417263", state="LA",
         street="3696 Levee Way", city="New Orleans, LA 70122", sex="M", height="5-10", eyes="BRO",
         issued="12/05/2026", expires="10/02/2030", blur=""),
    dict(case="C-0032", first="Leticia", last="Cantu", dob="12/02/1982", number="L551390627", state="OK",
         street="8412 Cimarron Blvd", city="Oklahoma City, OK 73120", sex="F", height="5-05", eyes="BRO",
         issued="11/16/2026", expires="12/02/2030", blur=""),
    dict(case="C-0037", first="Porter", last="Arceneaux", dob="07/15/1980", number="A302947716", state="OK",
         street="2210 E 51st St", city="Tulsa, OK 74105", sex="M", height="6-01", eyes="BLU",
         issued="06/02/2023", expires="07/15/2027", blur=""),
    dict(case="C-0041", first="Raymond", last="Ortiz", suffix="Sr.", dob="04/22/1958", number="17730592", state="TX",
         street="1207 W 39th St", city="Austin, TX 78756", sex="M", height="5-08", eyes="BRO",
         issued="05/03/2022", expires="04/22/2030", blur=""),
    dict(case="C-0051", first="Beau", last="Landry", suffix="III", dob="09/30/2002", number="004718263", state="LA",
         street="1520 Lafitte St", city="Lafayette, LA 70501", sex="M", height="6-00", eyes="HAZ",
         issued="10/11/2024", expires="09/30/2030", blur=""),
    dict(case="C-0052", first="Maya", last="Wainwright", dob="03/11/2009", number="092648315", state="NM",
         street="3429 Camino Alto Rd", city="Rio Rancho, NM 87124", sex="F", height="5-04", eyes="GRN",
         issued="12/05/2026", expires="03/11/2030", blur=""),
    dict(case="hard_04", first="Mason", last="Fairbanks", dob="03/19/2009", number="46019327", state="TX",
         street="3370 Indian Paintbrush Blvd", city="Austin, TX 78748", sex="M", height="5-10", eyes="BRO",
         issued="12/04/2026", expires="03/19/2031", blur=""),
]

CSS = """
body { margin: 0; padding: 24px; background: #d9d4c7; font-family: Helvetica, Arial, sans-serif; }
.card { position: relative; width: 640px; height: 400px; border-radius: 22px; overflow: hidden;
        background: linear-gradient(135deg, #e7eef2 0%, #c9d8e0 55%, #b6c7cf 100%); color: #1d2a33;
        box-shadow: 0 3px 10px rgba(0, 0, 0, 0.35); }
.card.blur-card { filter: blur(7px); }
.top { display: flex; justify-content: space-between; align-items: baseline; padding: 16px 24px 8px;
       background: #3f5a6b; color: #f3f6f8; }
.top .state { font-size: 30px; font-weight: bold; letter-spacing: 3px; text-transform: uppercase; }
.top .kind { font-size: 16px; letter-spacing: 2px; }
.specimen { background: #b3261e; color: #fff; text-align: center; font-size: 15px; font-weight: bold;
            letter-spacing: 4px; padding: 4px 0; }
.body { display: flex; padding: 16px 24px; gap: 22px; }
.photo { position: relative; width: 150px; height: 190px; background: #9fb0ba; border: 2px solid #6d818d; }
.photo .head { position: absolute; left: 47px; top: 30px; width: 56px; height: 66px; border-radius: 50%;
               background: #6d818d; }
.photo .shoulders { position: absolute; left: 20px; top: 104px; width: 110px; height: 90px;
                    border-radius: 55px 55px 0 0; background: #6d818d; }
.fields { flex: 1; font-size: 15px; }
.label { color: #3f5a6b; font-size: 11px; font-weight: bold; margin-right: 6px; }
.dlno { font-size: 25px; font-weight: bold; color: #8a1c14; letter-spacing: 1px; }
.blur-number .dlno { filter: blur(7px); }
.glare { display: none; }
.blur-number .glare { display: block; position: absolute; left: 190px; top: 92px; width: 300px; height: 70px;
                      border-radius: 50%; background: radial-gradient(rgba(255, 255, 255, 0.95), rgba(255, 255, 255, 0)); }
.row { margin-bottom: 7px; }
.name { font-size: 20px; font-weight: bold; text-transform: uppercase; }
.grid { display: grid; grid-template-columns: repeat(3, auto); gap: 4px 14px; margin-top: 10px; font-size: 14px; }
.footer { position: absolute; bottom: 10px; left: 24px; right: 24px; font-size: 10px; color: #4e616c;
          display: flex; justify-content: space-between; }
.wm { position: absolute; right: -40px; bottom: 70px; transform: rotate(-24deg); font-size: 44px;
      font-weight: bold; color: rgba(179, 38, 30, 0.16); letter-spacing: 6px; }
"""


def suffix_row(lic):
    if not lic.get("suffix"):
        return ""
    return f'\n      <div class="row"><span class="label">SFX</span><span class="name">{escape(lic["suffix"])}</span></div>'


def card_html(lic):
    e = {key: escape(str(value)) for key, value in lic.items()}
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="card {'blur-card' if lic['blur'] == 'card' else ''} {'blur-number' if lic['blur'] == 'number' else ''}">
  <div class="top"><span class="state">{STATE_NAMES[lic['state']]}</span><span class="kind">DRIVER LICENSE</span></div>
  <div class="specimen">SPECIMEN &mdash; NOT A REAL ID</div>
  <div class="body">
    <div class="photo"><div class="head"></div><div class="shoulders"></div></div>
    <div class="fields">
      <div class="row"><span class="label">DL NO.</span><span class="dlno">{e['number']}</span></div>
      <div class="row"><span class="label">LN</span><span class="name">{e['last']}</span></div>
      <div class="row"><span class="label">FN</span><span class="name">{e['first']}</span></div>{suffix_row(lic)}
      <div class="row">{e['street']}<br>{e['city']}</div>
      <div class="grid">
        <div><span class="label">DOB</span>{e['dob']}</div>
        <div><span class="label">ISS</span>{e['issued']}</div>
        <div><span class="label">EXP</span>{e['expires']}</div>
        <div><span class="label">CLASS</span>{LICENSE_CLASS[lic['state']]}</div>
        <div><span class="label">SEX</span>{e['sex']}</div>
        <div><span class="label">HGT</span>{e['height']}</div>
        <div><span class="label">EYES</span>{e['eyes']}</div>
      </div>
    </div>
  </div>
  <div class="glare"></div>
  <div class="wm">SPECIMEN</div>
  <div class="footer"><span>Fictional test card &middot; Lone Star Mutual eval fixture</span><span>{e['state']}</span></div>
</div>
</body></html>"""


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 720, "height": 480})
        for lic in LICENSES:
            if sys.argv[1:] and lic["case"] not in sys.argv[1:]:
                continue
            out = CASES / lic["case"] / "attachments" / f"license_{lic['first'].lower()}.png"
            out.parent.mkdir(parents=True, exist_ok=True)
            page.set_content(card_html(lic))
            page.locator("body").screenshot(path=str(out))
            print(f"wrote {out}")
        browser.close()


if __name__ == "__main__":
    main()
