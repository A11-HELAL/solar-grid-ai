import type { SoilingResponse } from "../api/types";
import { isoDateOffset } from "../utils/format";

const soilingCurve = [
  2.4, 2.5, 2.7, 2.9, 3.0, 3.2, 3.4, 3.5, 3.7, 3.9,
  4.1, 4.3, 4.5, 4.7, 4.9, 5.1, 5.4, 5.7, 6.0, 6.3,
  1.8, 2.0, 2.1, 2.3, 2.4, 2.6, 2.8, 3.0, 3.2, 3.5,
];
const recoveryIndex = 20;
const prCurve = soilingCurve.map((soiling) =>
  Number((0.977 - soiling * 0.004).toFixed(4)),
);

export const soilingMock: SoilingResponse = soilingCurve.map(
  (soiling_loss_pct, index) => {
    const is_recovery_event = index === recoveryIndex;
    const window = prCurve.slice(Math.max(0, index - 2), index + 1);
    const prSmooth = window.reduce((total, value) => total + value, 0) / window.length;
    return {
      date_utc: isoDateOffset(index - (soilingCurve.length - 1)),
      pr_tc: prCurve[index],
      pr_smooth: Number(prSmooth.toFixed(4)),
      soiling_loss_pct,
      is_recovery_event,
      status: is_recovery_event
        ? "RECOVERY"
        : soiling_loss_pct >= 5
          ? "CLEANING RECOMMENDED"
          : "HEALTHY",
    };
  },
);
