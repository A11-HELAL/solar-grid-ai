import type { ReactNode } from "react";

interface BrandMarkProps {
  size?: number;
  className?: string;
}

export function BrandMark({ size = 42, className = "" }: BrandMarkProps) {
  return (
    <svg
      className={`brand-mark-svg ${className}`}
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      aria-hidden="true"
    >
      <rect width="48" height="48" rx="13" fill="url(#brand-bg)" />
      <circle cx="30" cy="17" r="6.5" fill="#F5C542" />
      <g stroke="#F5C542" strokeWidth="1.7" strokeLinecap="round">
        <path d="M30 6.5v2.7M30 24.8v2.7M19.5 17h2.7M37.8 17h2.7M22.6 9.6l1.9 1.9M35.5 22.5l1.9 1.9M37.4 9.6l-1.9 1.9M24.5 22.5l-1.9 1.9" />
      </g>
      <path d="M9 25.5h19.5l-1.6 12H10.6L9 25.5Z" fill="#0B1B2D" stroke="#36E6A0" strokeWidth="1.4" />
      <path d="M14.9 25.5 13.7 37.5M20.7 25.5 19.8 37.5M26.8 25.5 25.9 37.5M10.9 29.4h17.4M10.5 33.4h18.2" stroke="#45C6D8" strokeWidth="1" opacity="0.9" />
      <defs>
        <linearGradient id="brand-bg" x1="4" y1="2" x2="45" y2="46" gradientUnits="userSpaceOnUse">
          <stop stopColor="#1D3555" />
          <stop offset="1" stopColor="#0E1D31" />
        </linearGradient>
      </defs>
    </svg>
  );
}

export function SolarPanelArt({ className = "", variant = "compact" }: { className?: string; variant?: "compact" | "thumbnail" }) {
  const detailed = variant === "thumbnail";
  return (
    <svg className={`solar-panel-art ${className}`} viewBox="0 0 260 160" role="img" aria-label="Solar panel array under a bright sun">
      <defs>
        <linearGradient id={`sky-${variant}`} x1="0" y1="0" x2="260" y2="160" gradientUnits="userSpaceOnUse">
          <stop stopColor="#0E2A47" />
          <stop offset="1" stopColor="#081728" />
        </linearGradient>
        <linearGradient id={`panel-${variant}`} x1="52" y1="68" x2="220" y2="140" gradientUnits="userSpaceOnUse">
          <stop stopColor="#164B6B" />
          <stop offset="1" stopColor="#0A243C" />
        </linearGradient>
        <radialGradient id={`sun-${variant}`} cx="0" cy="0" r="1" gradientTransform="translate(184 45) rotate(90) scale(42)">
          <stop stopColor="#F5C542" stopOpacity="0.45" />
          <stop offset="1" stopColor="#F5C542" stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect width="260" height="160" rx="18" fill={`url(#sky-${variant})`} />
      <circle cx="184" cy="45" r="42" fill={`url(#sun-${variant})`} />
      <circle cx="184" cy="45" r="16" fill="#F5C542" />
      <g stroke="#F5C542" strokeLinecap="round" strokeWidth="2">
        <path d="M184 21v-7M184 76v-7M160 45h-7M215 45h-7M167 28l-5-5M206 67l-5-5M201 28l5-5M172 67l-5-5" />
      </g>
      {detailed && (
        <g opacity="0.9">
          <path d="M24 118h212" stroke="#1F4E68" strokeWidth="1.5" />
          <path d="M38 118v14M220 118v14M74 122v12M188 122v12" stroke="#2A627B" strokeWidth="2" />
        </g>
      )}
      <g transform="translate(39 68) skewX(-12)">
        <rect width="166" height="61" rx="4" fill="#091B2C" stroke="#46B8C9" strokeWidth="1.4" />
        <rect x="5" y="5" width="156" height="51" rx="2" fill={`url(#panel-${variant})`} />
        <g stroke="#48B0C6" strokeWidth="1" opacity="0.75">
          <path d="M44 5v51M83 5v51M122 5v51M5 22h156M5 39h156" />
        </g>
        <path d="M5 5h156" stroke="#7DE5F0" strokeWidth="1.4" opacity="0.8" />
      </g>
      <g fill="#36E6A0" opacity="0.9">
        <circle cx="35" cy="132" r="2" />
        <circle cx="48" cy="136" r="1.5" />
        <circle cx="225" cy="137" r="2" />
      </g>
    </svg>
  );
}

export function Sparkline({ data, color = "var(--green)", height = 38 }: { data: number[]; color?: string; height?: number }) {
  const gradientId = `spark-${Math.abs(hash(data.join(",") + color)).toString(36)}`;
  const width = 132;
  const values = data.length > 1 ? data : [0, 0];
  const minimum = Math.min(...values);
  const maximum = Math.max(...values);
  const range = maximum - minimum || 1;
  const padding = 3;
  const points = values.map((value, index) => {
    const x = padding + (index / (values.length - 1)) * (width - padding * 2);
    const y = height - padding - ((value - minimum) / range) * (height - padding * 2);
    return [x, y] as const;
  });
  const linePath = points
    .map(([x, y], index) => `${index === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`)
    .join(" ");
  const areaPath = `${linePath} L${width - padding},${height} L${padding},${height} Z`;

  return (
    <svg className="sparkline" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.28" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={areaPath} fill={`url(#${gradientId})`} />
      <path
        d={linePath}
        fill="none"
        stroke={color}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        pathLength={1}
        className="sparkline-path"
      />
    </svg>
  );
}

function hash(value: string): number {
  let result = 0;
  for (let index = 0; index < value.length; index += 1) {
    result = (result << 5) - result + value.charCodeAt(index);
    result |= 0;
  }
  return result;
}

export function CircularProgress({
  value,
  size = 152,
  stroke = 11,
  color = "var(--green)",
  trackColor = "rgba(148, 163, 184, 0.14)",
  children,
  label = "Progress",
}: {
  value: number;
  size?: number;
  stroke?: number;
  color?: string;
  trackColor?: string;
  children?: ReactNode;
  label?: string;
}) {
  const gradientId = `ring-${Math.abs(hash(label + size)).toString(36)}`;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const safeValue = Math.min(100, Math.max(0, value));
  const offset = circumference * (1 - safeValue / 100);

  return (
    <div
      className="circular-progress"
      style={{ width: size, height: size }}
      role="img"
      aria-label={`${label}: ${safeValue.toFixed(1)}%`}
    >
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity="0.65" />
            <stop offset="100%" stopColor={color} />
          </linearGradient>
        </defs>
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke={trackColor} strokeWidth={stroke} />
        <circle
          className="circular-progress-value"
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={`url(#${gradientId})`}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
      </svg>
      <div className="circular-progress-content">{children}</div>
    </div>
  );
}
