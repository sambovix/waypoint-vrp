from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from pydantic import BaseModel
from typing import List

from backend.data_loader import load_csv, DataLoadError
from backend.solver import solve_vrp, VRPSolverError

app = FastAPI(title="RouteOptim API")

class VRPSolutionResponse(BaseModel):
    total_distance: int
    routes: List[List[int]]
    dropped_nodes: List[int]

@app.post("/solve", response_model=VRPSolutionResponse)
async def solve_vrp_endpoint(
    file: UploadFile = File(...),
    vehicle_capacity: int = Form(50),
    num_vehicles: int = Form(3),
    time_limit_seconds: int = Form(10),
):
    """
    Solve the VRP problem from an uploaded CSV file.
    """
    try:
        content = await file.read()
        data = load_csv(content, file.filename or "upload.csv")
    except DataLoadError as e:
        raise HTTPException(status_code=400, detail=str(e))
        
    capacities = [vehicle_capacity] * num_vehicles
    
    try:
        solution = solve_vrp(
            locations=data.locations,
            demands=data.demands,
            vehicle_capacities=capacities,
            time_limit_seconds=time_limit_seconds,
        )
    except VRPSolverError as e:
        raise HTTPException(status_code=400, detail=str(e))
        
    return VRPSolutionResponse(
        total_distance=solution.total_distance,
        routes=solution.routes,
        dropped_nodes=solution.dropped_nodes
    )

@app.get("/health")
def health_check():
    return {"status": "ok"}
