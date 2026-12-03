from __future__ import annotations

from typing import Dict, List

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from backend.data_loader import DataLoadError, MAX_CSV_BYTES, load_csv
from backend.models import RoutingProblem, RoutingResult
from backend.solver import VRPSolverError, solve_routing, solve_vrp

app = FastAPI(title="RouteOptim API")


class VRPSolutionResponse(BaseModel):
    total_distance: int
    routes: List[List[int]]
    dropped_nodes: List[int]


@app.post("/solve", response_model=VRPSolutionResponse)
def solve_vrp_endpoint(
    file: UploadFile = File(...),
    vehicle_capacity: int = Form(50, ge=1, le=1_000_000),
    num_vehicles: int = Form(3, ge=1, le=200),
    time_limit_seconds: int = Form(10, ge=1, le=120),
) -> VRPSolutionResponse:
    """Solve a Capacitated VRP from an uploaded CSV file."""
    content = file.file.read(MAX_CSV_BYTES + 1)
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Uploaded CSV exceeds maximum size of {MAX_CSV_BYTES // (1024 * 1024)} MB.",
        )

    try:
        data = load_csv(content, file.filename or "upload.csv")
    except DataLoadError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    capacities = [vehicle_capacity] * num_vehicles

    try:
        solution = solve_vrp(
            locations=data.locations,
            demands=data.demands,
            vehicle_capacities=capacities,
            time_limit_seconds=time_limit_seconds,
        )
    except VRPSolverError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return VRPSolutionResponse(
        total_distance=solution.total_distance,
        routes=solution.routes,
        dropped_nodes=solution.dropped_nodes,
    )


@app.post("/optimize", response_model=RoutingResult)
def optimize_routing_endpoint(problem: RoutingProblem) -> RoutingResult:
    """Solve TSP, CVRP, VRPTW, MDHVRPTW, or PDPTW from a structured JSON specification."""
    try:
        return solve_routing(problem)
    except VRPSolverError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/health")
def health_check() -> Dict[str, str]:
    return {"status": "ok"}
