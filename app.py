# =====================================================
# Sahulat Analytics App  -  STEP 1
# Safe CSV loading, cleaning, data quality summary, sidebar navigation
# =====================================================
from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Sahulat Analytics", page_icon="🛠️", layout="wide")

# The CSV files must be in the same folder as this app.py file
FOLDER = Path(__file__).parent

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
            (bookings["quoted_price_pkr"] >= 1_000_000).sum(), "Kept, but flagged. Excluded from average price")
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
STATUS_MAP = {"completed": "Completed", "pending": "Pending", "in progress": "In Progress",
              "cancelled": "Cancelled", "no-show": "No-show"}


def clean_bookings(df):
    df = df.copy()
    df["status"] = df["status"].str.strip().str.lower().map(STATUS_MAP).fillna(df["status"])
    df["booked_at"] = pd.to_datetime(df["booked_at"], errors="coerce")
    df["scheduled_for"] = pd.to_datetime(df["scheduled_for"], errors="coerce")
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


# ---------- 4. Page header (navy banner used at the top of every page) ----------
def page_header(icon, title, subtitle):
    st.markdown(
        f"""<div style="background:linear-gradient(90deg,#0B2545,#0E9F9A);padding:18px 24px;
        border-radius:12px;margin-bottom:18px;">
        <h2 style="color:white;margin:0;">{icon} {title}</h2>
        <p style="color:#D6F5F2;margin:4px 0 0 0;">{subtitle}</p></div>""",
        unsafe_allow_html=True,
    )


def coming_soon(step_text):
    st.info(f"🚧 This page will be built in {step_text}.")


# ---------- 5. Load the data (same as Step 1) ----------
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


# ---------- 6. The pages ----------
def page_home():
    page_header("🏠", "Home Dashboard", "Overview of Sahulat bookings, customers and payments")
    coming_soon("Step 3 (KPI cards)")


def page_bookings():
    page_header("📅", "Bookings", "Browse, search, filter and sort booking records")
    coming_soon("Step 6")


def page_customers():
    page_header("👥", "Customers", "Browse and search customer records")
    coming_soon("Step 6")


def page_payments():
    page_header("💳", "Payments", "Browse payments and fraud-flagged transactions")
    coming_soon("Step 6")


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

    with st.expander("🔍 Preview the cleaned data (first 10 rows)"):
        for name, df in [("Bookings", bookings), ("Customers", customers), ("Payments", payments)]:
            if df is not None:
                st.markdown(f"**{name}**")
                st.dataframe(df.head(10), hide_index=True)


def page_charts():
    page_header("📈", "Charts & Insights", "Charts that update with your filters")
    coming_soon("Step 7")


def page_downloads():
    page_header("⬇️", "Download Center", "Download each dataset as a CSV file")
    coming_soon("Step 8")


def page_about():
    page_header("ℹ️", "About Project", "What Sahulat is and how this app works")
    coming_soon("Step 8")


# ---------- 7. Sidebar navigation ----------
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
st.sidebar.divider()
choice = st.sidebar.radio("Navigate", list(PAGES.keys()), label_visibility="collapsed")

# Friendly file errors are shown on every page
for message in problems:
    st.error("📂 " + message)

PAGES[choice]()
