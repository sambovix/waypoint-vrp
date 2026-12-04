# RouteOptim: Multi-Variant Vehicle Routing Optimization

[![CI](https://github.com/sambovix/waypoint-vrp/actions/workflows/ci.yml/badge.svg)](https://github.com/sambovix/waypoint-vrp/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![OR-Tools](https://img.shields.io/badge/Solver-Google%20OR--Tools-orange.svg)](https://developers.google.com/optimization)
[![Streamlit](https://img.shields.io/badge/Frontend-Streamlit-FF4B4B.svg)](https://streamlit.io/)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-routeoptim.streamlit.app-2563EB.svg)](https://routeoptim.streamlit.app/)

> **RouteOptim** is an open-source decision-support system for last-mile and middle-mile logistics optimization. Powered by **Google OR-Tools**, it solves **TSP**, **CVRP**, **VRPTW**, **MDHVRPTW**, and **PDPTW** instances over a unified domain schema while quantifying fuel savings, Scope 1 CO₂ impact, and operating cost economics.

Built by [**Mohamed Abderrahmane AYATI**](https://devaultos.me) | Master's student in Supply Chain Management, passionate about building at the intersection of **Operations Research**, **AI**, and **Supply Chain Digitalization**.

---

## ✨ Live Demo Preview & Routing Solutions

**Live interactive app:** [routeoptim.streamlit.app](https://routeoptim.streamlit.app/)

### KPI Dashboard: Logistics & ESG Impact Metrics

![RouteOptim KPI Dashboard](docs/demo_kpis.png)
*CVRP run across 19 stops in Algiers (`-40.3%` / `-50.5 km` reduction vs. sequential baseline, `5.3 L` fuel saved, `14.2 kg` Scope 1 CO₂ avoided).*

### 1. CVRP (Capacitated Vehicle Routing Problem)

![RouteOptim Optimized CVRP Map](docs/demo_full_view.png)
*Color-coded 3-vehicle dispatch with numbered sequence badges (`1..8`), compact route legend, and per-vehicle payload balance (`90/93u`, `90/93u`, `54/93u`).*

![Naive Baseline Comparison](docs/demo_naive.png)
*Sequential single-vehicle routing baseline (`125.5 km`) displayed for direct comparison.*

![Route Details and Payload Utilization](docs/demo_details.png)
*Stop-by-stop vehicle itinerary showing ETA, wait, service dwell, departure clock, and payload utilization bar (`96.8%`).*

### 2. TSP (Travelling Salesman Problem)

![RouteOptim TSP Single-Vehicle Tour](docs/demo_tsp.png)
*Capacity-unconstrained single-vehicle shortest tour covering all 19 Algiers stops in `58.0 km` (`-53.7%` vs. sequential baseline), supporting both closed and open tours.*

### 3. VRPTW (Vehicle Routing with Time Windows)

![RouteOptim VRPTW Dispatch](docs/demo_vrptw.png)
*Temporal routing dimension honoring single or multiple customer time windows, service dwell times, vehicle shifts, and mandatory driver breaks.*

### 4. MDHVRPTW (Multi-Depot Heterogeneous Fleet VRPTW)

![RouteOptim MDHVRPTW Fleet Editor and KPIs](docs/demo_mdhvrptw.png)
*Interactive heterogeneous fleet editor configuring per-vehicle origin/return depots, capacities, shift windows, skills, fixed costs, and cost per km.*

![RouteOptim MDHVRPTW Multi-Depot Map](docs/demo_mdhvrptw_map.png)
*Two-depot Algiers dispatch (`Place des Martyrs` + `Bab El Oued`) routing 3 vehicles across 18 stops.*

### 5. PDPTW (Pickup & Delivery Problem with Time Windows)

![RouteOptim PDPTW Shipments Dashboard](docs/demo_pdptw.png)
*All 4 paired orders (`53u` total) dispatched via refrigerated vehicle `V2` (`standard;cold`) in `38.9 km` (`2h 23m`), `$33.05` total operating cost.*

![RouteOptim PDPTW Paired Map](docs/demo_pdptw_map.jpg)
*Single consolidated route with green pickup (`P`) and orange/blue delivery (`D`) numbered sequence markers across Greater Algiers.*

![RouteOptim PDPTW Route Details](docs/demo_pdptw_details.png)
*Pickup-before-delivery itinerary (`10:56 → 13:19`) tracking live onboard cargo load (`0 → 12 → 20 → 8 → 0 → 15 → 33 → 18 → 0u`, `82.5%` peak capacity).*

![RouteOptim PDPTW Export](docs/demo_pdptw_export.jpg)
*Exportable stop schedule (`CSV`), standalone offline-compatible `HTML` map, and `JSON` solver payload.*

---

## 🧠 Operations Research & Supply Chain Context

Last-mile delivery represents up to **53% of total logistics costs** ([Capgemini Research Institute](https://www.capgemini.com/)). Without algorithmic dispatching, sequential or manual routing leads to overlapping vehicle paths, underutilized fleet capacity, excess fuel burn, and higher Scope 1 carbon emissions.

RouteOptim models classic and industrial routing variants through one OR-Tools engine:

| Variant | Capabilities |
|---|---|
| **TSP** | Single-vehicle shortest closed or open tour (capacity unconstrained) |
| **CVRP** | Homogeneous multi-vehicle dispatching constrained by vehicle capacities |
| **VRPTW** | Single/multiple customer time windows, service times, driver breaks, and shift windows |
| **MDHVRPTW** | Multiple start/end depots, open trips, heterogeneous capacities, fixed/km costs, vehicle skills |
| **PDPTW** | Paired pickup-and-delivery shipments with precedence, same-vehicle coupling, and time windows |
| **Supply Chain Analytics** | Configurable road circuity multiplier, average speed, fuel burn, Scope 1 CO₂, multi-currency |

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

- **Google OR-Tools Metaheuristic Engine**: *Path Cheapest Arc* initial strategy + *Guided Local Search (GLS)* to escape local minima
- **Zero-Dependency Distance Engine**: In-memory Haversine distance matrix, no external API, no subscription fees
- **Supply Chain & ESG Analytics**: Fuel savings, GHG Protocol Scope 1 CO₂ reduction, and operational cost impact
- **Multi-Country Benchmark Dataset**: 10 international logistics hubs (Algeria, France, USA, Japan, UK, Germany, Brazil, India, UAE, Australia)
- **Interactive Geospatial Visualization**: Folium/Leaflet route overlays with depot markers, sequential stop badges, and vehicle payload tracking
- **Production Architecture**: Decoupled backend (solver + FastAPI), Streamlit dashboard, pytest test suite, GitHub Actions CI, Docker support

---

## 📁 Project Structure

```
waypoint-vrp/
├── backend/
│   ├── analytics.py          # Supply chain, fuel, CO₂, and cost model
│   ├── app.py                # FastAPI endpoints (POST /solve, POST /optimize)
│   ├── data_loader.py        # CSV validation (stops & shipments) & Nominatim geocoding
│   ├── distance_matrix.py    # Haversine + circuity matrix and travel duration calculator
│   ├── models.py             # Canonical Pydantic domain schema (RoutingProblem / RoutingResult)
│   └── solver.py             # Unified Google OR-Tools solver (TSP, CVRP, VRPTW, MDHVRPTW, PDPTW)
├── frontend/
│   ├── components/           # State, fleet editor, Folium maps, KPIs, exports
│   └── app.py                # Streamlit interactive dashboard
├── data/
│   └── sample_deliveries.csv # Multi-country benchmark (96 stops across 10 countries)
├── tests/                    # Automated pytest unit & integration suite (31 tests)
├── docs/                     # Screenshots & visual assets
├── .github/workflows/ci.yml  # GitHub Actions CI pipeline (ruff, mypy, pytest, docker)
├── pyproject.toml            # Ruff and mypy configuration
├── .streamlit/config.toml    # Explicit light theme configuration
├── Dockerfile                # Hardened non-root container image
├── requirements.txt          # Runtime dependencies
├── requirements-dev.txt      # Lint, type-check, and test dependencies
├── CONTRIBUTING.md
├── LICENSE (MIT)
└── README.md
```

---

## ⚡ Quick Start

### Option 1: Local Python Environment

```bash
# Clone the repository
git clone https://github.com/sambovix/waypoint-vrp.git
cd waypoint-vrp

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Launch the app
streamlit run frontend/app.py
```

Open **http://localhost:8501** in your browser.

### Option 2: Docker (One Command)

```bash
docker build -t routeoptim .
docker run -p 8501:8501 routeoptim
```

### Option 3: Headless REST API (FastAPI)

```bash
uvicorn backend.app:app --host 0.0.0.0 --port 8000
```

API docs at **http://localhost:8000/docs**:
- `POST /solve`: multipart CSV upload for homogeneous CVRP
- `POST /optimize`: structured JSON payload supporting `tsp`, `cvrp`, `vrptw`, `mdhvrptw`, and `pdptw`

---

## 📘 User Guide: How to Use RouteOptim

### 1. Loading Your Delivery Data

RouteOptim accepts CSV files with delivery stop information. You have two options:

#### Option A: Coordinates (Recommended, instant)

```csv
id,latitude,longitude,demand,address,country
depot,36.7538,3.0588,0,Central Warehouse,Algeria
D01,36.7650,3.0470,12,Bab El Oued,Algeria
D02,36.7430,3.0730,8,Belouizdad,Algeria
D03,36.7270,3.0850,15,Hussein Dey,Algeria
```

#### Option B: Addresses (Geocoded automatically via Nominatim)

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
| `demand` | ✅ | Non-negative units to deliver (depot must be `0`) |
| `address` | ✅* | Physical address for Nominatim geocoding |
| `country` | ❌ | Enables region filtering in the sidebar |
| `tw_start`, `tw_end` | ❌ | Optional service time window (`HH:MM` or integer minutes) |
| `service_minutes` | ❌ | Optional service dwell time in minutes |
| `priority` | ❌ | Optional integer priority (`1`–`10000`, default `100`) |
| `skills` | ❌ | Optional required vehicle skills (`;` or `|` separated) |

*\*Either `latitude`+`longitude` or `address` is required. Both can coexist.*

For **PDPTW**, paired shipment CSV files expect `id`, `amount`, pickup/delivery coordinates or addresses, and optional `pickup_tw_*` / `delivery_tw_*` / `skills` columns.

### 2. Configuring the Optimization

In the Streamlit sidebar:

| Parameter | What It Controls | Tips |
|---|---|---|
| **Problem Variant** | Selects `Auto`, `TSP`, `CVRP`, `VRPTW`, `MDHVRPTW`, or `PDPTW` | `Auto` adapts dynamically to columns in your CSV |
| **Region & Depots** | Country filter + single or multi-depot selection | Multi-depot enables per-vehicle fleet table editing |
| **Customize Delivery Stops** | Select specific stops to include | Leave empty to include all stops in the region |
| **Fleet Configuration** | Vehicle count, capacity, shifts, skills, and fixed/km costs | Interactive `data_editor` unlocks in MDHVRPTW and PDPTW |
| **Supply Chain & Cost** | Road circuity factor (`1.30` default), speed (`40 km/h`), route start clock, fuel, CO₂, currency | Adjust assumptions live before or between runs |
| **Solver Controls** | Search budget (`1–60s`), `allow_drops`, soft time windows | Unassign infeasible tasks cleanly with clear reasons |

Before solving, RouteOptim displays a **Network Preview Map** and **Loaded Dataset** table so you can inspect stops and demands visually.

### 3. Understanding the Results

After clicking **Optimize**, RouteOptim displays:

| Panel | What It Shows |
|---|---|
| **Logistics KPIs** | Baseline vs. optimized distance, reduction %, fleet utilization |
| **Supply Chain Impact** | Fuel impact (L), Scope 1 CO₂ (kg), operating economics in chosen currency |
| **Optimized Routes Map** | Numbered stop badges, color-coded route legend chips, layer control, unassigned markers |
| **Naive Baseline Map** | Sequential single-vehicle route when baseline comparison applies |
| **Route Details** | Payload utilization bars + ETA, wait, service, departure, and load per stop |
| **Export** | Route schedule CSV, standalone offline-compatible HTML map, and structured JSON output |

### 4. Customizing for Your Business

#### Custom Fuel Consumption & Cost Parameters

The default impact calculation assumes standard light commercial vehicle parameters:

| Parameter | Default | Source |
|---|---|---|
| Fuel consumption | 10.5 L/100km | Industry average for LCVs |
| CO₂ emission factor | 2.68 kg CO₂/L | GHG Protocol diesel standard |
| Operating cost | $0.85/km (auto-converted to `€` / `DZD`) | Reference FX: `1 $ = 0.92 € = 135 DZD` |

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
pip install -r requirements-dev.txt
pytest -v --cov=backend
```

The automated test suite validates matrix properties, solver invariants across all five variants (TSP, CVRP, VRPTW, MDHVRPTW, PDPTW), CSV parsing and mocked Nominatim geocoding, Supply Chain formulas, XSS escaping, and REST endpoints.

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
