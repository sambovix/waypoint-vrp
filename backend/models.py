from __future__ import annotations

import math
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

ProblemVariant = Literal["auto", "tsp", "cvrp", "vrptw", "mdhvrptw", "pdptw"]
StopKind = Literal["start", "job", "pickup", "delivery", "end"]


class TimeWindow(BaseModel):
    """Half-open planning interval measured in seconds from horizon start."""

    start_seconds: int = Field(..., ge=0)
    end_seconds: int = Field(..., ge=0)

    @model_validator(mode="after")
    def validate_bounds(self) -> TimeWindow:
        if self.end_seconds < self.start_seconds:
            raise ValueError(
                f"TimeWindow end_seconds ({self.end_seconds}) must be >= start_seconds ({self.start_seconds})."
            )
        return self


class LocationPoint(BaseModel):
    """Geographic coordinate in WGS84 degrees."""

    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    label: Optional[str] = None

    @field_validator("latitude", "longitude")
    @classmethod
    def check_finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Coordinate values must be finite numbers.")
        return value


class VehicleSpec(BaseModel):
    """Heterogeneous vehicle definition supporting shifts, skills, and open trips."""

    id: str = Field(..., min_length=1)
    capacities: List[int] = Field(default_factory=lambda: [0])
    start_index: Optional[int] = Field(default=0, ge=0)
    end_index: Optional[int] = Field(default=0, ge=0)
    time_window: Optional[TimeWindow] = None
    breaks: List[TimeWindow] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    fixed_cost: float = Field(default=0.0, ge=0.0)
    cost_per_km: Optional[float] = Field(default=None, ge=0.0)
    speed_factor: float = Field(default=1.0, gt=0.0, le=5.0)

    @field_validator("capacities")
    @classmethod
    def validate_capacities(cls, values: List[int]) -> List[int]:
        if not values:
            raise ValueError("Vehicle capacities must contain at least one metric.")
        for idx, cap in enumerate(values):
            if cap < 0:
                raise ValueError(f"Vehicle capacity[{idx}] must be >= 0 (got {cap}).")
        return values

    @model_validator(mode="after")
    def validate_endpoints(self) -> VehicleSpec:
        if self.start_index is None and self.end_index is None:
            raise ValueError(
                f"Vehicle '{self.id}' must define at least start_index or end_index."
            )
        return self


class DeliveryJob(BaseModel):
    """Single-location visit with delivery and/or backhaul pickup quantities."""

    id: str = Field(..., min_length=1)
    location_index: int = Field(..., ge=0)
    deliveries: List[int] = Field(default_factory=lambda: [0])
    pickups: List[int] = Field(default_factory=lambda: [0])
    service_seconds: int = Field(default=0, ge=0)
    time_windows: List[TimeWindow] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    priority: int = Field(default=100, ge=1, le=10_000)

    @field_validator("deliveries", "pickups")
    @classmethod
    def validate_non_negative_quantities(cls, values: List[int]) -> List[int]:
        if not values:
            raise ValueError("Quantity vectors must contain at least one metric.")
        for idx, qty in enumerate(values):
            if qty < 0:
                raise ValueError(f"Quantity[{idx}] must be >= 0 (got {qty}).")
        return values


class ShipmentStep(BaseModel):
    """Either the pickup or delivery leg of a paired shipment."""

    location_index: int = Field(..., ge=0)
    service_seconds: int = Field(default=0, ge=0)
    time_windows: List[TimeWindow] = Field(default_factory=list)


class ShipmentPair(BaseModel):
    """Paired pickup-and-delivery order that must travel on a single vehicle."""

    id: str = Field(..., min_length=1)
    pickup: ShipmentStep
    delivery: ShipmentStep
    amounts: List[int] = Field(default_factory=lambda: [0])
    skills: List[str] = Field(default_factory=list)
    priority: int = Field(default=100, ge=1, le=10_000)

    @field_validator("amounts")
    @classmethod
    def validate_amounts(cls, values: List[int]) -> List[int]:
        if not values:
            raise ValueError("Shipment amounts must contain at least one metric.")
        for idx, qty in enumerate(values):
            if qty < 0:
                raise ValueError(f"Shipment amount[{idx}] must be >= 0 (got {qty}).")
        return values


