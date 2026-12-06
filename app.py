# =====================================================
# Sahulat Analytics App  -  FINAL VERSION
# Pages: Home, Bookings, Customers, Payments, Data Cleaning Report,
#        Charts & Insights, Download Center, About
# Run with:  streamlit run app.py
# =====================================================
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

# The CSV files must be in the same folder as this app.py file
FOLDER = Path(__file__).parent

# ---------- Theme file (navy / teal / white) ----------
# Streamlit reads colours from .streamlit/config.toml. If the file does not exist,
# the app creates it. Stop the app and run it again once to see the colours.
THEME_TEXT = """[theme]
primaryColor = "#0E9F9A"
backgroundColor = "#FFFFFF"
secondaryBackgroundColor = "#EEF4F8"
textColor = "#0B2545"

[theme.sidebar]
backgroundColor = "#0B2545"
secondaryBackgroundColor = "#13315C"
textColor = "#FFFFFF"
primaryColor = "#2DD4BF"
"""
try:
    theme_file = FOLDER / ".streamlit" / "config.toml"
    if not theme_file.exists():
        theme_file.parent.mkdir(exist_ok=True)
        theme_file.write_text(THEME_TEXT)
except Exception:
    pass  # If the folder is read-only the app still works with default colours

st.set_page_config(page_title="Sahulat Analytics", page_icon="🛠️", layout="wide")

NAVY = "#0B2545"
TEAL = "#0E9F9A"

# Small bit of styling for KPI cards and buttons
st.markdown(
    """<style>
    .kpi {background:#FFFFFF; border:1px solid #DCE6EE; border-left:6px solid #0E9F9A;
          border-radius:12px; padding:14px 16px; margin-bottom:14px;
          box-shadow:0 2px 6px rgba(11,37,69,0.08);}
    .kpi-label {color:#4A6078; font-size:0.85rem; font-weight:600;}
    .kpi-value {color:#0B2545; font-size:1.4rem; font-weight:800; line-height:1.4; white-space:nowrap;}
    .kpi-note {color:#6B7F93; font-size:0.78rem;}
    .stButton button, .stDownloadButton button {background:#0E9F9A; color:white; border:none; border-radius:8px;}
    .stButton button:hover, .stDownloadButton button:hover {background:#0B7F7B; color:white;}
    </style>""",
    unsafe_allow_html=True,
)

# The real columns each file must contain (taken from your CSV files)
FILES = {
    "Bookings": {
        "file": "bookings_clean.csv",
        "columns": ["booking_id", "customer_id", "provider_id", "service_id", "area",
                    "booked_at", "scheduled_for", "status", "quoted_price_pkr", "channel"],
    },
    "Customers": {
        "file": "customers_clean.csv",
        "columns": ["customer_id", "full_name", "gender", "email", "phone", "area",
                    "city", "signup_date", "preferred_language"],
    },
    "Payments": {
        "file": "payments_clean.csv",
        "columns": ["payment_id", "booking_id", "method", "amount_pkr", "paid_at",
                    "is_flagged_fraud"],
    },
}

MAX_PRICE = 1_000_000  # prices at or above this (or 0 or below) are flagged as "Check price"


# ---------- 1. Load one CSV safely ----------
def load_csv(name):
    """Returns (data, error_message). If something is wrong, data is None
    and error_message explains the problem in plain English."""
    info = FILES[name]
    path = FOLDER / info["file"]

    if not path.exists():
        return None, (f"The file **{info['file']}** was not found. "
                      f"Please place it in the same folder as app.py and refresh the page.")
    try:
        data = pd.read_csv(path)
    except pd.errors.EmptyDataError:
        return None, f"The file **{info['file']}** is empty."
    except Exception:
        return None, f"The file **{info['file']}** could not be read. Please check that it is a valid CSV file."

    missing = [col for col in info["columns"] if col not in data.columns]
    if missing:
        return None, f"The file **{info['file']}** is missing these columns: {', '.join(missing)}."
    if data.empty:
        return None, f"The file **{info['file']}** has no rows."
    return data, None


# ---------- 2. Data quality checks (run on the ORIGINAL data) ----------
STATUS_MAP = {"completed": "Completed", "pending": "Pending", "in progress": "In Progress",
              "cancelled": "Cancelled", "no-show": "No-show"}


