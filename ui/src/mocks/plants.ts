import type { HealthResponse, PlantsResponse } from "../api/types";

export const healthMock: HealthResponse = {
  status: "healthy",
  version: "1.1.0",
  mock_mode: true,
};

export const plantsMock: PlantsResponse = [
  {
    plant_id: "dka_01",
    name: "DKA Solar Centre Site 14",
    capacity_kwp: 5.4,
    inverter_max_kw: 5.0,
  },
];
