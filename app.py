"""
app.py
Mobile-first inventory app for general store partners.

Built to feel like a native Android app when opened on a phone (or wrapped
into an APK — see README.md): PIN lock screen, hidden browser chrome,
narrow centered layout, touch-friendly card lists, and a top tab bar.

Run locally:
    streamlit run app.py

See README.md for setup, PIN configuration, deployment, and Android
APK packaging instructions.
"""

import io
import os
import re
from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

from db_helper import (
    init_db,
    upsert_items,
    get_all_items,
    search_items,
    get_metrics,
    delete_item,
    clear_all_items,
    LOW_STOCK_THRESHOLD,
)

# --------------------------------------------------------------------------
# Page config — "centered" + a hard max-width below keeps this feeling like
# a phone screen even when someone opens it on a desktop browser.
# --------------------------------------------------------------------------
st.set_page_config(
    page_title="Store Inventory",
    page_icon="📦",
    layout="centered",
    initial_sidebar_state="collapsed",
)

CURRENCY_SYMBOL = os.environ.get("CURRENCY_SYMBOL", "₹")
STORE_NAME = os.environ.get("STORE_NAME", "Store Inventory")


# ==========================================================================
# CUSTOM CSS — hides all Streamlit/browser chrome and re-skins the app to
# look and feel like a native Android app.
# ==========================================================================
def inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        /* ---------- Hide Streamlit chrome ---------- */
        #MainMenu, header[data-testid="stHeader"], footer,
        [data-testid="stToolbar"], [data-testid="stDecoration"],
        [data-testid="stStatusWidget"], .stDeployButton,
        [data-testid="stSidebarCollapsedControl"] {
            display: none !important;
            visibility: hidden !important;
            height: 0 !important;
        }
        #root > div:first-child { padding-top: 0 !important; }

        /* ---------- Base app frame ---------- */
        html, body, [data-testid="stAppViewContainer"] {
            background: #0f1115;
        }
        [data-testid="stAppViewContainer"] > .main {
            background: #f4f5f7;
        }
        @media (prefers-color-scheme: dark) {
            [data-testid="stAppViewContainer"] > .main { background: #0f1115; }
        }

        /* ---------- Mobile container: cap width, center on desktop ---------- */
        .block-container {
            max-width: 600px;
            margin: 0 auto;
            padding-top: 0.5rem;
            padding-bottom: 5.5rem;
            padding-left: 1rem;
            padding-right: 1rem;
        }

        * { -webkit-tap-highlight-color: transparent; }

        /* ---------- Top app bar ---------- */
        .app-topbar {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0.85rem 0.25rem 0.9rem 0.25rem;
            margin-bottom: 0.4rem;
        }
        .app-topbar .app-title {
            font-size: 1.25rem;
            font-weight: 800;
            letter-spacing: -0.01em;
            color: var(--app-text, #16181c);
        }
        .app-topbar .app-subtitle {
            font-size: 0.78rem;
            color: #8a8f98;
            margin-top: 0.1rem;
        }
        @media (prefers-color-scheme: dark) {
            .app-topbar .app-title { color: #f2f3f5; }
        }

        /* ---------- Segmented / tab bar styling ---------- */
        .stTabs [data-baseweb="tab-list"] {
            gap: 4px;
            background: rgba(120, 120, 130, 0.12);
            padding: 5px;
            border-radius: 14px;
        }
        .stTabs [data-baseweb="tab"] {
            height: 44px;
            border-radius: 10px;
            padding: 0 10px;
            background: transparent;
            font-weight: 600;
            font-size: 0.82rem;
        }
        .stTabs [aria-selected="true"] {
            background: #ffffff !important;
            box-shadow: 0 1px 4px rgba(0,0,0,0.12);
        }
        @media (prefers-color-scheme: dark) {
            .stTabs [aria-selected="true"] { background: #262a33 !important; }
        }
        .stTabs [data-baseweb="tab-highlight"] { display: none; }
        .stTabs [data-baseweb="tab-border"] { display: none; }

        /* ---------- Buttons ---------- */
        .stButton > button, .stDownloadButton > button {
            border-radius: 12px;
            height: 3rem;
            font-weight: 700;
            width: 100%;
            border: none;
        }
        .stButton > button[kind="primary"], .stDownloadButton > button {
            background: #2563eb;
            color: white;
        }

        /* ---------- Product card ---------- */
        .p-card {
            background: #ffffff;
            border-radius: 16px;
            padding: 0.95rem 1.05rem;
            margin-bottom: 0.65rem;
            box-shadow: 0 1px 3px rgba(20,20,30,0.06), 0 1px 2px rgba(20,20,30,0.08);
            border: 1px solid rgba(20,20,30,0.05);
        }
        @media (prefers-color-scheme: dark) {
            .p-card {
                background: #1a1d24;
                border: 1px solid rgba(255,255,255,0.06);
                box-shadow: 0 1px 3px rgba(0,0,0,0.4);
            }
        }
        .p-card-top {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 0.5rem;
        }
        .p-name {
            font-weight: 800;
            font-size: 1.05rem;
            color: #1d4ed8;
            line-height: 1.2;
        }
        @media (prefers-color-scheme: dark) { .p-name { color: #93c5fd; } }
        .p-meta {
            display: flex;
            flex-wrap: wrap;
            gap: 1rem;
            margin-top: 0.65rem;
            color: #475569;
            font-size: 0.95rem;
        }
        .p-price {
            font-weight: 700;
            color: #2563eb;
        }
        .p-sub {
            font-weight: 700;
            color: #334155;
        }
        .p-valuation {
            font-size: 0.9rem;
            color: #334155;
        }
        .status-pill {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            padding: 0.28rem 0.65rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 700;
            letter-spacing: 0.01em;
            white-space: nowrap;
            border: 1px solid transparent;
        }
        .status-pill--warning {
            background: #f0f9ff;
            color: #0369a1;
            border-color: #bae6fd;
        }
        .status-pill--danger {
            background: #fee2e2;
            color: #b91c1c;
            border-color: #fecaca;
        }

        /* ---------- Stock badges ---------- */
        .badge {
            display: inline-block;
            padding: 0.22rem 0.6rem;
            border-radius: 999px;
            font-size: 0.68rem;
            font-weight: 700;
            white-space: nowrap;
        }
        .badge-green { background: #dcfce7; color: #15803d; }
        .badge-yellow { background: #fef9c3; color: #a16207; }
        .badge-red { background: #fee2e2; color: #b91c1c; }
        @media (prefers-color-scheme: dark) {
            .badge-green { background: #123420; color: #4ade80; }
            .badge-yellow { background: #3a2f0a; color: #facc15; }
            .badge-red { background: #3a1414; color: #f87171; }
        }

        /* ---------- KPI cards ---------- */
        .kpi-grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 0.6rem;
            margin-bottom: 0.6rem;
        }
        .kpi-card {
            background: #ffffff;
            border-radius: 16px;
            padding: 1rem;
            border: 1px solid rgba(20,20,30,0.05);
            box-shadow: 0 1px 3px rgba(20,20,30,0.06);
        }
        @media (prefers-color-scheme: dark) {
            .kpi-card { background: #1a1d24; border: 1px solid rgba(255,255,255,0.06); }
        }
        .kpi-label {
            font-size: 0.7rem;
            font-weight: 700;
            color: #9096a2;
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }
        .kpi-value {
            font-size: 1.35rem;
            font-weight: 800;
            color: #16181c;
            margin-top: 0.25rem;
        }
        @media (prefers-color-scheme: dark) { .kpi-value { color: #f2f3f5; } }

        /* ---------- Filter chip radio ---------- */
        div[role="radiogroup"] {
            gap: 0.4rem;
        }
        div[role="radiogroup"] label {
            background: rgba(120,120,130,0.12);
            padding: 0.4rem 0.85rem;
            border-radius: 999px;
            font-size: 0.8rem;
            font-weight: 600;
        }

        /* ---------- Lock screen ---------- */
        .lock-wrap {
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            padding-top: 3.5rem;
            text-align: center;
        }
        .lock-icon {
            width: 76px;
            height: 76px;
            border-radius: 22px;
            background: linear-gradient(135deg, #2563eb, #1d4ed8);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 2.1rem;
            margin-bottom: 1.1rem;
            box-shadow: 0 8px 20px rgba(37,99,235,0.35);
        }
        .lock-title {
            font-size: 1.3rem;
            font-weight: 800;
            color: #16181c;
        }
        @media (prefers-color-scheme: dark) { .lock-title { color: #f2f3f5; } }
        .lock-sub {
            font-size: 0.85rem;
            color: #9096a2;
            margin-top: 0.3rem;
            margin-bottom: 1.6rem;
        }

        /* ---------- Section headers ---------- */
        .section-title {
            font-weight: 800;
            font-size: 0.95rem;
            margin: 0.9rem 0 0.5rem 0;
            color: #16181c;
        }
        @media (prefers-color-scheme: dark) { .section-title { color: #f2f3f5; } }

        .empty-state {
            text-align: center;
            padding: 2.5rem 1rem;
            color: #9096a2;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# --------------------------------------------------------------------------
# Column name normalization (unchanged logic — Excel headers vary a lot)
# --------------------------------------------------------------------------
NAME_SYNONYMS = [
    "item name", "itemname", "item", "product", "product name",
    "productname", "description", "name", "sku", "item description",
]
QUANTITY_SYNONYMS = [
    "quantity", "qty", "total no", "total no.", "total number",
    "stock", "total quantity", "count", "units", "in stock",
    "available quantity", "no of units", "no. of units",
]
PRICE_SYNONYMS = [
    "price", "cost", "unit price", "rate", "unit cost",
    "agreed price", "agreed cost", "cost price", "selling price", "amount",
]


def _clean(col: str) -> str:
    col = str(col).strip().lower()
    col = re.sub(r"[_\-\.]", " ", col)
    col = re.sub(r"\s+", " ", col)
    return col.strip()


def map_columns(df: pd.DataFrame):
    """Identify item_name / quantity / price columns from arbitrary Excel headers."""
    cleaned_lookup = {_clean(c): c for c in df.columns}

    def find_match(synonyms):
        for syn in synonyms:
            if syn in cleaned_lookup:
                return cleaned_lookup[syn]
        for cleaned, original in cleaned_lookup.items():
            for syn in synonyms:
                if syn in cleaned or cleaned in syn:
                    return original
        return None

    name_col = find_match(NAME_SYNONYMS)
    qty_col = find_match(QUANTITY_SYNONYMS)
    price_col = find_match(PRICE_SYNONYMS)

    missing = []
    if name_col is None:
        missing.append("item name")
    if qty_col is None:
        missing.append("quantity")
    if price_col is None:
        missing.append("price")

    if missing:
        return None, missing

    result = pd.DataFrame({
        "item_name": df[name_col].astype(str).str.strip(),
        "quantity": pd.to_numeric(df[qty_col], errors="coerce").fillna(0),
        "price": pd.to_numeric(df[price_col], errors="coerce").fillna(0),
    })
    result = result[result["item_name"] != ""]
    result = result[result["item_name"].str.lower() != "nan"]
    return result, []


# --------------------------------------------------------------------------
# Authentication — app-lock style PIN screen
# --------------------------------------------------------------------------
def check_authentication() -> bool:
    correct_pin = None
    try:
        correct_pin = st.secrets.get("APP_PIN")
    except Exception:
        correct_pin = None
    if not correct_pin:
        correct_pin = os.environ.get("APP_PIN")

    if not correct_pin:
        st.markdown('<div class="lock-wrap">', unsafe_allow_html=True)
        st.markdown('<div class="lock-icon">📦</div>', unsafe_allow_html=True)
        st.markdown('<div class="lock-title">Setup required</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
        st.error(
            "No `APP_PIN` is configured. Set `APP_PIN` in `.streamlit/secrets.toml` "
            "(locally) or in your Streamlit Cloud app secrets before using this "
            "app. See README.md."
        )
        st.stop()

    if st.session_state.get("authenticated"):
        return True

    st.markdown('<div class="lock-wrap">', unsafe_allow_html=True)
    st.markdown('<div class="lock-icon">📦</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="lock-title">{STORE_NAME}</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="lock-sub">Enter your partner PIN to continue</div>',
        unsafe_allow_html=True,
    )
    st.markdown('</div>', unsafe_allow_html=True)

    with st.form("pin_form", clear_on_submit=False):
        pin_input = st.text_input(
            "PIN", type="password", key="pin_input",
            label_visibility="collapsed", placeholder="Enter PIN",
        )
        submit = st.form_submit_button("Unlock", type="primary", use_container_width=True)

    if submit:
        if pin_input == str(correct_pin):
            st.session_state["authenticated"] = True
            st.rerun()
        else:
            st.error("Incorrect PIN. Please try again.")

    st.stop()
    return False


# --------------------------------------------------------------------------
# Stock badge helper
# --------------------------------------------------------------------------
def stock_badge_text(quantity: float, low_stock_threshold: float) -> str:
    if quantity <= 0:
        return "🚫 Out of Stock"
    if quantity < low_stock_threshold:
        return "⚠️ Low Stock"
    return ""


def render_cards(df: pd.DataFrame, low_stock_threshold: float) -> None:
    """Render each row of df as a touch-friendly product card."""
    if df.empty:
        st.markdown('<div class="empty-state">🔍<br>No items match.</div>', unsafe_allow_html=True)
        return

    cards_html = []
    for _, row in df.iterrows():
        qty = row["quantity"]
        price = row["price"]
        line_value = qty * price
        badge_text = stock_badge_text(qty, low_stock_threshold)
        badge_style = (
            "background:#fee2e2;color:#b91c1c;border:1px solid #fecaca;"
            if qty <= 0 else
            "background:#f0f9ff;color:#0369a1;border:1px solid #bae6fd;"
        )
        badge_html = (
            f'<span style="display:inline-flex;align-items:center;justify-content:center;'
            f'padding:0.28rem 0.65rem;border-radius:999px;font-size:0.75rem;font-weight:700;'
            f'letter-spacing:0.01em;white-space:nowrap;{badge_style}">{badge_text}</span>'
            if badge_text else ""
        )

        card_html = (
            '<div style="background:#ffffff;border-radius:16px;padding:16px;margin-bottom:16px;'
            'box-shadow:0 1px 3px rgba(20,20,30,0.08),0 1px 2px rgba(20,20,30,0.05);'
            'border:1px solid rgba(20,20,30,0.08);">'
            '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.5rem;">'
            f'<div style="font-weight:800;font-size:1.05rem;color:#1d4ed8;line-height:1.2;">{row["item_name"]}</div>'
            f'{badge_html}'
            '</div>'
            '<div style="display:flex;flex-wrap:wrap;gap:1rem;margin-top:0.75rem;color:#475569;font-size:0.95rem;">'
            f'<div style="font-weight:700;color:#2563eb;">Price: <strong>{CURRENCY_SYMBOL}{price:,.2f}</strong></div>'
            f'<div style="font-weight:700;color:#334155;">Qty: <strong>{qty:,.0f}</strong></div>'
            f'<div style="color:#334155;">Total value: <strong>{CURRENCY_SYMBOL}{line_value:,.2f}</strong></div>'
            '</div>'
            '</div>'
        )
        cards_html.append(card_html)

    st.markdown("\n".join(cards_html), unsafe_allow_html=True)


# --------------------------------------------------------------------------
# Excel export helper
# --------------------------------------------------------------------------
def build_export_excel(df: pd.DataFrame) -> bytes:
    output = io.BytesIO()
    export_df = df.copy()
    if "quantity" in export_df.columns and "price" in export_df.columns:
        export_df["line_value"] = export_df["quantity"] * export_df["price"]
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        export_df.to_excel(writer, index=False, sheet_name="Inventory")
    return output.getvalue()


# --------------------------------------------------------------------------
# Tab: Inventory Cards
# --------------------------------------------------------------------------
def render_inventory_tab() -> None:
    df = get_all_items()
    if df.empty:
        st.markdown(
            '<div class="empty-state">📭<br>No inventory yet.<br>'
            'Go to the <b>Upload</b> tab to add items.</div>',
            unsafe_allow_html=True,
        )
        return

    if "low_stock_threshold" not in st.session_state:
        st.session_state["low_stock_threshold"] = LOW_STOCK_THRESHOLD
    low_stock_threshold = float(st.session_state["low_stock_threshold"])

    st.markdown(f'<div class="section-title">All Items ({len(df)})</div>', unsafe_allow_html=True)
    render_cards(df, low_stock_threshold)


# --------------------------------------------------------------------------
# Tab: Search & Filter
# --------------------------------------------------------------------------
def render_search_tab() -> None:
    search_term = st.text_input(
        "Search", placeholder="🔍 Search by item name…", label_visibility="collapsed",
    )
    filter_choice = st.radio(
        "Filter",
        options=["All", "Low Stock", "Out of Stock"],
        horizontal=True,
        label_visibility="collapsed",
    )
    filter_map = {
        "All": "all",
        "Low Stock": "low_stock",
        "Out of Stock": "out_of_stock",
    }

    if "low_stock_threshold" not in st.session_state:
        st.session_state["low_stock_threshold"] = LOW_STOCK_THRESHOLD

    low_stock_threshold = st.number_input(
        "Low stock threshold",
        min_value=0.0,
        value=float(st.session_state["low_stock_threshold"]),
        step=1.0,
        format="%.0f",
        help="Items below this quantity are treated as low stock.",
        key="low_stock_threshold",
    )

    results = search_items(
        term=search_term,
        filter_type=filter_map[filter_choice],
        low_stock_threshold=low_stock_threshold,
    )
    st.markdown(
        f'<div class="section-title">{len(results)} result{"s" if len(results) != 1 else ""}</div>',
        unsafe_allow_html=True,
    )

    if filter_choice == "Low Stock" and not results.empty:
        with st.expander("Edit a low stock item"):
            edit_item = st.selectbox(
                "Select item to edit",
                options=[""] + sorted(results["item_name"].tolist()),
                label_visibility="visible",
            )
            if edit_item:
                row = results[results["item_name"] == edit_item].iloc[0]
                new_qty = st.number_input(
                    "Quantity",
                    min_value=0.0,
                    value=float(row["quantity"]),
                    step=1.0,
                    format="%.0f",
                )
                new_price = st.number_input(
                    "Price",
                    min_value=0.0,
                    value=float(row["price"]),
                    step=1.0,
                    format="%.2f",
                )
                if st.button("Save changes"):
                    edit_df = pd.DataFrame([
                        {
                            "item_name": edit_item,
                            "quantity": new_qty,
                            "price": new_price,
                        }
                    ])
                    upsert_items(edit_df, updated_by="Low Stock Edit")
                    st.success(f"Updated '{edit_item}'.")
                    st.rerun()

    render_cards(results, low_stock_threshold)


# --------------------------------------------------------------------------
# Tab: Upload File
# --------------------------------------------------------------------------
def render_upload_tab() -> None:
    st.markdown('<div class="section-title">Upload inventory file</div>', unsafe_allow_html=True)
    st.caption("Column headers can vary — item name, quantity, and price are auto-detected.")

    uploaded_file = st.file_uploader("Upload .xlsx or .xls", type=["xlsx", "xls"])
    uploader_name = st.text_input("Your name (tagged on this upload)", value="")

    if uploaded_file is not None:
        try:
            raw_df = pd.read_excel(uploaded_file)
        except Exception as e:
            st.error(f"Could not read the Excel file: {e}")
            raw_df = None

        if raw_df is not None:
            mapped_df, missing = map_columns(raw_df)
            if missing:
                st.error(
                    "Could not confidently detect these required columns: "
                    f"**{', '.join(missing)}**.\n\n"
                    f"Detected headers in your file: {list(raw_df.columns)}"
                )
            else:
                st.success(f"Detected {len(mapped_df)} valid rows.")
                st.dataframe(mapped_df.head(5), use_container_width=True, hide_index=True)
                if st.button("Confirm & Save to Database", type="primary", use_container_width=True):
                    n = upsert_items(mapped_df, updated_by=uploader_name.strip() or "Unknown")
                    st.success(f"Saved {n} items to the shared database.")
                    st.rerun()

    st.divider()

    df = get_all_items()
    if not df.empty:
        st.markdown('<div class="section-title">Export current inventory</div>', unsafe_allow_html=True)
        excel_bytes = build_export_excel(df)
        st.download_button(
            "⬇️ Download as Excel",
            data=excel_bytes,
            file_name=f"inventory_export_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

        with st.expander("Manage data"):
            item_to_delete = st.selectbox(
                "Remove a single item", options=[""] + sorted(df["item_name"].tolist())
            )
            if item_to_delete and st.button(f"Delete '{item_to_delete}'"):
                delete_item(item_to_delete)
                st.success(f"Deleted '{item_to_delete}'.")
                st.rerun()

            st.caption("⚠️ Danger zone — clears the shared database for all partners.")
            if st.button("Clear entire database"):
                clear_all_items()
                st.success("Database cleared.")
                st.rerun()

    st.divider()
    if st.button("Log out", use_container_width=True):
        st.session_state["authenticated"] = False
        st.rerun()


# --------------------------------------------------------------------------
# Tab: Quick Summary
# --------------------------------------------------------------------------
def render_summary_tab() -> None:
    if "low_stock_threshold" not in st.session_state:
        st.session_state["low_stock_threshold"] = LOW_STOCK_THRESHOLD
    low_stock_threshold = float(st.session_state["low_stock_threshold"])
    metrics = get_metrics(low_stock_threshold=low_stock_threshold)

    if metrics["total_unique_items"] == 0:
        st.markdown(
            '<div class="empty-state">📊<br>No data yet.<br>'
            'Upload an inventory file to see your store summary.</div>',
            unsafe_allow_html=True,
        )
        return

    last_updated = metrics["last_updated"]
    if last_updated:
        try:
            last_updated = datetime.fromisoformat(last_updated).strftime("%d %b, %I:%M %p")
        except Exception:
            pass

    st.markdown(
        f"""
        <div class="kpi-grid">
            <div class="kpi-card">
                <div class="kpi-label">Total Items</div>
                <div class="kpi-value">{metrics['total_unique_items']:,}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Total Stock</div>
                <div class="kpi-value">{metrics['total_quantity']:,.0f}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Store Value</div>
                <div class="kpi-value">{CURRENCY_SYMBOL}{metrics['total_valuation']:,.0f}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Last Updated</div>
                <div class="kpi-value" style="font-size:0.95rem;">{last_updated or '—'}</div>
            </div>
        </div>
        <div class="kpi-grid">
            <div class="kpi-card">
                <div class="kpi-label">⚠️ Low Stock</div>
                <div class="kpi-value">{metrics['low_stock_count']:,}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">🚫 Out of Stock</div>
                <div class="kpi-value">{metrics['out_of_stock_count']:,}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    df = get_all_items()
    df["line_value"] = df["quantity"] * df["price"]

    st.markdown('<div class="section-title">Top Items by Value</div>', unsafe_allow_html=True)
    top_n = min(10, len(df))
    top_df = df.sort_values("line_value", ascending=False).head(top_n)
    fig = px.bar(
        top_df, x="item_name", y="line_value",
        labels={"item_name": "", "line_value": f"Value ({CURRENCY_SYMBOL})"},
    )
    fig.update_layout(
        xaxis_tickangle=-40, height=320,
        margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(size=11),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


# --------------------------------------------------------------------------
# Main app
# --------------------------------------------------------------------------
def main():
    init_db()
    inject_custom_css()
    check_authentication()

    st.markdown(
        f"""
        <div class="app-topbar">
            <div>
                <div class="app-title">📦 {STORE_NAME}</div>
                <div class="app-subtitle">Partner inventory app</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_inventory, tab_search, tab_upload, tab_summary = st.tabs(
        ["📦 Inventory", "🔍 Search", "📤 Upload", "📊 Summary"]
    )

    with tab_inventory:
        render_inventory_tab()
    with tab_search:
        render_search_tab()
    with tab_upload:
        render_upload_tab()
    with tab_summary:
        render_summary_tab()


if __name__ == "__main__":
    main()