def quality_checks(bookings, customers, payments):
    """Builds a list of real problems found in the data. Nothing is invented:
    every number below is counted from your files."""
    rows = []

    def add(dataset, check, count, action):
        rows.append({"Dataset": dataset, "Check": check, "Records affected": int(count), "What the app does": action})

    if bookings is not None:
        status_fix = (bookings["status"] != bookings["status"].str.strip().str.lower().map(STATUS_MAP)).sum()
        add("Bookings", "Status written in mixed capitalisation (e.g. 'completed' vs 'Completed')",
            status_fix, "Standardised to one spelling")
        add("Bookings", "Quoted price is zero or negative",
            (bookings["quoted_price_pkr"] <= 0).sum(), "Kept, but flagged. Excluded from average price")
        add("Bookings", "Quoted price is 1,000,000 PKR or more (looks like an error)",
            (bookings["quoted_price_pkr"] >= MAX_PRICE).sum(), "Kept, but flagged. Excluded from average price")
        if customers is not None:
            add("Bookings", "Booking's customer_id is not found in the Customers file",
                (~bookings["customer_id"].isin(customers["customer_id"])).sum(), "Kept. Customer name shows as 'Unknown'")

    if customers is not None:
        add("Customers", "Duplicate customer rows (exact copies)",
            customers.duplicated().sum(), "Extra copy removed")
        add("Customers", "Missing email address", customers["email"].isna().sum(), "Kept. Shown as empty")
        add("Customers", "City written as 'KHI' instead of 'Karachi'",
            (customers["city"] == "KHI").sum(), "Standardised to 'Karachi'")

    if payments is not None:
        add("Payments", "Payment method written as 'jazz cash' instead of 'JazzCash'",
            (payments["method"] == "jazz cash").sum(), "Standardised to 'JazzCash'")

    return pd.DataFrame(rows)


# ---------- 3. Light cleaning (only fixes spelling/duplicates, never invents data) ----------
def clean_bookings(df):
    df = df.copy()
    df["status"] = df["status"].str.strip().str.lower().map(STATUS_MAP).fillna(df["status"])
    df["booked_at"] = pd.to_datetime(df["booked_at"], errors="coerce")
    df["scheduled_for"] = pd.to_datetime(df["scheduled_for"], errors="coerce")
    # Flag suspicious prices (the rows are kept)
    df["price_flag"] = "OK"
    bad_price = (df["quoted_price_pkr"] <= 0) | (df["quoted_price_pkr"] >= MAX_PRICE)
    df.loc[bad_price, "price_flag"] = "Check price"
    return df


def clean_customers(df):
    df = df.drop_duplicates().copy()
    df["city"] = df["city"].replace({"KHI": "Karachi"})
    df["signup_date"] = pd.to_datetime(df["signup_date"], errors="coerce")
    return df


def clean_payments(df):
    df = df.copy()
    df["method"] = df["method"].replace({"jazz cash": "JazzCash"})
    df["paid_at"] = pd.to_datetime(df["paid_at"], errors="coerce")
    return df


def add_customer_names(bookings, customers):
    """Looks up each booking's customer name. Unknown customers are labelled 'Unknown'."""
    names = customers.drop_duplicates("customer_id").set_index("customer_id")["full_name"]
    bookings = bookings.copy()
    position = bookings.columns.get_loc("customer_id") + 1
    bookings.insert(position, "customer_name", bookings["customer_id"].map(names).fillna("Unknown"))
    return bookings


# ---------- 4. Load everything ----------
raw = {}
problems = []
for name in FILES:
    data, error = load_csv(name)
    raw[name] = data
    if error:
        problems.append(error)

if raw["Bookings"] is None and raw["Customers"] is None and raw["Payments"] is None:
    for message in problems:
        st.error("📂 " + message)
    st.warning("No data is available, so the app cannot show anything yet. Fix the file problems above and refresh.")
    st.stop()

bookings = clean_bookings(raw["Bookings"]) if raw["Bookings"] is not None else None
customers = clean_customers(raw["Customers"]) if raw["Customers"] is not None else None
payments = clean_payments(raw["Payments"]) if raw["Payments"] is not None else None

