"""Renders the fake bills of sale that vehicle-replacing cases attach.

    uv run python data/gen/render_bills_of_sale.py [case ...]

Writes data/cases/<case>/attachments/bill_of_sale_<make>.png, for every bill or only the named
cases. Every seller, dealer and signature here is made up, and each page is stamped as a specimen.
"""
import sys
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

CASES = Path(__file__).resolve().parent.parent / "cases"

# lien: "" when paid in full, else the lender's name
BILLS = [
    dict(case="C-0006", date="12/08/2026", seller="Doug Pemberton", seller_addr="2210 Oltorf Ridge Ln, Austin, TX 78741",
         buyer="Marcus Vance", buyer_addr="3173 Prairie Dawn Way, Austin, TX 78745",
         year=2022, make="Honda", model="Accord", vin="1HGCV1F30NA071482", color="Silver", odometer="41,882",
         price="19,400.00", payment="Cash", lien=""),
    dict(case="C-0009", date="12/16/2026", seller="Cimarron Trail Motors", seller_addr="9100 N Broadway Ext, Oklahoma City, OK 73114",
         buyer="Valerie Holloway", buyer_addr="2964 Wheatfield Cir, Oklahoma City, OK 73118",
         year=2025, make="Toyota", model="RAV4", vin="2T3P1RFVXSC218305", color="Blueprint", odometer="6,215",
         price="33,850.00", payment="Trade-in (2020 Ford Escape) + cash", lien=""),
    dict(case="C-0015", date="12/12/2026", seller="Hidden Creek Auto Group", seller_addr="4700 W Waco Dr, Waco, TX 76710",
         buyer="Garrett Vance", buyer_addr="8628 Red Bud Way, Waco, TX 76712",
         year=2024, make="Honda", model="CR-V", vin="7FARS4H56RE104729", color="Meteorite Gray", odometer="11,940",
         price="31,990.00", payment="Retail installment contract", lien="First Prairie Credit Union"),
    dict(case="C-0018", date="12/11/2026", seller="Harold Kimbrough", seller_addr="1134 Ridgecrest Pl, Rogers, AR 72756",
         buyer="Brianna L. Stroud", buyer_addr="1128 Ridgecrest Pl, Rogers, AR 72756",
         year=2021, make="Toyota", model="Corolla", vin="5YFEPMAE3MP216370", color="White", odometer="58,307",
         price="17,500.00", payment="Cash", lien=""),
    dict(case="C-0023", date="12/12/2026", seller="Green Country Motors", seller_addr="2300 S Elm Pl, Broken Arrow, OK 74012",
         buyer="Noelle A. Ellsworth", buyer_addr="9312 Turner Falls Dr, Broken Arrow, OK 74012",
         year=2024, make="Toyota", model="Highlander", vin="5TDKDRBH8RS052281", color="Celestial Silver", odometer="9,102",
         price="41,300.00", payment="Cashier's check", lien=""),
    dict(case="C-0027", date="12/17/2026", seller="Lakeside Pre-Owned", seller_addr="3901 Stadium Blvd, Jonesboro, AR 72404",
         buyer="Spencer Esparza", buyer_addr="4383 Dogwood Way, Jonesboro, AR 72404",
         year=2023, make="Honda", model="Accord", vin="1HGCY1F39PA033954", color="Crystal Black", odometer="22,416",
         price="26,750.00", payment="Paid in full", lien=""),
    dict(case="C-0031", date="12/14/2026", seller="Ridgeway Motor Co.", seller_addr="5600 Rogers Ave, Fort Smith, AR 72903",
         buyer="Bethany Villarreal", buyer_addr="6250 Ridgecrest Cir, Fort Smith, AR 72903",
         year=2026, make="Subaru", model="Crosstrek", vin="JF2GUADC7TH214567", color="Oasis Blue", odometer="14",
         price="29,480.00", payment="Trade-in + cash, paid in full", lien=""),
    dict(case="C-0034", date="12/16/2026", seller="Brushy Creek Auto Sales", seller_addr="1500 S IH-35, Round Rock, TX 78681",
         buyer="Georgia A. Varner", buyer_addr="7852 Bluebonnet Ct, Austin, TX 78745",
         year=2025, make="Mazda", model="CX-5", vin="JM3KFBCM7S1402183", color="Soul Red", odometer="3,870",
         price="30,900.00", payment="Paid in full", lien=""),
    dict(case="C-0036", date="12/17/2026", seller="Bosque County Truck Center", seller_addr="801 N Valley Mills Dr, Waco, TX 76710",
         buyer="Spencer Cantu", buyer_addr="1079 Pecan Grove Dr, Waco, TX 76712",
         year=2021, make="Ford", model="F-150", vin="1FTFW1E52MFB30917", color="Oxford White", odometer="47,551",
         price="34,200.00", payment="Paid in full", lien=""),
    dict(case="C-0039", date="12/11/2026", seller="Ernesto Iverson", seller_addr="6612 NW 23rd St, Bethany, OK 73008",
         buyer="Priscilla Iverson", buyer_addr="178 Redbud St, Oklahoma City, OK 73120",
         year=2020, make="Honda", model="Accord", vin="1HGCV1F12LA128860", color="Modern Steel", odometer="63,020",
         price="18,900.00", payment="Cash", lien=""),
    dict(case="C-0049", date="12/15/2026", seller="Trinity Crest Motorcars", seller_addr="6100 Camp Bowie Blvd, Fort Worth, TX 76116",
         buyer="Bethany Kincaid", buyer_addr="543 Agarita Ln, Fort Worth, TX 76107",
         year=2027, make="Porsche", model="Cayenne", vin="WP1AA2AY3VDA41738", color="Carrara White", odometer="12",
         price="96,450.00", payment="Paid in full", lien=""),
    dict(case="C-0054", date="12/04/2026", seller="Mesa Ridge Auto Sales", seller_addr="4401 E Main St, Farmington, NM 87402",
         buyer="Paige A. Archuleta", buyer_addr="4061 Turquoise Trail Ln, Farmington, NM 87401",
         year=2022, make="Subaru", model="Outback", vin="4S4BTAFC6N3164829", color="Autumn Green", odometer="28,664",
         price="27,300.00", payment="Trade-in (2017 Toyota Camry) + cash", lien=""),
    dict(case="C-0058", date="11/27/2026", seller="Ridgeview Toyota of Allen", seller_addr="1200 N Central Expy, Allen, TX 75013",
         buyer="Yesenia B. Castellanos", buyer_addr="1306 Longhorn St, Plano, TX 75093",
         year=2024, make="Toyota", model="Highlander", vin="5TDKDRBH1RS318742", color="Magnetic Gray", odometer="18,233",
         price="38,750.00", payment="Trade-in (2013 Honda Pilot) + cash", lien=""),
    dict(case="C-0061", date="12/13/2026", seller="Capital Area EV Sales", seller_addr="9800 Airline Hwy, Baton Rouge, LA 70816",
         buyer="Quentin Lovato", buyer_addr="992 Cypress Point Rd, Baton Rouge, LA 70816",
         year=2026, make="Tesla", model="Model Y", vin="7SAYGDEE8TF402917", color="Pearl White", odometer="9",
         price="51,630.00", payment="Paid in full", lien=""),
    dict(case="hard_03", date="12/17/2026", seller="Broadway Auto Plaza", seller_addr="1400 S Broadway, Edmond, OK 73034",
         buyer="Bradley D. Dunaway", buyer_addr="7850 Wheatfield Trl, Edmond, OK 73034",
         year=2024, make="Honda", model="Accord", vin="1HGARGWF1RV690406", color="Platinum White", odometer="12,388",
         price="27,950.00", payment="Paid in full", lien=""),
    dict(case="hard_05", date="12/12/2026", seller="Lake Waco Motors", seller_addr="6215 W Waco Dr, Waco, TX 76710",
         buyer="Marcus Delacroix", buyer_addr="9589 Lantana Blvd, Waco, TX 76706",
         year=2023, make="Mazda", model="CX-5", vin="JM3LDBRT6PJ415247", color="Machine Gray", odometer="24,906",
         price="24,300.00", payment="Trade-in (2017 Toyota Camry) + cash", lien=""),
    dict(case="hard_15", date="12/16/2026", seller="Sandia Crest Auto Mall", seller_addr="8100 Lomas Blvd NE, Albuquerque, NM 87110",
         buyer="Heather Kowalczyk", buyer_addr="9429 Chamisa Pl, Albuquerque, NM 87112",
         year=2025, make="Kia", model="Telluride", vin="5XYS9YB55SG065736", color="Wolf Gray", odometer="4,512",
         price="44,780.00", payment="Trade-in (2015 Kia Sorento) + retail installment contract, 60 mo",
         lien="Sandia Peak Federal Credit Union"),
    dict(case="hard_17", date="12/15/2026", seller="Organ Mountain Auto Sales", seller_addr="2850 N Main St, Las Cruces, NM 88001",
         buyer="Colby Whitfield", buyer_addr="8898 Rio Bravo Rd, Las Cruces, NM 88007",
         year=2022, make="Honda", model="Civic", vin="2HG0JDHF0NA430038", color="Sonic Gray", odometer="31,077",
         price="21,400.00", payment="Cash", lien=""),
]

