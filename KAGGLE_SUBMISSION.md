# ⚡ Pole Risk Intelligence — AI-Powered Grid Defense for Michigan's 4.7M Utility Poles

### *Assessing current pole conditions & predicting failures before the next storm hits — powered by 8 real-time APIs and Google Gemini AI*

**Team:** Motor City Innovators  
**Developers:** Arijit Dey, Kalyankar Sai  
**Track:** Michigan Infrastructure & Energy  

---

## 🌟 Inspiration

Michigan's aging electrical grid is one of the most vulnerable in the nation. In 2023 alone, DTE Energy customers experienced an average of **over 5 major outage events**, with some storms leaving hundreds of thousands without power for days. The root cause? **Over 4.7 million wooden utility poles** crisscross the state, many decades old, battered by increasingly severe weather, encroached by vegetation, and sitting in flood-prone zones — yet utilities still rely on **reactive, complaint-driven maintenance** and slow manual inspections.

We identified a critical gap: **there is no unified, AI-powered platform** that combines real-time environmental data with pole infrastructure attributes to proactively predict which poles are most likely to fail *before* the next storm hits. Every hour of unplanned outage costs Michigan's economy millions in lost productivity, spoiled goods, and emergency response. Rural and underserved communities are disproportionately affected.

We set out to build a tool that transforms utility pole maintenance from **reactive to predictive** — giving field crews, planners, and emergency managers a single dashboard to see risk, prioritize work, and act fast.

---

## 🔧 What the Project Does

**Pole Risk Intelligence Dashboard** is a full-stack, AI-powered web application that assesses the failure risk of every utility pole in Metro Detroit using **8 real-time public data sources** and **Google Gemini AI**.

When a user logs in, they experience:

- **🗺️ Interactive 3D Risk Map** — A PyDeck-powered map showing ~1,000 real utility poles color-coded by risk (Critical → Low). Users can filter by risk level, material, age, and voltage.
- **🔍 Pole Inspector** — Select any pole for a deep-dive: risk gauges, environmental scores (flood, vegetation, wind, terrain), and an **AI-generated risk narrative** explaining *why* that pole is at risk in plain English.
- **📊 Analytics Dashboard** — Plotly charts showing risk distribution, aging curves, material breakdown, and geographic clustering patterns.
- **🌪️ Storm Simulator** — Slide a wind speed dial to simulate storm events and instantly see which poles would be impacted, with dynamic re-scoring.
- **📋 AI Work Orders** — One-click generation of **branded PDF work orders** with AI-written repair descriptions, dynamic cost estimates, and email dispatch to field crews.
- **📸 Vision AI** — Upload a photo of any pole and Gemini's multimodal model analyzes visible damage, lean, rot, vegetation contact, and hardware condition.
- **🤖 AI Assistant** — Chat with a context-aware AI that knows the entire pole dataset and can answer questions like *"Which neighborhoods have the most critical poles?"*

**Target Track:** Michigan Infrastructure & Energy — specifically grid resilience and predictive maintenance for electric utilities.

---

## 🛠️ How It Was Built

### Tech Stack
| Layer | Technology |
| ----- | ---------- |
| Frontend | Streamlit with custom dark-theme CSS, Material Symbols |
| Visualization | PyDeck (3D maps), Plotly (charts), Folium (geospatial) |
| AI Engine | Google Gemini API (`google-genai`) — multi-model fallback chain |
| Data Pipeline | Python (pandas, numpy, requests) with 1-hour disk cache |
| PDF Generation | fpdf2 — branded work order documents |
| Deployment | Docker (Python 3.11-slim) → Google Cloud Run |

### 8 Public Data Sources (Zero API Keys Required)
1. **OpenStreetMap Overpass API** — Real power pole locations (lat/lon, material, voltage tags)
2. **Open-Meteo Forecast API** — Current wind speed, gusts, precipitation
3. **Open-Meteo Historical API** — 12-month storm exposure history per grid cell
4. **FEMA National Flood Hazard Layer (ArcGIS)** — Flood zone classification per pole
5. **USGS Elevation Point Query Service** — Terrain elevation for drainage/exposure scoring
6. **NASA POWER API** — Monthly precipitation averages (vegetation growth proxy)
7. **OSM Landuse Query** — Vegetation land cover density per grid cell
8. **OSM Water Bodies** — Proximity to rivers/lakes (storm surge amplification)