# Most pages need all three files
all_loaded = bookings is not None and customers is not None and payments is not None
if all_loaded:
    bookings = add_customer_names(bookings, customers)


# ---------- 5. Small helper functions for the screen ----------
def page_header(icon, title, subtitle):
    st.markdown(
        f"""<div style="background:linear-gradient(90deg,#0B2545,#0E9F9A);padding:18px 24px;
        border-radius:12px;margin-bottom:18px;">
        <h2 style="color:white;margin:0;">{icon} {title}</h2>
        <p style="color:#D6F5F2;margin:4px 0 0 0;">{subtitle}</p></div>""",
        unsafe_allow_html=True,
    )


def kpi_card(label, value, note=""):
    st.markdown(
        f"""<div class="kpi"><div class="kpi-label">{label}</div>
        <div class="kpi-value">{value}</div><div class="kpi-note">{note}&nbsp;</div></div>""",
        unsafe_allow_html=True,
    )


def need_all_files():
    """Shows a friendly message if a CSV file could not be loaded."""
    if all_loaded:
        return True
    st.warning("📂 This page needs all three CSV files (bookings, customers and payments). "
               "Please fix the file errors shown above and refresh.")
    return False


def to_csv_bytes(df):
    return df.to_csv(index=False).encode("utf-8")


# ---------- 6. Filters ----------
# Each filter: (session key, label). Choosing "All" means "no filter".
FILTER_KEYS = ["f_status", "f_area", "f_channel", "f_gender", "f_language", "f_method", "f_fraud"]


def options_for(df, column):
    return ["All"] + sorted(df[column].dropna().astype(str).unique())


def clear_filters():
    for key in FILTER_KEYS:
        st.session_state[key] = "All"


def render_filters():
    """Draws the filter dropdowns in the sidebar."""
    st.sidebar.subheader("🔎 Filters")
    if not all_loaded:
        st.sidebar.caption("Filters need all three CSV files.")
        return
    specs = [
        ("f_status", "Booking status", options_for(bookings, "status")),
        ("f_area", "Customer area", options_for(customers, "area")),
        ("f_channel", "Booking channel", options_for(bookings, "channel")),
        ("f_gender", "Customer gender", options_for(customers, "gender")),
        ("f_language", "Preferred language", options_for(customers, "preferred_language")),
        ("f_method", "Payment method", options_for(payments, "method")),
        ("f_fraud", "Fraud-flagged status", ["All", "Flagged", "Not flagged"]),
    ]
    for key, label, options in specs:
        # Invalid selection protection: if the saved choice is not in the list, reset it
        if st.session_state.get(key, "All") not in options:
            st.session_state[key] = "All"
        st.sidebar.selectbox(label, options, key=key)
    st.sidebar.button("🧹 Clear All Filters", on_click=clear_filters)
    st.sidebar.caption("Filters apply to Home, Bookings, Customers, Payments and Charts.")


def apply_filters():
    """Returns (filtered_bookings, filtered_customers, filtered_payments, list_of_active_filters)."""
    sel = {key: st.session_state.get(key, "All") for key in FILTER_KEYS}
    active = []

    # Customer filters
    cust = customers
    customer_filtered = False
    for key, column, label in [("f_area", "area", "Area"), ("f_gender", "gender", "Gender"),
                               ("f_language", "preferred_language", "Language")]:
        if sel[key] != "All":
            cust = cust[cust[column].astype(str) == sel[key]]
            customer_filtered = True
            active.append(f"{label}: {sel[key]}")

    # Payment filters
    pay = payments
    payment_filtered = False
    if sel["f_method"] != "All":
        pay = pay[pay["method"] == sel["f_method"]]
        payment_filtered = True
        active.append(f"Payment method: {sel['f_method']}")
    if sel["f_fraud"] == "Flagged":
        pay = pay[pay["is_flagged_fraud"] == 1]
        payment_filtered = True
        active.append("Fraud: Flagged")
    elif sel["f_fraud"] == "Not flagged":
        pay = pay[pay["is_flagged_fraud"] == 0]
        payment_filtered = True
        active.append("Fraud: Not flagged")

    # Booking filters
    book = bookings
    booking_filtered = False
    if sel["f_status"] != "All":
        book = book[book["status"] == sel["f_status"]]
        booking_filtered = True
        active.append(f"Status: {sel['f_status']}")
    if sel["f_channel"] != "All":
        book = book[book["channel"] == sel["f_channel"]]
        booking_filtered = True
        active.append(f"Channel: {sel['f_channel']}")

    # Link the three tables together
    if customer_filtered:
        book = book[book["customer_id"].isin(cust["customer_id"])]
    if payment_filtered:
        book = book[book["booking_id"].isin(pay["booking_id"])]

    any_filter = customer_filtered or payment_filtered or booking_filtered
    pay_out = payments[payments["booking_id"].isin(book["booking_id"])] if any_filter else payments
    cust_out = cust
    if booking_filtered or payment_filtered:
        cust_out = cust[cust["customer_id"].isin(book["customer_id"])]

    return book, cust_out, pay_out, active