CSS = """
body { margin: 0; padding: 24px; background: #cfc9bb; font-family: Georgia, 'Times New Roman', serif; }
.page { position: relative; width: 720px; padding: 30px 40px 26px; background: #fbf8f0; color: #222;
        box-shadow: 0 3px 10px rgba(0, 0, 0, 0.3); overflow: hidden; }
h1 { margin: 0; text-align: center; font-size: 26px; letter-spacing: 3px; }
.sub { text-align: center; font-size: 12px; color: #555; margin: 4px 0 12px; }
.specimen { background: #b3261e; color: #fff; text-align: center; font-family: Helvetica, Arial, sans-serif;
            font-size: 13px; font-weight: bold; letter-spacing: 4px; padding: 4px 0; margin-bottom: 16px; }
.section { margin-bottom: 14px; }
.section h2 { margin: 0 0 6px; font-size: 13px; letter-spacing: 2px; border-bottom: 1px solid #888; }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
td { padding: 3px 6px; vertical-align: top; }
td.k { width: 150px; color: #555; font-size: 12px; text-transform: uppercase; letter-spacing: 1px; }
.vin { font-family: 'Courier New', monospace; font-size: 17px; font-weight: bold; letter-spacing: 2px; }
.terms { font-size: 11px; color: #444; line-height: 1.4; margin: 10px 0 46px; }
.signs { display: flex; gap: 40px; }
.sign { flex: 1; border-top: 1px solid #333; padding-top: 4px; font-size: 11px; color: #555; position: relative; }
.sign .ink { position: absolute; top: -30px; left: 8px; font-family: 'Brush Script MT', cursive; font-size: 26px;
             color: #1f3a8a; }
.footer { margin-top: 18px; font-size: 10px; color: #777; display: flex; justify-content: space-between;
          font-family: Helvetica, Arial, sans-serif; }
.wm { position: absolute; left: 120px; top: 330px; transform: rotate(-24deg); font-size: 90px; font-weight: bold;
      color: rgba(179, 38, 30, 0.12); letter-spacing: 10px; font-family: Helvetica, Arial, sans-serif; }
"""


