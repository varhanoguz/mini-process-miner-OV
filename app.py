import base64
from io import BytesIO
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from graphs import discover, observed
from mining import (ACT, CASE, TIME, cases, connections, demo, duration, filter_events,
                    grouped, prepare, read_log)

st.set_page_config(page_title="OV · Process Studio", layout="wide")
st.markdown("""
<style>
.block-container{padding-top:3.6rem;max-width:1600px}
[data-testid="stMetric"]{padding:14px 18px;background:#f4f8fc;border:1px solid #e3ecf3;border-radius:14px}
[data-testid="stMetricValue"]{font-weight:650;letter-spacing:-.04em}
[data-testid="stSidebar"] .block-container{padding-top:2rem}
.brand{display:flex;align-items:center;gap:12px;font-size:22px;font-weight:700;letter-spacing:-.6px}
.logo{background:#103553;color:white;border-radius:12px;padding:9px 10px;font-size:18px}
.logo b{color:#57e4c0}
.eyebrow{color:#00796d;font-size:11px;letter-spacing:2px;font-weight:bold}
</style>
<div class="brand"><span class="logo">O<b>V</b></span><div>
<div class="eyebrow">PROCESS MINING</div>Süreç stüdyosu</div></div>
""", unsafe_allow_html=True)


def pick_column(title, aliases, fallback):
    options = raw.columns.tolist()
    idx = next((i for i, name in enumerate(options) if name.lower().strip() in aliases), fallback)
    return st.selectbox(title, options, index=idx)


def csv_data(frame):
    safe = frame.copy()
    for name in safe.select_dtypes(include="object"):
        safe[name] = safe[name].map(protect)
    return safe.rename(columns=protect).to_csv(index=False).encode("utf-8-sig")