def filter_summary(fb, fc, fp, active):
    """Shows record counts after filters, and a message if nothing matches."""
    if active:
        st.markdown("**Active filters:** " + "  |  ".join(active))
    else:
        st.caption("No filters applied - showing all records.")
    c1, c2, c3 = st.columns(3)
    c1.info(f"📅 Bookings: **{len(fb):,}** of {len(bookings):,}")
    c2.info(f"👥 Customers: **{len(fc):,}** of {len(customers):,}")
    c3.info(f"💳 Payments: **{len(fp):,}** of {len(payments):,}")
    if active and len(fb) == 0 and len(fc) == 0 and len(fp) == 0:
        st.warning("😕 No records match this combination of filters. Try changing a filter or press **Clear All Filters** in the sidebar.")


# ---------- 7. Table with sorting and preview ----------
def show_table(df, key, noun, total):
    st.caption(f"Showing {len(df):,} of {total:,} {noun}")
    if df.empty:
        st.warning(f"😕 No {noun} match the current filters. Press **Clear All Filters** in the sidebar.")
        return
    c1, c2, c3 = st.columns([2, 2, 2])
    with c1:
        sort_col = st.selectbox("↕️ Sort by", ["(original order)"] + list(df.columns), key=f"{key}_sort")
    with c2:
        order = st.radio("Order", ["Ascending", "Descending"], horizontal=True, key=f"{key}_order")
    with c3:
        rows = st.selectbox("👁️ Preview rows", ["10", "50", "100", "All"], index=1, key=f"{key}_rows")
    if sort_col in df.columns:
        df = df.sort_values(sort_col, ascending=(order == "Ascending"), na_position="last")
    if rows != "All":
        df = df.head(int(rows))
    st.dataframe(df, hide_index=True)


# ---------- 8. Charts (they use the filtered data) ----------
def make_bar_chart(df, column, title, color):
    if df.empty:
        return None
    counts = df.groupby(column).size().reset_index(name="Records").sort_values("Records", ascending=False)
    fig = px.bar(counts, x=column, y="Records", text="Records", title=title, color_discrete_sequence=[color])
    fig.update_layout(plot_bgcolor="white", paper_bgcolor="white", font_color=NAVY,
                      margin=dict(l=10, r=10, t=50, b=10), xaxis_title=None)
    fig.update_traces(textposition="outside")
    return fig


def show_chart(fig, key, insight=""):
    if fig is None:
        st.info("📊 There is no data to chart for the current filters.")
    else:
        st.plotly_chart(fig, key=key)
        if insight:
            st.caption(insight)


def chart_status(fb):
    return make_bar_chart(fb, "status", "Bookings by status", TEAL)


def chart_channel(fb):
    return make_bar_chart(fb, "channel", "Bookings by channel", NAVY)


def chart_method(fp):
    return make_bar_chart(fp, "method", "Payments by method", TEAL)


def insight_line(df, column, what):
    """One-line insight: the most common value in a column, e.g. the most common booking status."""
    if df.empty:
        return ""
    counts = df[column].value_counts()
    return f"💡 Most common {what}: {counts.index[0]} ({int(counts.iloc[0]):,} records, {counts.iloc[0] / len(df) * 100:.1f}%)"


