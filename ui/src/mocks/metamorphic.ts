import type { MetamorphicResponse, MetamorphicTest } from "../api/types";
import { hoursAgo } from "../utils/format";

const tests: MetamorphicTest[] = [
  {
    test_id: "MR1",
    test_name: "Night Zeroing",
    physics_description:
      "Predicted power must be exactly 0 kW whenever the sun is below the horizon.",
    test_result: "PASS",
    success_pct: 100,
  },
  {
    test_id: "MR2",
    test_name: "Cloud Cover Monotonicity",
    physics_description:
      "Increasing cloud cover must never increase the predicted generation.",
    test_result: "PASS",
    success_pct: 99.2,
  },
  {
    test_id: "MR3",
    test_name: "POA Irradiance Monotonicity",
    physics_description:
      "Increasing plane-of-array irradiance must never decrease predicted output.",
    test_result: "PASS",
    success_pct: 100,
  },
  {
    test_id: "MR4",
    test_name: "High Temperature Derating",
    physics_description:
      "Higher module temperature must produce a physically consistent power derating.",
    test_result: "PASS",
    success_pct: 98.7,
  },
  {
    test_id: "MR5",
    test_name: "Inverter AC Ceiling Respect",
    physics_description:
      "Predicted AC power must always respect the configured inverter ceiling.",
    test_result: "PASS",
    success_pct: 100,
  },
  {
    test_id: "MR6",
    test_name: "Clear-Sky Envelope Respect",
    physics_description:
      "Predictions must remain inside the clear-sky physical generation envelope.",
    test_result: "PASS",
    success_pct: 99.6,
  },
  {
    test_id: "MR7",
    test_name: "Dawn/Dusk Symmetry",
    physics_description:
      "Equivalent irradiance at dawn and dusk should produce comparable output.",
    test_result: "PASS",
    success_pct: 97.4,
  },
  {
    test_id: "MR8",
    test_name: "Zero Irradiance Zero Output",
    physics_description:
      "Zero irradiance must yield exactly zero AC output under every condition.",
    test_result: "PASS",
    success_pct: 100,
  },
];

export const metamorphicMock: MetamorphicResponse = {
  tests,
  pass_rate_pct: 99.4,
  threshold_pct: 95,
  total_tests: tests.length,
  evaluation_timestamp_utc: hoursAgo(2),
};
