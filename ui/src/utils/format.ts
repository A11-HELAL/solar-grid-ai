export function toFiniteNumber(value: unknown): number | undefined {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  return undefined;
}

export function formatNumber(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return value.toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatPower(kw: number | null | undefined): string {
  if (kw === null || kw === undefined || !Number.isFinite(kw)) return "—";
  const absolute = Math.abs(kw);
  if (absolute >= 1_000) {
    const mw = kw / 1_000;
    return `${mw.toLocaleString("en-US", {
      minimumFractionDigits: mw >= 100 ? 0 : 1,
      maximumFractionDigits: mw >= 100 ? 1 : 2,
    })} MW`;
  }
  if (absolute >= 10) return `${formatNumber(kw, 0)} kW`;
  if (absolute >= 1) return `${formatNumber(kw, 1)} kW`;
  return `${formatNumber(kw, 2)} kW`;
}

export function powerUnit(kw: number | null | undefined): "MW" | "kW" {
  return kw !== null && kw !== undefined && Math.abs(kw) >= 1_000 ? "MW" : "kW";
}

export function formatEnergy(kwh: number | null | undefined): string {
  if (kwh === null || kwh === undefined || !Number.isFinite(kwh)) return "—";
  const absolute = Math.abs(kwh);
  if (absolute >= 1_000_000) {
    return `${(kwh / 1_000_000).toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })} GWh`;
  }
  if (absolute >= 1_000) {
    return `${(kwh / 1_000).toLocaleString("en-US", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    })} MWh`;
  }
  return `${formatNumber(kwh, 0)} kWh`;
}

export function formatPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${formatNumber(value, digits)}%`;
}

export function formatRatioPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const ratio = Math.abs(value) <= 1.5 ? value * 100 : value;
  return formatPercent(ratio, digits);
}

export function ratioToPercent(value: number | null | undefined): number | undefined {
  if (value === null || value === undefined || !Number.isFinite(value)) return undefined;
  return Math.abs(value) <= 1.5 ? value * 100 : value;
}

export function formatSignedPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${formatNumber(value, digits)}%`;
}

export function formatInteger(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return Math.round(value).toLocaleString("en-US");
}

const DATE_FORMATTER = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
});
const SHORT_DATE_FORMATTER = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
});
const WEEKDAY_DATE_FORMATTER = new Intl.DateTimeFormat("en-US", {
  weekday: "long",
  month: "long",
  day: "numeric",
  year: "numeric",
});
const TIME_FORMATTER = new Intl.DateTimeFormat("en-US", {
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});
const DATE_TIME_FORMATTER = new Intl.DateTimeFormat("en-US", {
  month: "short",
  day: "numeric",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

function parseDate(value: string | Date | null | undefined): Date | null {
  if (!value) return null;
  const date = value instanceof Date ? value : new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatShortDate(value: string | Date | null | undefined): string {
  const date = parseDate(value);
  return date ? SHORT_DATE_FORMATTER.format(date) : "—";
}

export function formatWeekdayDate(value: string | Date | null | undefined): string {
  const date = parseDate(value);
  return date ? WEEKDAY_DATE_FORMATTER.format(date) : "—";
}

export function formatTime(value: string | Date | null | undefined): string {
  const date = parseDate(value);
  return date ? TIME_FORMATTER.format(date) : "—";
}

export function formatDateTime(value: string | Date | null | undefined): string {
  const date = parseDate(value);
  return date ? DATE_TIME_FORMATTER.format(date) : "—";
}

export function formatDate(value: string | Date | null | undefined): string {
  const date = parseDate(value);
  return date ? DATE_FORMATTER.format(date) : "—";
}

export function formatRelativeTime(value: string | Date | null | undefined): string {
  const date = parseDate(value);
  if (!date) return "—";
  const deltaSeconds = Math.round((date.getTime() - Date.now()) / 1_000);
  const absolute = Math.abs(deltaSeconds);
  if (absolute < 45) return "just now";
  const formatter = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  if (absolute < 3_600) return formatter.format(Math.round(deltaSeconds / 60), "minute");
  if (absolute < 86_400) return formatter.format(Math.round(deltaSeconds / 3_600), "hour");
  if (absolute < 604_800) return formatter.format(Math.round(deltaSeconds / 86_400), "day");
  return formatDate(date);
}

export function formatHourLabel(hour: number): string {
  const normalized = ((hour % 24) + 24) % 24;
  if (normalized === 0) return "12AM";
  if (normalized === 12) return "12PM";
  if (normalized < 12) return `${normalized}AM`;
  return `${normalized - 12}PM`;
}

export function formatHourValue(hour: number): string {
  const normalized = ((hour % 24) + 24) % 24;
  return `${String(normalized).padStart(2, "0")}:00`;
}

export function isoDateOffset(days: number, base = new Date()): string {
  const date = new Date(
    Date.UTC(base.getUTCFullYear(), base.getUTCMonth(), base.getUTCDate()),
  );
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

export function minutesAgo(minutes: number): string {
  return new Date(Date.now() - minutes * 60_000).toISOString();
}

export function hoursAgo(hours: number): string {
  return new Date(Date.now() - hours * 3_600_000).toISOString();
}