### AI Architecture

We implemented a **6-model fallback chain** for maximum reliability:
`gemini-2.0-flash → flash-lite → 1.5-flash → gemma-3-27b → 12b → 4b → local fallback`

This ensures the dashboard never fails even if a specific model is rate-limited or unavailable.

#### 🤖 Current AI Implementations

| Feature | AI Model | How It Works |
| ------- | -------- | ------------ |
| **Risk Narratives** | Gemini 2.0 Flash | Given a pole's risk score, material, age, and environmental scores, Gemini generates a plain-English explanation of *why* the pole is at risk and what to do about it |
| **Vision AI** | Gemini Multimodal | Users upload a pole photo → image is base64-encoded → Gemini analyzes visible damage, lean angle, rot, vegetation contact, cracked crossarms, and hardware corrosion |
| **Work Order Generation** | Gemini Flash | AI writes professional repair descriptions, priority justifications, and safety notes tailored to each pole's specific failure mode |
| **Email Drafting** | Gemini Flash | Generates dispatch-ready email bodies with pole ID, location, risk summary, and recommended crew actions |
| **AI Assistant** | Gemini Chat | Context-aware conversational AI injected with the full pole dataset summary — answers questions like "Which zip code has the most critical poles?" or "What's the average age of high-risk wood poles?" |
| **Dynamic Cost Estimation** | Heuristic Engine | Rule-based model using risk score, material, age, vegetation density, and flood zone to estimate replacement/repair costs ($2K–$45K range) |

#### 🔮 Future AI Implementations (Planned)

| Feature | Planned Approach | Impact |
| ------- | ---------------- | ------ |
| **ML Risk Prediction** | Train XGBoost/LightGBM on historical pole failure data from utility partners | Replace heuristic scoring with data-driven failure probability (0–1) |
| **Anomaly Detection** | Isolation Forest on sensor/inspection data streams | Auto-flag poles with unusual degradation patterns before they reach Critical |
| **NLP Inspection Reports** | Fine-tuned LLM on utility inspection logs | Extract structured risk data from free-text field crew reports |
| **Predictive Storm Impact** | GNN (Graph Neural Network) over grid topology + NWS forecast | Predict cascade failure paths — which poles failing triggers downstream outages |
| **Computer Vision at Scale** | Fine-tuned object detection (YOLOv8) on pole imagery | Automated defect detection from drone/streetview imagery fleet-wide |
| **Reinforcement Learning Scheduler** | RL agent optimizing maintenance crew routing | Maximize risk reduction per dollar spent given crew constraints and geography |
| **RAG Knowledge Base** | Retrieval-Augmented Generation over utility standards (NESC, RUS) | AI Assistant answers code-compliance questions with cited references |

### Data Processing
All 8 APIs feed into a **grid-based scoring engine** in `real_data.py` (~440 lines). Metro Detroit is divided into grid cells; environmental scores (flood, vegetation, wind, terrain) are computed per cell and then assigned to each pole within that cell. A composite **risk score (0–100)** is calculated as a weighted combination of all factors including pole age, material, voltage, and environmental exposure.

---

## 🚧 Challenges We Ran Into

1. **API Rate Limits & Reliability** — Several free APIs (especially NASA POWER and FEMA ArcGIS) would intermittently return 422/timeout errors. We solved this with a **disk-based caching layer** (1-hour TTL) and graceful fallbacks that assign neutral scores when an API is unavailable.

2. **PDF Generation Layout Bugs** — FPDF2's `multi_cell()` method threw persistent "Not enough horizontal space" errors. After multiple iterations, we fixed it by explicitly resetting `pdf.set_x(10)` before every multi-cell call — a subtle but critical fix.

3. **Gemini Model Availability** — During peak hackathon hours, `gemini-2.0-flash` would hit quota limits. Our 6-model fallback chain was born out of necessity and became one of our strongest features.

