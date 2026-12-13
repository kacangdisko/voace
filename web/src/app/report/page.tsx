"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Download,
  FileText,
  Printer,
  RotateCcw,
  Upload,
  XCircle,
} from "lucide-react";
import { PaceChart } from "@/components/PaceChart";
import { api, fmtClock, fmtDateShort } from "@/lib/api";
import { useVoace } from "@/lib/store";
import type { PauseItem, ReportData, TranscriptWord } from "@/lib/types";

function toneBadge(tone: "good" | "warn" | "alert") {
  if (tone === "good") return "bg-[var(--status-good-soft)] text-[var(--status-good-text)]";
  if (tone === "warn") return "bg-[var(--status-warn-soft)] text-[var(--status-warn-text)]";
  return "bg-[var(--status-alert-soft)] text-[var(--status-alert-text)]";
}

function ReportInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const idParam = searchParams.get("id");
  const { lastReport, setLastReport, user } = useVoace();

  const [report, setReport] = useState<ReportData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showAllPauses, setShowAllPauses] = useState(false);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        if (idParam && /^\d+$/.test(idParam)) {
          const id = Number(idParam);
          if (lastReport && lastReport.id === id) {
            setReport(lastReport);
            setLoading(false);
            return;
          }
          const res = await api.getRun(id);
          if (active) {
            setReport(res.report);
            setLastReport(res.report);
          }
        } else if (lastReport) {
          setReport(lastReport);
        } else if (user) {
          const runs = await api.listRuns();
          if (runs.runs.length > 0) {
            const res = await api.getRun(runs.runs[0].id);
            if (active) {
              setReport(res.report);
              setLastReport(res.report);
            }
          }
        }
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Could not load report");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [idParam, lastReport, setLastReport, user]);

  // Group transcript by slide (with slides) or ~45s paragraphs (without slides)
  const transcriptBlocks = useMemo(() => {
    if (!report) return [];
    const words = report.transcript || [];
    const pauses = report.pauses?.items || [];

    if (report.slides_breakdown && report.slides_breakdown.length > 0) {
      return report.slides_breakdown.map((s) => ({
        key: `slide-${s.slide_index}`,
        slide: s,
        start: s.start ?? 0,
        words: words.filter((w) => w.slide_index === s.slide_index),
        pauses: pauses.filter((p) => p.slide_index === s.slide_index),
      }));
    }

    // Group into ~35-second blocks for no-slides mode
    const blocks: {
      key: string;
      slide: null;
      start: number;
      words: TranscriptWord[];
      pauses: PauseItem[];
    }[] = [];
    let cur: TranscriptWord[] = [];
    let blockStart = words[0]?.start ?? 0;

    for (const w of words) {
      if (cur.length > 0 && w.start - blockStart >= 35) {
        const end = w.start;
        blocks.push({
          key: `p-${blocks.length}`,
          slide: null,
          start: blockStart,
          words: cur,
          pauses: pauses.filter((p) => p.start >= blockStart && p.start < end),
        });
        cur = [];
        blockStart = w.start;
      }
      cur.push(w);
    }
    if (cur.length > 0) {
      blocks.push({
        key: `p-${blocks.length}`,
        slide: null,
        start: blockStart,
        words: cur,
        pauses: pauses.filter((p) => p.start >= blockStart),
      });
    }
    return blocks;
  }, [report]);

  if (loading) {
    return (
      <div className="mx-auto max-w-[1440px] px-6 py-16 text-center text-[15px] text-[var(--text-secondary)]">
        Loading rehearsal report...
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="mx-auto max-w-[720px] px-6 py-20 text-center">
        <h1 className="text-[26px] font-bold text-[var(--text-primary)]">No report yet</h1>
        <p className="mt-2 text-[15px] text-[var(--text-secondary)]">
          {error || "Complete a rehearsal first to see your score, pace chart, fillers, pauses, and annotated transcript."}
        </p>
        <Link
          href="/setup"
          className="mt-6 inline-flex h-[48px] items-center gap-2 rounded-full bg-[var(--brand-primary)] px-7 text-[15px] font-semibold text-white hover:opacity-95"
        >
          Go to Setup
        </Link>
      </div>
    );
  }

  const hasSlides = report.slides_breakdown && report.slides_breakdown.length > 0;
  const [lo, hi] = report.pace_band;
  const paceInTarget = report.avg_wpm >= lo && report.avg_wpm <= hi;
  const topFillerEntry = Object.entries(report.fillers.by_word || {})[0];
  const fillerMax = topFillerEntry ? topFillerEntry[1] : 1;
  const onTime =
    report.target_duration_s > 0
      ? report.duration <= report.target_duration_s * 1.05 && report.duration >= report.target_duration_s * 0.8
      : true;

  const ringCircumference = 2 * Math.PI * 36;
  const ringOffset = ringCircumference * (1 - Math.max(0, Math.min(100, report.score)) / 100);
  const visiblePauses = showAllPauses ? report.pauses.items : report.pauses.items.slice(0, 6);

  return (
    <div className="mx-auto max-w-[1440px] space-y-10 px-6 py-8 lg:px-14">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--border-default)] pb-6">
        <div>
          <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">
            Run {report.run_number}, {fmtDateShort(report.created_at)}
          </p>
          <h1 className="mt-1 text-[34px] font-bold leading-tight text-[var(--text-primary)]">
            {report.talk_title || "Rehearsal report"}
          </h1>
          <p className="mt-1 text-[14px] text-[var(--text-secondary)]">
            {fmtClock(report.duration)} of {fmtClock(report.target_duration_s)},{" "}
            {report.lang === "en" ? "English" : "Bahasa campur"}, {report.feedback_level} feedback,{" "}
            {report.engine_label}
            {report.rtf != null ? `, RTF ${report.rtf}` : ""}
          </p>
        </div>

        <div className="no-print flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex h-[42px] items-center gap-2 rounded-full border border-[var(--border-default)] bg-white px-4 text-[14px] font-semibold text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
          >
            <Printer className="h-4 w-4" /> Export PDF
          </button>
          {report.id && (
            <a
              href={`/api/runs/${report.id}.md`}
              className="inline-flex h-[42px] items-center gap-2 rounded-full border border-[var(--border-default)] bg-white px-4 text-[14px] font-semibold text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
            >
              <Download className="h-4 w-4" /> Export Markdown
            </a>
          )}
          <button
            type="button"
            onClick={() => router.push("/rehearse")}
            className="inline-flex h-[42px] items-center gap-2 rounded-full bg-[var(--brand-primary)] px-5 text-[14px] font-semibold text-white hover:bg-[var(--brand-primary-hover)]"
          >
            <RotateCcw className="h-4 w-4" /> Rehearse again
          </button>
        </div>
      </div>

      {/* Summary Strip: Score ring + 5 KPI stats matching Figma */}
      <section className="grid grid-cols-2 gap-6 border-b border-[var(--border-default)] pb-8 lg:grid-cols-12">
        <div className="col-span-2 flex items-center gap-5 lg:col-span-4">
          <div className="relative h-24 w-24 shrink-0">
            <svg viewBox="0 0 88 88" className="h-full w-full -rotate-90">
              <circle cx="44" cy="44" r="36" fill="none" stroke="#efeff5" strokeWidth="7" />
              <circle
                cx="44"
                cy="44"
                r="36"
                fill="none"
                stroke="#3a3a6b"
                strokeWidth="7"
                strokeLinecap="round"
                strokeDasharray={ringCircumference}
                strokeDashoffset={ringOffset}
              />
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center">
              <span className="text-[26px] font-bold leading-none text-[var(--text-primary)]">{report.score}</span>
              <span className="text-[11px] text-[var(--text-tertiary)]">of 100</span>
            </div>
          </div>
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">Score</p>
            <p className="text-[20px] font-bold text-[var(--text-primary)]">{report.verdict}</p>
            <p className="mt-0.5 text-[13px] text-[var(--text-secondary)]">{report.verdict_note}</p>
          </div>
        </div>

        <div className="col-span-2 grid grid-cols-2 gap-5 sm:grid-cols-5 lg:col-span-8 lg:border-l lg:border-[var(--border-default)] lg:pl-6">
          <KpiStat
            label="Avg pace"
            value={`${report.avg_wpm}`}
            unit="WPM"
            sub={paceInTarget ? `Within ${lo}-${hi} target` : `Target ${lo}-${hi} (${report.avg_sps} syl/s)`}
            subTone={paceInTarget ? "good" : "warn"}
          />
          <KpiStat
            label="Fillers"
            value={`${report.fillers.total}`}
            unit="total"
            sub={`${report.fillers.per_min}/min${topFillerEntry ? `, mostly “${topFillerEntry[0]}”` : ""}`}
          />
          <KpiStat
            label="Pauses"
            value={`${report.pauses.counts.good}`}
            unit="good"
            sub={`${report.pauses.counts.freeze} freezes, ${report.hesitations} hesitations`}
            subTone={report.pauses.counts.freeze > 0 ? "alert" : "good"}
          />
          {hasSlides ? (
            <KpiStat
              label="Slide timing"
              value={`${report.slide_summary.on_plan} / ${report.slide_summary.total}`}
              unit="slides"
              sub={`on plan, ${report.slide_summary.way_off} way off`}
            />
          ) : (
            <KpiStat
              label="Longest pause"
              value={report.pauses.longest ? `${report.pauses.longest.duration} s` : "0 s"}
              unit=""
              sub={
                report.pauses.longest
                  ? `${report.pauses.longest.kind} at ${fmtClock(report.pauses.longest.start)}`
                  : "No long pauses"
              }
              subTone={report.pauses.longest?.kind === "freeze" ? "alert" : undefined}
            />
          )}
          <KpiStat
            label="Duration"
            value={fmtClock(report.duration)}
            unit={`/ ${fmtClock(report.target_duration_s)}`}
            sub={onTime ? "On time" : report.duration > report.target_duration_s ? "Over target" : "Under target"}
            subTone={onTime ? "good" : "warn"}
          />
        </div>
      </section>

      {/* Slide-by-slide Coaching OR Add Slides CTA */}
      {hasSlides ? (
        <section className="space-y-5 border-b border-[var(--border-default)] pb-8">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 className="text-[20px] font-bold text-[var(--text-primary)]">Slide by slide</h2>
              <p className="text-[13px] text-[var(--text-secondary)]">
                Time, pace and fillers for each of your {report.slides_breakdown.length} slides
              </p>
            </div>
            <div className="flex items-center gap-2 text-[12px] font-semibold">
              <span className="rounded-full bg-[var(--status-good-soft)] px-3 py-1 text-[var(--status-good-text)]">
                On plan
              </span>
              <span className="rounded-full bg-[var(--status-warn-soft)] px-3 py-1 text-[var(--status-warn-text)]">
                A bit off
              </span>
              <span className="rounded-full bg-[var(--status-alert-soft)] px-3 py-1 text-[var(--status-alert-text)]">
                Way off
              </span>
            </div>
          </div>

          {/* Headline insight cards */}
          {report.slide_insights.length > 0 && (
            <div className="grid gap-4 md:grid-cols-2">
              {report.slide_insights.map((ins, i) => (
                <div
                  key={i}
                  className={`flex items-start gap-4 rounded-2xl p-4 ${
                    ins.tone === "alert"
                      ? "bg-[var(--status-alert-soft)]"
                      : ins.tone === "warn"
                        ? "bg-[var(--status-warn-soft)]"
                        : "bg-[var(--status-good-soft)]"
                  }`}
                >
                  <div className="flex h-12 w-20 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-white text-[12px] font-bold text-[var(--brand-primary)]">
                    {ins.image_path ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img src={ins.image_path} alt="" className="h-full w-full object-cover" />
                    ) : (
                      `Slide ${ins.slide_index}`
                    )}
                  </div>
                  <div>
                    <p
                      className={`text-[15px] font-bold ${
                        ins.tone === "alert"
                          ? "text-[var(--status-alert-text)]"
                          : ins.tone === "warn"
                            ? "text-[var(--status-warn-text)]"
                            : "text-[var(--status-good-text)]"
                      }`}
                    >
                      {ins.title}
                    </p>
                    <p className="mt-1 text-[13px] text-[var(--text-secondary)]">{ins.detail}</p>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Actual vs Plan proportional bar */}
          <div className="space-y-2 pt-2">
            <div className="flex items-center gap-3 text-[12px]">
              <span className="w-12 font-semibold text-[var(--text-secondary)]">Actual</span>
              <div className="flex h-7 flex-1 gap-1 overflow-hidden">
                {report.slides_breakdown.map((s) => {
                  const pct = report.duration > 0 ? Math.max(2, (s.actual_s / report.duration) * 100) : 10;
                  const bg =
                    s.timing_tier === "way_off"
                      ? "bg-[var(--status-alert)] text-white"
                      : s.timing_tier === "bit_off"
                        ? "bg-[var(--status-warn)] text-white"
                        : "bg-[#9c9cd4] text-white";
                  return (
                    <div
                      key={s.slide_index}
                      title={`Slide ${s.slide_index}: ${fmtClock(s.actual_s)} / ${fmtClock(s.planned_s)}`}
                      className={`flex items-center justify-center rounded-md text-[11px] font-bold ${bg}`}
                      style={{ width: `${pct}%` }}
                    >
                      {s.slide_index}
                    </div>
                  );
                })}
              </div>
              <span className="w-11 text-right font-semibold tabular-nums text-[var(--text-secondary)]">
                {fmtClock(report.duration)}
              </span>
            </div>

            <div className="flex items-center gap-3 text-[12px]">
              <span className="w-12 text-[var(--text-tertiary)]">Plan</span>
              <div className="flex h-6 flex-1 gap-1 overflow-hidden">
                {report.slides_breakdown.map((s) => {
                  const totalPlan = report.slides_breakdown.reduce((sum, x) => sum + x.planned_s, 0) || 1;
                  const pct = Math.max(2, (s.planned_s / totalPlan) * 100);
                  return (
                    <div
                      key={s.slide_index}
                      className="flex items-center justify-center rounded-md bg-[var(--surface-sunken)] text-[11px] font-medium text-[var(--text-secondary)]"
                      style={{ width: `${pct}%` }}
                    >
                      {s.slide_index}
                    </div>
                  );
                })}
              </div>
              <span className="w-11 text-right tabular-nums text-[var(--text-tertiary)]">
                {fmtClock(report.target_duration_s)}
              </span>
            </div>
          </div>

          {/* Per-slide breakdown table */}
          <div className="overflow-x-auto pt-2">
            <table className="w-full min-w-[680px] border-collapse text-left text-[13px]">
              <thead>
                <tr className="border-b border-[var(--border-default)] text-[11px] font-semibold uppercase tracking-[0.06em] text-[var(--text-tertiary)]">
                  <th className="py-2.5">Slide</th>
                  <th className="py-2.5">Time vs plan</th>
                  <th className="py-2.5">Pace</th>
                  <th className="py-2.5">Fillers</th>
                  <th className="py-2.5">Pauses</th>
                  <th className="py-2.5 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-default)]">
                {report.slides_breakdown.map((s) => {
                  const ratio = Math.min(1.8, s.actual_s / Math.max(1, s.planned_s));
                  return (
                    <tr key={s.slide_index}>
                      <td className="py-3">
                        <div className="flex items-center gap-3">
                          <div className="flex h-9 w-14 shrink-0 items-center justify-center overflow-hidden rounded-md border border-[var(--border-default)] bg-[var(--surface-subtle)] text-[10px] font-bold text-[var(--text-secondary)]">
                            {s.image_path ? (
                              // eslint-disable-next-line @next/next/no-img-element
                              <img src={s.image_path} alt="" className="h-full w-full object-cover" />
                            ) : (
                              `#${s.slide_index}`
                            )}
                          </div>
                          <div>
                            <p className="font-semibold text-[var(--text-primary)]">
                              {s.slide_index}. {s.title}
                            </p>
                            <p className="text-[11px] text-[var(--text-tertiary)]">
                              {s.start != null && s.end != null ? `${fmtClock(s.start)} – ${fmtClock(s.end)}` : "Not visited"}
                            </p>
                          </div>
                        </div>
                      </td>
                      <td className="py-3">
                        <div className="flex items-center gap-3">
                          <span className="w-24 font-semibold tabular-nums text-[var(--text-primary)]">
                            {fmtClock(s.actual_s)}{" "}
                            <span className="font-normal text-[var(--text-tertiary)]">/ {fmtClock(s.planned_s)}</span>
                          </span>
                          <div className="h-1.5 w-24 overflow-hidden rounded-full bg-[var(--surface-sunken)]">
                            <div
                              className={`h-full rounded-full ${
                                s.timing_tier === "way_off"
                                  ? "bg-[var(--status-alert)]"
                                  : s.timing_tier === "bit_off"
                                    ? "bg-[var(--status-warn)]"
                                    : "bg-[var(--brand-primary)]"
                              }`}
                              style={{ width: `${Math.min(100, Math.round((ratio / 1.5) * 100))}%` }}
                            />
                          </div>
                        </div>
                      </td>
                      <td className="py-3 font-semibold tabular-nums">
                        <span className={s.wpm > hi ? "text-[var(--status-warn-text)]" : "text-[var(--text-primary)]"}>
                          {s.wpm || "–"}
                        </span>{" "}
                        <span className="font-normal text-[var(--text-tertiary)]">WPM</span>
                      </td>
                      <td className="py-3 font-semibold tabular-nums text-[var(--text-primary)]">{s.fillers}</td>
                      <td className="py-3">
                        {s.freezes > 0 ? (
                          <span className="rounded-full bg-[var(--status-alert-soft)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--status-alert-text)]">
                            {s.freezes} freeze
                          </span>
                        ) : (
                          <span className="text-[var(--text-tertiary)]">-</span>
                        )}
                      </td>
                      <td className="py-3 text-right">
                        <span className={`rounded-full px-3 py-1 text-[12px] font-semibold ${toneBadge(s.status_tone)}`}>
                          {s.status_label}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      ) : (
        <div className="no-print flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[var(--border-default)] bg-[var(--surface-subtle)] p-5">
          <div className="flex items-center gap-3.5">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[var(--brand-accent-soft)] text-[var(--brand-primary)]">
              <Upload className="h-5 w-5" />
            </div>
            <div>
              <p className="text-[15px] font-bold text-[var(--text-primary)]">Presenting with slides next time?</p>
              <p className="text-[13px] text-[var(--text-secondary)]">
                Upload your .pptx or .pdf in Setup and Voace will break down timing, pace, and notes slide by slide.
              </p>
            </div>
          </div>
          <Link
            href="/setup"
            className="rounded-full border border-[var(--border-default)] bg-white px-5 py-2 text-[13px] font-semibold text-[var(--text-primary)] hover:bg-[var(--surface-sunken)]"
          >
            Add slides
          </Link>
        </div>
      )}

      {/* Pace Over Time Chart */}
      <section className="space-y-4 border-b border-[var(--border-default)] pb-8">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-[20px] font-bold text-[var(--text-primary)]">Pace over time</h2>
            <p className="text-[13px] text-[var(--text-secondary)]">
              Words per minute over a 20-second sliding window{hasSlides ? ", with slide boundaries marked" : ""}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-4 text-[12px] text-[var(--text-secondary)]">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-0.5 w-4 bg-[var(--brand-primary)]" /> Your pace
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-3 w-3 rounded-xs bg-[var(--status-good-soft)] border border-[var(--status-good)]/40" />{" "}
              Target {lo}–{hi}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-[var(--status-warn)]" /> Above target
            </span>
          </div>
        </div>
        <PaceChart
          points={report.pace_timeline}
          paceBand={report.pace_band}
          duration={report.duration}
          pauses={report.pauses.items}
          slidesBreakdown={report.slides_breakdown}
        />
      </section>

      {/* Details 2-column: Annotated Transcript (Left) + Breakdowns (Right) */}
      <section className="grid gap-10 lg:grid-cols-12">
        {/* Transcript */}
        <div className="space-y-5 lg:col-span-8">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-[20px] font-bold text-[var(--text-primary)]">Transcript</h2>
            <div className="flex flex-wrap items-center gap-2 text-[11px] font-semibold">
              <span className="rounded-full bg-[var(--status-warn-soft)] px-2.5 py-0.5 text-[var(--status-warn-text)]">
                Filler
              </span>
              <span className="rounded-full bg-[var(--status-alert-soft)] px-2.5 py-0.5 text-[var(--status-alert-text)]">
                Freeze
              </span>
              <span className="rounded-full bg-[var(--status-good-soft)] px-2.5 py-0.5 text-[var(--status-good-text)]">
                Pause
              </span>
              {report.hotwords?.length > 0 && (
                <span className="rounded-full bg-[var(--brand-accent-soft)] px-2.5 py-0.5 text-[var(--brand-primary)]">
                  From your slides
                </span>
              )}
              <span className="unclear-word rounded-full bg-[var(--surface-subtle)] px-2.5 py-0.5 text-[var(--text-secondary)]">
                Unclear word
              </span>
            </div>
          </div>

          {transcriptBlocks.length === 0 ? (
            <p className="rounded-2xl bg-[var(--surface-subtle)] p-6 text-[14px] text-[var(--text-secondary)]">
              No spoken words were detected in this rehearsal.
            </p>
          ) : (
            <div className="divide-y divide-[var(--border-default)]">
              {transcriptBlocks.map((blk) => (
                <div key={blk.key} className="py-5 first:pt-1">
                  {blk.slide && (
                    <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <span className="text-[14px] font-bold text-[var(--text-primary)]">
                          Slide {blk.slide.slide_index}: {blk.slide.title}
                        </span>
                        <span className="text-[12px] text-[var(--text-tertiary)]">
                          {blk.slide.start != null ? `${fmtClock(blk.slide.start)} to ${fmtClock(blk.slide.end ?? blk.slide.start)} (` : ""}
                          {fmtClock(blk.slide.actual_s)} of {fmtClock(blk.slide.planned_s)}
                          {blk.slide.start != null ? ")" : ""}
                        </span>
                      </div>
                      <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${toneBadge(blk.slide.status_tone)}`}>
                        {blk.slide.status_label}
                      </span>
                    </div>
                  )}

                  <div className="flex gap-4">
                    <span className="mt-1 shrink-0 rounded-md bg-[var(--surface-subtle)] px-2 py-0.5 text-[11px] font-semibold tabular-nums text-[var(--text-tertiary)]">
                      {fmtClock(blk.start)}
                    </span>
                    <div className="flex-1 space-y-3">
                      <p className="text-[15px] leading-[1.7] text-[var(--text-primary)]">
                        {blk.words.length === 0 ? (
                          <span className="italic text-[var(--text-tertiary)]">(no speech on this slide)</span>
                        ) : (
                          blk.words.map((w, idx) => (
                            <ReportWord key={idx} word={w} pauses={blk.pauses} nextWord={blk.words[idx + 1]} />
                          ))
                        )}
                      </p>

                      {/* Inline Skipped Speaker Notes Callout */}
                      {blk.slide && blk.slide.skipped_notes.length > 0 && (
                        <div className="space-y-2">
                          {blk.slide.skipped_notes.map((sk) => (
                            <div
                              key={sk.index}
                              className="rounded-xl border-l-4 border-[var(--status-alert)] bg-[var(--status-alert-soft)] p-3.5"
                            >
                              <div className="flex items-center gap-1.5 text-[12px] font-bold text-[var(--status-alert-text)]">
                                <XCircle className="h-4 w-4" />
                                <span>Skipped from your speaker notes</span>
                              </div>
                              <p className="mt-1 text-[13px] italic text-[var(--text-primary)]">“{sk.text}”</p>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Right Column: Filler Breakdown, Pauses, Notes/Script Coverage */}
        <aside className="space-y-8 lg:col-span-4">
          {/* Filler breakdown */}
          <div>
            <div className="flex items-baseline justify-between">
              <h3 className="text-[16px] font-bold text-[var(--text-primary)]">Filler breakdown</h3>
              <span className="text-[12px] text-[var(--text-tertiary)]">
                {report.fillers.total} total ({report.fillers.per_min}/min)
              </span>
            </div>
            {Object.keys(report.fillers.by_word || {}).length === 0 ? (
              <p className="mt-3 rounded-xl bg-[var(--status-good-soft)] px-4 py-3 text-[13px] font-medium text-[var(--status-good-text)]">
                Zero filler words detected in this run.
              </p>
            ) : (
              <div className="mt-3 space-y-2.5">
                {Object.entries(report.fillers.by_word).map(([word, count]) => (
                  <div key={word} className="flex items-center gap-3 text-[13px]">
                    <span className="w-20 truncate font-semibold text-[var(--text-primary)]">{word}</span>
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-[var(--surface-sunken)]">
                      <div
                        className="h-full rounded-full bg-[var(--status-warn)]"
                        style={{ width: `${Math.max(8, Math.round((count / fillerMax) * 100))}%` }}
                      />
                    </div>
                    <span className="w-6 text-right font-bold tabular-nums text-[var(--text-primary)]">{count}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Pauses */}
          <div>
            <div className="flex items-baseline justify-between">
              <h3 className="text-[16px] font-bold text-[var(--text-primary)]">Pauses</h3>
              <span className="text-[12px] text-[var(--text-tertiary)]">{report.pauses.items.length} detected</span>
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5 text-[11px] font-semibold">
              <span className="rounded-full bg-[var(--status-good-soft)] px-2.5 py-0.5 text-[var(--status-good-text)]">
                {report.pauses.counts.good} good
              </span>
              <span className="rounded-full bg-[var(--status-alert-soft)] px-2.5 py-0.5 text-[var(--status-alert-text)]">
                {report.pauses.counts.freeze} freezes
              </span>
              <span className="rounded-full bg-[var(--status-warn-soft)] px-2.5 py-0.5 text-[var(--status-warn-text)]">
                {report.hesitations} hesitations
              </span>
            </div>

            {report.pauses.items.length === 0 ? (
              <p className="mt-3 text-[13px] text-[var(--text-tertiary)]">No pauses over 0.5 s detected.</p>
            ) : (
              <div className="mt-3 divide-y divide-[var(--border-default)]">
                {visiblePauses.map((p, i) => {
                  const label = p.hesitation ? "Hesitation" : p.kind === "freeze" ? "Freeze" : p.kind === "long" ? "Long" : "Good";
                  const tone: "good" | "warn" | "alert" =
                    p.kind === "freeze" ? "alert" : p.hesitation || p.kind === "long" ? "warn" : "good";
                  return (
                    <div key={i} className="flex items-center justify-between gap-2 py-2.5 text-[13px]">
                      <div className="flex items-center gap-2.5">
                        <span className="w-10 tabular-nums text-[var(--text-tertiary)]">{fmtClock(p.start)}</span>
                        <span className="w-10 font-bold tabular-nums text-[var(--text-primary)]">
                          {(p.duration ?? p.end - p.start).toFixed(1)} s
                        </span>
                        <span className="text-[12px] text-[var(--text-secondary)]">
                          {p.slide_index ? `slide ${p.slide_index}` : p.hesitation ? "filler + pause" : "pause"}
                        </span>
                      </div>
                      <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${toneBadge(tone)}`}>
                        {label}
                      </span>
                    </div>
                  );
                })}
              </div>
            )}

            {report.pauses.items.length > 6 && (
              <button
                type="button"
                onClick={() => setShowAllPauses((s) => !s)}
                className="mt-2 text-[13px] font-semibold text-[var(--brand-primary)] hover:underline"
              >
                {showAllPauses ? "Show fewer pauses" : `Show all ${report.pauses.items.length} pauses`}
              </button>
            )}
          </div>

          {/* Notes / Script coverage */}
          {report.teleprompter?.enabled && (
            <div>
              <div className="flex items-baseline justify-between">
                <h3 className="text-[16px] font-bold text-[var(--text-primary)]">
                  {report.teleprompter.mode === "notes" ? "Notes coverage" : "Script coverage"}
                </h3>
                <span className="text-[12px] capitalize text-[var(--text-tertiary)]">
                  {report.teleprompter.mode === "notes" ? "Speaker notes" : "Full script"}
                </span>
              </div>
              <div className="mt-2 flex items-baseline gap-2">
                <span className="text-[28px] font-bold text-[var(--text-primary)]">
                  {report.teleprompter.coverage_pct ?? 0}%
                </span>
                <span className="text-[13px] text-[var(--text-secondary)]">
                  of your {report.teleprompter.mode === "notes" ? "speaker notes" : "script"} covered
                </span>
              </div>
              <div className="mt-2.5 h-2 w-full overflow-hidden rounded-full bg-[var(--status-alert-soft)]">
                <div
                  className="h-full rounded-full bg-[var(--status-good)]"
                  style={{ width: `${report.teleprompter.coverage_pct ?? 0}%` }}
                />
              </div>
              {report.teleprompter.skipped_items.length > 0 && (
                <div className="mt-3 space-y-1.5">
                  {report.teleprompter.skipped_items.slice(0, 3).map((sk) => (
                    <div key={sk.index} className="flex items-start gap-2 text-[12px]">
                      <span className="shrink-0 rounded-full bg-[var(--status-alert-soft)] px-2 py-0.5 font-semibold text-[var(--status-alert-text)]">
                        Skipped{sk.slide_index ? ` (slide ${sk.slide_index})` : ""}
                      </span>
                      <span className="line-clamp-2 text-[var(--text-secondary)]">“{sk.text}”</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Quick link to Progress */}
          {user && (
            <div className="no-print rounded-2xl border border-[var(--border-default)] bg-[var(--surface-subtle)] p-4">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-[13px] font-semibold text-[var(--text-primary)]">
                  <FileText className="h-4 w-4 text-[var(--brand-primary)]" />
                  <span>Compare across runs</span>
                </div>
                <Link
                  href="/progress"
                  className="text-[13px] font-semibold text-[var(--brand-primary)] hover:underline"
                >
                  Open Progress →
                </Link>
              </div>
            </div>
          )}
        </aside>
      </section>
    </div>
  );
}

function KpiStat({
  label,
  value,
  unit,
  sub,
  subTone,
}: {
  label: string;
  value: string;
  unit: string;
  sub: string;
  subTone?: "good" | "warn" | "alert";
}) {
  return (
    <div>
      <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">{label}</p>
      <div className="mt-1 flex items-baseline gap-1">
        <span className="text-[24px] font-bold tabular-nums text-[var(--text-primary)]">{value}</span>
        {unit && <span className="text-[12px] text-[var(--text-secondary)]">{unit}</span>}
      </div>
      <p
        className={`mt-1 text-[12px] font-medium ${
          subTone === "good"
            ? "text-[var(--status-good-text)]"
            : subTone === "warn"
              ? "text-[var(--status-warn-text)]"
              : subTone === "alert"
                ? "text-[var(--status-alert-text)]"
                : "text-[var(--text-secondary)]"
        }`}
      >
        {sub}
      </p>
    </div>
  );
}

function ReportWord({
  word,
  pauses,
  nextWord,
}: {
  word: TranscriptWord;
  pauses: PauseItem[];
  nextWord?: TranscriptWord;
}) {
  const afterPause = nextWord
    ? pauses.find((p) => p.start >= word.end - 0.15 && p.end <= nextWord.start + 0.15)
    : undefined;

  return (
    <>
      {word.filler ? (
        <span className="font-semibold text-[var(--status-warn-text)]">{word.text}</span>
      ) : word.hotword ? (
        <span className="font-semibold text-[var(--brand-primary)]">{word.text}</span>
      ) : word.unclear ? (
        <span className="unclear-word" title={`Low ASR confidence (${word.conf})`}>
          {word.text}
        </span>
      ) : (
        <span>{word.text}</span>
      )}{" "}
      {afterPause && (
        <span
          className={`mx-0.5 text-[13px] font-semibold ${
            afterPause.kind === "freeze"
              ? "text-[var(--status-alert-text)]"
              : afterPause.kind === "long"
                ? "text-[var(--status-warn-text)]"
                : "text-[var(--status-good-text)]"
          }`}
        >
          ({afterPause.kind === "freeze" ? "freeze" : "pause"}{" "}
          {(afterPause.duration ?? afterPause.end - afterPause.start).toFixed(1)} s){" "}
        </span>
      )}
    </>
  );
}

export default function ReportPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-[1440px] px-6 py-16 text-center text-[15px] text-[var(--text-secondary)]">
          Loading rehearsal report...
        </div>
      }
    >
      <ReportInner />
    </Suspense>
  );
}
