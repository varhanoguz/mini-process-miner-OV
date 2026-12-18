"""Event log preparation and statistics, independent of the UI."""
import csv
from io import BytesIO, StringIO

import pandas as pd

CASE, ACT, TIME = "case_id", "activity", "timestamp"


def read_log(data, sheet=None):
    if sheet is not None:
        raw = pd.read_excel(BytesIO(data), sheet_name=sheet, engine="openpyxl",
                            dtype=object, keep_default_na=False)
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1254")
        sep = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;\t|").delimiter
        reader = csv.reader(StringIO(text), delimiter=sep, skipinitialspace=True, strict=True)
        header = next(reader)
        rows = []
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError(f"{reader.line_num}. satırdaki sütun sayısı hatalı.")
            rows.append(row)
        raw = pd.DataFrame(rows, columns=header)
    raw.columns = raw.columns.astype(str).str.strip()
    if raw.columns.has_duplicates or raw.empty:
        raise ValueError("Benzersiz sütun başlıkları ve veri satırları gerekli.")
    return raw


def prepare(raw, mapping, day_first=True):
    if len(set(mapping)) != 3:
        raise ValueError("Üç farklı sütun seçin.")
    extras = {f"dim{i}": col for i, col in enumerate(raw) if col not in mapping}
    frame = raw[list(mapping) + list(extras.values())].copy()
    frame.columns = [CASE, ACT, TIME, *extras]
    for col in [CASE, ACT, *extras]:
        frame[col] = frame[col].fillna("").astype(str).str.strip()
    dates = frame[TIME].astype(str).str.strip()
    iso = dates.str.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}")
    parsed = pd.to_datetime(dates, utc=True, errors="coerce", format="mixed", dayfirst=False)
    if day_first:
        parsed.loc[~iso] = pd.to_datetime(dates[~iso], utc=True, errors="coerce",
                                          format="mixed", dayfirst=True)
    # Excel serial dates in unformatted cells (1900 date system).
    serial = pd.to_numeric(dates, errors="coerce")
    mask = serial.between(10000, 100000)
    parsed.loc[mask] = pd.to_datetime(serial[mask], unit="D", origin="1899-12-30", utc=True)
    frame[TIME] = parsed
    valid = frame[CASE].ne("") & frame[ACT].ne("") & parsed.notna()
    return frame[valid].sort_values([CASE, TIME], kind="stable").reset_index(drop=True), extras


def filter_events(log, *, exclude_cases=(), exclude_events=(), include=(),
                  attributes=None, dates=None, minimum=1):
    removed = log.loc[log[ACT].isin(exclude_cases), CASE]
    keep = ~log[CASE].isin(removed) & ~log[ACT].isin(exclude_events)
    if include:
        keep &= log[ACT].isin(include)
    for col, values in (attributes or {}).items():
        if values:
            keep &= log[col].isin(values)
    if dates:
        keep &= log[TIME].dt.date.between(*dates)
    view = log[keep]
    return view[view.groupby(ACT)[CASE].transform("size") >= minimum]


def connections(log):
    following = log.groupby(CASE, sort=False)[[ACT, TIME]].shift(-1)
    pairs = log.assign(target=following[ACT], seconds=(following[TIME]-log[TIME]).dt.total_seconds())
    return (pairs.groupby([ACT, "target"], as_index=False)
            .agg(count=(CASE, "size"), cases=(CASE, "nunique"),
                 mean=("seconds", "mean"), median=("seconds", "median"), maximum=("seconds", "max"))
            .sort_values("count", ascending=False))


def cases(log):
    result = log.groupby(CASE).agg(start=(TIME, "min"), end=(TIME, "max"),
                                   events=(ACT, "size"), path=(ACT, tuple))
    result["seconds"] = (result.end-result.start).dt.total_seconds()
    return result


def grouped(log, dimension):
    # A case can contribute separately to each group. Measure its span within that group.
    spans = log.groupby([dimension, CASE])[TIME].agg(["size", "min", "max"])
    spans["elapsed"] = (spans["max"]-spans["min"]).dt.total_seconds()
    return (spans.groupby(level=0).agg(events=("size", "sum"), cases=("size", "size"),
                                       median=("elapsed", "median"))
            .sort_values("events", ascending=False))


def duration(seconds):
    for unit, scale in [("g", 86400), ("sa", 3600), ("dk", 60), ("sn", 1)]:
        if seconds >= scale or scale == 1:
            return f"{seconds / scale:.2f}".rstrip("0").rstrip(".") + " " + unit


def demo():
    rows = []
    for i in range(120):
        t = pd.Timestamp("2026-01-05 08:00") + pd.Timedelta(hours=3*i)
        steps = ["Talep", "Ön inceleme", "Etki analizi"]
        if i % 5 == 0:
            steps.extend(["Revizyon", "Etki analizi"])
        steps.extend(["Onay", "Yayın"] if i % 7 else ["Ret"])
        for j, step in enumerate(steps):
            t += pd.Timedelta(minutes=(i % 9 + 2) * (85 if step == "Onay" else 10+j))
            rows.append([f"CR-{1000+i}", step, t, ["Yapı", "Sistem", "Aviyonik"][i % 3],
                         "Acil" if i % 4 == 0 else "Normal"])
    return pd.DataFrame(rows, columns=[CASE, ACT, TIME, "Birim", "Öncelik"])
