# Databricks notebook source
# MAGIC %md
# MAGIC # Job market insights
# MAGIC Turns the public files of the US Department of Labor into one small summary file for the visa app.
# MAGIC
# MAGIC **How to use it:** choose **Run all** at the top. If the last line of step 1 says that files are missing,
# MAGIC download them with the links it shows, upload them to the folder it names, and choose **Run all** again.
# MAGIC
# MAGIC | Step | What it does | Where the result is |
# MAGIC |---|---|---|
# MAGIC | 1 | Finds the official Excel files | volume `job_market.files` |
# MAGIC | 2 | Copies the useful columns, unchanged | tables `raw_...` |
# MAGIC | 3 | Cleans: one row for each case, pay per year, two-letter states | table `cases` |
# MAGIC | 4 | Checks the quality and compares with the official totals | table `quality` |
# MAGIC | 5 | Writes the small summary for the app | `job_market_summary.json` |

# COMMAND ----------

# MAGIC %pip install --quiet python-calamine

# COMMAND ----------

# Settings: everything that changes with a new release of the official files is in this cell.
import json
import os
import re
import shutil
import urllib.request
from datetime import datetime, timezone

import pandas as pd
from pyspark.sql import DataFrame, functions as F
from pyspark.sql.window import Window

# The page that lists every official file. A new release comes out about every three months.
SOURCE_PAGE = "https://www.dol.gov/agencies/eta/foreign-labor/performance"
FISCAL_YEAR = 2026  # October 1, 2025 to September 30, 2026

# program -> the official files. PERM is one file for the year, the LCA files hold one quarter each.
FILES = {
    "perm": ["https://www.dol.gov/media/PERM_Disclosure_Data_FY2026_Q4.xlsx"],
    "lca": [f"https://www.dol.gov/media/LCA_Disclosure_Data_FY2026_Q{q}.xlsx" for q in (1, 2, 3, 4)],
}

# The totals that the Department of Labor publishes for the same year. Step 4 compares our numbers with them.
# Source: PERM and LCA Selected Statistics FY2026 Q4 on the page above.
OFFICIAL = {"perm": {"decided": 171079, "certified": 159277}, "lca": {"decided": 553859, "certified": 517856}}

# Our name -> the column in the official file. Names, phone numbers and emails of people are left out on purpose.
COLUMNS = {
    "perm": {
        "case_number": "CASE_NUMBER", "status": "CASE_STATUS", "decision_date": "DECISION_DATE",
        "employer": "EMP_BUSINESS_NAME", "job_title": "JOB_TITLE", "soc_code": "PWD_SOC_CODE", "soc_title": "PWD_SOC_TITLE",
        "city": "PRIMARY_WORKSITE_CITY", "state": "PRIMARY_WORKSITE_STATE",
        "pay_from": "JOB_OPP_WAGE_FROM", "pay_to": "JOB_OPP_WAGE_TO", "pay_unit": "JOB_OPP_WAGE_PER",
    },
    "lca": {
        "case_number": "CASE_NUMBER", "status": "CASE_STATUS", "decision_date": "DECISION_DATE",
        "employer": "EMPLOYER_NAME", "job_title": "JOB_TITLE", "soc_code": "SOC_CODE", "soc_title": "SOC_TITLE",
        "city": "WORKSITE_CITY", "state": "WORKSITE_STATE",
        "pay_from": "WAGE_RATE_OF_PAY_FROM", "pay_to": "WAGE_RATE_OF_PAY_TO", "pay_unit": "WAGE_UNIT_OF_PAY",
        "visa_class": "VISA_CLASS", "positions": "TOTAL_WORKER_POSITIONS",
    },
}

# How many of each pay unit are in one year of full-time work.
PER_YEAR = {"hour": 2080, "week": 52, "bi-weekly": 26, "month": 12, "year": 1}
# Yearly pay outside this range is almost always a typing mistake, such as a yearly amount marked as hourly. Our own limits.
LOWEST_PAY, HIGHEST_PAY = 15_000, 1_500_000
# A typical pay is only shown for at least this many cases, because fewer would say little. Our own limit.
FEWEST_CASES = 10
# How many entries the summary keeps, so that it stays small.
OCCUPATIONS, EMPLOYERS, TOP = 300, 50, 5