def bill_html(bill):
    e = {key: escape(str(value)) for key, value in bill.items()}
    lien = e["lien"] or "None &mdash; paid in full"
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="page">
  <h1>MOTOR VEHICLE BILL OF SALE</h1>
  <div class="sub">Generic form &middot; not an official state document</div>
  <div class="specimen">SPECIMEN &mdash; FICTIONAL TEST DOCUMENT</div>
  <div class="section"><h2>SALE</h2><table>
    <tr><td class="k">Date of sale</td><td>{e['date']}</td></tr>
    <tr><td class="k">Price</td><td>${e['price']}</td></tr>
    <tr><td class="k">Payment</td><td>{e['payment']}</td></tr>
    <tr><td class="k">Lienholder</td><td>{lien}</td></tr>
  </table></div>
  <div class="section"><h2>VEHICLE</h2><table>
    <tr><td class="k">Year / Make / Model</td><td>{e['year']} {e['make']} {e['model']}</td></tr>
    <tr><td class="k">VIN</td><td class="vin">{e['vin']}</td></tr>
    <tr><td class="k">Color</td><td>{e['color']}</td></tr>
    <tr><td class="k">Odometer</td><td>{e['odometer']} miles (actual)</td></tr>
  </table></div>
  <div class="section"><h2>PARTIES</h2><table>
    <tr><td class="k">Seller</td><td>{e['seller']}<br>{e['seller_addr']}</td></tr>
    <tr><td class="k">Buyer</td><td>{e['buyer']}<br>{e['buyer_addr']}</td></tr>
  </table></div>
  <div class="terms">The seller transfers the vehicle above to the buyer for the price shown and states that it is
    free of liens except as listed. The vehicle is sold as is, with no warranty.</div>
  <div class="signs">
    <div class="sign"><span class="ink">{e['seller']}</span>Seller signature</div>
    <div class="sign"><span class="ink">{e['buyer']}</span>Buyer signature</div>
  </div>
  <div class="footer"><span>Fictional test document &middot; Lone Star Mutual eval fixture</span><span>Form BOS-1 (generic)</span></div>
  <div class="wm">SPECIMEN</div>
</div>
</body></html>"""


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 800, "height": 800})
        for bill in BILLS:
            if sys.argv[1:] and bill["case"] not in sys.argv[1:]:
                continue
            out = CASES / bill["case"] / "attachments" / f"bill_of_sale_{bill['make'].lower()}.png"
            out.parent.mkdir(parents=True, exist_ok=True)
            page.set_content(bill_html(bill))
            page.locator(".page").screenshot(path=str(out))
            print(f"wrote {out}")
        browser.close()


if __name__ == "__main__":
    main()