# ---------- 9. Global search ----------
MAX_SEARCH_ROWS = 200


def contains(series, text):
    """True where the column contains the text (ignores capital letters, safe with symbols)."""
    return series.astype(str).str.contains(text, case=False, regex=False, na=False)


def clear_search():
    st.session_state["search_text"] = ""


def search_box():
    """Draws the search bar at the top of the page and returns the text typed."""
    col1, col2 = st.columns([6, 1])
    with col1:
        text = st.text_input(
            "Search", key="search_text", label_visibility="collapsed",
            placeholder="🔍 Search by booking ID, customer ID, customer name or payment ID...")
    with col2:
        st.button("Clear search", on_click=clear_search)
    return text.strip()


def show_search_results(text):
    st.subheader("🔍 Search results")
    st.text(f"Search term: {text}")
    st.caption("Search looks through all records (filters are not applied). Clear the search box to go back to the page.")

    found_bookings = bookings[contains(bookings["booking_id"], text) | contains(bookings["customer_id"], text)
                              | contains(bookings["customer_name"], text)]
    found_customers = customers[contains(customers["customer_id"], text) | contains(customers["full_name"], text)]
    pay_info = payments.merge(bookings[["booking_id", "customer_id", "customer_name"]], on="booking_id", how="left")
    found_payments = pay_info[contains(pay_info["payment_id"], text) | contains(pay_info["booking_id"], text)
                              | contains(pay_info["customer_id"], text) | contains(pay_info["customer_name"], text)]

    if len(found_bookings) + len(found_customers) + len(found_payments) == 0:
        st.warning("😕 **No results found.** Please check the spelling and try again.")
        st.caption(f"Example searches: booking ID **{bookings['booking_id'].iloc[0]}**, customer ID "
                   f"**{customers['customer_id'].iloc[0]}**, customer name **{customers['full_name'].iloc[0]}**, "
                   f"payment ID **{payments['payment_id'].iloc[0]}**")
        return

    c1, c2, c3 = st.columns(3)
    c1.metric("Matching bookings", f"{len(found_bookings):,}")
    c2.metric("Matching customers", f"{len(found_customers):,}")
    c3.metric("Matching payments", f"{len(found_payments):,}")

    for title, found in [("📅 Bookings", found_bookings), ("👥 Customers", found_customers),
                         ("💳 Payments", found_payments)]:
        if len(found) > 0:
            st.markdown(f"**{title}**")
            if len(found) > MAX_SEARCH_ROWS:
                st.caption(f"Showing the first {MAX_SEARCH_ROWS} of {len(found):,} matches. Type more of the ID or name to narrow it down.")
            st.dataframe(found.head(MAX_SEARCH_ROWS), hide_index=True)


# ---------- 10. The pages ----------
def page_home():
    page_header("🏠", "Home Dashboard", "Overview of Sahulat bookings, customers and payments")
    if not need_all_files():
        return
    fb, fc, fp, active = apply_filters()
    filter_summary(fb, fc, fp, active)

    # KPI values (all calculated from the filtered data)
    completed_rate = f"{(fb['status'] == 'Completed').mean() * 100:.1f}%" if len(fb) else "-"
    cancelled_rate = f"{(fb['status'] == 'Cancelled').mean() * 100:.1f}%" if len(fb) else "-"
    good_prices = fb[fb["price_flag"] == "OK"]["quoted_price_pkr"]
    avg_price = f"PKR {good_prices.mean():,.0f}" if len(good_prices) else "-"
    bad_price_count = int((fb["price_flag"] != "OK").sum())
    fraud_count = int(fp["is_flagged_fraud"].sum())
    fraud_pct = f"{fraud_count / len(fp) * 100:.1f}% of payments" if len(fp) else "no payments"

    row1 = st.columns(4)
    with row1[0]:
        kpi_card("📅 Total Bookings", f"{len(fb):,}", "after filters")
    with row1[1]:
        kpi_card("👥 Total Customers", f"{len(fc):,}", "after filters")
    with row1[2]:
        kpi_card("💳 Total Payments", f"{len(fp):,}", "after filters")
    with row1[3]:
        kpi_card("💰 Total Payment Value", f"PKR {fp['amount_pkr'].sum():,.0f}", "sum of amount_pkr")
    row2 = st.columns(4)
    with row2[0]:
        kpi_card("✅ Completion Rate", completed_rate, "bookings with status Completed")
    with row2[1]:
        kpi_card("❌ Cancellation Rate", cancelled_rate, "bookings with status Cancelled")
    with row2[2]:
        kpi_card("🏷️ Average Quoted Price", avg_price, f"{bad_price_count} flagged prices excluded")
    with row2[3]:
        kpi_card("🚩 Fraud-flagged", f"{fraud_count:,}", fraud_pct)

    left, right = st.columns(2)
    with left:
        show_chart(chart_status(fb), "home_status", insight_line(fb, "status", "booking status"))
    with right:
        show_chart(chart_channel(fb), "home_channel", insight_line(fb, "channel", "booking channel"))


