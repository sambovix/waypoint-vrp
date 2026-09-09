# RouteOptim — Capacitated Vehicle Routing Problem (CVRP) Solver

[![CI](https://github.com/your-username/RouteOptim/actions/workflows/ci.yml/badge.svg)](https://github.com/your-username/RouteOptim/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![OR-Tools](https://img.shields.io/badge/Solver-Google%20OR--Tools-orange.svg)](https://developers.google.com/optimization)
[![Streamlit](https://img.shields.io/badge/Frontend-Streamlit-FF4B4B.svg)](https://streamlit.io/)

> **RouteOptim** is an open-source decision-support system for last-mile logistics optimization. Powered by **Google OR-Tools** metaheuristic search, it solves the Capacitated Vehicle Routing Problem to compute distance-optimal delivery schedules while quantifying fuel savings, CO₂ emissions reduction, and operating cost impact.

Built by [**Mohamed Abderrahmane AYATI**](https://devaultos.me) — Master's student in Supply Chain Management, passionate about building at the intersection of **Operations Research**, **AI**, and **Supply Chain Digitalization**.

---

## ✨ Live Demo Preview

### KPI Dashboard — Logistics & ESG Impact Metrics

![RouteOptim KPI Dashboard](docs/demo_kpis.png)
*Real-time distance comparison, fuel savings (litres), CO₂ emissions avoided (GHG Protocol Scope 1), and operating cost reduction.*

### Optimized Multi-Vehicle Route Map — Algiers, Algeria

![RouteOptim Optimized Routes Map](docs/demo_full_view.png)
*Color-coded vehicle routes radiating from Place des Martyrs depot across 19 delivery points in Greater Algiers, with interactive tooltips showing per-stop demand and cumulative vehicle payload.*

### Naive vs. Optimized Side-by-Side

![Naive Baseline Comparison](docs/demo_naive.png)
*Naive sequential single-vehicle routing (before optimization) — used as the baseline to quantify distance and cost savings.*

### Route Details — Vehicle Itineraries & Payload Tracking

![Route Details](docs/demo_details.png)
*Stop-by-stop itinerary per vehicle with cumulative demand load tracking to verify capacity constraint satisfaction.*

---

## 🧠 Operations Research & Supply Chain Context

Last-mile delivery represents up to **53% of total logistics costs** ([Capgemini Research Institute](https://www.capgemini.com/)). Without algorithmic dispatching, sequential or manual routing leads to overlapping vehicle paths, underutilized fleet capacity, excess fuel burn, and higher Scope 1 carbon emissions.

RouteOptim solves the **Capacitated Vehicle Routing Problem (CVRP)**:

| Property | Description |
|---|---|
| **Objective** | Minimize total fleet travel distance |
| **Depot constraint** | Every route starts and ends at a central distribution hub |
| **Capacity constraint** | Total customer demand on any route ≤ vehicle max capacity ($Q_k$) |
| **Assignment constraint** | Each customer is visited exactly once by exactly one vehicle |
| **Disjunction penalty** | Controlled stop-dropping when fleet is over-constrained |

```mermaid
flowchart LR
    A["📄 Delivery CSV\n(Coordinates or Addresses)"] --> B["📐 Haversine\nDistance Matrix"]
    B --> C["⚙️ OR-Tools CVRP\nGuided Local Search"]
    C --> D["🗺️ Optimized Routes\n& Folium Maps"]
    C --> E["📊 Supply Chain KPIs\nFuel · CO₂ · Cost"]
    C --> F["📥 Export\nCSV · HTML · PDF"]
```

---

## 🚀 Key Features

- **Google OR-Tools Metaheuristic Engine** — *Path Cheapest Arc* initial strategy + *Guided Local Search (GLS)* to escape local minima
- **Zero-Dependency Distance Engine** — In-memory Haversine distance matrix, no external API, no subscription fees
- **Supply Chain & ESG Analytics** — Fuel savings, GHG Protocol Scope 1 CO₂ reduction, and operational cost impact
- **Multi-Country Benchmark Dataset** — 10 international logistics hubs (Algeria, France, USA, Japan, UK, Germany, Brazil, India, UAE, Australia)
- **Interactive Geospatial Visualization** — Folium/Leaflet route overlays with depot markers, sequential stop badges, and vehicle payload tracking
- **Production Architecture** — Decoupled backend (solver + FastAPI), Streamlit dashboard, pytest test suite, GitHub Actions CI, Docker support

---

## 📁 Project Structure

```
RouteOptim/
├── backend/
│   ├── analytics.py          # Supply chain, fuel, CO₂ KPI engine
│   ├── app.py                # FastAPI REST API endpoint
│   ├── data_loader.py        # CSV validation & Nominatim geocoder
│   ├── distance_matrix.py    # Haversine distance matrix generator
│   └── solver.py             # Google OR-Tools CVRP solver
├── frontend/
│   └── app.py                # Streamlit interactive dashboard
├── data/
│   └── sample_deliveries.csv # Multi-country benchmark (97 stops, 10 countries)
├── tests/                    # Automated pytest test suite (15 tests)
├── docs/                     # Screenshots & demo assets
├── .github/workflows/ci.yml  # GitHub Actions CI pipeline
├── Dockerfile                # Containerized deployment
├── requirements.txt
├── CONTRIBUTING.md
├── LICENSE (MIT)
└── README.md
```

---

## ⚡ Quick Start

### Option 1 — Local Python Environment

```bash
# Clone the repository
git clone https://github.com/your-username/RouteOptim.git
cd RouteOptim

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Launch the app
streamlit run frontend/app.py
```

Open **http://localhost:8501** in your browser.

### Option 2 — Docker (One Command)

```bash
docker build -t routeoptim .
docker run -p 8501:8501 routeoptim
```

### Option 3 — Headless REST API (FastAPI)

```bash
uvicorn backend.app:app --host 0.0.0.0 --port 8000
```

API docs at **http://localhost:8000/docs**.

---

## 📘 User Guide — How to Use RouteOptim

### 1. Loading Your Delivery Data

RouteOptim accepts CSV files with delivery stop information. You have two options:

#### Option A — Coordinates (Recommended, instant)

```csv
id,latitude,longitude,demand,address,country
depot,36.7538,3.0588,0,Central Warehouse,Algeria
D01,36.7650,3.0470,12,Bab El Oued,Algeria
D02,36.7430,3.0730,8,Belouizdad,Algeria
D03,36.7270,3.0850,15,Hussein Dey,Algeria
```

#### Option B — Addresses (Geocoded automatically via Nominatim)

```csv
id,address,demand
depot,"Place des Martyrs, Alger",0
D01,"Bab El Oued, Alger",12
D02,"Belouizdad, Alger",8
```

| Column | Required | Description |
|---|---|---|
| `id` | ✅ | Unique identifier for each stop (depot must be first row or selected) |
| `latitude` | ✅* | GPS latitude (-90 to 90) |
| `longitude` | ✅* | GPS longitude (-180 to 180) |
| `demand` | ✅ | Units of goods to deliver (depot must be `0`) |
| `address` | ✅* | Physical address for Nominatim geocoding |
| `country` | ❌ | Enables region filtering in the sidebar |

*\*Either `latitude`+`longitude` or `address` is required. Both can coexist.*

### 2. Configuring the Optimization

In the Streamlit sidebar:

| Parameter | What It Controls | Tips |
|---|---|---|
| **Country Selection** | Filters stops by region | Useful for multi-country datasets |
| **Origin Depot** | Starting/ending point for all vehicles | Choose your warehouse or distribution center |
| **Customize Delivery Stops** | Select specific stops to include | Leave empty to use all stops |
| **Fleet Size** | Number of vehicles available | RouteOptim suggests an optimal fleet size |
| **Vehicle Capacity** | Max units each vehicle can carry | Must be ≥ largest single stop demand |
| **Solver Time Budget** | How long OR-Tools searches for a better solution | Longer = potentially better routes (5-60 seconds) |

### 3. Understanding the Results

After clicking **Optimize Routes**, RouteOptim displays:

| Panel | What It Shows |
|---|---|
| **Logistics KPIs** | Naive vs. optimized distance, % reduction, fleet utilization |
| **Supply Chain Impact** | Fuel saved (L), CO₂ avoided (kg), operating cost savings ($) |
| **Optimized Routes Map** | Interactive Folium map with color-coded vehicle paths |
| **Naive Baseline Map** | Unoptimized sequential route for visual comparison |
| **Route Details** | Stop-by-stop itinerary per vehicle with cumulative demand |
| **Export** | Download route schedule (CSV) or interactive map (HTML) |

### 4. Customizing for Your Business

#### Custom Fuel Consumption & Cost Parameters

The default impact calculation assumes standard light commercial vehicle parameters:

| Parameter | Default | Source |
|---|---|---|
| Fuel consumption | 10.5 L/100km | Industry average for LCVs |
| CO₂ emission factor | 2.68 kg CO₂/L | GHG Protocol diesel standard |
| Operating cost | $0.85/km | Fuel + maintenance + driver |

These can be adjusted in [`backend/analytics.py`](backend/analytics.py) by modifying the `compute_supply_chain_impact()` function parameters.

#### Adding Your Own Dataset

1. Prepare a CSV file following the format above
2. Launch the app → select **"Upload my own CSV"** in the sidebar
3. Upload your file → configure fleet parameters → click **Optimize Routes**

---

## 🔬 Mathematical Formulation

### Great-Circle (Haversine) Distance

$$d = 2R \cdot \arcsin\sqrt{\sin^2\!\left(\frac{\Delta\phi}{2}\right) + \cos\phi_1\cos\phi_2\sin^2\!\left(\frac{\Delta\lambda}{2}\right)}$$

Where $R = 6{,}371$ km (Earth's mean radius).

### Supply Chain Impact Metrics

| Metric | Formula |
|---|---|
| **Fuel Saved** | $\Delta d \times \frac{C_{\text{fuel}}}{100}$ where $C_{\text{fuel}} = 10.5$ L/100km |
| **CO₂ Avoided** | $\text{Fuel Saved} \times 2.68$ kg CO₂/L (GHG Protocol) |
| **Cost Saved** | $\Delta d \times C_{\text{op}}$ where $C_{\text{op}} = \$0.85$/km |

---

## 🧪 Running Tests

```bash
pytest -v
```

The test suite validates distance matrix properties, solver constraint satisfaction, CSV error handling, supply chain formulas, and API endpoints.

---

## 🤝 Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup instructions and pull request guidelines. We welcome contributions in:

- Additional VRP variants (time windows, multi-depot)
- Real-time traffic integration
- Cost model calibration for specific fleet types
- UI/UX improvements and localization

---

## 🛠️ Tech Stack

| Layer | Technology | Role |
|---|---|---|
| Optimization | Google OR-Tools | CVRP solver with GLS metaheuristic |
| Distance | Haversine formula | Zero-cost distance matrix |
| Geocoding | Nominatim / OSM | Offline-first, free address resolution |
| Dashboard | Streamlit | Interactive web UI |
| Mapping | Folium / Leaflet | Geospatial route visualization |
| REST API | FastAPI / Uvicorn | Headless solver endpoint |
| Testing | Pytest | Unit + integration test suite |
| CI/CD | GitHub Actions | Automated test pipeline |
| Container | Docker | One-command deployment |

---

## 👤 Author

**Mohamed Abderrahmane AYATI**

Master's student in Supply Chain Management · AI & Programming Enthusiast · Building at the intersection of Supply Chain and Digital Transformation.

🌐 [devaultos.me](https://devaultos.me)

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
