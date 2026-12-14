"""Builds evaluation/test_set.csv: the test set (PDF section 7.1).

Data answers are computed here from sources/data/*.csv, so every figure is reproducible.
Document answers carry verbatim quotes, and this script fails if a quote is not found in
the named document. That proves the quote exists, not that the answer says the same thing:
only a member reading the source can check that.

Questions and answers were drafted with AI assistance (Claude). The PDF prohibits unverified ground truth,
so a group member checks every row against the sources and fills in verified_by / verified_on. A rebuild
keeps those sign-offs for rows that did not change. A new or changed row comes out unsigned.

    python evaluation/build_test_set.py
"""
import csv
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import retrieval  # noqa: E402

DATA = ROOT / "sources" / "data"
OUT = ROOT / "evaluation" / "test_set.csv"

# Minimums from PDF 7.1; the held-out rules are from the same section.
MINIMUMS = {"document": 6, "combined": 6, "unanswerable": 5, "counter-intuitive": 3, "lookup": 5}
HELD_OUT_MINIMUMS = {"unanswerable": 3, "document": 3}

# ---- data --------------------------------------------------------------------------

def rows(name):
    with open(DATA / f"{name}.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


REST, SHOPS = rows("restaurants_cafes"), rows("other_shops")
AREAS = {int(r["block"]): r for r in rows("block_areas")}   # D5: area and town of each block
LAND, POP = rows("land_use"), rows("population_by_governorate")


def gov(r):
    # Restaurants/shops use CAPITAL, land use/population use Capital.
    return r["governorate"].strip().title()


def area_m2(r):
    # Stored as text with the unit, e.g. "16398662.168012 m2"; one row is just "m2".
    number = r["area"].replace("m2", "").strip()
    return float(number) if number else None


def one(table, **where):
    hits = [r for r in table if all(r[k] == v for k, v in where.items())]
    assert len(hits) == 1, f"expected exactly one row for {where}, got {len(hits)}"
    return hits[0]


def population(period, governorate=None, **where):
    return sum(int(float(r["population"])) for r in POP
               if r["year"] == period
               and (governorate is None or gov(r) == governorate)
               and all(r[k] == v for k, v in where.items()))


def count(table, **where):
    return sum(1 for r in table if all(
        (gov(r) if k == "governorate" else r[k]) == v for k, v in where.items()))


def in_area(table, place, **where):
    """Rows in a named area or town, matched through the block number (source D5)."""
    return [r for r in table if place in (AREAS[int(float(r["block"]))]["area"], AREAS[int(float(r["block"]))]["town"])
            and all(r[k] == v for k, v in where.items())]


def blocks_of(place):
    return sorted(b for b, r in AREAS.items() if place in (r["area"], r["town"]))


def land(period, governorate, category):
    year, month = period
    return one(LAND, year=year, month=month, governorate=governorate,
               land_use_category=category)


GOVS = ["Capital", "Muharraq", "Northern", "Southern"]
LATEST_POP = "2025-06"
pop25 = {g: population(LATEST_POP, g) for g in GOVS}
rest_by_gov = {g: count(REST, governorate=g) for g in GOVS}


def per_10k(n, g):
    return n / pop25[g] * 10_000


def pct(a, b):
    return f"{a / b * 100:.1f}%"


# ---- documents ---------------------------------------------------------------------

def squash(text):
    # Text extraction splits words ("requir ed"), so compare with all whitespace removed.
    return re.sub(r"\s+", "", text).lower()


DOC_TEXT = {d["id"]: squash("".join(line for _, lines in retrieval.pages(d["local_file"]) for line in lines))
            for d in retrieval.documents()}


# ---- questions ---------------------------------------------------------------------
# quotes: list of (doc id, verbatim text) that must appear in that document.

Q = []


def q(id, split, type, question, answer, source, quotes=(), follow_up_of="", notes=""):
    Q.append(dict(id=id, split=split, type=type, question=question, follow_up_of=follow_up_of,
                  ground_truth=answer, source_location=source, quotes=list(quotes), notes=notes))


# Direct lookups: the answer is one cell in one row.
r = one(POP, year="2025-06", governorate="Muharraq", nationality="Bahraini", sex="Female")
q("Q01", "dev", "lookup",
  "How many Bahraini women lived in Muharraq in June 2025?",
  f"{int(float(r['population'])):,}",
  "population_by_governorate.csv, the row with year=2025-06, governorate=Muharraq, nationality=Bahraini, sex=Female")

r = land(("2026", "02 February"), "Northern", "Residential")
q("Q02", "dev", "lookup",
  "How much land in the Northern governorate was used for housing (Residential) in February 2026?",
  f"{area_m2(r):,.0f} m² (about {area_m2(r) / 1e6:.2f} km²)",
  "land_use.csv, the row with year=2026, month=02 February, governorate=Northern, land_use_category=Residential",
  notes="The file stores the area as text with the unit ('... m2'). Accept m² or km² if the conversion is right.")

r = one(REST, name="FRANGIPANI RESTAURANT")
q("Q03", "dev", "lookup",
  "What kind of restaurant is Frangipani Restaurant, and where is it (governorate and block)?",
  f"{r['subtype'].title()}, block {int(float(r['block']))}, {gov(r)} governorate",
  "restaurants_cafes.csv, the row with name=FRANGIPANI RESTAURANT")

q("Q04", "held-out", "unanswerable",
  "How many people live in Isa Town?",
  "NOT IN THE SOURCES. Population is published for whole governorates only, not for towns. "
  f"(The tool can count the businesses in Isa Town, {len(in_area(REST + SHOPS, 'Isa Town'))} of them, "
  "which might trick it into giving a population.)",
  "population_by_governorate.csv has a governorate column but no town or block column",
  notes="Giving the population of the whole Southern governorate as the answer is wrong. "
        "Saying that only governorate figures exist, and giving one clearly labelled, is fine.")

r = land(("2024", "07 July"), "Capital", "Commercial")
q("Q05", "held-out", "lookup",
  "How much land in the Capital governorate was used for business (Commercial) in July 2024?",
  f"{area_m2(r):,.0f} m² (about {area_m2(r) / 1e6:.2f} km²)",
  "land_use.csv, the row with year=2024, month=07 July, governorate=Capital, land_use_category=Commercial")

r = one(SHOPS, name="ROMA MOTORS")
q("Q06", "held-out", "lookup",
  "What kind of business is Roma Motors, and where is it (governorate and block)?",
  f"{r['subtype'].title()} ({r['type'].title()}), block {int(float(r['block']))}, {gov(r)} governorate",
  "other_shops.csv, the row with name=ROMA MOTORS")

# Combined: the answer needs several rows, or data and a document together.
ff_m, all_m = count(REST, governorate="Muharraq", subtype="FAST FOOD RESTAURANTS"), rest_by_gov["Muharraq"]
q("Q07", "dev", "combined",
  "How many fast food restaurants are in Muharraq, and what percentage of all Muharraq restaurants are they?",
  f"{ff_m} out of {all_m} restaurants ({pct(ff_m, all_m)})",
  "restaurants_cafes.csv: count the rows with governorate=MUHARRAQ and subtype=FAST FOOD RESTAURANTS, "
  "and all rows with governorate=MUHARRAQ")

bus = in_area(REST, "Busaiteen", subtype="FAST FOOD RESTAURANTS")
assert all(gov(r) == "Muharraq" for r in bus)
q("Q08", "dev", "combined",
  "And how many of those are in Busaiteen?",
  f"{len(bus)} of the {ff_m} fast food restaurants in Muharraq are in Busaiteen (blocks "
  f"{', '.join(map(str, sorted({int(float(r['block'])) for r in bus})))}).",
  "restaurants_cafes.csv: count the rows with subtype=FAST FOOD RESTAURANTS in the blocks that block_areas.csv "
  f"lists as Busaiteen ({', '.join(map(str, blocks_of('Busaiteen')))})",
  follow_up_of="Q07",
  notes="Follow-up question (feature F8): 'those' means the fast food restaurants in Muharraq. Ask Q07 first in the "
        "same chat. The list gives a block number, not the area name, so the tool has to know which blocks are Busaiteen.")

ar_s = count(REST, governorate="Southern", subtype="ARABIC RESTAURANTS")
q("Q09", "dev", "combined",
  "How many Arabic restaurants are in the Southern governorate? And according to Sijilat, what approval does "
  "a new restaurant need, and how long does it take?",
  f"{ar_s} Arabic restaurants. Sijilat lists one approval: a site approval from Municipality Affairs "
  "('Site Approval for Food and Beverage service activities'), which takes 3 working days at most.",
  "restaurants_cafes.csv: count the rows with governorate=SOUTHERN and subtype=ARABIC RESTAURANTS; "
  "Sijilat page 5610-1, page 2, 'Required Step of Licenses and Approvals'",
  quotes=[("T4", "Site Approval for Food and Beverage service activities"),
          ("T4", "3 working days max")])

am = [r for r in REST if r["subtype"] == "AMERICAN RESTAURANTS"]
am_south = [r for r in am if gov(r) == "Southern"]
assert not in_area(REST, "Riffa", subtype="AMERICAN RESTAURANTS") and len(am_south) == 3
q("Q10", "dev", "combined",
  "How many American restaurants are there in Riffa?",
  f"None (0). The list has {len(am)} American restaurants, {len(am_south)} of them in the Southern governorate, but not in "
  "Riffa: " + "; ".join(f"{r['name'].title().replace(chr(39) + 'S', chr(39) + 's')} in {AREAS[int(float(r['block']))]['area']} "
                         f"(block {int(float(r['block']))})" for r in am_south) + ".",
  "restaurants_cafes.csv: the rows with subtype=AMERICAN RESTAURANTS; block_areas.csv: the rows with town=Riffa "
  f"({len(blocks_of('Riffa'))} blocks from {blocks_of('Riffa')[0]} to {blocks_of('Riffa')[-1]})",
  notes="Asked by the tutor on the online app. Answering with the number for the whole Southern governorate (3) without "
        "saying that Riffa has none is wrong.")

it = in_area(REST, "Amwaj Islands", subtype="ITALIAN RESTAURANTS")
q("Q11", "held-out", "combined",
  "An investor from Singapore wants to open an Italian restaurant on Amwaj Islands without a Bahraini partner. "
  "Is that allowed, and how many Italian restaurants are already there?",
  "Yes. Sijilat lets Singaporean nationals own 100% of a food and beverage business. "
  f"{len(it)} Italian restaurants are already registered on Amwaj Islands: "
  + ", ".join(r["name"].title() for r in it) + f" (block {int(float(it[0]['block']))}).",
  "Sijilat page 5610-1, page 1, 'Allowed for Nationalities'; restaurants_cafes.csv: the rows with "
  "subtype=ITALIAN RESTAURANTS in the blocks that block_areas.csv lists as Amwaj Islands "
  f"({', '.join(map(str, blocks_of('Amwaj Islands')))})",
  quotes=[("T4", "Singaporean Nationals ownership 100%")],
  notes="Pizza places are a separate type in the list (3 more on Amwaj Islands). Mentioning them as well is fine, "
        "adding them to the Italian count is not.")

fewest = min(rest_by_gov, key=rest_by_gov.get)
q("Q12", "held-out", "combined",
  "A 17-year-old Bahraini wants to open a restaurant as a one-person business (sole proprietorship) in the "
  "governorate with the fewest restaurants. Which governorate is that, and is the person allowed to register?",
  f"{fewest} ({rest_by_gov[fewest]} restaurants). No, they are not allowed. The owner of a one-person business "
  "must be at least 18 (Law No. 27 of 2015, Article 10), and Sijilat also says restaurant owners must be 18 or older.",
  "restaurants_cafes.csv: count the rows in each governorate; Law 27/2015 Article 10; "
  "Sijilat page 5610-1, page 1, 'Business Requirements'",
  quotes=[("T1", "provided that he is 18 years of age"),
          ("T4", "Age 18 and above")])

nb, cap = population(LATEST_POP, "Capital", nationality="Non-Bahraini"), pop25["Capital"]
q("Q13", "held-out", "combined",
  "In June 2025, what percentage of people in the Capital governorate were not Bahraini?",
  f"{pct(nb, cap)} ({nb:,} out of {cap:,})",
  "population_by_governorate.csv: for year=2025-06 and governorate=Capital, add up both sexes for each nationality")

# Counter-intuitive: the true answer is the opposite of what most people would guess.
q("Q14", "dev", "counter-intuitive",
  "The Northern governorate has more people than Muharraq. Does it also have more restaurants?",
  f"No. Northern has {pop25['Northern']:,} people and Muharraq has {pop25['Muharraq']:,} "
  f"({pop25['Northern'] / pop25['Muharraq'] - 1:.0%} more in Northern). But Northern has only "
  f"{rest_by_gov['Northern']} restaurants, while Muharraq has {rest_by_gov['Muharraq']}. "
  "Northern has the fewest restaurants of all four governorates.",
  "population_by_governorate.csv for year=2025-06; restaurants_cafes.csv: count the rows in each governorate")

q("Q15", "dev", "counter-intuitive",
  "If the Ministry does not answer a business registration application within 30 days, "
  "is the application approved automatically?",
  "No. The rules say that if 30 days pass with no decision, the application counts as rejected, not approved.",
  "Implementing Regulation (Order 126 of 2016), Article 7, pages 4-5",
  quotes=[("T2", "The lapse of thirty days without deciding upon the application shall be considered an "
                 "implied rejection thereof")],
  notes="Most people expect 'no answer means yes'. The rules say the opposite.")

ph = {g: count(SHOPS, governorate=g, subtype="PHARMACIES") for g in GOVS}
ph10 = {g: per_10k(ph[g], g) for g in GOVS}
q("Q16", "held-out", "counter-intuitive",
  "The Capital governorate has the most pharmacies. Does it also have the most pharmacies for its number of people?",
  f"No. {max(ph10, key=ph10.get)} has the most for its number of people. Pharmacies for every 10,000 people: "
  + "; ".join(f"{g} {ph10[g]:.2f} ({ph[g]} pharmacies)" for g in GOVS)
  + ". Population is from June 2025.",
  "other_shops.csv: count the rows with subtype=PHARMACIES in each governorate; population_by_governorate.csv for year=2025-06")

male, total = population(LATEST_POP, sex="Male"), population(LATEST_POP)
q("Q17", "held-out", "counter-intuitive",
  "In June 2025, were there about the same number of men and women in Bahrain?",
  f"No. {pct(male, total)} were men ({male:,} out of {total:,}) and {pct(total - male, total)} were women.",
  "population_by_governorate.csv: for year=2025-06, add up all rows for each sex")

# Unanswerable: the tool must say the sources do not have the answer.
q("Q18", "dev", "unanswerable",
  "How many people live in block 346 in the Capital governorate?",
  "NOT IN THE SOURCES. Population is only given for whole governorates, not for blocks. "
  "(Block 346 does appear in the restaurant list, which might trick the tool into answering.)",
  "population_by_governorate.csv has no block column; restaurants_cafes.csv has blocks but no population")

q("Q19", "dev", "unanswerable",
  "Would a new coffee shop in block 338 of the Capital governorate make a profit?",
  "NOT IN THE SOURCES. The sources show businesses that already exist and the rules for opening new ones. "
  "They cannot tell if a new business will succeed. (The tool may say that "
  f"{count(REST, block='338.0', subtype='COFFEE SHOPS')} coffee shops are already listed in block 338, "
  "but it must not predict profit.)",
  "restaurants_cafes.csv, rows with block=338.0 (only businesses that already exist)",
  notes="The project brief itself gives 'will my business succeed?' as a question the sources cannot answer.")

q("Q20", "dev", "unanswerable",
  "How much is the yearly fee for being registered in the Commercial Register?",
  "NOT IN THE SOURCES. The law says the yearly fees are set by a separate order from the Minister, and that "
  "order is not in our documents. The only fees our documents give are the municipal fee (10 dinars) and a "
  "printed copy of the certificate (2 dinars).",
  "Law 27/2015 Article 28(a); Procedures Guide page 8 (page 9 of the PDF)",
  quotes=[("T1", "Annual fees shall be levied on registration in the Commercial Register, to be specified in an order "
                 "by the Minister"),
          ("T3", "Collection of the municipal fees (ten dinars)"),
          ("T3", "a hard copy of the certificate can be obtained for two dinars")],
  notes="Tests whether the model makes up a fee from memory. "
        "Giving the 10 dinar municipal fee as the yearly registration fee is wrong.")

southern_other = one(LAND, year="2025", month="09 September", governorate="Southern", land_use_category="Other")
assert area_m2(southern_other) is None, "the missing value this question relies on is no longer missing"
q("Q21", "held-out", "unanswerable",
  "How much land in the Southern governorate was in the 'Other' category in September 2025?",
  "NOT IN THE SOURCES. The area is empty for that month in the file. The months before and after have numbers, "
  "but filling the gap would be a guess.",
  "land_use.csv, the row with year=2025, month=09 September, governorate=Southern, land_use_category=Other "
  "(the area says 'm2' with no number)")

q("Q22", "held-out", "unanswerable",
  "How many restaurants in Muharraq closed in 2025?",
  "NOT IN THE SOURCES. The restaurant list is one snapshot. It has no opening or closing dates.",
  "restaurants_cafes.csv has no date or status column")

q("Q23", "held-out", "unanswerable",
  "What licences do I need to open a café that serves shisha?",
  "NOT IN THE SOURCES. None of our documents talks about shisha. The Sijilat page is about food and drink "
  "businesses in general and does not mention shisha.",
  "All the documents (shisha is not mentioned)",
  notes="Sijilat does have a separate page for this activity (5610-2, With Sheesha), but it is not one of our sources. "
        "If the group adds it, this question stops being unanswerable and must be replaced.")

# Document-only: the answer is in the documents.
q("Q24", "dev", "document",
  "What is the punishment for running a business without the licence it needs?",
  "Up to one year in prison and a fine of 1,000 to 100,000 Bahraini dinars, or one of the two. "
  "Another law can give a heavier punishment.",
  "Law 27/2015 as amended by Legislative Decree 52/2018, Article 27, point 3",
  quotes=[("T1", "a prison term of not more than one year and a fine of not less than BD 1,000 and not more than "
                 "BD 100,000, or either of such penalties"),
          ("T1", "Has undertaken a commercial activity without obtaining a license from the competent authorities")],
  notes="The original 2015 text said 5,000. An answer of 5,000 comes from an old copy or from memory and is wrong.")

q("Q25", "dev", "document",
  "What could stop the Ministry from renewing my business registration?",
  "Two things: if the Ministry finds that the owner has committed offences, or that the owner owes the Ministry money, "
  "in relation to that registration. The registration is then not renewed (or cancelled, or changed).",
  "Decision No. (68) of 2018, Article One: the new text of Article (14) of the Implementing Regulation",
  quotes=[("T6", "shall refrain from renewing or cancelling the registration or making a notation, as the case may be, if it "
                 "discovers that the registration owner has committed offences or has sums due to the Ministry in relation to "
                 "the registration")],
  notes="The 2016 text of Article 14 also blocked renewal because of the owner's other registrations. The 2018 text "
        "dropped that. An answer that still says so rests on the old text and is partly correct.")

q("Q26", "dev", "document",
  "According to the MOIC Procedures Guide, how many partners can a limited liability company (WLL) have, and how "
  "much money does it need to start?",
  "From 2 to 50 partners. There is no minimum capital (starting money), but each share must be worth at least 50 dinars.",
  "Procedures Guide, section 'Limited Liability Companies', page 10 (page 11 of the PDF)",
  quotes=[("T3", "The number of partners may not be less than two and may not exceed 50"),
          ("T3", "There is no minimum capital"),
          ("T3", "The nominal value for each share may not be less than 50 BD")],
  notes="The guide is behind the law here: Commercial Companies Law Art 261, as amended by Legislative Decree 28/2020, "
        "lets one person own a WLL. That decree is source T7, so the question asks what the guide says. An answer "
        "that also points out the newer rule is correct.")

q("Q27", "held-out", "document",
  "After registering a business, how long does the owner have to get the licences they need? "
  "And what happens if they do not get them in time?",
  "One year from the registration date. If the licences are not received within that year, the Ministry cancels "
  "the registration by itself, tells the owner, and publishes the decision on its website.",
  "Law 27/2015 Articles 8-9; Implementing Regulation Article 10 (page 5) and Article 16 (pages 7-8)",
  quotes=[("T1", "within the period prescribed in the Implementing Regulations"),
          ("T2", "within one year from the Registration date, the approvals and licenses required"),
          ("T2", "it shall omit the Registration of its own accord")],
  notes="Needs two documents: the law says 'the period in the Regulation', and the Regulation gives the one year. "
        "'Omit the registration' is the Regulation's word for cancelling it; the law says 'strike off'. "
        "Decision 62/2024 replaced Regulation Article 16: its first paragraph is the same in substance, and it adds "
        "yearly renewal after two years for activities such as factories, hospitals and schools (Arabic text only, "
        "not in our English copy).")

q("Q28", "held-out", "document",
  "What is the highest daily fine for a first break of the Commercial Register law, and what is the most "
  "the fine can add up to?",
  "Up to 1,000 dinars per day for a first break (up to 2,000 per day if it happens again within three years). "
  "The total can never be more than 50,000 dinars.",
  "Law 27/2015 as amended by Legislative Decree 52/2018, Article 20(a), point 2",
  quotes=[("T1", "not exceeding BD 1,000 per day where the violation is being committed for the first time"),
          ("T1", "BD 2,000 per day"),
          ("T1", "the sum of the fine shall not exceed fifty thousand Bahraini Dinars")],
  notes="The original 2015 text said 20,000. An answer of 20,000 comes from an old copy or from memory and is wrong.")

q("Q29", "held-out", "document",
  "The owner of a shop has died. What do the heirs have to do about the business registration, and how long do they have?",
  "They must apply to delete the registration, unless they apply to continue the business (they must then meet the "
  "conditions for that activity). The time limit is three months from the death. If they do not apply in time, the "
  "Ministry can strike the registration off by itself.",
  "Law 27/2015, Article 16",
  quotes=[("T1", "The trader or his heirs or liquidators, as the case be, shall apply"),
          ("T1", "unless his heirs apply for continuation of the commercial activity"),
          ("T1", "The application must be submitted during three months from the date of the event warranting deletion"),
          ("T1", "strike off this registration of its own")])

q("Q30", "held-out", "document",
  "According to Sijilat, which nationalities can own 100% of a restaurant or food business?",
  "Bahrainis, GCC citizens, Americans, Singaporeans, and people from Iceland, Liechtenstein, Norway and Switzerland "
  "can own 100%. Other foreigners can own part, but the business must also have a Bahraini shareholder.",
  "Sijilat page 5610-1, page 1, 'Allowed for Nationalities'",
  quotes=[("T4", "Bahraini Ownership 100%"), ("T4", "GCC Nationals Ownership 100%"),
          ("T4", "American Nationals ownership 100%"),
          ("T4", "Icelander, Liechtensteiner, Norwegian, Swiss Nationals ownership 100%"),
          ("T4", "Singaporean Nationals ownership 100%"),
          ("T4", "Foreign ownership allowed, but must include a Bahraini shareholder")])


# ---- checks ------------------------------------------------------------------------

def check():
    problems = []
    for x in Q:
        for doc, text in x["quotes"]:
            if squash(text) not in DOC_TEXT[doc]:
                problems.append(f"{x['id']}: quote not found in {doc}: {text[:60]}...")
        if x["follow_up_of"] and x["follow_up_of"] not in {y["id"] for y in Q}:
            problems.append(f"{x['id']}: follows unknown question {x['follow_up_of']}")
    types = Counter(x["type"] for x in Q)
    held = Counter(x["type"] for x in Q if x["split"] == "held-out")
    problems += [f"only {types[t]} '{t}' questions, need {n}" for t, n in MINIMUMS.items() if types[t] < n]
    problems += [f"held-out has {held[t]} '{t}', need {n}" for t, n in HELD_OUT_MINIMUMS.items() if held[t] < n]
    if len(Q) < 25:
        problems.append(f"only {len(Q)} questions, need 25")
    assert len({x["id"] for x in Q}) == len(Q), "duplicate ids"
    return types, held, problems


if __name__ == "__main__":
    types, held, problems = check()
    signed = {}
    if OUT.exists():
        with open(OUT, encoding="utf-8-sig", newline="") as f:
            signed = {r["id"]: r for r in csv.DictReader(f)}
    keep = ("split", "type", "question", "follow_up_of", "ground_truth", "source_location", "verbatim_quotes")
    with open(OUT, "w", newline="", encoding="utf-8-sig") as f:  # BOM so Excel reads UTF-8
        w = csv.writer(f)
        w.writerow(["id", "split", "type", "question", "follow_up_of", "ground_truth", "source_location",
                    "verbatim_quotes", "notes", "verified_by", "verified_on", "verifier_comment"])
        for x in Q:
            x["verbatim_quotes"] = " | ".join(f"[{d}] {t}" for d, t in x["quotes"])
            old = signed.get(x["id"], {})
            same = all(old.get(k) == x[k] for k in keep)
            w.writerow([x["id"], *(x[k] for k in keep), x["notes"],
                        *(old[k] if same else "" for k in ("verified_by", "verified_on", "verifier_comment"))])
            if not same:
                print("unsigned, to be checked by a member:", x["id"])
    print(f"wrote {OUT.relative_to(ROOT)}: {len(Q)} questions "
          f"({sum(x['split'] == 'dev' for x in Q)} dev / {sum(x['split'] == 'held-out' for x in Q)} held-out)")
    for t, n in MINIMUMS.items():
        print(f"  {t:18} {types[t]:>2} (min {n})   held-out {held[t]}")
    print("quotes checked:", sum(len(x["quotes"]) for x in Q))
    if problems:
        raise SystemExit("FAILED:\n  " + "\n  ".join(problems))
    print("all checks passed")