class RoutingProblem(BaseModel):
    """Unified optimization request covering TSP, CVRP, VRPTW, MDHVRPTW, and PDPTW."""

    variant: ProblemVariant = "auto"
    locations: List[LocationPoint] = Field(..., min_length=1)
    vehicles: List[VehicleSpec] = Field(..., min_length=1)
    jobs: List[DeliveryJob] = Field(default_factory=list)
    shipments: List[ShipmentPair] = Field(default_factory=list)
    circuity_factor: float = Field(default=1.0, ge=1.0, le=3.0)
    avg_speed_kmh: float = Field(default=40.0, gt=0.0, le=200.0)
    horizon_seconds: int = Field(default=86_400, ge=60, le=604_800)
    time_limit_seconds: int = Field(default=10, ge=1, le=120)
    allow_drops: bool = True
    soft_time_window_penalty: Optional[int] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_problem_consistency(self) -> RoutingProblem:
        num_locations = len(self.locations)

        vehicle_ids = [v.id for v in self.vehicles]
        if len(set(vehicle_ids)) != len(vehicle_ids):
            raise ValueError("Vehicle IDs must be unique.")

        task_ids = [j.id for j in self.jobs] + [s.id for s in self.shipments]
        if len(set(task_ids)) != len(task_ids):
            raise ValueError("Job and shipment IDs must be unique.")

        num_metrics = len(self.vehicles[0].capacities)
        for vehicle in self.vehicles:
            if len(vehicle.capacities) != num_metrics:
                raise ValueError(
                    f"Vehicle '{vehicle.id}' capacity dimensions ({len(vehicle.capacities)}) "
                    f"do not match expected dimension count ({num_metrics})."
                )
            if vehicle.start_index is not None and vehicle.start_index >= num_locations:
                raise ValueError(
                    f"Vehicle '{vehicle.id}' start_index {vehicle.start_index} exceeds location count {num_locations}."
                )
            if vehicle.end_index is not None and vehicle.end_index >= num_locations:
                raise ValueError(
                    f"Vehicle '{vehicle.id}' end_index {vehicle.end_index} exceeds location count {num_locations}."
                )
            if vehicle.time_window and vehicle.time_window.end_seconds > self.horizon_seconds:
                raise ValueError(
                    f"Vehicle '{vehicle.id}' time_window exceeds horizon_seconds ({self.horizon_seconds})."
                )

        for job in self.jobs:
            if job.location_index >= num_locations:
                raise ValueError(
                    f"Job '{job.id}' location_index {job.location_index} exceeds location count {num_locations}."
                )
            if len(job.deliveries) != num_metrics or len(job.pickups) != num_metrics:
                raise ValueError(
                    f"Job '{job.id}' quantity dimensions must match vehicle capacity dimensions ({num_metrics})."
                )
            for tw in job.time_windows:
                if tw.end_seconds > self.horizon_seconds:
                    raise ValueError(
                        f"Job '{job.id}' time_window exceeds horizon_seconds ({self.horizon_seconds})."
                    )

        for shipment in self.shipments:
            if shipment.pickup.location_index >= num_locations:
                raise ValueError(
                    f"Shipment '{shipment.id}' pickup location_index {shipment.pickup.location_index} "
                    f"exceeds location count {num_locations}."
                )
            if shipment.delivery.location_index >= num_locations:
                raise ValueError(
                    f"Shipment '{shipment.id}' delivery location_index {shipment.delivery.location_index} "
                    f"exceeds location count {num_locations}."
                )
            if len(shipment.amounts) != num_metrics:
                raise ValueError(
                    f"Shipment '{shipment.id}' amount dimensions must match vehicle capacity dimensions ({num_metrics})."
                )
            for tw in shipment.pickup.time_windows + shipment.delivery.time_windows:
                if tw.end_seconds > self.horizon_seconds:
                    raise ValueError(
                        f"Shipment '{shipment.id}' time_window exceeds horizon_seconds ({self.horizon_seconds})."
                    )

        if self.variant == "tsp":
            if len(self.vehicles) != 1:
                raise ValueError("TSP variant requires exactly one vehicle.")
            if self.shipments:
                raise ValueError("TSP variant does not support paired pickup-and-delivery shipments.")

        return self


class RouteStop(BaseModel):
    """Single stop event inside an executed vehicle itinerary."""

    node_index: int
    kind: StopKind
    entity_id: Optional[str] = None
    arrival_seconds: int
    departure_seconds: int
    wait_seconds: int
    service_seconds: int
    lateness_seconds: int = 0
    cumulative_loads: List[int] = Field(default_factory=list)


class RouteSchedule(BaseModel):
    """Assigned sequence and performance metrics for a single vehicle."""

    vehicle_id: str
    stops: List[RouteStop]
    distance_m: int
    duration_seconds: int
    cost: float
    peak_loads: List[int] = Field(default_factory=list)


class RoutingResult(BaseModel):
    """Unified response returned by the multi-variant OR-Tools engine."""

    variant_resolved: str
    total_distance_m: int
    total_duration_seconds: int
    total_cost: float
    routes: List[RouteSchedule]
    dropped_ids: List[str] = Field(default_factory=list)
    unassigned_reasons: Dict[str, str] = Field(default_factory=dict)