# Where everything is kept. The environment variable is only used by the tests on a computer.
ON_DATABRICKS = "DATABRICKS_RUNTIME_VERSION" in os.environ
CATALOG = spark.catalog.currentCatalog()
SCHEMA = f"{CATALOG}.job_market"
FOLDER = os.environ.get("JOB_MARKET_FOLDER", f"/Volumes/{CATALOG}/job_market/files")

# COMMAND ----------

# Step 1: make the folder, then find or download the official files.
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
if ON_DATABRICKS:
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {SCHEMA}.files")


def path_of(url: str) -> str:
    """The place of one official file in our folder."""
    return f"{FOLDER}/{url.rsplit('/', 1)[-1]}"


def table_of(url: str) -> str:
    """The raw table that belongs to one official file."""
    return f"{SCHEMA}.raw_{url.rsplit('/', 1)[-1].removesuffix('.xlsx').lower()}"


def download(url: str) -> bool:
    """Try to fetch one file. The free edition reaches only some websites, so a refusal is normal."""
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "job-market-notebook/1.0"})
        # Write to a temporary place first, so an interrupted download never looks like a finished file.
        with urllib.request.urlopen(request, timeout=30) as answer, open("/tmp/download.xlsx", "wb") as target:
            shutil.copyfileobj(answer, target)
        shutil.copyfile("/tmp/download.xlsx", path_of(url))
        return True
    except OSError as error:
        print(f"Could not download it from here ({type(error).__name__}).")
        return False


wanted = [url for urls in FILES.values() for url in urls]
# A file is done when its raw table exists, even if the Excel file was deleted afterwards.
missing = [u for u in wanted if not os.path.exists(path_of(u)) and not spark.catalog.tableExists(table_of(u))]
# When the first download is refused, the others would be refused too.
while missing and download(missing[0]):
    missing.pop(0)
if missing:
    links = "\n".join(f"  {u}" for u in missing)
    raise RuntimeError(f"FILES MISSING. Download these in your browser:\n{links}\nThen upload them to {FOLDER} and choose Run all again.")
print("All official files are here.")

# COMMAND ----------

# Step 2: copy the useful columns into raw tables, one for each file and without any change.
def read_file(path: str, names: dict[str, str]) -> pd.DataFrame:
    """Read only the columns we need, all as text, so that nothing is guessed or changed."""
    with pd.ExcelFile(path, engine="calamine") as book:
        # Header names are compared without spaces and capitals, because these differ between releases.
        header = {re.sub(r"\W", "", str(c)).upper(): i for i, c in enumerate(book.parse(nrows=0).columns)}
        absent = [c for c in names.values() if c not in header]
        if absent:
            raise ValueError(f"{path} has no column {absent}. The layout changed, so update COLUMNS.")
        order = {header[c]: ours for ours, c in names.items()}
        rows = book.parse(usecols=sorted(order), dtype=object)
    rows.columns = [order[i] for i in sorted(order)]
    # Empty cells become real gaps, everything else becomes text.
    return rows.astype(object).where(rows.notna(), None).map(lambda v: None if v is None else str(v).strip())


for program, urls in FILES.items():
    for url in urls:
        # A second run skips the files that are already in a table.
        if spark.catalog.tableExists(table_of(url)):
            print(f"{table_of(url)}: already there")
            continue
        rows = read_file(path_of(url), COLUMNS[program])
        schema = ", ".join(f"{c} string" for c in rows.columns)
        spark.createDataFrame(rows, schema=schema).write.saveAsTable(table_of(url))
        print(f"{table_of(url)}: {len(rows):,} rows")

# COMMAND ----------

