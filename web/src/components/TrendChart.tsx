"use client";

import type { ProgressData } from "@/lib/types";

export type TrendMetric = "score" | "fillers" | "pace" | "pauses" | "coverage";

interface TrendChartProps {
  trend: ProgressData["trend"];
  metric: TrendMetric;
}

const META: Record<TrendMetric, { caption: string; lowerIsBetter: boolean; unit: string }> = {
  score: { caption: "Overall score out of 100 (higher is better)", lowerIsBetter: false, unit: "" },
  fillers: { caption: "Total fillers per run (lower is better)", lowerIsBetter: true, unit: "" },
  pace: { caption: "Average pace in WPM per run", lowerIsBetter: false, unit: " WPM" },
  pauses: { caption: "Freezes over 3 seconds per run (lower is better)", lowerIsBetter: true, unit: "" },
  coverage: { caption: "Notes or script coverage percentage (higher is better)", lowerIsBetter: false, unit: "%" },
};

export function TrendChart({ trend, metric }: TrendChartProps) {
  const validPoints = trend
    .map((pt) => ({ ...pt, val: pt[metric] }))
    .filter((pt): pt is typeof pt & { val: number } => pt.val !== null && pt.val !== undefined);

  const info = META[metric];

  if (validPoints.length === 0) {
    return (
      <div className="rounded-2xl bg-[var(--surface-subtle)] p-10 text-center text-[14px] text-[var(--text-secondary)]">
        No {metric} data recorded yet for these runs.
      </div>
    );
  }

  const W = 680;
  const H = 260;
  const padL = 42;
  const padR = 36;
  const padT = 36;
  const padB = 48;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const vals = validPoints.map((p) => p.val);
  const rawMax = Math.max(...vals);
  const maxY = metric === "score" || metric === "coverage" ? 100 : Math.max(10, Math.ceil((rawMax * 1.25) / 10) * 10);
  const minY = 0;

  const x = (i: number) =>
    validPoints.length === 1 ? padL + plotW / 2 : padL + (i / (validPoints.length - 1)) * plotW;
  const y = (v: number) => padT + plotH - ((v - minY) / Math.max(1, maxY - minY)) * plotH;

  const poly = validPoints.map((p, i) => `${x(i).toFixed(1)},${y(p.val).toFixed(1)}`).join(" ");
  const area =
    validPoints.length > 1
      ? `M ${x(0).toFixed(1)},${(padT + plotH).toFixed(1)} L ${validPoints
          .map((p, i) => `${x(i).toFixed(1)},${y(p.val).toFixed(1)}`)
          .join(" L ")} L ${x(validPoints.length - 1).toFixed(1)},${(padT + plotH).toFixed(1)} Z`
      : "";

  const ticks = [0, Math.round(maxY / 3), Math.round((2 * maxY) / 3), maxY];

  return (
    <div>
      <p className="mb-3 text-[13px] text-[var(--text-tertiary)]">{info.caption}</p>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label={`Trend chart for ${metric}`}>
        {ticks.map((tk) => (
          <g key={tk}>
            <line x1={padL} x2={W - padR} y1={y(tk)} y2={y(tk)} stroke="#efeff5" />
            <text x={padL - 10} y={y(tk) + 4} textAnchor="end" fontSize="11" fill="#9a9ab0">
              {tk}
            </text>
          </g>
        ))}

        {area && <path d={area} fill="#3a3a6b" opacity={0.08} />}

        {validPoints.length > 1 && (
          <polyline
            points={poly}
            fill="none"
            stroke="#3a3a6b"
            strokeWidth="2.5"
            strokeLinejoin="round"
            strokeLinecap="round"
          />
        )}

        {/* Between-point deltas */}
        {validPoints.map((p, i) => {
          if (i === 0) return null;
          const diff = p.val - validPoints[i - 1].val;
          if (diff === 0) return null;
          const mx = (x(i - 1) + x(i)) / 2;
          const my = (y(validPoints[i - 1].val) + y(p.val)) / 2 + 18;
          const good = info.lowerIsBetter ? diff < 0 : diff > 0;
          return (
            <text
              key={`d-${i}`}
              x={mx}
              y={my}
              textAnchor="middle"
              fontSize="11"
              fontWeight="600"
              fill={good ? "#00736a" : "#ae5517"}
            >
              {diff > 0 ? `+${diff}` : diff}
            </text>
          );
        })}

        {/* Dots + value labels + run dates */}
        {validPoints.map((p, i) => {
          const isLast = i === validPoints.length - 1;
          const dt = (() => {
            try {
              return new Date(p.created_at).toLocaleDateString("en-GB", {
                weekday: "short",
                day: "numeric",
                month: "short",
              });
            } catch {
              return "";
            }
          })();
          return (
            <g key={p.run_id}>
              <circle
                cx={x(i)}
                cy={y(p.val)}
                r={isLast ? 5.5 : 4.5}
                fill={isLast ? "#3a3a6b" : "#ffffff"}
                stroke="#3a3a6b"
                strokeWidth="2.5"
              />
              <text
                x={x(i)}
                y={y(p.val) - 12}
                textAnchor="middle"
                fontSize={isLast ? "15" : "13"}
                fontWeight="700"
                fill={isLast ? "#3a3a6b" : "#16162a"}
              >
                {p.val}
                {info.unit}
              </text>
              <text
                x={x(i)}
                y={H - 22}
                textAnchor="middle"
                fontSize="12"
                fontWeight={isLast ? "700" : "500"}
                fill={isLast ? "#16162a" : "#5c5c77"}
              >
                Run {p.run_number}
              </text>
              <text x={x(i)} y={H - 6} textAnchor="middle" fontSize="11" fill="#9a9ab0">
                {dt}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
