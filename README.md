# 📦 Store Inventory — Mobile Partner App

A mobile-first inventory dashboard for general store partners, built with
Streamlit. It's designed to be opened on an Android phone and feel like a
native app: PIN lock screen, no browser chrome, card-based item list, and a
top tab bar for navigation.

**Features**
- PIN-protected access (shared partner PIN, no per-user accounts)
- Upload an Excel file and the app auto-detects item name / quantity / price
  columns, even if your headers vary ("Qty" vs "Stock" vs "Total No.", etc.)
- Product cards with price, quantity, and color-coded stock badges
  (Green = healthy, Yellow = moderate, Red = low/out of stock)
- Fast search and filter (All / Low Stock / Out of Stock)
- Quick summary with total items, total stock, total store value, and
  low/out-of-stock counts
- Export the current inventory back out to Excel
- Data is stored in a local SQLite file (`inventory.db`), shared by all
  partners who use the same deployed app

---

## 1. Project structure

```
.
├── app.py             # Streamlit app: UI, tabs, CSS, auth
├── db_helper.py        # SQLite read/write/search helpers
├── requirements.txt
├── .gitignore
└── README.md
```

---

## 2. Local setup

**Requirements:** Python 3.9+

```bash
# 1. Clone your repo and enter it
git clone <your-repo-url>
cd <your-repo>

# 2. Create and activate a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set your access PIN (see section 3 below)

# 5. Run the app
streamlit run app.py
```

The app opens at `http://localhost:8501`. On your phone, connect to the
same Wi-Fi network as your computer and open `http://<your-computer-ip>:8501`
to test the mobile layout on a real device before deploying.

---

## 3. Setting up `APP_PIN`

The app will not run without a PIN configured. You have two options:

**Option A — Local secrets file (recommended for local dev)**

Create `.streamlit/secrets.toml` in the project root (this file is already
in `.gitignore`, so it will never be committed):

```toml
APP_PIN = "4821"
```

**Option B — Environment variable**

```bash
export APP_PIN="4821"          # Windows (PowerShell): $env:APP_PIN="4821"
streamlit run app.py
```

Optional extra settings (also via `secrets.toml` or env vars):

```toml
APP_PIN = "4821"
```

```bash
export CURRENCY_SYMBOL="₹"     # defaults to ₹
export STORE_NAME="My General Store"   # shown in the app header
```

Pick a PIN that's easy for partners to remember but not written on a sticky
note taped to the register. Everyone shares the same PIN — this is
access control for casual protection, not a real multi-user auth system.

---

## 4. Deploying to Streamlit Community Cloud

1. Push this repo to GitHub (public or private).
2. Go to [share.streamlit.io](https://share.streamlit.io) and sign in.
3. Click **New app**, select your repo, branch, and set the main file path
   to `app.py`.
4. Before (or after) the first deploy, open **App settings → Secrets** and
   paste:
   ```toml
   APP_PIN = "4821"
   STORE_NAME = "My General Store"
   ```
5. Click **Deploy**. You'll get a public URL like:
   `https://your-app-name.streamlit.app`

**Important limitation:** Streamlit Community Cloud's filesystem is
ephemeral — the app can sleep or redeploy, and `inventory.db` can be reset
when that happens. For a store's real inventory data, treat this as
acceptable only if you're comfortable re-uploading the Excel file
periodically, or plan to migrate to a persistent database (e.g. Turso,
Supabase Postgres, or a mounted volume on a different host) once the data
matters enough to protect.

---

## 5. Turning the deployed app into an Android `.apk`

Once your app is live at a public HTTPS URL (from step 4), you can wrap it
into an installable Android app in a few minutes using either of these free
tools. Both just wrap your URL in a WebView/Trusted Web Activity shell —
they do **not** make the app work offline or change how it runs.

### Option A — WebIntoApp (simplest, no manifest needed)

1. Go to [webintoapp.com](https://webintoapp.com) and create a free account.
2. Click **Create New App**.
3. Enter your Streamlit app URL (e.g. `https://your-app-name.streamlit.app`).
4. Set the app name and upload an icon (512×512 PNG works well — a simple
   📦 box icon or your store logo).
5. Under app settings, disable pull-to-refresh and enable "fullscreen" /
   "hide address bar" if offered, so it feels native.
6. Click **Build** and wait for the `.apk` to generate.
7. Download the `.apk` and either:
   - Send it directly to partners' phones (they'll need to enable
     "Install unknown apps" for their file manager/browser), or
   - Upload it to Google Play Console if you want it distributed through
     the Play Store (requires a one-time $25 developer account fee).

### Option B — PWABuilder (Google/Microsoft-backed, more configurable)

1. Go to [pwabuilder.com](https://www.pwabuilder.com).
2. Enter your Streamlit app URL and click **Start**.
3. PWABuilder will score your site as a Progressive Web App. Streamlit apps
   don't ship a web manifest by default, so PWABuilder will offer to
   auto-generate one for you — accept the generated manifest, set the app
   name, theme color (e.g. `#2563eb` to match this app's blue), and icon.
4. Go to the **Android** package tab, choose **Trusted Web Activity (TWA)**,
   and click **Generate Package**.
5. Download the resulting `.apk` (or `.aab` if you're publishing to Play
   Store) and install/distribute it the same way as Option A.

### Practical notes for partners' phones

- Either method produces a real, installable `.apk` — no Play Store account
  is required just to install it on a phone directly.
- The app still needs an internet connection every time it's opened (it's
  a live web app inside a wrapper, not an offline app).
- If you rename or move the deployed Streamlit URL later, the wrapped app
  will break — repackage a new `.apk` if that happens.
- Icon and splash screen are cosmetic only; all the actual UI (tabs, cards,
  PIN lock) is what you already see in the browser.

---

## 6. Notes on the auto-detected Excel columns

The uploader tries to match your spreadsheet's headers against common
variants for three fields:

| Field | Recognized header examples |
|---|---|
| Item name | Item Name, Product, Description, SKU, Name |
| Quantity | Qty, Stock, Total No., Units, In Stock |
| Price | Price, Cost, Unit Price, Rate, Selling Price |

If none of your columns match, the app tells you exactly which fields it
couldn't find and lists your actual column headers, so you can rename them
and re-upload.

Uploading a file with an item name that already exists **overwrites** that
item's quantity and price — it does not add a duplicate row.
# store-inventory-app
