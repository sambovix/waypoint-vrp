# RouteOptim: Capacitated Vehicle Routing Problem (CVRP) Solver

[![CI](https://github.com/your-username/RouteOptim/actions/workflows/ci.yml/badge.svg)](https://github.com/your-username/RouteOptim/actions/workflows/ci.yml)
[![Python Version](https://img.shields.io/badge/python-3.9%20%7C%203.10%20%7C%203.11%20%7C%203.12-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![OR-Tools](https://img.shields.io/badge/Solver-Google%20OR--Tools-orange.svg)](https://developers.google.com/optimization)
[![Streamlit](https://img.shields.io/badge/Frontend-Streamlit-FF4B4B.svg)](https://streamlit.io/)

RouteOptim is an open-source decision-support system and Vehicle Routing Problem (VRP) solver engineered for last-mile logistics optimization. Powered by **Google OR-Tools** and metaheuristic search algorithms, RouteOptim calculates distance-optimal, capacity-constrained delivery schedules while quantifying fuel savings, financial cost reductions, and Scope 1 $CO_2$ emissions avoided.

---

## Operations Research & Supply Chain Context

Last-mile delivery represents up to **53% of total logistics costs**. Without algorithmic dispatching, manual or naive sequential routing leads to overlapping vehicle routes, underutilized vehicle capacity, excessive fuel consumption, and higher operational emissions.

RouteOptim solves the **Capacitated Vehicle Routing Problem (CVRP)**:
- **Objective**: Minimize total fleet travel distance and vehicle operating costs.
- **Constraints**:
  - Every route begins and ends at a central distribution depot.
  - Total customer demand on any route cannot exceed vehicle capacity ($Q_k$).
  - Each customer location is visited exactly once by a single vehicle.
  - Disjunction penalties allow controlled stop dropping when fleet capacity is over-constrained.

```mermaid
flowchart LR
    A[Delivery CSV Data\nLat/Lon or Addresses] --> B[Haversine Distance Matrix\nSymmetric Integer Metres]
    B --> C[OR-Tools CVRP Engine\nGuided Local Search Metaheuristic]
    C --> D[Optimized Route Schedules\nPer-Vehicle Itineraries]
    D --> E[Interactive Folium Maps\nTurn-by-Turn Visuals]
    D --> F[Supply Chain Impact\nFuel, CO2, Cost KPIs]
    D --> G[Export Formats\nCSV Schedule & HTML Map]
```

---

## Key Features

- **Google OR-Tools Metaheuristic Engine**: Uses *Path Cheapest Arc* initial solution strategy and *Guided Local Search (GLS)* to escape local minima.
- **Zero-Dependency Distance Engine**: In-memory Haversine distance matrix computation with zero external API fees, zero quota limits, and zero latency.
- **Supply Chain & ESG Analytics**: Real-time computation of fuel saved (Litres), greenhouse gas emissions avoided ($kg\text{ }CO_2$, GHG Protocol Scope 1), and operating cost reductions.
- **Multi-Country Built-In Benchmark**: Includes curated datasets across 10 international logistics hubs (Algeria, France, USA, Japan, UK, Germany, Brazil, India, UAE, Australia).
- **Interactive Geospatial Visualization**: Folium route overlays, depot marking, sequential stop badges, and cumulative vehicle payload tracking.
- **Production-Ready Architecture**: Decoupled backend solver, Streamlit UI, headless FastAPI endpoint, unit test suite (`pytest`), GitHub Actions CI/CD, and Docker support.

---

## Architecture Overview

```
RouteOptim/
├── backend/
│   ├── analytics.py        # Supply chain, fuel, and CO2 KPI engine
│   ├── app.py              # FastAPI REST API endpoint
│   ├── data_loader.py      # CSV validation & Nominatim geocoder
│   ├── distance_matrix.py  # Haversine distance matrix generator
│   └── solver.py           # Google OR-Tools CVRP solver engine
├── frontend/
│   └── app.py              # Streamlit interactive dashboard & Folium maps
├── data/
│   └── sample_deliveries.csv # Multi-country benchmark dataset
├── tests/                  # Automated pytest test suite
│   ├── test_analytics.py
│   ├── test_api.py
│   ├── test_data_loader.py
│   ├── test_distance_matrix.py
│   └── test_solver.py
├── .github/workflows/
│   └── ci.yml              # GitHub Actions automated CI pipeline
├── Dockerfile              # Containerized deployment definition
├── requirements.txt        # Production dependencies
├── CONTRIBUTING.md         # Contribution guidelines
├── LICENSE                 # MIT License
└── README.md
```

---

## Quick Start

### 1. Local Python Environment

```bash
# Clone the repository
git clone https://github.com/your-username/RouteOptim.git
cd RouteOptim

# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Launch the Streamlit Web Application

```bash
streamlit run frontend/app.py
```
Open `http://localhost:8501` in your browser.

### 3. Launch via Docker

```bash
docker build -t routeoptim .
docker run -p 8501:8501 routeoptim
```

### 4. Headless REST API (FastAPI)

```bash
uvicorn backend.app:app --host 0.0.0.0 --port 8000
```
Interactive API documentation will be accessible at `http://localhost:8000/docs`.

---

## Running Automated Tests

Run the full test suite with `pytest`:

```bash
pytest -v
```

All 15 test cases cover distance calculation, solver constraints, CSV ingestion, ESG impact formulas, and REST API endpoints.

---

## Data Format

Custom CSV uploads support either direct geographic coordinates or physical addresses:

### Coordinate Format (Recommended for zero latency)
```csv
id,latitude,longitude,demand,address,country
depot,36.7538,3.0588,0,Algiers Distribution Center,Algeria
D01,36.7650,3.0470,12,Bab El Oued,Algeria
D02,36.7430,3.0730,8,Belouizdad,Algeria
```

### Address Format (Automatic Nominatim Geocoding)
```csv
id,address,demand
depot,"Place des Martyrs, Alger",0
D01,"Bab El Oued, Alger",12
D02,"Belouizdad, Alger",8
```

---

## Mathematical Formulation & Impact Metrics

### 1. Great-Circle Haversine Distance
Given two coordinates $(\phi_1, \lambda_1)$ and $(\phi_2, \lambda_2)$:

$$\Delta\sigma = 2 \arcsin \sqrt{\sin^2\left(\frac{\Delta\phi}{2}\right) + \cos(\phi_1)\cos(\phi_2)\sin^2\left(\frac{\Delta\lambda}{2}\right)}$$

$$d = R \cdot \Delta\sigma \quad (\text{where } R = 6,371\text{ km})$$

### 2. Supply Chain Impact Formulas
- **Fuel Saved ($L$)**: $\Delta d_{\text{saved}} \times \frac{\text{Fuel Consumption (L/100km)}}{100}$
- **Avoided $CO_2$ ($kg$)**: $\text{Fuel Saved (L)} \times 2.68\text{ kg } CO_2/\text{L}$ *(GHG Protocol Diesel standard)*
- **Cost Reduction ($)**: $\Delta d_{\text{saved}} \times \text{Marginal Cost/km}$

---

## Tech Stack

| Component | Technology | Purpose |
|---|---|---|
| **Optimization Solver** | Google OR-Tools (Python) | Vehicle routing metaheuristics |
| **Distance Matrix** | Haversine Formula | High-speed offline distance computation |
| **Geocoding** | Nominatim / OpenStreetMap | Fallback address-to-coordinate resolution |
| **Dashboard UI** | Streamlit | Interactive parameters and analytics |
| **Geospatial Mapping** | Folium / Leaflet | Multi-color route rendering |
| **REST API** | FastAPI / Uvicorn | Headless solver integration |
| **Testing & CI** | Pytest / GitHub Actions | Continuous integration and quality assurance |
| **Containerization** | Docker | Reproducible deployment |

---

## License

This project is licensed under the [MIT License](LICENSE).