# Step 3: clean the raw rows and put both programs into one table.
STATES = dict(pair.split(":") for pair in (
    "ALABAMA:AL,ALASKA:AK,ARIZONA:AZ,ARKANSAS:AR,CALIFORNIA:CA,COLORADO:CO,CONNECTICUT:CT,DELAWARE:DE,DISTRICT OF COLUMBIA:DC,"
    "FLORIDA:FL,GEORGIA:GA,HAWAII:HI,IDAHO:ID,ILLINOIS:IL,INDIANA:IN,IOWA:IA,KANSAS:KS,KENTUCKY:KY,LOUISIANA:LA,MAINE:ME,"
    "MARYLAND:MD,MASSACHUSETTS:MA,MICHIGAN:MI,MINNESOTA:MN,MISSISSIPPI:MS,MISSOURI:MO,MONTANA:MT,NEBRASKA:NE,NEVADA:NV,"
    "NEW HAMPSHIRE:NH,NEW JERSEY:NJ,NEW MEXICO:NM,NEW YORK:NY,NORTH CAROLINA:NC,NORTH DAKOTA:ND,OHIO:OH,OKLAHOMA:OK,OREGON:OR,"
    "PENNSYLVANIA:PA,RHODE ISLAND:RI,SOUTH CAROLINA:SC,SOUTH DAKOTA:SD,TENNESSEE:TN,TEXAS:TX,UTAH:UT,VERMONT:VT,VIRGINIA:VA,"
    "WASHINGTON:WA,WEST VIRGINIA:WV,WISCONSIN:WI,WYOMING:WY,PUERTO RICO:PR,GUAM:GU,VIRGIN ISLANDS:VI,AMERICAN SAMOA:AS,"
    "NORTHERN MARIANA ISLANDS:MP").split(","))


def lookup(column, words: dict):
    """Translate a column with a small dictionary. Unknown words become empty."""
    return F.element_at(F.create_map(*[F.lit(x) for pair in words.items() for x in pair]), column)


def as_number(name: str):
    """Text such as "$120,000.00" as a number, or empty when it is not one."""
    return F.expr(f"try_cast(regexp_replace({name}, '[$, ]', '') as double)")


def as_date(name: str):
    """Dates come as 2026-01-31, as 1/31/2026 or as the day number that Excel uses."""
    # The first pattern needs both dashes, because Spark would read the day number 46053 as the year 46053.
    return F.coalesce(F.expr(f"try_cast(regexp_extract({name}, '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}', 0) as date)"),
                      F.expr(f"try_cast(try_to_timestamp({name}, 'M/d/yyyy') as date)"),
                      F.expr(f"date_add(date'1899-12-30', try_cast(try_cast({name} as double) as int))"))


def clean(raw: DataFrame, program: str) -> DataFrame:
    """One tidy row for each case of one program."""
    for extra in ("visa_class", "positions"):
        if extra not in raw.columns:
            raw = raw.withColumn(extra, F.lit(None).cast("string"))
    unit = lookup(F.lower(F.trim("pay_unit")), PER_YEAR)
    state = F.upper(F.trim("state"))
    status = F.lower(F.trim("status"))
    rows = raw.select(
        F.lit(program).alias("program"), F.trim("case_number").alias("case_number"),
        # A certificate that ran out later was still certified. One that the employer took back counts as withdrawn.
        F.when(status.isin("certified", "certified-expired"), "certified").when(status == "denied", "denied")
         .when(status.contains("withdrawn"), "withdrawn").alias("status"),
        as_date("decision_date").alias("decision_date"),
        F.trim("employer").alias("employer"),
        # The same company is written in many ways, so compare it without punctuation, capitals and the legal form.
        F.trim(F.regexp_replace(F.regexp_replace(F.upper("employer"), r"[^A-Z0-9& ]", " "),
                                r"\b(INC|LLC|LLP|LP|CORP|CORPORATION|INCORPORATED|LTD|LIMITED|CO|COMPANY)\b|\s+", " ")).alias("employer_key"),
        F.trim("job_title").alias("job_title"),
        # "15-1252.00" and "15-1252" are the same occupation.
        F.regexp_extract("soc_code", r"(\d{2}-\d{4})", 1).alias("soc_code"), F.trim("soc_title").alias("soc_title"),
        F.initcap(F.trim("city")).alias("city"),
        F.when(state.isin(list(STATES.values())), state).otherwise(lookup(state, STATES)).alias("state"),
        # A PERM case is always for one job. An H-1B application can be for several.
        F.coalesce(F.expr("try_cast(try_cast(positions as double) as int)"), F.lit(1)).alias("positions"),
        F.coalesce(F.trim("visa_class"), F.lit("PERM")).alias("visa_class"),
        (as_number("pay_from") * unit).alias("pay_from"), (as_number("pay_to") * unit).alias("pay_to"))
    rows = rows.withColumn("employer_key", F.trim(F.regexp_replace("employer_key", r"\s+", " ")))
    # The offered pay is the lower end of the range, because that is what the employer promised at least.
    rows = rows.withColumn("pay", F.when(F.col("pay_from").between(LOWEST_PAY, HIGHEST_PAY), F.col("pay_from")))
    # The fiscal year starts in October.
    return rows.withColumn("fiscal_year", F.year(F.add_months("decision_date", 3)))


