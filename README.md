# ⚡ Pole Risk Intelligence Dashboard

> **MI Hackathon 2026** — Team: Motor City Innovators  
> **Developers:** Arijit Dey, Kalyankar Sai

An AI-powered utility pole risk assessment platform for Metro Detroit, combining 8 real-time APIs, Google Gemini AI, and interactive geospatial analytics into a single Streamlit dashboard.

---

## 📐 Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          USER BROWSER                                       │
│  ┌───────────┐                                                              │
│  │ Login Page │──▶ Session Auth (st.session_state)                          │
│  └─────┬─────┘                                                              │
│        ▼                                                                    │
│  ┌──────────────────────────────────────────────────────────────────────┐   │
│  │                    STREAMLIT DASHBOARD (app.py)                       │   │
│  │                                                                      │   │
│  │  ┌──────────┬──────────┬───────────┬───────────┬─────────┬────────┐ │   │
│  │  │ Risk Map │ Pole     │ Analytics │ Storm Sim │ Work    │ Vision │ │   │
│  │  │ (PyDeck) │ Inspector│ (Plotly)  │           │ Orders  │ AI     │ │   │
│  │  └────┬─────┴────┬─────┴─────┬─────┴─────┬─────┴────┬────┴───┬────┘ │   │
│  │       │          │           │           │          │        │       │   │
│  │  ┌────▼──────────▼───────────▼───────────▼──────────▼────────▼────┐ │   │
│  │  │              SIDEBAR: Filters, CSV Export, Sign Out             │ │   │
│  │  └────────────────────────────────────────────────────────────────┘ │   │
│  └──────────────────────────────┬───────────────────────────────────────┘   │
└─────────────────────────────────┼───────────────────────────────────────────┘
                                  │
                    ┌─────────────▼──────────────┐
                    │     BACKEND SERVICES        │
                    │                             │
     ┌──────────────┼──────────────┐              │
     ▼              ▼              ▼              │
┌─────────┐  ┌───────────┐  ┌──────────┐        │
│real_data │  │ Google    │  │  FPDF2   │        │
│  .py     │  │ Gemini AI │  │  PDF Gen │        │
│ 8 APIs   │  │ (genai)   │  │          │        │
└────┬─────┘  └─────┬─────┘  └────┬─────┘        │
     │              │              │              │
     │              │              ▼              │
     │              │       ┌──────────┐         │
     │              │       │ Work Order│         │
     │              │       │ PDF + Email│        │
     │              │       └──────────┘         │
     │              │                             │
     │              ├── AI Risk Narratives        │
     │              ├── Vision AI (Multimodal)    │
     │              └── AI Assistant Chat         │
     │                                            │
     └──────────────────────────────────────────┘
