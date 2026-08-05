# RouteOptim — Vehicle Routing Problem (VRP) Solver

RouteOptim is an open-source Vehicle Routing Problem solver designed to optimize delivery logistics. By balancing vehicle capacities and geographic coordinates, RouteOptim computes optimal delivery sequences to minimize overall travel distance and fleet operational costs.

## Problem Solved

Last-mile delivery operations often suffer from inefficient routing, leading to excess fuel consumption, vehicle wear, and delay risks. Sequential or unoptimized routes result in overlapping vehicle paths and unnecessary travel distance.

RouteOptim addresses the Capacitated Vehicle Routing Problem (CVRP): given a fleet of vehicles with fixed capacity constraints and a set of delivery destinations with specific demand quantities, it calculates non-overlapping, distance-optimized routes starting and ending at a central depot.

## Demo

![RouteOptim UI Demo](docs/demo.gif)
*Interactive map comparison showing naive sequential delivery vs. optimized Google OR-Tools multi-vehicle routing with real-time distance savings metrics.*

## Key Features

- **Capacitated VRP Optimization**: Employs Google OR-Tools Guided Local Search heuristic for vehicle routing.
- **Offline Haversine Distance Matrix**: Zero external API dependencies, zero latency, and zero subscription costs.
- **Flexible Data Input**: Load custom delivery CSVs (coordinates or addresses) or run instant benchmarks using the included Algiers 20-stop dataset.
- **Interactive Visualization**: Side-by-side metric comparisons and color-coded multi-vehicle Folium route maps.

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/your-username/RouteOptim.git
   cd RouteOptim
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

Launch the Streamlit web application:

```bash
streamlit run frontend/app.py
```

Access the web interface in your browser at `http://localhost:8501`.

### Data Format

Uploaded CSV files should contain the following column header structure:

```csv
id,latitude,longitude,demand
depot,36.7538,3.0588,0
D01,36.7650,3.0470,12
D02,36.7430,3.0730,8
```

Alternatively, an `address` column can be provided for automatic Nominatim geocoding:

```csv
id,address,demand
depot,"Place des Martyrs, Alger",0
D01,"Bab El Oued, Alger",12
```

## Tech Stack

| Layer | Component | Description |
|---|---|---|
| Solver | Google OR-Tools | Open-source VRP routing engine |
| Distance | Haversine Formula | Great-circle distance matrix computation |
| Geocoding | Nominatim / OpenStreetMap | Rate-limited address geocoding |
| Frontend | Streamlit | Interactive web application UI |
| Mapping | Folium | Interactive map visualization |

## License

Distributed under the [MIT License](LICENSE).