4. **Streamlit Layout Constraints** — Building a professional-looking login page and dark theme within Streamlit's opinionated layout system required extensive custom CSS injection and creative use of `st.markdown` with HTML.

5. **Data Fusion at Scale** — Joining 8 heterogeneous APIs (REST, ArcGIS, Overpass QL) into a single coherent DataFrame with consistent scoring required careful normalization and a grid-based spatial join approach.

6. **Cost Estimation Without Historical Data** — With no access to actual utility repair cost data, we built a **dynamic cost estimation function** that factors in risk score, material type, pole age, vegetation score, and flood exposure to generate realistic cost ranges.

---

## 🏆 Accomplishments We're Proud Of

- **100% Real Data** — Every pole on our map is a real utility pole from OpenStreetMap. Every risk score is computed from real environmental data. Zero synthetic/mock data in production.

- **8 APIs, Zero Keys** — We built a complete data pipeline using only free, publicly available APIs. No paid subscriptions, no API keys, no vendor lock-in.

- **AI That Actually Helps** — The Gemini integration isn't a gimmick. It generates actionable risk narratives, writes work order descriptions that field crews can use, and analyzes pole photos for visible defects.

- **Production-Ready Deployment** — The app runs on Google Cloud Run with Docker containerization, handles concurrent users, and is accessible via a public HTTPS URL.

- **End-to-End Workflow** — From risk identification → pole inspection → work order generation → PDF download → email dispatch. A utility worker can go from "which pole is at risk?" to "work order sent to crew" in under 60 seconds.

- **Professional UI/UX** — Custom dark theme, metric cards with color-coded risk indicators, branded PDFs, and a clean login page — built entirely in Streamlit.

---

## 📚 What We Learned

- **Michigan's grid is more vulnerable than we thought.** Cross-referencing flood zones, vegetation density, and pole age revealed that a significant percentage of poles in certain Detroit neighborhoods score as Critical or High risk — and many are in areas with known outage history.

- **Free public data is surprisingly powerful.** The combination of OSM, Open-Meteo, FEMA, USGS, and NASA provides enough signal to build meaningful risk models without any proprietary datasets.

- **AI model reliability matters more than capability.** A fallback chain of 6 models that always returns *something useful* is better than a single cutting-edge model that fails 10% of the time.

- **Streamlit can do more than prototypes.** With enough custom CSS and architectural planning, Streamlit can deliver a professional, multi-page application — but you have to fight its defaults.

- **Domain expertise is the bottleneck.** The hardest part wasn't the code — it was understanding how utilities actually prioritize pole replacement, what field crews need in a work order, and which environmental factors matter most for structural failure.

---

## 🔮 Next Steps for Our Project

If we had more time, here's what we'd build next:

1. **Real Utility Data Integration** — Partner with DTE Energy or Consumers Energy to incorporate actual pole inspection records, outage history, and asset management data for validated risk scoring.

2. **Machine Learning Risk Model** — Train a supervised model on historical pole failure data to replace our heuristic scoring with a data-driven prediction engine (XGBoost/LightGBM).

3. **Real-Time Storm Alerts** — Connect to NWS weather alerts to automatically flag at-risk poles when severe weather is incoming, with push notifications to field crews.

4. **Mobile Field App** — Build a companion mobile interface (Flutter/React Native) so line workers can access pole data, submit inspection photos, and update work orders from the field.

5. **Statewide Expansion** — Scale from Metro Detroit to all of Michigan's 83 counties. The architecture is region-agnostic — just change the bounding box.

6. **Digital Twin Integration** — Connect pole risk data with a 3D digital twin of the grid for immersive planning and scenario modeling.

7. **Cost-Benefit Optimizer** — Given a fixed annual maintenance budget, algorithmically determine the optimal set of poles to service for maximum risk reduction.

To turn this into a deployable solution, we'd need: utility data partnerships, a proper ML training pipeline, SOC2 compliance for handling infrastructure data, and integration with existing utility work management systems (e.g., Oracle WAM, IBM Maximo).

---

*Built in 48 hours for MI Hackathon 2026 by Arijit Dey & Kalyankar Sai — Team Motor City Innovators*
