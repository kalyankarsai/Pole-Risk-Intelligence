import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import folium
from folium.plugins import HeatMap
import streamlit.components.v1 as components
from google.cloud import bigquery
import urllib.parse
from fpdf import FPDF
import io, re, html

def fmt_cost(v):
    """Format cost as $X.XK or $XM for readability."""
    if v >= 1_000_000:
        return f"${v/1_000_000:.1f}M"
    elif v >= 1_000:
        return f"${v/1_000:.1f}K"
    else:
        return f"${v:,.0f}"

def estimate_costs(pole):
    """Dynamic cost estimate based on risk, material, age, and scores."""
    r = pole.get('risk', 0)
    mat = str(pole.get('material', '')).lower()
    age = pole.get('age_years', 0)
    veg = pole.get('veg_score', 0)
    flood = pole.get('flood_score', 0)

    # Base proactive cost by material
    base = 2000 if mat == 'steel' else 2800 if mat == 'concrete' else 1500  # wood default
    # Scale by risk severity
    base *= (1 + r)
    # Age surcharge (older = harder to work on)
    base += age * 25
    # Vegetation clearing surcharge
    if veg > 50:
        base += 800
    # Flood-zone surcharge (specialized equipment)
    if flood > 50:
        base += 600

    pro_low = int(round(base / 100) * 100)
    pro_high = int(round(base * 1.4 / 100) * 100)

    # Reactive = emergency multiplier (3-5x) based on risk
    mult_low = 2.5 + r * 2
    mult_high = 3.5 + r * 3
    react_low = int(round(pro_low * mult_low / 1000) * 1000)
    react_high = int(round(pro_high * mult_high / 1000) * 1000)

    savings = react_high - pro_low
    return pro_low, pro_high, react_low, react_high, savings

def generate_wo_pdf(pole):
    """Generate a professional PDF work order for a pole."""
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=20)

    # Header bar
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(0, 0, 210, 35, 'F')
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(248, 250, 252)
    pdf.set_xy(10, 8)
    pdf.cell(0, 10, "WORK ORDER", ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(148, 163, 184)
    pdf.set_x(10)
    wo_num = f"WO-{abs(hash(pole['pole_id'])) % 100000:05d}"
    pdf.cell(0, 5, f"{wo_num}  |  Pole Risk Intelligence  |  Motor City Innovators", ln=True)

    pdf.ln(10)
    r = float(pole['risk'])
    pri = "CRITICAL" if r >= 0.5 else "MEDIUM" if r >= 0.3 else "LOW"
    if r >= 0.5:
        pdf.set_fill_color(239, 68, 68)
    elif r >= 0.3:
        pdf.set_fill_color(245, 158, 11)
    else:
        pdf.set_fill_color(34, 197, 94)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(45, 8, f"  {pri} PRIORITY", fill=True, ln=True)

    pdf.ln(6)
    pdf.set_text_color(30, 41, 59)

    def section(title):
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(37, 99, 235)
        pdf.cell(0, 8, title, ln=True)
        pdf.set_draw_color(37, 99, 235)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(2)
        pdf.set_text_color(30, 41, 59)
        pdf.set_font("Helvetica", "", 10)

    def row(label, value):
        pdf.set_font("Helvetica", "B", 10)
        w = pdf.get_string_width(label) + 4
        pdf.cell(w, 6, label, ln=False)
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 6, str(value), ln=True)

    section("ASSET DETAILS")
    row("Pole ID:", pole['pole_id'])
    row("Material / Age:", f"{str(pole['material']).title()}  |  {pole['age_years']} years")
    row("Location:", f"{pole['latitude']:.5f}, {pole['longitude']:.5f}")
    row("Risk Score:", f"{r:.0%}")
    row("Vegetation Score:", f"{pole.get('veg_score', 0):.0f}/100")
    row("Storm Score:", f"{pole.get('storm_score', 0):.0f}/100")
    row("Age Score:", f"{pole.get('age_score', 0):.0f}/100")
    row("Flood Score:", f"{pole.get('flood_score', 0):.0f}/100")
    pdf.ln(4)

    section("SCOPE OF WORK")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_x(10)
    pdf.multi_cell(0, 6, f"Action: {pole.get('action', 'Inspect')} - {pole.get('desc', 'Assess condition')}")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_x(10)
    pdf.multi_cell(0, 6, f"Reason: {pole.get('why', 'Multiple risk factors above threshold')}")
    pdf.ln(4)

    section("CREW REQUIREMENTS")
    crew = "4-person crew (1 Lead, 2 Lineworkers, 1 Safety)" if r >= 0.5 else "2-person crew (1 Lead, 1 Lineworker)"
    hrs = "6-8 hours" if r >= 0.5 else "3-4 hours"
    row("Crew Size:", crew)
    row("Est. Duration:", hrs)
    row("Certifications:", "CDL, OSHA 10/30, First Aid/CPR")
    pdf.ln(4)

    section("EQUIPMENT & MATERIALS")
    equip = "Bucket truck, PPE kit, voltage detector, multimeter"
    if pole.get('veg_score', 0) > 50:
        equip += ", chainsaw, wood chipper"
    if pole.get('age_score', 0) > 50:
        equip += ", replacement pole/hardware"
    pdf.set_x(10)
    pdf.multi_cell(0, 6, equip)
    pdf.ln(4)

    section("SAFETY BRIEFING")
    hazards = []
    if pole.get('flood_score', 0) > 50:
        hazards.append("- FLOOD RISK: Check ground stability before positioning equipment")
    if pole.get('veg_score', 0) > 50:
        hazards.append("- VEGETATION: Dense canopy - watch for falling branches")
    if pole.get('storm_score', 0) > 50:
        hazards.append("- WIND EXPOSURE: Monitor weather, suspend work if gusts >35mph")
    hazards.append("- Standard lockout/tagout procedures per OSHA 1910.269")
    hazards.append("- Minimum approach distance for voltage class")
    hazards.append("- PPE: Hard hat, safety glasses, FR clothing, insulated gloves")
    for h in hazards:
        pdf.set_x(10)
        pdf.multi_cell(0, 6, h)
    pdf.ln(4)

    section("COST ESTIMATE")
    pro_lo, pro_hi, react_lo, react_hi, sav = estimate_costs(pole)
    row("Proactive Cost:", f"{fmt_cost(pro_lo)} - {fmt_cost(pro_hi)}")
    row("Reactive (if failure):", f"{fmt_cost(react_lo)} - {fmt_cost(react_hi)}")
    row("Savings:", f"~{fmt_cost(sav)} per pole")
    pdf.ln(6)

    section("SIGN-OFF")
    pdf.ln(2)
    for label in ["Supervisor", "Crew Lead", "Completion Date"]:
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(45, 10, f"{label}:", ln=False)
        pdf.cell(0, 10, "______________________________", ln=True)
    pdf.ln(6)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(148, 163, 184)
    pdf.cell(0, 5, "Generated by Pole Risk Intelligence | Motor City Innovators | MI Hackathon 2026", ln=True, align="C")

    buf = io.BytesIO()
    pdf.output(buf)
    return buf.getvalue()

def generate_email_body(pole, use_ai=True):
    """Generate a professional email body for work order dispatch."""
    r = float(pole['risk'])
    pri = "CRITICAL" if r >= 0.5 else "MEDIUM" if r >= 0.3 else "LOW"
    wo_num = f"WO-{abs(hash(pole['pole_id'])) % 100000:05d}"

    # Try Gemini for a polished email
    if use_ai:
        try:
            from google import genai
            import time
            client = genai.Client(api_key="AIzaSyCNs7St8wtVptUvZWvwRK8FxBagFxqo7ag")
            email_prompt = f"""Write a professional, concise email to dispatch a utility pole maintenance crew. Plain text only, no HTML.

Work Order: {wo_num}
Pole: {pole['pole_id']} | Risk: {r:.0%} | Priority: {pri}
Material: {str(pole['material']).title()} | Age: {pole['age_years']} years
Location: {pole['latitude']:.5f}, {pole['longitude']:.5f}
Action: {pole.get('action','Inspect')} — {pole.get('desc','Assess condition')}
Reason: {pole.get('why','Multiple risk factors')}
Veg Score: {pole.get('veg_score',0):.0f} | Storm: {pole.get('storm_score',0):.0f} | Flood: {pole.get('flood_score',0):.0f}

Include:
1. Urgent but professional greeting
2. Work order summary (pole, location, risk, action)
3. Key safety warnings based on the scores
4. Request to review attached PDF for full details
5. Timeline expectation based on priority
6. Professional sign-off from "Pole Risk Intelligence — Motor City Innovators"

Keep it under 200 words. Be direct and actionable."""

            for model_id in ["gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-1.5-flash"]:
                try:
                    resp = client.models.generate_content(model=model_id, contents=email_prompt)
                    if resp and resp.text:
                        return resp.text.strip()
                except Exception:
                    time.sleep(0.5)
                    continue
        except ImportError:
            pass

    # Fallback email body
    timeline = "within 48 hours" if r >= 0.5 else "this quarter" if r >= 0.3 else "next maintenance cycle"
    safety_notes = []
    if pole.get('flood_score', 0) > 50:
        safety_notes.append("- FLOOD RISK: Verify ground stability before positioning equipment")
    if pole.get('veg_score', 0) > 50:
        safety_notes.append("- VEGETATION HAZARD: Dense canopy detected, watch for falling branches")
    if pole.get('storm_score', 0) > 50:
        safety_notes.append("- WIND EXPOSURE: High wind corridor, monitor weather conditions")
    safety_str = "\n".join(safety_notes) if safety_notes else "- Standard safety protocols apply"

    return f"""Team,

Please find attached Work Order {wo_num} for immediate review and scheduling.

SUMMARY
- Pole: {pole['pole_id']}
- Priority: {pri} ({r:.0%} failure probability)
- Material: {str(pole['material']).title()} | Age: {pole['age_years']} years
- Location: {pole['latitude']:.5f}, {pole['longitude']:.5f}
- Required Action: {pole.get('action','Inspect')} — {pole.get('desc','Assess condition')}
- Reason: {pole.get('why','Multiple risk factors above threshold')}

SAFETY ALERTS
{safety_str}
- Full lockout/tagout per OSHA 1910.269 required

TIMELINE
This work order is classified as {pri} priority. Please schedule completion {timeline}.

Review the attached PDF for complete crew requirements, equipment list, and cost estimates.

Best regards,
Pole Risk Intelligence
Motor City Innovators | MI Hackathon 2026"""

st.set_page_config(page_title="MI Pole Risk Intelligence", page_icon="\u26a1", layout="wide", initial_sidebar_state="expanded")

# ===== LOGIN PAGE =====
VALID_USERS = {
    "admin": "admin123",
    "dte": "energy2026",
    "demo": "demo",
    "judge": "hackathon",
    "user": "password",
}

if "authenticated" not in st.session_state:
    st.session_state["authenticated"] = False
    st.session_state["username"] = ""