def page_bookings():
    page_header("📅", "Bookings", "Browse, filter and sort booking records")
    if not need_all_files():
        return
    fb, fc, fp, active = apply_filters()
    filter_summary(fb, fc, fp, active)
    show_table(fb, "bookings", "bookings", len(bookings))


def page_customers():
    page_header("👥", "Customers", "Browse and filter customer records")
    if not need_all_files():
        return
    fb, fc, fp, active = apply_filters()
    filter_summary(fb, fc, fp, active)
    show_table(fc, "customers", "customers", len(customers))


def page_payments():
    page_header("💳", "Payments", "Browse payments and fraud-flagged transactions")
    if not need_all_files():
        return
    fb, fc, fp, active = apply_filters()
    filter_summary(fb, fc, fp, active)
    show_table(fp, "payments", "payments", len(payments))


def page_cleaning_report():
    page_header("🧹", "Data Cleaning Report", "What was checked and fixed in the three CSV files")

    st.subheader("📁 Data files")
    columns = st.columns(3)
    for box, name in zip(columns, FILES):
        with box:
            if raw[name] is None:
                st.metric(name, "Not loaded")
            else:
                st.metric(name, f"{len(raw[name]):,} rows")

    st.subheader("✅ Data quality summary")
    quality = quality_checks(raw["Bookings"], raw["Customers"], raw["Payments"])
    issues = quality[quality["Records affected"] > 0]
    if issues.empty:
        st.success("No data quality problems were found.")
    else:
        st.info(f"{len(issues)} data quality checks found something. Nothing is deleted except the exact duplicate customer row.")
        st.dataframe(issues, hide_index=True)
    st.caption("Rows with a suspicious price are kept and marked **Check price** in the bookings table (column price_flag).")

    with st.expander("🔍 Preview the cleaned data (first 10 rows)"):
        for name, df in [("Bookings", bookings), ("Customers", customers), ("Payments", payments)]:
            if df is not None:
                st.markdown(f"**{name}**")
                st.dataframe(df.head(10), hide_index=True)


def page_charts():
    page_header("📈", "Charts & Insights", "Charts update when you change the filters")
    if not need_all_files():
        return
    fb, fc, fp, active = apply_filters()
    filter_summary(fb, fc, fp, active)

    left, right = st.columns(2)
    with left:
        show_chart(chart_status(fb), "charts_status", insight_line(fb, "status", "booking status"))
    with right:
        show_chart(chart_channel(fb), "charts_channel", insight_line(fb, "channel", "booking channel"))
    show_chart(chart_method(fp), "charts_method", insight_line(fp, "method", "payment method"))


