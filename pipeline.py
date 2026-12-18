import os, json, sqlite3, zipfile
from pathlib import Path
import pandas as pd
import numpy as np

root = Path(os.getenv("DATA_DIR", "."))
db = sqlite3.connect("work.sqlite")


def save(df, name):
    df.to_sql(name, db, index=False, if_exists="replace", chunksize=5000)


def sql(query):
    return pd.read_sql_query(query, db)


def publish(frame):
    assert len(frame) and not frame.isna().any().any()
    save(frame, "report")
    Path("report.tmp").write_text(frame.to_json(orient="records", double_precision=3))
    Path("report.tmp").replace("report.json")
    print(frame.shape, frame.head(2))


with zipfile.ZipFile(root / "retail.zip") as z:
    sheets = pd.read_excel(
        __import__("io").BytesIO(z.read(z.namelist()[0])),
        sheet_name=None,
        engine="calamine",
    )
raw = pd.concat(sheets.values(), ignore_index=True)
raw["month"] = raw.InvoiceDate.dt.strftime("%Y-%m")

save(raw, "bronze")
# Both sheets overlap in December. Prefer the later extract for shared dates.
a, b = sheets.values()
clean = pd.concat([a[a.InvoiceDate < b.InvoiceDate.min()], b]).copy()
clean["market"] = clean.Country.where(
    clean.Country.isin(["United Kingdom", "Germany", "France", "EIRE"]), "Other"
)
clean["month"] = clean.InvoiceDate.dt.strftime("%Y-%m")
clean["pence"] = (clean.Quantity * clean.Price * 100).round().astype(int)
save(clean, "silver")
publish(sql("""select market,month,count(distinct Invoice) invoices,
 sum(Quantity) units, sum(max(pence,0))/100.0 gross,
 -sum(min(pence,0))/100.0 credits,sum(pence)/100.0 net
 from silver group by market,month order by market,month"""))