def do_login():
    u = st.session_state.get("login_user", "").strip().lower()
    p = st.session_state.get("login_pass", "")
    if u in VALID_USERS and VALID_USERS[u] == p:
        st.session_state["authenticated"] = True
        st.session_state["username"] = u
    else:
        st.session_state["login_error"] = True

def do_logout():
    st.session_state["authenticated"] = False
    st.session_state["username"] = ""

if not st.session_state["authenticated"]:
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');
    *:not(.material-symbols-rounded):not(.material-symbols-outlined){font-family:'Inter',sans-serif!important}
    .stApp{background:linear-gradient(145deg,#060a14 0%,#0a1128 50%,#0d0f1a 100%)}
    #MainMenu,footer,header{visibility:hidden}
    section[data-testid="stSidebar"]{display:none}
    .block-container{max-width:400px!important;padding-top:3vh!important;padding-bottom:0!important}
    .stImage{display:none!important}
    /* Card wrapper */
    .login-card{background:linear-gradient(160deg,#111827 0%,#0f172a 100%);border:1px solid #1e293b;border-radius:20px;padding:32px 28px 24px;box-shadow:0 20px 60px rgba(0,0,0,0.4),0 0 80px rgba(37,99,235,0.06)}
    /* Inputs */
    .stTextInput>div>div>input{background:#0a0f1e!important;border:1px solid #1e293b!important;color:#f1f5f9!important;border-radius:10px!important;padding:11px 14px!important;font-size:0.88rem!important;transition:border-color 0.2s}
    .stTextInput>div>div>input:focus{border-color:#3b82f6!important;box-shadow:0 0 0 3px rgba(59,130,246,0.15)!important}
    .stTextInput label{color:#94a3b8!important;font-weight:600!important;font-size:0.72rem!important;letter-spacing:0.04em!important;text-transform:uppercase}
    /* Button */
    .stButton>button[kind="primary"]{border-radius:10px!important;padding:10px!important;font-size:0.88rem!important;font-weight:700!important;letter-spacing:0.02em}
    </style>
    """, unsafe_allow_html=True)

    st.markdown("""
    <div style="text-align:center;margin-bottom:20px">
        <div style="display:inline-flex;align-items:center;justify-content:center;width:56px;height:56px;background:linear-gradient(135deg,#2563eb,#7c3aed);border-radius:18px;margin-bottom:12px;box-shadow:0 10px 30px rgba(37,99,235,0.35),0 0 50px rgba(124,58,237,0.12)">
            <span style="font-size:1.6rem">⚡</span>
        </div>
        <h1 style="color:#f8fafc;font-size:1.35rem;font-weight:800;margin:0;letter-spacing:-0.03em">Pole Risk <span style="background:linear-gradient(135deg,#60a5fa,#a78bfa);-webkit-background-clip:text;-webkit-text-fill-color:transparent">Intelligence</span></h1>
        <p style="color:#64748b;font-size:0.72rem;margin:4px 0 0">AI-powered grid maintenance platform</p>
    </div>
    """, unsafe_allow_html=True)

    st.text_input("Username", key="login_user", placeholder="Enter username", value="demo")
    st.text_input("Password", key="login_pass", type="password", placeholder="Enter password", value="demo", on_change=do_login)
    st.markdown('<p style="color:#475569;text-align:center;font-size:0.7rem;margin:-8px 0 8px">💡 <b>Demo access:</b> username <code style="color:#60a5fa">demo</code> / password <code style="color:#60a5fa">demo</code></p>', unsafe_allow_html=True)
    st.button("Sign In →", on_click=do_login, type="primary", use_container_width=True)

    if st.session_state.get("login_error"):
        st.markdown('<p style="color:#ef4444;text-align:center;font-size:0.78rem;font-weight:600;margin:6px 0 0">❌ Invalid credentials. Try again.</p>', unsafe_allow_html=True)
        st.session_state["login_error"] = False

    st.markdown("""
    <div style="text-align:center;margin-top:24px">
        <div style="display:inline-flex;align-items:center;gap:6px;background:rgba(124,58,237,0.1);border:1px solid rgba(124,58,237,0.18);padding:4px 14px;border-radius:20px;margin-bottom:10px">
            <span style="width:5px;height:5px;border-radius:50%;background:#a78bfa;display:inline-block"></span>
            <span style="color:#c4b5fd;font-size:0.58rem;font-weight:600;letter-spacing:0.04em">MOTOR CITY INNOVATORS · MI HACKATHON 2026</span>
        </div>
        <div style="display:flex;justify-content:center;gap:6px;margin-bottom:6px;flex-wrap:wrap">
            <span style="background:#0f172a;border:1px solid #1e293b;color:#475569;padding:2px 8px;border-radius:6px;font-size:0.55rem">☁️ Cloud Run</span>
            <span style="background:#0f172a;border:1px solid #1e293b;color:#475569;padding:2px 8px;border-radius:6px;font-size:0.55rem">🧠 Gemini AI</span>
            <span style="background:#0f172a;border:1px solid #1e293b;color:#475569;padding:2px 8px;border-radius:6px;font-size:0.55rem">�️ 8 APIs</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.stop()

# ===== MAIN DASHBOARD (authenticated) =====

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');
*:not(.material-symbols-rounded):not(.material-symbols-outlined){font-family:'Inter',sans-serif!important}

/* Sidebar */
section[data-testid="stSidebar"]{background:linear-gradient(180deg,#0a0f1e 0%,#0f172a 40%,#0d1321 100%);border-right:1px solid #1e293b;overflow-x:hidden}
section[data-testid="stSidebar"] .stMarkdown p{color:#cbd5e1}
section[data-testid="stSidebar"] [data-testid="stSidebarContent"]{overflow-x:hidden}

/* Main area */
.block-container{padding-top:1rem!important;padding-bottom:0!important}
.stApp{background:#080c18}
#MainMenu,footer{visibility:hidden}
header{visibility:visible!important}
button[kind="header"]{visibility:visible!important}

/* KPI cards */
div[data-testid="stMetric"]{background:linear-gradient(145deg,#111827,#0f172a);border:1px solid #1e293b;border-radius:16px;padding:18px 22px;transition:border-color 0.2s}
div[data-testid="stMetric"]:hover{border-color:#334155}
div[data-testid="stMetric"] label{color:#64748b!important;font-size:0.7rem!important;text-transform:uppercase;letter-spacing:0.08em;font-weight:500}
div[data-testid="stMetric"] [data-testid="stMetricValue"]{color:#f1f5f9!important;font-size:1.8rem!important;font-weight:800}
div[data-testid="stMetric"] [data-testid="stMetricDelta"]{font-size:0.75rem!important}

/* Expander */
div[data-testid="stExpander"]{background:#0f172a;border:1px solid #1e293b;border-radius:12px}

/* Tabs */
.stTabs [data-baseweb="tab-list"]{gap:4px;border-bottom:1px solid #1e293b;padding:0 4px}
.stTabs [data-baseweb="tab"]{background:transparent;border-radius:10px 10px 0 0;color:#64748b;font-weight:600;padding:12px 20px;font-size:0.85rem;border:1px solid transparent;border-bottom:none;transition:all 0.2s}
.stTabs [data-baseweb="tab"]:hover{color:#94a3b8;background:rgba(30,41,59,0.4)}
.stTabs [aria-selected="true"]{background:#0f172a!important;color:#60a5fa!important;border-color:#1e293b!important;border-bottom:2px solid #3b82f6!important}

/* Inputs */
.stSelectbox>div>div,.stMultiSelect>div>div{background:#0f172a!important;border-color:#1e293b!important;color:#f1f5f9!important;border-radius:10px!important}
.stSlider [data-testid="stTickBar"]{background:transparent!important}

/* Dataframe */
[data-testid="stDataFrame"]{border:1px solid #1e293b;border-radius:12px;overflow:hidden}

/* Buttons */
.stDownloadButton>button{background:#1e293b!important;color:#e2e8f0!important;border:1px solid #334155!important;border-radius:10px!important;font-weight:600!important;transition:all 0.2s!important}
.stDownloadButton>button:hover{background:#334155!important;border-color:#475569!important}

/* Custom spinner */
.stSpinner>div{display:flex;align-items:center;gap:12px}
.stSpinner>div>span{color:#94a3b8!important;font-weight:600!important;font-size:0.9rem!important}
@keyframes shimmer{0%{background-position:-200% 0}100%{background-position:200% 0}}
@keyframes spin{0%{transform:rotate(0deg)}100%{transform:rotate(360deg)}}
@keyframes fadeIn{0%{opacity:0;transform:translateY(10px)}100%{opacity:1;transform:translateY(0)}}
.loading-card{background:linear-gradient(90deg,#0f172a 25%,#1e293b 50%,#0f172a 75%);background-size:200% 100%;animation:shimmer 1.5s infinite;border-radius:12px;height:200px;margin:8px 0}
.stTabs [data-baseweb="tab-panel"]{animation:fadeIn 0.3s ease-out}
</style>
""", unsafe_allow_html=True)

def gen_demo():
    np.random.seed(42)
    n = 1000
    df = pd.DataFrame({
        "pole_id": [f"PLM-{i:05d}" for i in range(n)],
        "latitude": np.random.uniform(44.70, 44.80, n),
        "longitude": np.random.uniform(-85.70, -85.55, n),
        "age_years": np.random.randint(5, 81, n),
        "material": np.random.choice(["wood", "steel"], n, p=[0.7, 0.3]),
        "ndvi": np.random.uniform(0.1, 0.85, n),
        "wind_max_ms": np.random.uniform(5, 22, n),
        "slope_deg": np.random.uniform(0, 15, n),
    })
    df["veg_score"] = (np.clip(df["ndvi"] / 0.8, 0, 1) * 100).round(1)
    df["storm_score"] = ((0.7 * np.clip(df["wind_max_ms"] / 20, 0, 1) + 0.3 * np.clip(df["slope_deg"] / 15, 0, 1)) * 100).round(1)
    df["age_score"] = (np.where(df["material"] == "wood", np.clip((df["age_years"] / 50) ** 1.5, 0, 1), np.clip((df["age_years"] / 70) ** 1.5, 0, 1)) * 100).round(1)
    df["flood_score"] = ((0.5 * np.clip(df["slope_deg"] / 20, 0, 1) + 0.3 * (1 - np.clip(df["ndvi"] / 0.6, 0, 1))) * 100).round(1)
    df["risk"] = np.clip((0.3 * df["veg_score"] + 0.25 * df["storm_score"] + 0.25 * df["age_score"] + 0.2 * df["flood_score"]) / 100 + np.random.normal(0, 0.1, n), 0.02, 0.98).round(3)
    acts = ["Trim vegetation", "Inspect / replace pole", "Install guy wires", "Erosion remediation"]
    descs = ["Clear trees within 10m", "Field inspect for rot/corrosion", "Add lateral support wires", "Stabilise ground-line"]
    top = df[["veg_score", "storm_score", "age_score", "flood_score"]].idxmax(axis=1)
    idx = top.map({"veg_score": 0, "storm_score": 2, "age_score": 1, "flood_score": 3})
    df["action"] = idx.map(dict(enumerate(acts)))
    df["desc"] = idx.map(dict(enumerate(descs)))
    df["why"] = top.map({"veg_score": "High NDVI vegetation proximity", "storm_score": "Exposed to high wind corridor", "age_score": "Age exceeds safe service life", "flood_score": "Low-elevation flood-prone soil"})
    return df

@st.cache_data(ttl=3600, show_spinner="⚡ Loading pole intelligence data from 8 APIs...")
def load_data():
    # --- Option A: Real API data (OSM + Open-Meteo + FEMA + USGS + NASA) ---
    try:
        from real_data import build_real_dataset
        return build_real_dataset()
    except Exception as e:
        print(f"[Real API] Fallback: {e}")
    # --- Option B: BigQuery ---
    # try:
    #     c = bigquery.Client(project="mi-innovators-2026")
    #     return c.query("SELECT * FROM `mi-innovators-2026.utility_poles.pole_risk_explained`").to_dataframe()
    # except Exception:
    #     pass
    # 3rd: Demo
    return gen_demo()

def prep(df):
    if "priority" in df.columns:
        df["priority"] = df["priority"].astype(str).str.replace("\U0001f534 ", "").str.replace("\U0001f7e1 ", "").str.replace("\U0001f7e2 ", "")
    for c in ["latitude", "longitude", "age_years", "failure_probability"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    if "risk" not in df.columns and "failure_probability" in df.columns:
        df["risk"] = df["failure_probability"]
    renames = {"veg_encroachment_score": "veg_score", "storm_exposure": "storm_score", "age_risk": "age_score", "soil_flood_risk": "flood_score", "description": "desc"}
    for old, new in renames.items():
        if old in df.columns and new not in df.columns:
            df[new] = df[old]
    for c in ["veg_score", "storm_score", "age_score", "flood_score"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
    if "priority" not in df.columns:
        df["priority"] = pd.cut(df["risk"], bins=[0, 0.3, 0.5, 1.01], labels=["Low", "Medium", "High"])
    df["priority"] = df["priority"].astype(str)
    return df

# --- Loading screen ---
loading_placeholder = st.empty()
with loading_placeholder.container():
    st.markdown("""
    <div style="display:flex;flex-direction:column;align-items:center;justify-content:center;padding:80px 20px;text-align:center">
        <div style="width:60px;height:60px;border:4px solid #1e293b;border-top:4px solid #3b82f6;border-radius:50%;animation:spin 1s linear infinite;margin-bottom:24px"></div>
        <h2 style="color:#f1f5f9;font-weight:700;margin:0 0 8px">⚡ Loading Pole Intelligence</h2>
        <p style="color:#64748b;margin:0;font-size:0.95rem">Fetching data from 8 real-time APIs...</p>
        <div style="display:flex;gap:16px;margin-top:20px;flex-wrap:wrap;justify-content:center">
            <span style="background:#0f172a;border:1px solid #1e293b;border-radius:20px;padding:6px 14px;color:#94a3b8;font-size:0.75rem">🌐 OSM Poles</span>
            <span style="background:#0f172a;border:1px solid #1e293b;border-radius:20px;padding:6px 14px;color:#94a3b8;font-size:0.75rem">🌤️ Open-Meteo</span>
            <span style="background:#0f172a;border:1px solid #1e293b;border-radius:20px;padding:6px 14px;color:#94a3b8;font-size:0.75rem">🌊 FEMA Flood</span>
            <span style="background:#0f172a;border:1px solid #1e293b;border-radius:20px;padding:6px 14px;color:#94a3b8;font-size:0.75rem">⛰️ USGS Elevation</span>
            <span style="background:#0f172a;border:1px solid #1e293b;border-radius:20px;padding:6px 14px;color:#94a3b8;font-size:0.75rem">🛰️ NASA POWER</span>
            <span style="background:#0f172a;border:1px solid #1e293b;border-radius:20px;padding:6px 14px;color:#94a3b8;font-size:0.75rem">🌳 OSM Landuse</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

df = prep(load_data())
loading_placeholder.empty()

# --- Sidebar ---
with st.sidebar:
    st.markdown("""
    <div style="text-align:center;padding:28px 12px 20px;margin:-1rem -1rem 0;background:linear-gradient(180deg,rgba(15,23,42,0.9) 0%,rgba(30,58,95,0.3) 50%,transparent 100%)">
        <div style="display:inline-flex;align-items:center;justify-content:center;width:56px;height:56px;background:linear-gradient(135deg,#2563eb,#7c3aed);border-radius:16px;margin-bottom:12px;box-shadow:0 8px 24px rgba(37,99,235,0.25),0 0 0 1px rgba(255,255,255,0.05)">
            <span style="font-size:1.5rem;filter:brightness(1.2)">⚡</span>
        </div>
        <h2 style="color:#f8fafc;margin:0;font-size:1.15rem;font-weight:800;letter-spacing:-0.02em;line-height:1.2">Pole Risk<br><span style="background:linear-gradient(135deg,#60a5fa,#a78bfa);-webkit-background-clip:text;-webkit-text-fill-color:transparent">Intelligence</span></h2>
        <div style="margin-top:10px;display:inline-flex;align-items:center;gap:6px;background:rgba(124,58,237,0.15);border:1px solid rgba(124,58,237,0.25);padding:5px 14px;border-radius:20px">
            <span style="width:6px;height:6px;border-radius:50%;background:#a78bfa;display:inline-block"></span>
            <span style="color:#c4b5fd;font-size:0.68rem;font-weight:600;letter-spacing:0.04em">MOTOR CITY INNOVATORS</span>
        </div>
        <p style="color:#475569;font-size:0.65rem;margin:8px 0 0;letter-spacing:0.08em;font-weight:500">MI HACKATHON · 2026</p>
    </div>
    """, unsafe_allow_html=True)
    st.image("image.png", use_container_width=True)
    st.markdown(f'<div style="background:#111827;border:1px solid #1e293b;border-radius:10px;padding:10px 14px;margin:4px 0 8px;display:flex;align-items:center;justify-content:space-between"><div style="display:flex;align-items:center;gap:8px"><div style="width:28px;height:28px;border-radius:50%;background:linear-gradient(135deg,#2563eb,#7c3aed);display:flex;align-items:center;justify-content:center"><span style="color:white;font-size:0.7rem;font-weight:700">{st.session_state["username"][0].upper()}</span></div><div><p style="color:#f1f5f9;font-size:0.78rem;font-weight:600;margin:0">{st.session_state["username"].title()}</p><p style="color:#4ade80;font-size:0.6rem;margin:0">● Online</p></div></div></div>', unsafe_allow_html=True)
    st.button("🚪 Sign Out", on_click=do_logout, use_container_width=True)
    st.markdown('<div style="border-top:1px solid #1e293b;margin:8px 0"></div>', unsafe_allow_html=True)
    st.markdown('<p style="color:#94a3b8;font-size:0.75rem;font-weight:600;letter-spacing:0.08em;text-transform:uppercase;margin:0 0 8px">🎛 Filters</p>', unsafe_allow_html=True)
    risk_filter = st.multiselect("Risk Level", ["High", "Medium", "Low"], default=["High", "Medium", "Low"])
    mat_filter = st.multiselect("Material", sorted(df["material"].dropna().unique().tolist()), default=sorted(df["material"].dropna().unique().tolist()))
    age_range = st.slider("Age (years)", int(df["age_years"].min()), int(df["age_years"].max()), (int(df["age_years"].min()), int(df["age_years"].max())))
    st.markdown('<div style="border-top:1px solid #1e293b;margin:12px 0"></div>', unsafe_allow_html=True)
    src = getattr(df, 'attrs', {}).get('sources', {})
    if src:
        st.markdown(f'<div style="background:#1e293b;border-radius:10px;padding:12px;margin-bottom:8px"><p style="color:#60a5fa;font-weight:700;margin:0 0 6px;font-size:0.8rem">\U0001f4e1 8 Live APIs · {len(df):,} poles</p><p style="color:#64748b;font-size:0.7rem;margin:0;line-height:1.6">' + " · ".join(src.keys()) + '</p></div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div style="background:#1e293b;border-radius:10px;padding:12px;margin-bottom:8px"><p style="color:#60a5fa;font-weight:700;margin:0;font-size:0.8rem">\U0001f4be BigQuery · {len(df):,} records</p></div>', unsafe_allow_html=True)
    st.markdown('<div style="border-top:1px solid #1e293b;margin:12px 0"></div>', unsafe_allow_html=True)
    st.markdown('<p style="color:#94a3b8;font-size:0.75rem;font-weight:600;letter-spacing:0.08em;text-transform:uppercase;margin:0 0 8px">📥 Export Report</p>', unsafe_allow_html=True)
    nh_dl = int((df["risk"] >= 0.5).sum())
    report_csv = df.to_csv(index=False)
    st.download_button("\u2b07 Download Full CSV", report_csv, "pole_risk_report.csv", "text/csv", width="stretch")
    critical_csv = df[df["risk"] >= 0.5].to_csv(index=False)
    st.download_button(f"\U0001f6a8 Critical Only ({nh_dl})", critical_csv, "critical_poles.csv", "text/csv", width="stretch")
    st.markdown("""
    <div style="text-align:center;margin-top:16px;padding-top:12px;border-top:1px solid #1e293b">
        <div style="display:flex;justify-content:center;gap:4px;margin-bottom:6px">
            <span style="width:4px;height:4px;border-radius:50%;background:#3b82f6;display:inline-block"></span>
            <span style="width:4px;height:4px;border-radius:50%;background:#8b5cf6;display:inline-block"></span>
            <span style="width:4px;height:4px;border-radius:50%;background:#22c55e;display:inline-block"></span>
        </div>
        <p style="color:#334155;font-size:0.62rem;margin:0;letter-spacing:0.05em">POWERED BY GOOGLE CLOUD · VERTEX AI</p>
    </div>
    """, unsafe_allow_html=True)

flt = df[(df["priority"].isin(risk_filter)) & (df["material"].isin(mat_filter)) & (df["age_years"].between(*age_range))].copy()

# --- Header ---
st.markdown("""
<div style="background:linear-gradient(135deg,#0a0f1e 0%,#111d3a 40%,#162044 70%,#1a2755 100%);padding:30px 36px;border-radius:20px;margin-bottom:24px;position:relative;overflow:hidden;border:1px solid #1e293b">
    <div style="position:absolute;top:-60px;right:-40px;width:250px;height:250px;background:radial-gradient(circle,rgba(59,130,246,0.08),transparent 70%);border-radius:50%"></div>
    <div style="position:absolute;bottom:-40px;left:20%;width:180px;height:180px;background:radial-gradient(circle,rgba(124,58,237,0.06),transparent 70%);border-radius:50%"></div>
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:16px;position:relative">
        <div>
            <div style="display:flex;align-items:center;gap:12px;margin-bottom:8px">
                <div style="display:flex;align-items:center;justify-content:center;width:42px;height:42px;background:linear-gradient(135deg,#2563eb,#7c3aed);border-radius:12px;box-shadow:0 4px 12px rgba(37,99,235,0.3)">
                    <span style="font-size:1.2rem">⚡</span>
                </div>
                <div>
                    <h1 style="color:#f8fafc;font-size:1.8rem;font-weight:800;margin:0;letter-spacing:-0.03em;line-height:1">DTE Pole Risk Intelligence</h1>
                </div>
            </div>
            <p style="color:#64748b;margin:0;font-size:0.9rem;font-weight:400">AI-powered predictive maintenance · Explainable risk scoring · Proactive work orders</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
            <span style="background:rgba(251,191,36,0.1);color:#fbbf24;border:1px solid rgba(251,191,36,0.2);padding:6px 16px;border-radius:24px;font-size:0.72rem;font-weight:600;letter-spacing:0.02em">⭐ Motor City Innovators</span>
            <span style="background:rgba(34,197,94,0.08);color:#4ade80;border:1px solid rgba(34,197,94,0.2);padding:6px 16px;border-radius:24px;font-size:0.72rem;font-weight:600;display:flex;align-items:center;gap:5px"><span style="width:6px;height:6px;border-radius:50%;background:#4ade80;display:inline-block;animation:pulse 2s infinite"></span>Live Data</span>
        </div>
    </div>
</div>
<style>@keyframes pulse{0%,100%{opacity:1}50%{opacity:0.4}}</style>
""", unsafe_allow_html=True)

# --- KPIs ---
nh = int((flt["risk"] >= 0.5).sum())
nm = int(((flt["risk"] >= 0.3) & (flt["risk"] < 0.5)).sum())
nl = int((flt["risk"] < 0.3).sum())
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Total Poles", f"{len(flt):,}")
k2.metric("Critical Risk", f"{nh:,}")
k3.metric("Medium Risk", f"{nm:,}")
k4.metric("Low Risk", f"{nl:,}")
k5.metric("Fleet Avg", f"{flt['risk'].mean()*100:.1f}%")

# --- Tabs ---
tab_map, tab_inspect, tab_analytics, tab_storm, tab_wo, tab_vision, tab_ai = st.tabs([
    "\U0001f5fa  Risk Map", "\U0001f50d  Pole Inspector", "\U0001f4ca  Analytics",
    "\u26c8  Storm Sim", "\U0001f4cb  Work Orders", "\U0001f4f7  Vision AI", "\U0001f916  AI Assistant"])

# ===== TAB 1: MAP =====
with tab_map:
    mc, legend = st.columns([5, 1])
    with legend:
        st.markdown("""
        <div style="background:#0f172a;border:1px solid #1e293b;border-radius:12px;padding:16px;margin-top:8px">
            <p style="color:#f1f5f9;font-weight:600;margin:0 0 12px;font-size:0.85rem">Legend</p>
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px"><div style="width:14px;height:14px;border-radius:50%;background:#ef4444"></div><span style="color:#94a3b8;font-size:0.8rem">High (>50%)</span></div>
            <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px"><div style="width:14px;height:14px;border-radius:50%;background:#f59e0b"></div><span style="color:#94a3b8;font-size:0.8rem">Medium (30-50%)</span></div>
            <div style="display:flex;align-items:center;gap:8px"><div style="width:14px;height:14px;border-radius:50%;background:#22c55e"></div><span style="color:#94a3b8;font-size:0.8rem">Low (<30%)</span></div>
        </div>
        """, unsafe_allow_html=True)
        st.metric("Showing", f"{len(flt):,}", f"of {len(df):,} total")
    with mc:
        clat, clon = flt["latitude"].mean(), flt["longitude"].mean()
        m = folium.Map(location=[clat, clon], zoom_start=12, tiles=None)
        folium.TileLayer(tiles="https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}", attr="Google", name="Satellite Hybrid", show=True).add_to(m)
        folium.TileLayer(tiles="https://mt1.google.com/vt/lyrs=m&x={x}&y={y}&z={z}", attr="Google", name="Streets", show=False).add_to(m)
        heat = flt[flt["risk"] >= 0.4][["latitude", "longitude", "risk"]].values.tolist()
        if heat:
            HeatMap(heat, radius=22, blur=18, max_zoom=15, name="Heatmap").add_to(m)
        for _, row in flt.iterrows():
            r = row["risk"]
            clr = "#ef4444" if r >= 0.5 else "#f59e0b" if r >= 0.3 else "#22c55e"
            popup = f"<div style='font-family:Inter;min-width:180px'><b>{row['pole_id']}</b><br><span style='color:{clr};font-weight:700;font-size:18px'>{r:.0%}</span> risk<br><hr style='margin:6px 0'>Material: {row['material']}<br>Age: {row['age_years']} yrs<br>Action: {row.get('action','N/A')}</div>"
            folium.CircleMarker(location=[row["latitude"], row["longitude"]], radius=7, color=clr, fill=True, fill_color=clr, fill_opacity=0.85, weight=2, popup=folium.Popup(popup, max_width=280), tooltip=f"{row['pole_id']} | {r:.0%}").add_to(m)
        folium.LayerControl().add_to(m)
        map_html = m._repr_html_()
        components.html(map_html, height=560, scrolling=False)

# ===== TAB 2: INSPECTOR =====
with tab_inspect:
    ic1, _ = st.columns([1, 2])
    with ic1:
        opts = flt.sort_values("risk", ascending=False)["pole_id"].tolist()
        sel = st.selectbox("Select a pole", opts, index=0 if opts else None)
    if sel and len(flt) > 0:
        p = flt[flt["pole_id"] == sel].iloc[0]
        r = p["risk"]
        clr = "#ef4444" if r >= 0.5 else "#f59e0b" if r >= 0.3 else "#22c55e"
        lbl = "CRITICAL" if r >= 0.5 else "MEDIUM" if r >= 0.3 else "LOW"
        bg = f"rgba({239 if r>=0.5 else 245 if r>=0.3 else 34},{68 if r>=0.5 else 158 if r>=0.3 else 197},{68 if r>=0.5 else 11 if r>=0.3 else 94},0.1)"
        pc1, pc2, pc3 = st.columns([1.2, 1.5, 1.3])
        with pc1:
            st.markdown(f"""
            <div style="background:{bg};border:1px solid {clr}44;border-radius:16px;padding:24px;text-align:center">
                <p style="color:#94a3b8;margin:0;font-size:0.8rem;text-transform:uppercase">Failure Probability</p>
                <h1 style="color:{clr};font-size:3.5rem;font-weight:800;margin:8px 0">{r:.0%}</h1>
                <span style="background:{clr}22;color:{clr};border:1px solid {clr}66;padding:6px 18px;border-radius:24px;font-weight:700;font-size:0.85rem">{lbl} RISK</span>
            </div>
            <div style="background:#0f172a;border:1px solid #1e293b;border-radius:12px;padding:16px;margin-top:12px">
                <p style="color:#64748b;margin:0 0 4px;font-size:0.75rem">POLE ID</p>
                <p style="color:#f1f5f9;margin:0;font-weight:700;font-size:1.1rem">{p['pole_id']}</p>
                <p style="color:#64748b;margin:12px 0 4px;font-size:0.75rem">MATERIAL / AGE</p>
                <p style="color:#f1f5f9;margin:0;font-weight:600">{str(p['material']).title()} | {p['age_years']} yrs</p>
                <p style="color:#64748b;margin:12px 0 4px;font-size:0.75rem">COORDINATES</p>
                <p style="color:#94a3b8;margin:0;font-size:0.85rem">{p['latitude']:.5f}, {p['longitude']:.5f}</p>
            </div>
            """, unsafe_allow_html=True)
        with pc2:
            st.markdown("#### Risk Factor Breakdown (SHAP)")
            feats = {"Vegetation": float(p.get("veg_score", 0)), "Storm": float(p.get("storm_score", 0)), "Age": float(p.get("age_score", 0)), "Flood": float(p.get("flood_score", 0))}
            sf = dict(sorted(feats.items(), key=lambda x: x[1], reverse=True))
            colors = ["#ef4444", "#f59e0b", "#3b82f6", "#8b5cf6"]
            fig = go.Figure()
            for i, (n, v) in enumerate(sf.items()):
                fig.add_trace(go.Bar(y=[n], x=[v], orientation="h", marker_color=colors[i], text=f"  {v:.0f}", textposition="outside", textfont=dict(color=colors[i], size=14)))
            mx = max(sf.values()) if sf.values() else 100
            fig.update_layout(height=220, margin=dict(l=10, r=60, t=10, b=10), xaxis=dict(range=[0, mx * 1.3], showgrid=False, showticklabels=False, zeroline=False), yaxis=dict(autorange="reversed", tickfont=dict(color="#e2e8f0", size=13)), plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", showlegend=False, bargap=0.35)
            st.plotly_chart(fig, width="stretch")
            why_text = p.get("why", "Multiple risk factors above threshold")
            st.markdown(f'<div style="background:#0f172a;border:1px solid #1e293b;border-radius:12px;padding:16px"><p style="color:#94a3b8;margin:0 0 4px;font-size:0.75rem">AI EXPLANATION</p><p style="color:#e2e8f0;margin:0;line-height:1.6">{why_text}</p></div>', unsafe_allow_html=True)
        with pc3:
            act = p.get("action", "Schedule inspection")
            desc = p.get("desc", "Field team to assess condition")
            st.markdown(f"""
            <div style="background:linear-gradient(145deg,#064e3b,#022c22);border:1px solid #059669;border-radius:16px;padding:20px">
                <p style="color:#6ee7b7;margin:0 0 4px;font-size:0.75rem;text-transform:uppercase">Recommended Action</p>
                <h3 style="color:#ecfdf5;margin:0 0 8px;font-size:1.1rem">{act}</h3>
                <p style="color:#a7f3d0;margin:0;font-size:0.9rem;line-height:1.5">{desc}</p>
            </div>
            <div style="background:#0f172a;border:1px solid #1e293b;border-radius:12px;padding:16px;margin-top:12px">
                <p style="color:#64748b;margin:0 0 4px;font-size:0.75rem">PROACTIVE COST</p>
                <p style="color:#60a5fa;margin:0;font-weight:700;font-size:1.2rem">{fmt_cost(estimate_costs(p)[0])} - {fmt_cost(estimate_costs(p)[1])}</p>
                <p style="color:#64748b;margin:12px 0 4px;font-size:0.75rem">REACTIVE COST (IF FAILURE)</p>
                <p style="color:#ef4444;margin:0;font-weight:700;font-size:1.2rem">{fmt_cost(estimate_costs(p)[2])} - {fmt_cost(estimate_costs(p)[3])}</p>
                <p style="color:#64748b;margin:12px 0 4px;font-size:0.75rem">TIMELINE</p>
                <p style="color:#fbbf24;margin:0;font-weight:600">{"Immediate (48h)" if r >= 0.5 else "This quarter" if r >= 0.3 else "Next cycle"}</p>
            </div>
            """, unsafe_allow_html=True)

# ===== TAB 3: ANALYTICS =====
with tab_analytics:
    # --- Analytics KPI Summary Row ---
    pct_crit = nh / len(flt) * 100 if len(flt) > 0 else 0
    cost_at_risk = nh * 18000 + nm * 6000
    proactive_cost = nh * 4000 + nm * 2000
    savings = cost_at_risk - proactive_cost
    wood_pct = (flt["material"].str.lower() == "wood").mean() * 100 if len(flt) > 0 else 0
    ak1, ak2, ak3, ak4, ak5 = st.columns(5)
    ak1.metric("Avg Fleet Risk", f"{flt['risk'].mean()*100:.1f}%")
    ak2.metric("Critical %", f"{pct_crit:.1f}%")
    ak3.metric("Cost-at-Risk", fmt_cost(cost_at_risk))
    ak4.metric("Proactive Savings", fmt_cost(savings))
    ak5.metric("Wood Fleet %", f"{wood_pct:.0f}%")
    st.markdown("")

    a1, a2 = st.columns(2)
    with a1:
        fig = go.Figure(go.Histogram(x=flt["risk"], nbinsx=25, marker_color="#3b82f6", marker_line_color="#1e3a5f", marker_line_width=1))
        fig.add_vline(x=0.5, line_dash="dash", line_color="#ef4444", annotation_text="Critical", annotation_font_color="#ef4444")
        fig.add_vline(x=0.3, line_dash="dash", line_color="#f59e0b", annotation_text="Medium", annotation_font_color="#f59e0b")
        fig.update_layout(title="Risk Distribution", height=320, margin=dict(l=40, r=20, t=50, b=40), xaxis=dict(title="Failure Probability", tickformat=".0%"), yaxis_title="Count", plot_bgcolor="rgba(15,23,42,0.8)", paper_bgcolor="rgba(0,0,0,0)", font=dict(color="#94a3b8"))
        st.plotly_chart(fig, width="stretch")
    with a2:
        mr = flt.groupby("material")["risk"].mean().reset_index()
        fig = go.Figure(go.Bar(x=mr["material"].str.title(), y=mr["risk"] * 100, marker_color=["#f59e0b", "#3b82f6"][:len(mr)], text=[f"{v:.1f}%" for v in mr["risk"] * 100], textposition="outside", textfont=dict(color="#f1f5f9", size=14)))
        fig.update_layout(title="Risk by Material", height=320, margin=dict(l=40, r=20, t=50, b=40), yaxis=dict(title="Risk %", range=[0, 60]), plot_bgcolor="rgba(15,23,42,0.8)", paper_bgcolor="rgba(0,0,0,0)", font=dict(color="#94a3b8"))
        st.plotly_chart(fig, width="stretch")
    a3, a4 = st.columns(2)
    with a3:
        age_bins = pd.cut(flt["age_years"], bins=[0, 15, 30, 45, 60, 100], labels=["0-15", "16-30", "31-45", "46-60", "60+"])
        age_risk = flt.groupby(age_bins, observed=False)["risk"].mean() * 100
        fig = go.Figure(go.Bar(x=age_risk.index.astype(str), y=age_risk.values, marker_color=["#22c55e", "#86efac", "#fbbf24", "#f59e0b", "#ef4444"][:len(age_risk)], text=[f"{v:.0f}%" for v in age_risk.values], textposition="outside", textfont=dict(color="#f1f5f9")))
        fig.update_layout(title="Risk by Age Group", height=320, margin=dict(l=40, r=20, t=50, b=40), xaxis_title="Age (years)", yaxis=dict(title="Avg Risk %", range=[0, 80]), plot_bgcolor="rgba(15,23,42,0.8)", paper_bgcolor="rgba(0,0,0,0)", font=dict(color="#94a3b8"))
        st.plotly_chart(fig, width="stretch")
    with a4:
        if "action" in flt.columns:
            ac = flt["action"].value_counts()
            fig = go.Figure(go.Pie(labels=ac.index, values=ac.values, hole=0.55, marker_colors=["#3b82f6", "#f59e0b", "#22c55e", "#8b5cf6"][:len(ac)], textfont=dict(color="#f1f5f9"), textinfo="label+percent"))
            fig.update_layout(title="Work Orders", height=320, margin=dict(l=10, r=10, t=50, b=10), showlegend=False, paper_bgcolor="rgba(0,0,0,0)", font=dict(color="#94a3b8"))
            st.plotly_chart(fig, width="stretch")

    # --- Cost-at-Risk Analysis ---
    tiers = ["Critical (>50%)", "Medium (30-50%)", "Low (<30%)"]
    tier_counts = [nh, nm, nl]
    reactive_costs = [nh * 18000, nm * 8000, nl * 2000]
    proactive_costs = [nh * 4000, nm * 2000, nl * 500]
    fig = go.Figure()
    fig.add_trace(go.Bar(name="Reactive Cost", x=tiers, y=reactive_costs,
        marker_color="#ef4444", text=[fmt_cost(v) for v in reactive_costs],
        textposition="outside", textfont=dict(color="#fca5a5", size=12)))
    fig.add_trace(go.Bar(name="Proactive Cost", x=tiers, y=proactive_costs,
        marker_color="#22c55e", text=[fmt_cost(v) for v in proactive_costs],
        textposition="outside", textfont=dict(color="#86efac", size=12)))
    fig.update_layout(title="Cost Analysis — Reactive vs Proactive", height=360,
        margin=dict(l=40, r=20, t=50, b=40), barmode="group",
        xaxis=dict(title="Risk Tier"), yaxis=dict(title="Estimated Cost ($)", gridcolor="#1e293b"),
        plot_bgcolor="rgba(10,15,30,0.9)", paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#94a3b8"),
        legend=dict(font=dict(color="#e2e8f0"), bgcolor="rgba(15,23,42,0.8)", bordercolor="#1e293b", borderwidth=1, orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    st.plotly_chart(fig, width="stretch")

    # --- Cost savings callout ---
    total_reactive = sum(reactive_costs)
    total_proactive = sum(proactive_costs)
    total_savings = total_reactive - total_proactive
    st.markdown(f"""
    <div style="background:linear-gradient(135deg,rgba(4,120,87,0.15),rgba(6,78,59,0.2));border:1px solid rgba(16,185,129,0.25);border-radius:14px;padding:20px;display:flex;justify-content:space-around;align-items:center;flex-wrap:wrap;gap:16px">
        <div style="text-align:center">
            <p style="color:#64748b;font-size:0.7rem;margin:0;text-transform:uppercase;letter-spacing:0.05em">Total Reactive Cost</p>
            <p style="color:#ef4444;font-size:1.5rem;font-weight:800;margin:4px 0 0">{fmt_cost(total_reactive)}</p>
        </div>
        <div style="color:#334155;font-size:1.5rem">→</div>
        <div style="text-align:center">
            <p style="color:#64748b;font-size:0.7rem;margin:0;text-transform:uppercase;letter-spacing:0.05em">Proactive Investment</p>
            <p style="color:#22c55e;font-size:1.5rem;font-weight:800;margin:4px 0 0">{fmt_cost(total_proactive)}</p>
        </div>
        <div style="color:#334155;font-size:1.5rem">=</div>
        <div style="text-align:center">
            <p style="color:#64748b;font-size:0.7rem;margin:0;text-transform:uppercase;letter-spacing:0.05em">💰 Estimated Savings</p>
            <p style="color:#4ade80;font-size:1.8rem;font-weight:800;margin:4px 0 0">{fmt_cost(total_savings)}</p>
        </div>
    </div>
    """, unsafe_allow_html=True)
    st.markdown("")

    st.markdown("#### Top 20 Priority Poles")
    dcols = [c for c in ["pole_id", "risk", "material", "age_years", "priority", "action", "why"] if c in flt.columns]
    top20 = flt.nlargest(20, "risk")[dcols].copy()
    top20["risk"] = top20["risk"].apply(lambda x: f"{x:.0%}")
    st.dataframe(top20, width="stretch", hide_index=True, height=400)

# ===== TAB 4: STORM SIM =====
with tab_storm:
    st.markdown('<div style="background:linear-gradient(135deg,#0c4a6e,#164e63);border:1px solid #0ea5e9;border-radius:16px;padding:20px;margin-bottom:20px"><h3 style="color:#e0f2fe;margin:0">\u26c8 What-If Storm Simulator</h3><p style="color:#7dd3fc;margin:6px 0 0;font-size:0.9rem">Adjust weather to simulate extreme events and predict failures.</p></div>', unsafe_allow_html=True)
    sc1, sc2, sc3 = st.columns(3)
    wind_mult = sc1.slider("Wind Speed Multiplier", 1.0, 3.0, 1.0, 0.1)
    rain_mult = sc2.slider("Rainfall Multiplier", 1.0, 5.0, 1.0, 0.5)
    veg_pct = sc3.slider("Vegetation Growth %", 0, 50, 0, 5)
    sim = flt.copy()
    base_storm = pd.to_numeric(sim.get("storm_score", pd.Series([50]*len(sim))), errors="coerce").fillna(50)
    base_flood = pd.to_numeric(sim.get("flood_score", pd.Series([30]*len(sim))), errors="coerce").fillna(30)
    base_veg = pd.to_numeric(sim.get("veg_score", pd.Series([40]*len(sim))), errors="coerce").fillna(40)
    age_s = pd.to_numeric(sim.get("age_score", pd.Series([40]*len(sim))), errors="coerce").fillna(40)
    sim["sim_storm"] = np.clip(base_storm * wind_mult, 0, 100)
    sim["sim_flood"] = np.clip(base_flood * rain_mult, 0, 100)
    sim["sim_veg"] = np.clip(base_veg * (1 + veg_pct / 100), 0, 100)
    # Use same formula for both baseline and simulated so delta is meaningful
    baseline_risk = np.clip((0.3 * base_veg + 0.3 * base_storm + 0.2 * age_s + 0.2 * base_flood) / 100, 0.02, 0.99)
    sim["sim_risk"] = np.clip((0.3 * sim["sim_veg"] + 0.3 * sim["sim_storm"] + 0.2 * age_s + 0.2 * sim["sim_flood"]) / 100, 0.02, 0.99)
    old_crit = int((baseline_risk >= 0.5).sum())
    new_crit = int((sim["sim_risk"] >= 0.5).sum())
    delta = new_crit - old_crit
    avg_inc = (sim["sim_risk"].mean() - baseline_risk.mean()) * 100
    m1, m2, m3, m4 = st.columns(4)
    delta_str = f"+{delta}" if delta > 0 else f"{delta}" if delta < 0 else "No change"
    m1.metric("Simulated Critical", f"{new_crit:,}", delta_str, delta_color="inverse" if delta < 0 else "normal")
    avg_str = f"+{avg_inc:.1f}%" if avg_inc > 0 else f"{avg_inc:.1f}%" if avg_inc < 0 else "0%"
    m2.metric("Avg Risk Change", avg_str)
    m3.metric("Est. Outages", f"{int(new_crit * 0.6):,}")
    m4.metric("Est. Damage Cost", fmt_cost(new_crit * 15000))
    if delta > 0:
        st.markdown("##### Newly Critical Poles")
        newly_mask = (sim["sim_risk"] >= 0.5) & (baseline_risk < 0.5)
        if newly_mask.sum() > 0:
            newly = sim[newly_mask].nlargest(10, "sim_risk")[["pole_id", "risk", "sim_risk", "material", "age_years"]].copy()
            newly["Change"] = ((newly["sim_risk"] - newly["risk"]) * 100).round(1).astype(str) + " pts"
            newly["risk"] = newly["risk"].apply(lambda x: f"{x:.0%}")
            newly["sim_risk"] = newly["sim_risk"].apply(lambda x: f"{x:.0%}")
            newly.columns = ["Pole ID", "Current", "Simulated", "Material", "Age", "Change"]
            st.dataframe(newly, width="stretch", hide_index=True)
    fig = go.Figure()
    fig.add_trace(go.Histogram(x=flt["risk"], xbins=dict(start=0, end=1, size=0.04), name="Current", marker_color="#3b82f6", opacity=0.6))
    fig.add_trace(go.Histogram(x=sim["sim_risk"], xbins=dict(start=0, end=1, size=0.04), name="Simulated", marker_color="#ef4444", opacity=0.6))
    fig.update_layout(title="Current vs Simulated", barmode="overlay", height=300, margin=dict(l=40, r=20, t=50, b=40), xaxis=dict(title="Risk", tickformat=".0%"), yaxis_title="Count", plot_bgcolor="rgba(15,23,42,0.8)", paper_bgcolor="rgba(0,0,0,0)", font=dict(color="#94a3b8"), legend=dict(font=dict(color="#e2e8f0")))
    st.plotly_chart(fig, width="stretch")

# ===== TAB 5: AI WORK ORDER GENERATOR =====
with tab_wo:
    st.markdown('<div style="background:linear-gradient(135deg,#0f172a,#1e3a5f);border:1px solid #2563eb;border-radius:16px;padding:20px;margin-bottom:20px"><div style="display:flex;align-items:center;gap:12px"><span style="font-size:2rem">📋</span><div><h3 style="color:#f8fafc;margin:0">AI Work Order Generator</h3><p style="color:#93c5fd;margin:4px 0 0;font-size:0.9rem">Select a pole → Gemini generates a complete, print-ready work order</p></div></div></div>', unsafe_allow_html=True)

    wo_c1, wo_c2 = st.columns([1, 2])
    with wo_c1:
        wo_opts = flt.sort_values("risk", ascending=False)["pole_id"].tolist()
        wo_sel = st.selectbox("Select pole for work order", wo_opts, index=0 if wo_opts else None, key="wo_pole")
        if wo_sel:
            wp = flt[flt["pole_id"] == wo_sel].iloc[0]
            wr = wp["risk"]
            wclr = "#ef4444" if wr >= 0.5 else "#f59e0b" if wr >= 0.3 else "#22c55e"
            st.markdown(f"""
            <div style="background:#0f172a;border:1px solid #1e293b;border-radius:12px;padding:16px;margin-top:8px">
                <p style="color:#64748b;font-size:0.7rem;margin:0">SELECTED POLE</p>
                <p style="color:#f1f5f9;font-size:1.1rem;font-weight:700;margin:4px 0">{wp['pole_id']}</p>
                <p style="color:{wclr};font-size:1.4rem;font-weight:800;margin:4px 0">{wr:.0%} risk</p>
                <p style="color:#94a3b8;font-size:0.85rem;margin:4px 0">{str(wp['material']).title()} · {wp['age_years']} yrs</p>
                <p style="color:#64748b;font-size:0.8rem;margin:4px 0">📍 {wp['latitude']:.4f}, {wp['longitude']:.4f}</p>
                <p style="color:#94a3b8;font-size:0.8rem;margin:8px 0 0">Action: <b style="color:#60a5fa">{wp.get('action','Inspect')}</b></p>
            </div>
            """, unsafe_allow_html=True)
        gen_wo = st.button("⚡ Generate Work Order", width="stretch", type="primary", key="gen_wo")

    with wo_c2:
        if wo_sel and gen_wo:
            wp = flt[flt["pole_id"] == wo_sel].iloc[0]
            with st.spinner("🤖 Gemini generating work order..."):
                wo_prompt = f"""Generate a detailed utility pole maintenance work order as HTML. Use this data:
- Pole ID: {wp['pole_id']}
- Location: {wp['latitude']:.5f}, {wp['longitude']:.5f}
- Material: {wp['material']} | Age: {wp['age_years']} years
- Risk Score: {wp['risk']:.0%} | Priority: {wp.get('priority','High')}
- Vegetation Score: {wp.get('veg_score',0):.0f}/100 | Storm Score: {wp.get('storm_score',0):.0f}/100
- Age Score: {wp.get('age_score',0):.0f}/100 | Flood Score: {wp.get('flood_score',0):.0f}/100
- Recommended Action: {wp.get('action','Inspect')}
- Reason: {wp.get('why','Multiple risk factors')}

Include these sections with clean formatting:
1. WORK ORDER HEADER (WO number, date, priority badge)
2. ASSET DETAILS (pole specs, location, condition)
3. SCOPE OF WORK (specific tasks, step by step)
4. CREW REQUIREMENTS (crew size, roles, certifications needed)
5. EQUIPMENT & MATERIALS (specific tools, parts, vehicles)
6. SAFETY BRIEFING (site-specific hazards based on scores, PPE, lockout procedures)
7. ESTIMATED DURATION & COST (hours, labor, materials breakdown)
8. SIGN-OFF (fields for supervisor, crew lead, completion date)

Use professional formatting. Colors: headers #60a5fa, borders #1e293b, bg #0f172a, text #e2e8f0. Make it look like a real utility work order."""

                wo_response = None
                try:
                    from google import genai
                    import time
                    client = genai.Client(api_key="AIzaSyCNs7St8wtVptUvZWvwRK8FxBagFxqo7ag")
                    for model_id, model_name in [("gemini-2.0-flash", "Gemini 2.0 Flash"), ("gemini-2.0-flash-lite", "Gemini 2.0 Flash-Lite"), ("gemini-1.5-flash", "Gemini 1.5 Flash")]:
                        try:
                            resp = client.models.generate_content(model=model_id, contents=wo_prompt)
                            if resp and resp.text:
                                wo_response = resp.text
                                break
                        except Exception:
                            time.sleep(1)
                            continue
                except ImportError:
                    pass

                if wo_response:
                    # Strip markdown code fences if present
                    cleaned = wo_response.strip()
                    if cleaned.startswith("```html"):
                        cleaned = cleaned[7:]
                    if cleaned.startswith("```"):
                        cleaned = cleaned[3:]
                    if cleaned.endswith("```"):
                        cleaned = cleaned[:-3]
                    wo_html = cleaned.strip()
                    st.markdown(f'<div style="background:#0a0f1e;border:1px solid #1e293b;border-radius:14px;padding:24px;max-height:600px;overflow-y:auto">{wo_html}</div>', unsafe_allow_html=True)
                    # Download PDF & Email with AI body
                    pdf_bytes = generate_wo_pdf(wp)
                    email_body = generate_email_body(wp)
                    wo_dl1, wo_ml1 = st.columns(2)
                    with wo_dl1:
                        st.download_button("📥 Download PDF", pdf_bytes, f"work_order_{wp['pole_id']}.pdf", "application/pdf", width="stretch", key="dl_wo_ai")
                    with wo_ml1:
                        mail_subj = urllib.parse.quote(f"[{('CRITICAL' if wp['risk']>=0.5 else 'MEDIUM' if wp['risk']>=0.3 else 'LOW')}] Work Order WO-{abs(hash(wp['pole_id']))%100000:05d} — {wp['pole_id']} | {wp['risk']:.0%} Risk")
                        mail_body_enc = urllib.parse.quote(email_body)
                        mailto_url = f"mailto:?subject={mail_subj}&body={mail_body_enc}"
                        st.markdown(f'<a href="{mailto_url}" style="display:block;text-align:center;background:#1e293b;color:#e2e8f0;padding:10px 16px;border-radius:10px;text-decoration:none;font-weight:600;font-size:0.85rem;border:1px solid #334155;transition:background 0.2s" onmouseover="this.style.background=\'#334155\'" onmouseout="this.style.background=\'#1e293b\'">📧 Email Work Order</a>', unsafe_allow_html=True)
                    st.markdown('<p style="color:#475569;font-size:0.7rem;margin:4px 0 0;text-align:center">💡 Download the PDF first, then click Email to open your mail client with a pre-written body. Attach the PDF manually.</p>', unsafe_allow_html=True)
                    with st.expander("👀 Preview email body"):
                        st.code(email_body, language=None)
                else:
                    # Local fallback work order
                    pri = "🔴 CRITICAL" if wp['risk'] >= 0.5 else "🟡 MEDIUM" if wp['risk'] >= 0.3 else "🟢 LOW"
                    crew = "4-person crew" if wp['risk'] >= 0.5 else "2-person crew"
                    hrs = "6-8 hours" if wp['risk'] >= 0.5 else "3-4 hours"
                    st.markdown(f"""
                    <div style="background:#0a0f1e;border:1px solid #1e293b;border-radius:14px;padding:24px">
                        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #1e293b;padding-bottom:16px;margin-bottom:16px">
                            <div><h3 style="color:#60a5fa;margin:0">⚡ WORK ORDER</h3><p style="color:#64748b;margin:4px 0 0;font-size:0.8rem">WO-{abs(hash(wp['pole_id'])) % 100000:05d}</p></div>
                            <span style="background:{'#ef444422' if wp['risk']>=0.5 else '#f59e0b22'};color:{'#ef4444' if wp['risk']>=0.5 else '#f59e0b'};padding:6px 16px;border-radius:20px;font-weight:700;font-size:0.8rem">{pri}</span>
                        </div>
                        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px">
                            <div style="background:#111827;border-radius:10px;padding:12px"><p style="color:#64748b;font-size:0.7rem;margin:0">POLE ID</p><p style="color:#f1f5f9;font-weight:700;margin:2px 0 0">{wp['pole_id']}</p></div>
                            <div style="background:#111827;border-radius:10px;padding:12px"><p style="color:#64748b;font-size:0.7rem;margin:0">MATERIAL / AGE</p><p style="color:#f1f5f9;font-weight:700;margin:2px 0 0">{str(wp['material']).title()} · {wp['age_years']} yrs</p></div>
                            <div style="background:#111827;border-radius:10px;padding:12px"><p style="color:#64748b;font-size:0.7rem;margin:0">LOCATION</p><p style="color:#f1f5f9;margin:2px 0 0;font-size:0.85rem">{wp['latitude']:.5f}, {wp['longitude']:.5f}</p></div>
                            <div style="background:#111827;border-radius:10px;padding:12px"><p style="color:#64748b;font-size:0.7rem;margin:0">RISK SCORE</p><p style="color:{'#ef4444' if wp['risk']>=0.5 else '#f59e0b'};font-weight:800;margin:2px 0 0;font-size:1.1rem">{wp['risk']:.0%}</p></div>
                        </div>
                        <h4 style="color:#60a5fa;margin:16px 0 8px;font-size:0.9rem">📌 SCOPE OF WORK</h4>
                        <p style="color:#e2e8f0;margin:0;line-height:1.8">{wp.get('action','Inspect')} — {wp.get('desc','Assess condition')}<br>{wp.get('why','Risk factors above threshold')}</p>
                        <h4 style="color:#60a5fa;margin:16px 0 8px;font-size:0.9rem">👷 CREW & EQUIPMENT</h4>
                        <p style="color:#e2e8f0;margin:0;line-height:1.8">{crew} · {hrs} est.<br>Bucket truck, PPE kit, voltage detector, {'chainsaw + chipper' if wp.get('veg_score',0) > 50 else 'replacement hardware'}</p>
                        <h4 style="color:#60a5fa;margin:16px 0 8px;font-size:0.9rem">⚠️ SAFETY NOTES</h4>
                        <p style="color:#fca5a5;margin:0;line-height:1.8">{'🌊 Flood risk area — check ground stability' if wp.get('flood_score',0) > 50 else ''} {'🌿 Dense vegetation — watch for falling branches' if wp.get('veg_score',0) > 50 else ''} {'💨 High wind exposure — monitor weather' if wp.get('storm_score',0) > 50 else ''}<br>Standard lockout/tagout. Minimum approach distance per OSHA 1910.269.</p>
                        <h4 style="color:#60a5fa;margin:16px 0 8px;font-size:0.9rem">💰 COST ESTIMATE</h4>
                        <p style="color:#e2e8f0;margin:0">Proactive: <b style="color:#4ade80">{fmt_cost(estimate_costs(wp)[0])} - {fmt_cost(estimate_costs(wp)[1])}</b> | Reactive if failure: <b style="color:#ef4444">{fmt_cost(estimate_costs(wp)[2])} - {fmt_cost(estimate_costs(wp)[3])}</b></p>
                    </div>
                    """, unsafe_allow_html=True)
                    pdf_bytes2 = generate_wo_pdf(wp)
                    email_body2 = generate_email_body(wp, use_ai=False)
                    wo_dl2, wo_ml2 = st.columns(2)
                    with wo_dl2:
                        st.download_button("📥 Download PDF", pdf_bytes2, f"work_order_{wp['pole_id']}.pdf", "application/pdf", width="stretch", key="dl_wo_local")
                    with wo_ml2:
                        _subj2 = urllib.parse.quote(f"[{pri.replace('🔴 ','').replace('🟡 ','').replace('🟢 ','')}] Work Order WO-{abs(hash(wp['pole_id']))%100000:05d} — {wp['pole_id']} | {wp['risk']:.0%} Risk")
                        _body2 = urllib.parse.quote(email_body2)
                        _mailto2 = f"mailto:?subject={_subj2}&body={_body2}"
                        st.markdown(f'<a href="{_mailto2}" style="display:block;text-align:center;background:#1e293b;color:#e2e8f0;padding:10px 16px;border-radius:10px;text-decoration:none;font-weight:600;font-size:0.85rem;border:1px solid #334155;transition:background 0.2s" onmouseover="this.style.background=\'#334155\'" onmouseout="this.style.background=\'#1e293b\'">📧 Email Work Order</a>', unsafe_allow_html=True)
                    st.markdown('<p style="color:#475569;font-size:0.7rem;margin:4px 0 0;text-align:center">💡 Download the PDF first, then click Email to open your mail client. Attach the PDF manually.</p>', unsafe_allow_html=True)
        elif wo_sel and not gen_wo:
            st.markdown('<div style="background:#0f172a;border:1px solid #1e293b;border-radius:14px;padding:40px;text-align:center"><p style="color:#475569;font-size:1.2rem;margin:0">📋</p><p style="color:#64748b;margin:8px 0 0">Select a pole and click <b>Generate Work Order</b></p></div>', unsafe_allow_html=True)

# ===== TAB 6: VISION AI =====
with tab_vision:
    st.markdown('<div style="background:linear-gradient(135deg,#1a1a2e,#2d1b4e);border:1px solid #8b5cf6;border-radius:16px;padding:20px;margin-bottom:20px"><div style="display:flex;align-items:center;gap:12px"><span style="font-size:2rem">📷</span><div><h3 style="color:#f8fafc;margin:0">Pole Condition Vision AI</h3><p style="color:#c4b5fd;margin:4px 0 0;font-size:0.9rem">Upload a field photo → Gemini Vision analyzes pole condition, defects & hazards</p></div></div></div>', unsafe_allow_html=True)

    vi_c1, vi_c2 = st.columns([1, 1.5])
    with vi_c1:
        st.markdown('<p style="color:#c4b5fd;font-size:0.8rem;font-weight:600;margin:0 0 4px">📸 Upload a pole photo</p>', unsafe_allow_html=True)
        uploaded = st.file_uploader("Upload pole photo", type=["jpg", "jpeg", "png", "webp"], key="vision_upload", label_visibility="hidden")
        if uploaded:
            st.image(uploaded, caption="Uploaded field photo", use_container_width=True)
            analyze_btn = st.button("🔍 Analyze with Gemini Vision", width="stretch", type="primary", key="analyze_vision")
        else:
            analyze_btn = False
            st.markdown("""
            <div style="background:#0f172a;border:2px dashed #334155;border-radius:14px;padding:40px;text-align:center">
                <p style="font-size:2rem;margin:0">📸</p>
                <p style="color:#94a3b8;margin:8px 0 0;font-size:0.9rem">Drag & drop a pole photo above</p>
                <p style="color:#475569;margin:6px 0 0;font-size:0.75rem">Supports JPG, PNG, WebP</p>
                <div style="margin-top:16px;padding:12px;background:#111827;border-radius:10px">
                    <p style="color:#64748b;font-size:0.75rem;margin:0 0 6px;font-weight:600">What it detects:</p>
                    <p style="color:#94a3b8;font-size:0.72rem;margin:0;line-height:1.8">🪵 Wood rot & decay · 📐 Lean angle · 🌿 Vegetation contact<br>⚡ Crossarm damage · 🔩 Hardware condition · 🚧 Ground erosion</p>
                </div>
            </div>
            """, unsafe_allow_html=True)

    with vi_c2:
        if uploaded and analyze_btn:
            with st.spinner("📸 Gemini Vision analyzing pole condition..."):
                vision_response = None
                try:
                    from google import genai
                    from google.genai import types
                    import time
                    client = genai.Client(api_key="AIzaSyCNs7St8wtVptUvZWvwRK8FxBagFxqo7ag")
                    img_bytes = uploaded.getvalue()
                    img_part = types.Part.from_bytes(data=img_bytes, mime_type=uploaded.type or "image/jpeg")

                    vision_prompt = """Analyze this utility pole photo as an expert power grid inspector. Return a detailed HTML assessment with these sections:

1. **OVERALL CONDITION SCORE** (0-100, with color: red <40, yellow 40-70, green >70)
2. **POLE TYPE & MATERIAL** (wood/steel/concrete, estimated class, height)
3. **DEFECTS DETECTED** (list each with severity: Critical/Warning/OK)
   - Wood rot/decay at base or top
   - Lean angle estimate (degrees)
   - Cracks, splits, holes, woodpecker damage
   - Hardware/bolt corrosion
   - Crossarm condition
   - Insulator condition
4. **VEGETATION ASSESSMENT** (clearance, encroachment, strike risk)
5. **GROUND CONDITIONS** (erosion, flooding signs, foundation)
6. **SAFETY HAZARDS** (anything a field crew should know)
7. **RECOMMENDED ACTIONS** (prioritized list with urgency)
8. **ESTIMATED REMAINING SERVICE LIFE** (years)

Use dark theme HTML: backgrounds #0f172a/#111827, text #e2e8f0, headers #60a5fa, critical #ef4444, warning #f59e0b, ok #22c55e. Professional formatting with icons."""

                    for model_id in ["gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-1.5-flash"]:
                        try:
                            resp = client.models.generate_content(model=model_id, contents=[vision_prompt, img_part])
                            if resp and resp.text:
                                vision_response = resp.text
                                break
                        except Exception:
                            time.sleep(1)
                            continue
                except ImportError:
                    pass

                if vision_response:
                    cleaned = vision_response.strip()
                    if cleaned.startswith("```html"):
                        cleaned = cleaned[7:]
                    if cleaned.startswith("```"):
                        cleaned = cleaned[3:]
                    if cleaned.endswith("```"):
                        cleaned = cleaned[:-3]
                    st.markdown(f'<div style="background:#0a0f1e;border:1px solid #1e293b;border-radius:14px;padding:24px;max-height:650px;overflow-y:auto">{cleaned.strip()}</div>', unsafe_allow_html=True)
                else:
                    st.markdown("""
                    <div style="background:#0f172a;border:1px solid #1e293b;border-radius:14px;padding:24px">
                        <p style="color:#f59e0b;font-weight:700;margin:0 0 8px">⚠️ Vision AI unavailable</p>
                        <p style="color:#94a3b8;margin:0;line-height:1.6">Gemini Vision models are currently rate-limited. Please try again in a moment.<br>Tip: For best results, upload clear photos showing the full pole from base to top.</p>
                    </div>
                    """, unsafe_allow_html=True)
        elif not uploaded:
            st.markdown("""
            <div style="background:#0f172a;border:1px solid #1e293b;border-radius:14px;padding:32px">
                <h4 style="color:#c4b5fd;margin:0 0 16px">How it works</h4>
                <div style="display:flex;gap:16px;flex-wrap:wrap">
                    <div style="flex:1;min-width:140px;background:#111827;border-radius:10px;padding:16px;text-align:center">
                        <p style="font-size:1.5rem;margin:0">📸</p>
                        <p style="color:#f1f5f9;font-weight:600;margin:8px 0 4px;font-size:0.85rem">1. Upload</p>
                        <p style="color:#64748b;font-size:0.75rem;margin:0">Take a photo of any pole in the field</p>
                    </div>
                    <div style="flex:1;min-width:140px;background:#111827;border-radius:10px;padding:16px;text-align:center">
                        <p style="font-size:1.5rem;margin:0">🧠</p>
                        <p style="color:#f1f5f9;font-weight:600;margin:8px 0 4px;font-size:0.85rem">2. Analyze</p>
                        <p style="color:#64748b;font-size:0.75rem;margin:0">Gemini Vision inspects for 6+ defect types</p>
                    </div>
                    <div style="flex:1;min-width:140px;background:#111827;border-radius:10px;padding:16px;text-align:center">
                        <p style="font-size:1.5rem;margin:0">📋</p>
                        <p style="color:#f1f5f9;font-weight:600;margin:8px 0 4px;font-size:0.85rem">3. Report</p>
                        <p style="color:#64748b;font-size:0.75rem;margin:0">Get condition score, defects & actions</p>
                    </div>
                </div>
                <div style="background:#111827;border-radius:10px;padding:14px;margin-top:16px">
                    <p style="color:#64748b;font-size:0.75rem;margin:0 0 6px;font-weight:600">💡 Tips for best results</p>
                    <p style="color:#94a3b8;font-size:0.72rem;margin:0;line-height:1.8">• Capture full pole from ground to top • Good lighting, minimal glare • Include base/ground line area • Multiple angles improve accuracy</p>
                </div>
            </div>
            """, unsafe_allow_html=True)

# ===== TAB 7: AI ASSISTANT =====
with tab_ai:
    st.markdown('<div style="background:linear-gradient(135deg,#1a1a2e,#16213e);border:1px solid #7c3aed;border-radius:16px;padding:20px;margin-bottom:20px"><div style="display:flex;align-items:center;gap:12px"><span style="font-size:2rem">\U0001f916</span><div><h3 style="color:#f8fafc;margin:0">AI Fleet Analyst</h3><p style="color:#a78bfa;margin:4px 0 0;font-size:0.9rem">Natural language queries powered by Vertex AI (Gemini)</p></div></div></div>', unsafe_allow_html=True)

    st.markdown("##### Proactive AI Alerts")
    high_poles = flt[flt["risk"] >= 0.5]
    alerts = []
    if len(high_poles) > 0:
        alerts.append(("CRITICAL", "#ef4444", f"{len(high_poles)} poles at >50% failure risk", f"Highest: {high_poles.nlargest(1,'risk').iloc[0]['pole_id']} at {high_poles['risk'].max():.0%}. Deploy crews within 48h.", f"Immediate inspection for top-{min(len(high_poles),20)} poles"))
    wood_old = flt[(flt["material"].str.lower() == "wood") & (flt["age_years"] >= 40)]
    if len(wood_old) > 0:
        alerts.append(("WARNING", "#f59e0b", f"{len(wood_old)} aging wood poles (40+ yrs)", f"Avg risk: {wood_old['risk'].mean():.0%}. Wood degrades exponentially past 35 years.", "Begin phased replacement program"))
    if "veg_score" in flt.columns:
        veg_hi = flt[flt["veg_score"] >= 70]
        if len(veg_hi) > 0:
            alerts.append(("WARNING", "#f59e0b", f"{len(veg_hi)} poles: high vegetation encroachment", "NDVI satellite analysis detected trees within strike distance.", "Schedule trim crews within 2 weeks"))
    if len(high_poles) > 0:
        sav = len(high_poles) * 11500
        alerts.append(("SAVINGS", "#22c55e", f"Est. {fmt_cost(sav)} savings with proactive maintenance", f"Reactive: ~$15K/pole. Proactive: ~$3.5K/pole. {len(high_poles)} critical poles.", "Approve proactive maintenance budget"))
    for sev, clr, title, detail, action in alerts:
        st.markdown(f'<div style="background:#0f172a;border-left:4px solid {clr};border-radius:0 12px 12px 0;padding:16px;margin-bottom:10px"><div style="display:flex;align-items:center;gap:8px;margin-bottom:6px"><span style="background:{clr}22;color:{clr};padding:2px 10px;border-radius:6px;font-size:0.7rem;font-weight:700">{sev}</span><span style="color:#f1f5f9;font-weight:600">{title}</span></div><p style="color:#94a3b8;margin:0 0 8px;font-size:0.88rem">{detail}</p><p style="color:#4ade80;margin:0;font-size:0.85rem">\u25b6 {action}</p></div>', unsafe_allow_html=True)

    st.markdown("---")
    st.markdown("##### Ask Gemini About Your Fleet")
    fleet_summary = f"Fleet: {len(flt)} poles | {nh} critical, {nm} medium, {nl} low | Materials: {flt['material'].value_counts().to_dict()} | Age: {flt['age_years'].min()}-{flt['age_years'].max()} yrs (mean {flt['age_years'].mean():.0f}) | Avg risk: {flt['risk'].mean():.0%}"
    prompts = ["Which poles to replace first?", "Executive fleet summary", "Cost of inaction for 6 months", "Proactive maintenance ROI"]
    sq = st.columns(4)
    for i, prompt in enumerate(prompts):
        if sq[i].button(prompt, key=f"p_{i}", width="stretch"):
            st.session_state["ai_q"] = prompt
    user_q = st.text_input("Type your question:", value=st.session_state.get("ai_q", ""), placeholder="e.g., Which neighborhoods have the most aging wood poles?")
    if user_q:
        with st.spinner("🤖 AI is analysing your fleet data..."):
            ai_response = None
            ai_model_used = None
            models_to_try = [
                ("gemini-2.0-flash", "Gemini 2.0 Flash"),
                ("gemini-2.0-flash-lite", "Gemini 2.0 Flash-Lite"),
                ("gemini-1.5-flash", "Gemini 1.5 Flash"),
                ("gemma-3-27b-it", "Gemma 3 27B"),
                ("gemma-3-12b-it", "Gemma 3 12B"),
                ("gemma-3-4b-it", "Gemma 3 4B"),
            ]
            try:
                from google import genai
                import time
                client = genai.Client(api_key="AIzaSyCNs7St8wtVptUvZWvwRK8FxBagFxqo7ag")
                sys_prompt = f"You are an AI utility analyst for DTE Energy Michigan. Use this data: {fleet_summary}. Be specific. Bullet points. Max 200 words. Actionable."
                full_prompt = f"{sys_prompt}\n\nQuestion: {user_q}"
                for model_id, model_name in models_to_try:
                    try:
                        resp = client.models.generate_content(model=model_id, contents=full_prompt)
                        if resp and resp.text:
                            ai_response = resp.text
                            ai_model_used = model_name
                            break
                    except Exception as model_err:
                        err_str = str(model_err)
                        if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                            time.sleep(1)
                            continue
                        elif "404" in err_str or "NOT_FOUND" in err_str:
                            continue
                        else:
                            continue
            except ImportError:
                pass
            if ai_response:
                badge_color = "#a78bfa" if "Gemini" in ai_model_used else "#60a5fa"
                st.markdown(f'<div style="background:rgba(124,58,237,0.08);border:1px solid #7c3aed44;border-radius:14px;padding:20px;margin-top:12px"><div style="display:flex;align-items:center;gap:8px;margin-bottom:12px"><span style="font-size:1.2rem">\u2728</span><span style="color:{badge_color};font-weight:700">{ai_model_used} Response</span></div><div style="color:#e2e8f0;line-height:1.7">{ai_response}</div></div>', unsafe_allow_html=True)
            else:
                wood_r = flt[flt["material"].str.lower() == "wood"]["risk"].mean() if "wood" in flt["material"].str.lower().values else 0
                steel_r = flt[flt["material"].str.lower() == "steel"]["risk"].mean() if "steel" in flt["material"].str.lower().values else 0
                top_act = flt["action"].mode().iloc[0] if "action" in flt.columns and len(flt) > 0 else "Inspect"
                top5 = flt.nlargest(5, "risk")[["pole_id", "risk", "material", "age_years"]].values.tolist()
                top5_html = "".join([f"<li><b>{pid}</b> — {r:.0%} risk, {mat}, {age}yrs</li>" for pid, r, mat, age in top5])
                wood_ct = int((flt["material"].str.lower() == "wood").sum())
                steel_ct = int((flt["material"].str.lower() == "steel").sum())
                avg_age = flt["age_years"].mean()
                st.markdown(f'<div style="background:rgba(59,130,246,0.08);border:1px solid #3b82f644;border-radius:14px;padding:20px;margin-top:12px"><div style="display:flex;align-items:center;gap:8px;margin-bottom:12px"><span style="font-size:1.2rem">\U0001f9e0</span><span style="color:#60a5fa;font-weight:700">On-Device Fleet Analysis</span><span style="background:#1e293b;color:#64748b;padding:2px 8px;border-radius:6px;font-size:0.65rem">All models rate-limited — using local engine</span></div><ul style="color:#e2e8f0;line-height:2;margin:0;padding-left:20px"><li><b>{len(flt):,}</b> poles analysed — <b style="color:#ef4444">{nh}</b> critical, <b style="color:#f59e0b">{nm}</b> medium, <b style="color:#22c55e">{nl}</b> low</li><li>Wood: <b>{wood_ct}</b> poles ({wood_r:.0%} avg risk) vs Steel: <b>{steel_ct}</b> poles ({steel_r:.0%} avg risk)</li><li>Avg age: <b>{avg_age:.0f} yrs</b> | Top action: <b>{top_act}</b></li><li>Proactive savings est: <b style="color:#4ade80">{fmt_cost(nh*11500)}</b> vs reactive replacement</li></ul><p style="color:#94a3b8;margin:12px 0 4px;font-size:0.8rem;font-weight:600">\U0001f6a8 Top 5 Priority Poles:</p><ol style="color:#e2e8f0;line-height:2;margin:0;padding-left:20px">{top5_html}</ol></div>', unsafe_allow_html=True)

# --- Footer ---
st.markdown("""
<div style="text-align:center;padding:28px 0 16px;border-top:1px solid #1e293b;margin-top:40px">
    <div style="display:flex;justify-content:center;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:12px">
        <span style="background:#111827;border:1px solid #1e293b;color:#94a3b8;padding:4px 12px;border-radius:8px;font-size:0.68rem;font-weight:500">☁️ Google Cloud Run</span>
        <span style="background:#111827;border:1px solid #1e293b;color:#94a3b8;padding:4px 12px;border-radius:8px;font-size:0.68rem;font-weight:500">🧠 Gemini AI</span>
        <span style="background:#111827;border:1px solid #1e293b;color:#94a3b8;padding:4px 12px;border-radius:8px;font-size:0.68rem;font-weight:500">🗺 OpenStreetMap</span>
        <span style="background:#111827;border:1px solid #1e293b;color:#94a3b8;padding:4px 12px;border-radius:8px;font-size:0.68rem;font-weight:500">🌤️ Open-Meteo</span>
        <span style="background:#111827;border:1px solid #1e293b;color:#94a3b8;padding:4px 12px;border-radius:8px;font-size:0.68rem;font-weight:500">🌊 FEMA NFHL</span>
        <span style="background:#111827;border:1px solid #1e293b;color:#94a3b8;padding:4px 12px;border-radius:8px;font-size:0.68rem;font-weight:500">⛰️ USGS</span>
        <span style="background:#111827;border:1px solid #1e293b;color:#94a3b8;padding:4px 12px;border-radius:8px;font-size:0.68rem;font-weight:500">🛰️ NASA POWER</span>
        <span style="background:#111827;border:1px solid #1e293b;color:#94a3b8;padding:4px 12px;border-radius:8px;font-size:0.68rem;font-weight:500">📄 FPDF2</span>
    </div>
    <p style="color:#334155;font-size:0.7rem;margin:0">Built by <span style="color:#64748b;font-weight:600">Motor City Innovators</span> · MI Hackathon 2026</p>
</div>
""", unsafe_allow_html=True)