def page_downloads():
    page_header("⬇️", "Download Center", "Download each dataset as a CSV file")
    st.caption("**Cleaned** = all rows after the cleaning steps.  **Filtered** = only the rows matching your current filters.")
    datasets = {"Bookings": bookings, "Customers": customers, "Payments": payments}

    if all_loaded:
        fb, fc, fp, active = apply_filters()
        filtered = {"Bookings": fb, "Customers": fc, "Payments": fp}
        st.caption("Current filters: " + (", ".join(active) if active else "none"))
    else:
        filtered = {}

    for name, df in datasets.items():
        with st.container(border=True):
            if df is None:
                st.markdown(f"**{name}**")
                st.warning(f"{name} data is not available (see the file error above).")
                continue
            st.markdown(f"**{name}**  -  {len(df):,} cleaned rows")
            c1, c2 = st.columns(2)
            with c1:
                st.download_button(f"⬇️ Download cleaned {name.lower()} (CSV)", to_csv_bytes(df),
                                   file_name=f"{name.lower()}_cleaned.csv", mime="text/csv",
                                   key=f"dl_clean_{name}")
            with c2:
                if name in filtered:
                    sub = filtered[name]
                    st.download_button(f"⬇️ Download filtered {name.lower()} ({len(sub):,} rows)", to_csv_bytes(sub),
                                       file_name=f"{name.lower()}_filtered.csv", mime="text/csv",
                                       key=f"dl_filtered_{name}", disabled=len(sub) == 0)
                    if len(sub) == 0:
                        st.caption("No rows match the filters, so there is nothing to download.")

    with st.container(border=True):
        quality = quality_checks(raw["Bookings"], raw["Customers"], raw["Payments"])
        st.markdown("**Data quality report**")
        st.download_button("⬇️ Download data quality report (CSV)", to_csv_bytes(quality),
                           file_name="data_quality_report.csv", mime="text/csv", key="dl_quality")