```

### 🔌 8-API Data Pipeline (`real_data.py`)

```
┌──────────────────────────────────────────────────────────────────────┐
│                    REAL DATA PIPELINE                                 │
│                                                                      │
│  ┌─────────────────┐   ┌─────────────────┐   ┌──────────────────┐  │
│  │ 1. OSM Overpass  │   │ 2. Open-Meteo   │   │ 3. Open-Meteo    │  │
│  │   Power Poles    │   │   Forecast      │   │   12-mo Archive  │  │
│  │   (locations)    │   │   (wind/precip) │   │   (storm history)│  │
│  └────────┬────────┘   └────────┬────────┘   └────────┬─────────┘  │
│           │                     │                      │            │
│  ┌────────┴────────┐   ┌───────┴─────────┐   ┌───────┴──────────┐ │
│  │ 4. FEMA NFHL    │   │ 5. USGS EPQS    │   │ 6. NASA POWER    │ │
│  │   Flood Zones   │   │   Elevation     │   │   Precipitation  │ │
│  │   (ArcGIS)      │   │   (terrain)     │   │   (veg proxy)    │ │
│  └────────┬────────┘   └───────┬─────────┘   └───────┬──────────┘ │
│           │                     │                      │            │
│  ┌────────┴────────┐   ┌───────┴─────────┐            │            │
│  │ 7. OSM Landuse  │   │ 8. OSM Water    │            │            │
│  │   Vegetation    │   │   Bodies        │            │            │
│  │   Cover         │   │   (proximity)   │            │            │
│  └────────┬────────┘   └───────┬─────────┘            │            │
│           │                     │                      │            │
│           └─────────┬───────────┴──────────────────────┘            │
│                     ▼                                                │
│           ┌─────────────────┐     ┌────────────────┐                │
│           │  Grid Scoring   │────▶│  Disk Cache    │                │
│           │  & Aggregation  │     │  (.api_cache/) │                │
│           └────────┬────────┘     └────────────────┘                │
│                    ▼                                                 │
│           ┌─────────────────┐                                        │
│           │  pd.DataFrame   │  ← 1000 poles, 20+ columns            │
│           │  (risk_score,   │     per pole: lat, lon, material,      │
│           │   veg, flood,   │     age, voltage, risk category,       │
│           │   wind, etc.)   │     flood/veg/wind/terrain scores      │
│           └─────────────────┘                                        │
└──────────────────────────────────────────────────────────────────────┘
```

### 🧠 Gemini AI Integration

```
┌───────────────────────────────────────────────────────┐
│              GEMINI AI (Multi-Model Fallback)          │
│                                                       │
│  Priority Chain:                                      │
│  gemini-2.0-flash ──▶ flash-lite ──▶ 1.5-flash       │
│       ──▶ gemma-3-27b ──▶ 12b ──▶ 4b                 │
│       ──▶ Local Fallback Analysis                     │
│                                                       │
│  Used For:                                            │
│  ├── 🗺️  Risk narrative generation (Pole Inspector)  │
│  ├── 📧  Email body generation (Work Orders)          │
│  ├── 📸  Multimodal pole photo analysis (Vision AI)   │
│  └── 💬  Conversational AI Assistant                  │
└───────────────────────────────────────────────────────┘
```

---

## 🗂️ Project Structure

```
MIHackathon/
├── app.py              # Main Streamlit app (~1100 lines)
│                         - Login page & session auth
│                         - 7 dashboard tabs
│                         - PDF generation (fpdf2)
│                         - Email dispatch (mailto)
│                         - Dynamic cost estimation
│                         - Professional dark theme CSS
├── real_data.py        # 8-API data pipeline (~440 lines)
│                         - OSM, Open-Meteo, FEMA, USGS, NASA
│                         - Grid scoring & aggregation
│                         - 1-hour disk cache
├── requirements.txt    # Python dependencies
├── Dockerfile          # Python 3.11-slim container
├── deploy.sh           # Google Cloud Run deploy script
├── .gcloudignore       # Cloud build exclusions
├── image.png           # Sidebar branding
└── .api_cache/         # Auto-generated API cache (gitignored)
```

---

## 🚀 Deployment Architecture

```
┌──────────────┐      ┌──────────────────┐      ┌─────────────────┐
│  Developer   │      │  Google Cloud     │      │  Google Cloud   │
│  Machine     │─────▶│  Build            │─────▶│  Run            │
│              │      │  (Dockerfile)     │      │  (Container)    │
└──────────────┘      └──────────────────┘      └────────┬────────┘
                                                         │
                       Project: mi-innovators-2026       │
                       Region:  us-central1              │
                       Memory:  1 Gi                     │
                       Timeout: 300s                     │
                       Auth:    Unauthenticated          │
                                                         ▼
                                                 ┌───────────────┐
                                                 │  Public URL    │
                                                 │  (HTTPS)       │
                                                 └───────────────┘
```

---

## 🧩 Tab Features

| Tab | Description | Key Tech |
|-----|-------------|----------|
| **🗺️ Risk Map** | 3D hex/scatter map of all poles | PyDeck, color-coded risk |
| **🔍 Pole Inspector** | Deep-dive into individual pole | Gemini AI narrative, gauges |
| **📊 Analytics** | Charts: risk distribution, aging, material | Plotly bar/pie/scatter |
| **🌪️ Storm Sim** | Simulate wind events, see impact | Slider + dynamic recolor |
| **📋 Work Orders** | AI-generated work orders + PDF download | FPDF2, mailto email |
| **📸 Vision AI** | Upload pole photo → Gemini multimodal analysis | Gemini vision, base64 |
| **🤖 AI Assistant** | Chat with AI about grid infrastructure | Gemini chat, context-aware |

---

## ⚙️ Key Design Decisions

- **No paid API keys required** — all 8 data sources are free/public
- **Multi-model Gemini fallback** — graceful degradation across 6+ models
- **Disk caching** — 1-hour TTL avoids redundant API calls
- **Dynamic cost estimation** — based on risk score, material, age, vegetation & flood exposure
- **Session-based auth** — lightweight login without external auth providers
- **Dark professional theme** — custom CSS with metric cards, Material Symbols icons

---

## 🏃 Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Run locally
streamlit run app.py

# Deploy to Cloud Run
bash deploy.sh
```

---

## 👨‍💻 Authors

- **Arijit Dey** — Architecture, full-stack development, AI integration
- **Kalyankar Sai** — Data pipeline, API integration, analytics

*Built for MI Hackathon 2026 — Team Motor City Innovators*