def newest(rows: DataFrame) -> DataFrame:
    """A case can be in two files. Keep its last decision only."""
    order = Window.partitionBy("program", "case_number").orderBy(F.col("decision_date").desc_nulls_last(), F.col("status"))
    return rows.withColumn("place", F.row_number().over(order)).where("place = 1").drop("place")


parts = [clean(spark.table(table_of(url)), program) for program, urls in FILES.items() for url in urls]
everything = parts[0]
for part in parts[1:]:
    everything = everything.unionByName(part)
newest(everything).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{SCHEMA}.cases")
cases = spark.table(f"{SCHEMA}.cases")
print(f"{cases.count():,} cases")

# COMMAND ----------

# Step 4: check the quality before anything goes to the app.
def check(program: str) -> list[dict]:
    """Each check has a value, a limit and a result: passed, look (a person should look) or failed."""
    mine = cases.where(F.col("program") == program)
    raw_rows = sum(spark.table(table_of(u)).count() for u in FILES[program])
    # One pass over the table answers every question.
    n = mine.agg(F.count("*").alias("rows"), F.count("status").alias("status"), F.count("decision_date").alias("dated"),
                 F.sum(F.when(F.col("fiscal_year") == FISCAL_YEAR, 1).otherwise(0)).alias("in_year"),
                 F.sum(F.when(F.col("soc_code") != "", 1).otherwise(0)).alias("soc"), F.count("state").alias("state"),
                 F.count("pay").alias("pay"), F.sum(F.when(F.col("status") == "certified", 1).otherwise(0)).alias("certified"),
                 ).first().asDict()
    total = max(n["rows"], 1)
    lines = [("repeated_rows", (raw_rows - n["rows"]) / max(raw_rows, 1), 0.05, 0.50)]
    # The share of rows with a gap.
    lines += [(f"no_{name}", 1 - n[key] / total, 0.02, 0.10) for name, key in
              (("status", "status"), ("date", "dated"), ("occupation", "soc"), ("usable_pay", "pay"))]
    # Some jobs move between states ("roving"), so more gaps are normal here.
    lines.append(("no_state", 1 - n["state"] / total, 0.08, 0.20))
    lines.append(("other_year", 1 - n["in_year"] / total, 0.02, 0.10))
    # How far our totals are from the published ones.
    for name, ours in (("decided", n["rows"]), ("certified", n["certified"])):
        lines.append((f"{name}_against_official", abs(ours / OFFICIAL[program][name] - 1), 0.03, 0.10))
    return [{"program": program, "check": name, "value": round(float(value), 4), "limit": look,
             "result": "passed" if value <= look else "look" if value <= stop else "failed"} for name, value, look, stop in lines]


quality = [line for program in FILES for line in check(program)]
spark.createDataFrame(pd.DataFrame(quality)).write.mode("overwrite").saveAsTable(f"{SCHEMA}.quality")
for line in quality:
    print(f"{line['result']:<7} {line['program']:<5} {line['check']:<27} {line['value']:.2%} (limit {line['limit']:.0%})")