def page_about():
    page_header("ℹ️", "About Project", "What Sahulat is, why this app exists and how it works")

    # ----- Purpose -----
    st.subheader("🎯 What is Sahulat and what is this project for?")
    st.markdown(
        "**Sahulat** is a service-booking platform: customers book services, and payments are made for those bookings. "
        "This project is an **analytics app** built on Sahulat's three data files (bookings, customers and payments).\n\n"
        "**Purpose:** to turn the raw records into something easy to explore. With this app you can see key numbers, "
        "search for any booking, customer or payment, filter the data, view charts, check how clean the data is, "
        "and download the results as CSV files."
    )

    if all_loaded:
        booked = bookings["booked_at"].dropna()
        period = f"{booked.min():%d %b %Y} to {booked.max():%d %b %Y}" if len(booked) else "not available"
        st.subheader("📦 What is in the data")
        st.markdown(
            f"- **{len(bookings):,} bookings** made between {period}\n"
            f"- **{len(customers):,} customers** in {customers['area'].nunique()} areas of {customers['city'].iloc[0]}\n"
            f"- **{len(payments):,} payments** using {payments['method'].nunique()} methods: "
            f"{', '.join(sorted(payments['method'].unique()))}\n"
            f"- Booking channels: {', '.join(sorted(bookings['channel'].unique()))}"
        )

    # ----- Data cleaning steps (numbers are counted from the real files) -----
    st.subheader("🧹 Data cleaning steps")
    quality = quality_checks(raw["Bookings"], raw["Customers"], raw["Payments"])

    def found(text):
        match = quality[quality["Check"].str.contains(text, regex=False)]
        return f"{int(match['Records affected'].iloc[0]):,}" if len(match) else "0"

    st.markdown(
        "The files were already cleaned once, but the app still checks them every time it starts. "
        "It only fixes spelling and removes exact duplicates. **It never invents or changes values.**\n\n"
        f"1. **Status spelling:** {found('mixed capitalisation')} bookings had a status like `completed` instead of `Completed`. They were standardised.\n"
        f"2. **City spelling:** {found('KHI')} customers had the city `KHI`. It was standardised to `Karachi`.\n"
        f"3. **Payment method spelling:** {found('jazz cash')} payments had `jazz cash`. It was standardised to `JazzCash`.\n"
        f"4. **Duplicate customers:** {found('Duplicate customer')} exact duplicate customer row was removed.\n"
        f"5. **Suspicious prices:** {found('zero or negative')} bookings have a price of -1 and {found('1,000,000')} have a price of 9,999,999. "
        "They are kept, marked **Check price**, and left out of the average price.\n"
        f"6. **Unknown customers:** {found('not found in the Customers')} bookings belong to a customer ID that is not in the Customers file. "
        "They are kept and shown with the name **Unknown**.\n"
        f"7. **Missing emails:** {found('Missing email')} customers have no email. They are kept and shown empty.\n"
        "8. **Dates:** date and time columns are converted so they can be sorted and summarised.\n\n"
        "The full list is on the **Data Cleaning Report** page."
    )

    # ----- Charts -----
    st.subheader("📈 Charts in the app")
    st.markdown(
        "- **Bookings by status:** how many bookings are Completed, Pending, In Progress, Cancelled or No-show.\n"
        "- **Bookings by channel:** how customers book (App, Web or AI Assistant).\n"
        "- **Payments by method:** which payment methods are used most.\n\n"
        "Each chart has a one-line insight under it and **updates when you change the filters**."
    )

    # ----- Workflow -----
    st.subheader("🔄 How the app works (workflow)")
    st.markdown(
        "1. **Load:** the three CSV files are read. If one is missing or wrong, a friendly message is shown instead of an error.\n"
        "2. **Check and clean:** the data quality checks run and the light cleaning is applied.\n"
        "3. **Explore:** use the **search bar** and the sidebar **filters**. Record counts, KPI cards, tables and charts all update.\n"
        "4. **Sort and preview:** choose a column to sort by and how many rows to show.\n"
        "5. **Download:** save the cleaned or filtered data as CSV files from the **Download Center**."
    )

    st.subheader("📖 What the columns mean")
    dictionary = pd.DataFrame([
        ("Bookings", "booking_id", "Unique ID of the booking"),
        ("Bookings", "customer_id", "ID of the customer who made the booking"),
        ("Bookings", "customer_name", "Added by this app: the customer's name, looked up from the Customers file"),
        ("Bookings", "provider_id / service_id", "IDs of the service provider and the service"),
        ("Bookings", "area", "Area of the booking"),
        ("Bookings", "booked_at / scheduled_for", "When the booking was made / when it is scheduled for"),
        ("Bookings", "status", "Booking status (Completed, Pending, In Progress, Cancelled, No-show)"),
        ("Bookings", "quoted_price_pkr", "Price quoted for the booking, in PKR"),
        ("Bookings", "channel", "How the booking was made"),
        ("Bookings", "price_flag", "Added by this app: 'Check price' if the price is 0 or below, or 1,000,000 or more"),
        ("Customers", "customer_id, full_name, gender, email, phone", "Customer details"),
        ("Customers", "area, city", "Where the customer lives"),
        ("Customers", "signup_date / preferred_language", "When the customer signed up / language they prefer"),
        ("Payments", "payment_id / booking_id", "Unique ID of the payment / the booking it belongs to"),
        ("Payments", "method / amount_pkr / paid_at", "Payment method, amount in PKR, and when it was paid"),
        ("Payments", "is_flagged_fraud", "1 = payment flagged as possible fraud, 0 = not flagged"),
    ], columns=["Dataset", "Column", "Meaning"])
    st.dataframe(dictionary, hide_index=True)

    st.subheader("⚠️ Things to keep in mind")
    st.markdown(
        "- All numbers in this app are calculated directly from the three CSV files. Nothing is estimated or invented.\n"
        "- Cancelled bookings have no payments in the data, so filtering by Cancelled shows 0 payments.\n"
        "- Search looks through all records and ignores the filters."
    )
    st.caption("Built with Python, pandas, Streamlit and Plotly.")


# ---------- 11. Sidebar navigation ----------
PAGES = {
    "🏠 Home Dashboard": page_home,
    "📅 Bookings": page_bookings,
    "👥 Customers": page_customers,
    "💳 Payments": page_payments,
    "🧹 Data Cleaning Report": page_cleaning_report,
    "📈 Charts & Insights": page_charts,
    "⬇️ Download Center": page_downloads,
    "ℹ️ About Project": page_about,
}

st.sidebar.title("🛠️ Sahulat")
st.sidebar.caption("Service booking analytics")
choice = st.sidebar.radio("Navigate", list(PAGES.keys()), label_visibility="collapsed")
st.sidebar.divider()
render_filters()

# ---------- 12. Main area: file errors, search bar, then the page ----------
for message in problems:
    st.error("📂 " + message)

search_text = ""
if all_loaded:
    search_text = search_box()

if search_text:
    show_search_results(search_text)
else:
    PAGES[choice]()