def protect(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def table(frame):
    st.dataframe(frame, hide_index=True, use_container_width=True)


with st.sidebar:
    st.subheader("Veri kaynağı")
    upload = st.file_uploader("Olay kaydı yükle", type=["csv", "xlsx"])
    if upload is None:
        raw = demo()
        st.caption("Örnek veri · Mühendislik değişiklik talepleri")
        st.download_button("Örnek CSV indir", csv_data(raw), "ornek.csv", "text/csv")
    else:
        try:
            data = upload.getvalue()
            sheet = None
            if upload.name.lower().endswith(".xlsx"):
                with pd.ExcelFile(BytesIO(data), engine="openpyxl") as book:
                    sheet = st.selectbox("Excel sayfası", book.sheet_names)
            raw = read_log(data, sheet)
        except Exception as exc:
            st.error(f"Dosya okunamadı. Başlıkları, ayırıcıyı ve dosya biçimini kontrol edin. {exc}")
            st.stop()
    if len(raw.columns) < 3:
        st.error("Vaka, aktivite ve zaman için en az üç sütun gerekli.")
        st.stop()
    with st.expander("Sütun eşleştirme", expanded=upload is not None):
        mapping = [
            pick_column("Vaka kimliği", [CASE, "case id", "case:concept:name", "vaka", "case"], 0),
            pick_column("Aktivite", [ACT, "concept:name", "aktivite", "event"], 1),
            pick_column("Zaman damgası", [TIME, "time:timestamp", "tarih", "date", "time"], 2),
        ]
        day_first = st.checkbox("Belirsiz tarihlerde önce gün", True)
        st.caption("ISO tarihleri yıl-ay-gün olarak okunur. Saat dilimi UTC.")
    try:
        log, extras = prepare(raw, mapping, day_first)
    except ValueError as exc:
        st.error(str(exc))
        st.stop()
    if len(raw) != len(log):
        st.warning(f"{len(raw)-len(log)} satır eksik alan veya geçersiz tarih nedeniyle atlandı.")
    if log.empty:
        st.error("Geçerli olay bulunamadı. Sütun eşleştirmesini kontrol edin.")
        st.stop()
    st.divider()
    st.subheader("Filtreler")
    activities = sorted(log[ACT].unique())
    exclude_cases = st.multiselect("Bu aktiviteleri içeren vakaları çıkar", activities)
    ids = st.multiselect("Vaka kimliği seç", sorted(log[CASE].unique()))
    include = st.multiselect("Gösterilecek aktiviteler", activities)
    exclude = st.multiselect("Yalnızca bu olayları çıkar", activities)
    bounds = (log[TIME].min().date(), log[TIME].max().date())
    dates = st.date_input("Olay tarihleri", bounds, min_value=bounds[0], max_value=bounds[1])
    attrs = {CASE: ids}
    for col in st.multiselect("Ek alan filtreleri", list(extras), format_func=extras.get):
        attrs[col] = st.multiselect(extras[col], sorted(log[col].unique()), key="filter_"+col,
                                    format_func=lambda v: v or "(Boş)")
    minimum = st.number_input("En az aktivite tekrarı", min_value=1, value=1)
    st.caption("Boş seçim tüm değerleri kapsar. Olay filtreleri sonrasında geçişler yeniden hesaplanır.")

view = filter_events(log, exclude_cases=exclude_cases, exclude_events=exclude, include=include,
                     attributes=attrs, dates=dates if len(dates)==2 else None, minimum=minimum)
if view.empty:
    st.warning("Filtrelerle eşleşen olay yok. Soldaki seçimleri genişletin.")
    st.stop()

summary = cases(view)
paths = summary.path.value_counts()
with st.sidebar:
    variant_ids = st.multiselect("Süreç varyantı", list(range(len(paths))),
        format_func=lambda i: f"{paths.iloc[i]} vaka · {' → '.join(paths.index[i])}")
if variant_ids:
    summary = summary[summary.path.isin([paths.index[i] for i in variant_ids])]
    view = view[view[CASE].isin(summary.index)]
edges = connections(view)
st.caption(f"{len(log):,} geçerli olayın %{len(view)/len(log):.1f} kadarı gösteriliyor · "
           f"{view[TIME].min():%d.%m.%Y} – {view[TIME].max():%d.%m.%Y} UTC")
for col, (title, value) in zip(st.columns(5), [
    ("Vaka", len(summary)), ("Olay", len(view)), ("Aktivite", view[ACT].nunique()),
    ("Varyant", summary.path.nunique()), ("Medyan vaka süresi", duration(summary.seconds.median()))
]):
    col.metric(title, value)

if edges.empty:
    st.info("Vaka başına tek olay var. Geçişleri görmek için ortak bir vaka kimliği seçin veya filtreleri genişletin.")

maps, groups, variants, details = st.tabs(["Süreç haritası", "Gruplar", "Varyantlar", "Olay kayıtları"])
with maps:
    mode = st.radio("Görünüm", ["DFG", "Petri Net", "Frequency", "Performance", "BPMN", "Process Tree"],
                    horizontal=True, label_visibility="collapsed")
    direct = mode in ("DFG", "Frequency", "Performance")
    left, middle, right = st.columns([2, 2, 1])
    direction = "TB" if left.checkbox("Dikey yerleşim") else "LR"
    threshold, metric = 1, "mean"
    if direct:
        threshold = middle.number_input("En az geçiş sayısı", min_value=1, value=1)
        if mode == "Performance":
            metric = left.selectbox("Geçiş süresi", ["mean", "median", "maximum"],
                format_func={"mean":"Ortalama", "median":"Medyan", "maximum":"Maksimum"}.get)
    visible = edges[edges["count"] >= threshold]
    captions = {
        "DFG": "Oklar doğrudan ardışık olayları, sayılar geçiş adetlerini gösterir.",
        "Frequency": "Kutular olay sayısını, ok kalınlığı geçiş sıklığını gösterir.",
        "Performance": "Kalın turuncu oklar daha uzun geçişleri gösterir. Süre, ardışık zaman damgalarının farkıdır.",
        "Petri Net": "Daireler yerleri, kutular geçişleri, koyu çubuklar sessiz geçişleri gösterir.",
        "BPMN": "× alternatif akışları, + paralel akışları gösterir.",
        "Process Tree": "→ sıra, × seçim, + paralellik, * döngü anlamına gelir.",
    }
    st.caption(captions[mode] + (" Kesikli çizgiler başlangıç ve bitiştir." if direct else
                                " Inductive Miner ile keşfedilen model."))
    if direct and len(visible) < len(edges):
        st.caption(f"{len(edges)-len(visible)} geçiş türü yalnızca haritada gizlendi.")
    try:
        graph = (observed(view, visible, mode, metric, direction) if direct
                 else discover(view, mode, direction))
        svg = graph.pipe(format="svg")
        right.download_button("SVG indir", svg, f"{mode}.svg", "image/svg+xml")
        template = Path(__file__).with_name("viewer.html").read_text(encoding="utf8")
        components.html(template.replace("GRAPH_DATA", base64.b64encode(svg).decode()), height=444)
    except Exception as exc:
        st.error(f"Harita çizilemedi. Graphviz (dot) ve PM4Py kurulumunu kontrol edin. {exc}")
    if not edges.empty:
        st.markdown("#### Geçişler")
        data = edges.copy()
        for field in ("mean", "median", "maximum"):
            data[field] = data[field].map(duration)
        table(data.rename(columns={ACT:"Kaynak", "target":"Hedef", "count":"Geçiş", "cases":"Vaka",
                                   "mean":"Ortalama", "median":"Medyan", "maximum":"En uzun"}))
        st.download_button("Geçişleri indir · saniye", csv_data(edges), "gecisler.csv", "text/csv")

with groups:
    dimensions = {ACT:"Aktivite", CASE:"Vaka", **extras}
    field = st.selectbox("Gruplama alanı", list(dimensions), format_func=dimensions.get)
    stats = grouped(view, field).reset_index()
    st.caption("Vaka süresi her grup içinde ilk ve son olay arasındadır. Bir vaka birden fazla grupta sayılabilir.")
    st.bar_chart(stats.head(20).set_index(field)[["events"]], color="#008579")
    stats["median"] = stats["median"].map(duration)
    table(stats.rename(columns={field:"Grup", "events":"Olay", "cases":"Vaka", "median":"Medyan süre"}))

with variants:
    st.caption("Varyant seçerek tüm görünümleri daraltmak için soldaki Süreç varyantı filtresini kullanın.")
    stats = summary.groupby("path").agg(n=("events","size"), med=("seconds","median")).sort_values("n", ascending=False)
    table(pd.DataFrame({"Aktivite sırası":[" → ".join(p) for p in stats.index], "Vaka":stats.n.values,
                        "Pay (%)":(100*stats.n.values/len(summary)).round(1), "Medyan süre":stats.med.map(duration).values}))

with details:
    events = view.rename(columns={**dict(zip([CASE, ACT, TIME], mapping)), **extras})
    st.download_button("Filtreli CSV indir", csv_data(events), "olaylar.csv", "text/csv")
    table(events)

st.caption("OV Process Studio · Orijinal Mini Process Miner: Dennis Arrindell · PM4Py · Graphviz")