if any(line["result"] == "failed" for line in quality):
    raise RuntimeError("STOPPED: a quality check failed, so no summary was written. Send Claude the lines above.")

# COMMAND ----------

# Step 5: count everything once in Databricks and write the small summary for the app.
def numbers() -> list:
    """The same four numbers for every group: cases, jobs, and the lower, middle and upper pay."""
    paid = F.count("pay")
    pay = [F.when(paid >= FEWEST_CASES, F.round(F.percentile_approx("pay", q, 10000), -2)).cast("int").alias(name)
           for name, q in (("pay_low", 0.25), ("pay_middle", 0.5), ("pay_high", 0.75))]
    return [F.count("*").alias("cases"), F.sum("positions").cast("long").alias("jobs"), *pay]


def rows_of(table: DataFrame) -> list[dict]:
    return [row.asDict() for row in table.collect()]


def top_in(rows: DataFrame, key: str, name: str) -> dict:
    """The largest names inside each occupation, such as its five biggest employers."""
    counted = rows.where(F.col(key).isNotNull() & (F.col(key) != "")).groupBy("soc_code", key).agg(F.mode(name).alias("name"), *numbers())
    place = F.row_number().over(Window.partitionBy("soc_code").orderBy(F.col("cases").desc(), F.col(key)))
    found = {}
    for row in rows_of(counted.withColumn("place", place).where(F.col("place") <= TOP).orderBy("soc_code", "place")):
        found.setdefault(row["soc_code"], []).append({"name": row["name"], "cases": row["cases"], "pay_middle": row["pay_middle"]})
    return found


def summary_of(program: str) -> dict:
    """Everything the app shows about one program."""
    mine = cases.where((F.col("program") == program) & (F.col("fiscal_year") == FISCAL_YEAR))
    certified = mine.where("status = 'certified'")
    known = certified.where("soc_code != ''")
    occupations = rows_of(known.groupBy("soc_code").agg(F.mode("soc_title").alias("title"), *numbers())
                          .orderBy(F.col("cases").desc(), "soc_code").limit(OCCUPATIONS))
    # The two lists inside each occupation are only needed for the occupations that stay.
    kept = known.where(F.col("soc_code").isin([o["soc_code"] for o in occupations]))
    employers, states = top_in(kept, "employer_key", "employer"), top_in(kept, "state", "state")
    for line in occupations:
        line["employers"], line["states"] = employers.get(line["soc_code"], []), states.get(line["soc_code"], [])
    return {
        "decisions": {row["status"]: row["count"] for row in rows_of(mine.where("status is not null").groupBy("status").count())},
        "all": rows_of(certified.agg(*numbers()))[0],
        "occupations": occupations,
        "states": rows_of(certified.where("state is not null").groupBy(F.col("state").alias("name")).agg(*numbers()).orderBy(F.col("cases").desc(), "name")),
        "employers": rows_of(certified.where("employer_key != ''").groupBy("employer_key").agg(F.mode("employer").alias("name"), *numbers())
                             .orderBy(F.col("cases").desc(), "employer_key").limit(EMPLOYERS).drop("employer_key")),
    }


# "version" lets the app refuse a file that it does not understand.
summary = {"version": 1, "made_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "fiscal_year": FISCAL_YEAR, "source": SOURCE_PAGE,
           "files": [u.rsplit("/", 1)[-1] for u in wanted], "quality": quality, "programs": {p: summary_of(p) for p in FILES}}
target = f"{FOLDER}/job_market_summary.json"
with open(target, "w", encoding="utf-8") as out:
    json.dump(summary, out, ensure_ascii=False, separators=(",", ":"))

print(f"DONE. The summary is in {target} ({os.path.getsize(target) / 1024:,.0f} KB). Download it and give it to Claude.")

# COMMAND ----------

# A first look at the result: the ten occupations with the most certified green card jobs.
ten = [{k: o[k] for k in ("title", "cases", "pay_low", "pay_middle", "pay_high")} for o in summary["programs"]["perm"]["occupations"][:10]]
print(pd.DataFrame(ten).to_string(index=False))
