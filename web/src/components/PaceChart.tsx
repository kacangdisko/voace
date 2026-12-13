"use client";

import { fmtClock } from "@/lib/api";
import type { PauseItem, SlideBreakdownRow } from "@/lib/types";

interface PaceChartProps {
  points: { t: number; wpm: number; sps: number }[];
  paceBand: [number, number];
  duration: number;
  pauses: PauseItem[];
  slidesBreakdown: SlideBreakdownRow[];
}

export function PaceChart({ points, paceBand, duration, pauses, slidesBreakdown }: PaceChartProps) {
  if (points.length < 2) {
    return (
      <div className="rounded-2xl border border-[var(--border-default)] bg-[var(--surface-subtle)] p-8 text-center text-[14px] text-[var(--text-secondary)]">
        Rehearsal was too short to plot a 20-second pace curve (speak for at least 15 seconds).
      </div>
    );
  }

  const W = 1000;
  const H = 260;
  const padL = 44;
  const padR = 24;
  const padT = 36;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const maxT = Math.max(duration, points[points.length - 1].t, 1);
  const [lo, hi] = paceBand;
  const minY = Math.min(90, lo - 30, ...points.map((p) => p.wpm));
  const maxY = Math.max(200, hi + 35, ...points.map((p) => p.wpm) ) ;

  const x = (t: number) => padL + (t / maxT) * plotW;
  const y = (v: number) => padT + plotH - ((v - minY) / Math.max(1, maxY - minY)) * plotH;

  const polyline = points.map((p) => `${x(p.t).toFixed(1)},${y(p.wpm).toFixed(1)}`).join(" ");
  const areaPath = `M ${x(points[0].t).toFixed(1)},${(padT + plotH).toFixed(1)} L ${points
    .map((p) => `${x(p.t).toFixed(1)},${y(p.wpm).toFixed(1)}`)
    .join(" L ")} L ${x(points[points.length - 1].t).toFixed(1)},${(padT + plotH).toFixed(1)} Z`;

  const yTicks = [100, lo, hi, Math.round(maxY / 10) * 10].filter((v, i, a) => a.indexOf(v) === i);
  const freezes = pauses.filter((p) => p.kind === "freeze").slice(0, 4);

  // X-axis tick spacing
  const stepS = maxT <= 90 ? 15 : maxT <= 240 ? 30 : 60;
  const xTicks: number[] = [];
  for (let t = 0; t <= maxT; t += stepS) xTicks.push(t);

  return (
    <div className="w-full overflow-x-auto">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full min-w-[640px]" role="img" aria-label="Pace over time chart">
        {/* Horizontal gridlines */}
        {yTicks.map((tick) => (
          <g key={tick}>
            <line
              x1={padL}
              x2={W - padR}
              y1={y(tick)}
              y2={y(tick)}
              stroke="#e4e4ee"
              strokeDasharray="4 4"
            />
            <text x={padL - 10} y={y(tick) + 4} textAnchor="end" fontSize="11" fill="#9a9ab0">
              {tick}
            </text>
          </g>
        ))}

        {/* Target pace band */}
        <rect
          x={padL}
          y={y(hi)}
          width={plotW}
          height={Math.max(2, y(lo) - y(hi))}
          fill="#e3f8f4"
          opacity={0.75}
        />
        <text x={W - padR - 6} y={y(hi) + 15} textAnchor="end" fontSize="11" fontWeight="600" fill="#00736a">
          Target {lo}–{hi}
        </text>

        {/* Slide boundary lines & top labels */}
        {slidesBreakdown.map((s) => {
          if (s.start == null) return null;
          const sx = x(s.start);
          const mid = x(s.start + s.actual_s / 2);
          const isWarn = s.status_tone !== "good";
          return (
            <g key={s.slide_index}>
              {s.start > 0 && (
                <line x1={sx} x2={sx} y1={padT} y2={padT + plotH} stroke="#e4e4ee" strokeWidth="1" />
              )}
              {s.actual_s / maxT > 0.03 && (
                <text
                  x={mid}
                  y={padT - 12}
                  textAnchor="middle"
                  fontSize="11"
                  fontWeight={isWarn ? "700" : "500"}
                  fill={isWarn ? "#16162a" : "#9a9ab0"}
                >
                  {s.slide_index}
                </text>
              )}
            </g>
          );
        })}

        {/* Freeze vertical markers */}
        {freezes.map((fr, idx) => {
          const fx = x(fr.start);
          return (
            <g key={`fr-${idx}`}>
              <line x1={fx} x2={fx} y1={padT} y2={padT + plotH} stroke="#d54877" strokeWidth="1.5" opacity={0.7} />
              <rect
                x={Math.min(W - padR - 125, Math.max(padL + 4, fx + 4))}
                y={padT + plotH - 26 - (idx % 2) * 24}
                width={118}
                height={20}
                rx={10}
                fill="#ffebf0"
              />
              <text
                x={Math.min(W - padR - 66, Math.max(padL + 63, fx + 63))}
                y={padT + plotH - 12 - (idx % 2) * 24}
                textAnchor="middle"
                fontSize="10"
                fontWeight="600"
                fill="#aa2b58"
              >
                Freeze {(fr.duration ?? fr.end - fr.start).toFixed(1)}s at {fmtClock(fr.start)}
              </text>
            </g>
          );
        })}

        {/* Soft lavender area fill */}
        <path d={areaPath} fill="#3a3a6b" opacity={0.07} />

        {/* Main pace curve */}
        <polyline
          points={polyline}
          fill="none"
          stroke="#3a3a6b"
          strokeWidth="2.5"
          strokeLinejoin="round"
          strokeLinecap="round"
        />

        {/* Highlight points above target */}
        {points
          .filter((p) => p.wpm > hi)
          .map((p, idx) => (
            <circle key={`hi-${idx}`} cx={x(p.t)} cy={y(p.wpm)} r={4} fill="#e79041" stroke="#ffffff" strokeWidth={1.5} />
          ))}

        {/* X axis ticks */}
        {xTicks.map((t) => (
          <text key={`xt-${t}`} x={x(t)} y={H - 8} textAnchor="middle" fontSize="11" fill="#9a9ab0">
            {fmtClock(t)}
          </text>
        ))}
      </svg>
    </div>
  );
}
