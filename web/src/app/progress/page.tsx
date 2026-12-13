"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AlertTriangle, ArrowRight, Check, Gauge, Mic, Pencil, RotateCcw, Target, Trash2, X } from "lucide-react";
import { ConfirmModal } from "@/components/ConfirmModal";
import { TrendChart, type TrendMetric } from "@/components/TrendChart";
import { api, fmtClock, fmtDateShort } from "@/lib/api";
import { useVoace } from "@/lib/store";
import type { ProgressData } from "@/lib/types";

const METRIC_TABS: { key: TrendMetric; label: string }[] = [
  { key: "score", label: "Score" },
  { key: "fillers", label: "Fillers" },
  { key: "pace", label: "Pace" },
  { key: "pauses", label: "Pauses" },
  { key: "coverage", label: "Coverage" },
];

export default function ProgressPage() {
  const router = useRouter();
  const { user, talks, activeTalk, selectTalk, refreshTalks } = useVoace();
  const [selectedTalkId, setSelectedTalkId] = useState<number | null>(activeTalk?.id ?? null);
  const [data, setData] = useState<ProgressData | null>(null);
  const [metric, setMetric] = useState<TrendMetric>("fillers");
  const [loading, setLoading] = useState(false);

  const [renaming, setRenaming] = useState(false);
  const [renameInput, setRenameInput] = useState("");
  const [confirmDeleteTalk, setConfirmDeleteTalk] = useState(false);
  const [deletingTalk, setDeletingTalk] = useState(false);
  const [confirmDeleteRunId, setConfirmDeleteRunId] = useState<number | null>(null);

  useEffect(() => {
    if (selectedTalkId && !talks.some((t) => t.id === selectedTalkId)) {
      setSelectedTalkId(talks[0]?.id ?? null);
    } else if (!selectedTalkId && activeTalk) {
      setSelectedTalkId(activeTalk.id);
    } else if (!selectedTalkId && talks.length > 0) {
      setSelectedTalkId(talks[0].id);
    }
  }, [activeTalk, talks, selectedTalkId]);

  useEffect(() => {
    let active = true;
    async function load() {
      if (!user || !selectedTalkId) {
        setData(null);
        return;
      }
      setLoading(true);
      try {
        const res = await api.talkProgress(selectedTalkId);
        if (active) setData(res);
      } catch {
        if (active) setData(null);
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [user, selectedTalkId]);

  if (!user) {
    return (
      <div className="mx-auto max-w-[720px] px-6 py-20 text-center">
        <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">
          Progress history
        </p>
        <h1 className="mt-2 text-[30px] font-bold text-[var(--text-primary)]">
          Pick a profile to track progress across runs
        </h1>
        <p className="mt-2 text-[15px] text-[var(--text-secondary)]">
          Create a local profile with your name to group rehearsals by talk and see how your fillers, pace, freezes,
          and score improve over time.
        </p>
        <Link
          href="/login"
          className="mt-6 inline-flex h-[48px] items-center gap-2 rounded-full bg-[var(--brand-primary)] px-7 text-[15px] font-semibold text-white hover:opacity-95"
        >
          Choose or create profile
        </Link>
      </div>
    );
  }

  async function handleDeleteRun(runId: number) {
    if (!selectedTalkId) return;
    await api.deleteRun(runId);
    setConfirmDeleteRunId(null);
    const res = await api.talkProgress(selectedTalkId);
    setData(res);
    await refreshTalks(selectedTalkId);
  }

  async function handleRenameTalk(e: React.FormEvent) {
    e.preventDefault();
    const clean = renameInput.trim();
    if (!talk || !clean) {
      setRenaming(false);
      return;
    }
    await api.updateTalk(talk.id, { title: clean });
    setRenaming(false);
    await refreshTalks(talk.id);
    const res = await api.talkProgress(talk.id);
    setData(res);
  }

  async function handleDeleteTalk() {
    if (!talk) return;
    setDeletingTalk(true);
    try {
      await api.deleteTalk(talk.id);
      setConfirmDeleteTalk(false);
      const remaining = await refreshTalks();
      setSelectedTalkId(remaining[0]?.id ?? null);
      if (remaining.length === 0) setData(null);
    } finally {
      setDeletingTalk(false);
    }
  }

  const talk = data?.talk || talks.find((t) => t.id === selectedTalkId) || null;

  if (!loading && talks.length === 0) {
    return (
      <div className="mx-auto max-w-[720px] px-6 py-20 text-center">
        <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">
          Progress history
        </p>
        <h1 className="mt-2 text-[30px] font-bold text-[var(--text-primary)]">No talks yet</h1>
        <p className="mt-2 text-[15px] text-[var(--text-secondary)]">
          Head to Setup to create a new talk and start tracking your practice runs.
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

  return (
    <div className="mx-auto max-w-[1440px] space-y-10 px-6 py-8 lg:px-14">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--border-default)] pb-6">
        <div>
          <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">
            Your talk ({data?.run_count ?? 0} {data?.run_count === 1 ? "run" : "runs"})
          </p>
          <div className="mt-1 flex flex-wrap items-center gap-3">
            {renaming && talk ? (
              <form onSubmit={handleRenameTalk} className="flex items-center gap-2">
                <input
                  type="text"
                  autoFocus
                  value={renameInput}
                  onChange={(e) => setRenameInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Escape") setRenaming(false);
                  }}
                  className="rounded-xl border border-[var(--brand-primary)] bg-white px-3.5 py-1.5 text-[24px] font-bold text-[var(--text-primary)] focus:outline-none"
                />
                <button
                  type="submit"
                  aria-label="Save name"
                  className="flex h-9 w-9 items-center justify-center rounded-full bg-[var(--brand-primary)] text-white hover:opacity-90"
                >
                  <Check className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  aria-label="Cancel rename"
                  onClick={() => setRenaming(false)}
                  className="flex h-9 w-9 items-center justify-center rounded-full border border-[var(--border-default)] text-[var(--text-secondary)] hover:bg-[var(--surface-subtle)]"
                >
                  <X className="h-4 w-4" />
                </button>
              </form>
            ) : (
              <>
                <h1 className="text-[34px] font-bold leading-tight text-[var(--text-primary)]">
                  {talk?.title || "My presentation"}
                </h1>
                {talk && (
                  <button
                    type="button"
                    title="Rename talk"
                    onClick={() => {
                      setRenameInput(talk.title);
                      setRenaming(true);
                    }}
                    className="rounded-full p-2 text-[var(--text-tertiary)] hover:bg-[var(--surface-subtle)] hover:text-[var(--brand-primary)]"
                  >
                    <Pencil className="h-4 w-4" />
                  </button>
                )}
              </>
            )}
            {talks.length > 0 && (
              <select
                aria-label="Switch talk"
                value={selectedTalkId ?? ""}
                onChange={(e) => {
                  const id = Number(e.target.value);
                  setRenaming(false);
                  setSelectedTalkId(id);
                  const found = talks.find((t) => t.id === id);
                  if (found) selectTalk(found);
                }}
                className="rounded-full border border-[var(--border-default)] bg-white px-4 py-1.5 text-[13px] font-semibold text-[var(--text-primary)] hover:border-[var(--brand-primary)] focus:outline-none"
              >
                {talks.map((t) => (
                  <option key={t.id} value={t.id}>
                    Switch talk: {t.title}
                  </option>
                ))}
              </select>
            )}
          </div>
          {talk && (
            <p className="mt-1 text-[14px] text-[var(--text-secondary)]">
              Target {fmtClock(talk.target_duration_s)}, {talk.lang === "en" ? "English" : "Bahasa campur"}
              {talk.slides.length > 0 ? `, ${talk.slides.length} slides` : ""}
              {talk.script_text.trim() ? `, ${talk.script_text.trim().split(/\s+/).length} words` : ""}
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {talk && (
            <button
              type="button"
              onClick={() => setConfirmDeleteTalk(true)}
              className="inline-flex h-[44px] items-center gap-2 rounded-full border border-[var(--status-alert)]/35 bg-[var(--status-alert-soft)] px-5 text-[14px] font-semibold text-[var(--status-alert-text)] transition-colors hover:bg-[var(--status-alert)] hover:text-white"
            >
              <Trash2 className="h-4 w-4" /> Delete talk
            </button>
          )}
          <button
            type="button"
            onClick={() => router.push("/rehearse")}
            className="inline-flex h-[44px] items-center gap-2 rounded-full bg-[var(--brand-primary)] px-6 text-[14px] font-semibold text-white hover:bg-[var(--brand-primary-hover)]"
          >
            <RotateCcw className="h-4 w-4" /> Rehearse again
          </button>
        </div>
      </div>

      {loading ? (
        <p className="py-12 text-center text-[15px] text-[var(--text-secondary)]">Loading progress...</p>
      ) : !data || data.run_count === 0 ? (
        <div className="rounded-2xl border border-dashed border-[var(--border-default)] bg-[var(--surface-subtle)] p-12 text-center">
          <h2 className="text-[20px] font-bold text-[var(--text-primary)]">No runs recorded for this talk yet</h2>
          <p className="mt-2 text-[14px] text-[var(--text-secondary)]">
            Complete your first rehearsal to unlock score trends, filler deltas, and next-run focus tips.
          </p>
          <button
            type="button"
            onClick={() => router.push("/rehearse")}
            className="mt-5 inline-flex h-[46px] items-center gap-2 rounded-full bg-[var(--brand-primary)] px-6 text-[14px] font-semibold text-white"
          >
            Start Run 1
          </button>
        </div>
      ) : (
        <>
          {/* Since your first run (6-metric delta strip) */}
          {data.deltas && (
            <section className="space-y-4 border-b border-[var(--border-default)] pb-8">
              <div className="flex items-baseline gap-3">
                <h2 className="text-[20px] font-bold text-[var(--text-primary)]">Since your first run</h2>
                <span className="text-[13px] text-[var(--text-tertiary)]">
                  Run {data.deltas.first_run} → Run {data.deltas.latest_run}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-6 sm:grid-cols-3 lg:grid-cols-6">
                <DeltaCard
                  label="Score"
                  from={`${data.deltas.score.from}`}
                  to={`${data.deltas.score.to}`}
                  badge={data.deltas.score.diff >= 0 ? `+${data.deltas.score.diff}` : `${data.deltas.score.diff}`}
                  tone={data.deltas.score.diff >= 0 ? "good" : "warn"}
                />
                <DeltaCard
                  label="Fillers"
                  from={`${data.deltas.fillers.from}`}
                  to={`${data.deltas.fillers.to}`}
                  badge={data.deltas.fillers.pct <= 0 ? `${data.deltas.fillers.pct}%` : `+${data.deltas.fillers.pct}%`}
                  tone={data.deltas.fillers.pct <= 0 ? "good" : "warn"}
                />
                <DeltaCard
                  label="Avg pace"
                  from={`${data.deltas.avg_wpm.from}`}
                  to={`${data.deltas.avg_wpm.to}`}
                  unit="WPM"
                  badge={data.deltas.avg_wpm.in_target ? "In target" : "Off target"}
                  tone={data.deltas.avg_wpm.in_target ? "good" : "warn"}
                />
                <DeltaCard
                  label="Freezes"
                  from={`${data.deltas.freezes.from}`}
                  to={`${data.deltas.freezes.to}`}
                  badge={data.deltas.freezes.diff <= 0 ? `${data.deltas.freezes.diff}` : `+${data.deltas.freezes.diff}`}
                  tone={data.deltas.freezes.diff <= 0 ? "good" : "alert"}
                />
                <DeltaCard
                  label="Coverage"
                  from={data.deltas.coverage.from != null ? `${data.deltas.coverage.from}%` : "-"}
                  to={data.deltas.coverage.to != null ? `${data.deltas.coverage.to}%` : "-"}
                  badge={
                    data.deltas.coverage.diff != null
                      ? `${data.deltas.coverage.diff >= 0 ? "+" : ""}${data.deltas.coverage.diff} pts`
                      : "Off"
                  }
                  tone={
                    data.deltas.coverage.diff == null
                      ? "neutral"
                      : data.deltas.coverage.diff >= 0
                        ? "good"
                        : "warn"
                  }
                />
                <DeltaCard
                  label="Hesitations"
                  from={`${data.deltas.hesitations.from}`}
                  to={`${data.deltas.hesitations.to}`}
                  badge={
                    data.deltas.hesitations.diff <= 0
                      ? `${data.deltas.hesitations.diff}`
                      : `+${data.deltas.hesitations.diff}`
                  }
                  tone={data.deltas.hesitations.diff <= 0 ? "good" : "warn"}
                />
              </div>
            </section>
          )}

          {/* Trend by run (left) + Focus for next run (right) */}
          <section className="grid gap-10 border-b border-[var(--border-default)] pb-8 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-[20px] font-bold text-[var(--text-primary)]">Trend by run</h2>
                <div className="inline-flex flex-wrap rounded-full bg-[var(--surface-sunken)] p-1 text-[12px] font-semibold">
                  {METRIC_TABS.map((t) => (
                    <button
                      key={t.key}
                      type="button"
                      onClick={() => setMetric(t.key)}
                      className={`rounded-full px-3.5 py-1.5 transition-all ${
                        metric === t.key
                          ? "bg-white text-[var(--text-primary)] shadow-xs"
                          : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      }`}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="mt-3">
                <TrendChart trend={data.trend} metric={metric} />
              </div>
            </div>

            <div className="lg:col-span-5 lg:border-l lg:border-[var(--border-default)] lg:pl-8">
              <h2 className="text-[20px] font-bold text-[var(--text-primary)]">
                Focus for run {data.run_count + 1}
              </h2>
              <p className="text-[13px] text-[var(--text-tertiary)]">Based on your last run</p>

              <div className="mt-5 space-y-5">
                {data.focus_for_next_run.map((tip, i) => (
                  <div key={i} className="flex items-start gap-3.5">
                    <div
                      className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full ${
                        tip.tone === "alert"
                          ? "bg-[var(--status-alert-soft)] text-[var(--status-alert-text)]"
                          : tip.tone === "warn"
                            ? "bg-[var(--status-warn-soft)] text-[var(--status-warn-text)]"
                            : "bg-[var(--status-good-soft)] text-[var(--status-good-text)]"
                      }`}
                    >
                      {tip.icon === "alert" ? (
                        <AlertTriangle className="h-4 w-4" />
                      ) : tip.icon === "mic" ? (
                        <Mic className="h-4 w-4" />
                      ) : tip.icon === "gauge" ? (
                        <Gauge className="h-4 w-4" />
                      ) : (
                        <Target className="h-4 w-4" />
                      )}
                    </div>
                    <div>
                      <p className="text-[15px] font-bold text-[var(--text-primary)]">{tip.title}</p>
                      <p className="mt-0.5 text-[13px] leading-relaxed text-[var(--text-secondary)]">{tip.detail}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </section>

          {/* All Runs Table */}
          <section className="space-y-4">
            <div className="flex items-baseline gap-3">
              <h2 className="text-[20px] font-bold text-[var(--text-primary)]">All runs</h2>
              <span className="text-[13px] text-[var(--text-tertiary)]">Newest first</span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] border-collapse text-left text-[13px]">
                <thead>
                  <tr className="border-b border-[var(--border-default)] text-[11px] font-semibold uppercase tracking-[0.06em] text-[var(--text-tertiary)]">
                    <th className="py-2.5 pl-3">Run</th>
                    <th className="py-2.5">Date</th>
                    <th className="py-2.5">Duration</th>
                    <th className="py-2.5">Avg pace</th>
                    <th className="py-2.5">Fillers</th>
                    <th className="py-2.5">Freezes</th>
                    <th className="py-2.5">Coverage</th>
                    <th className="py-2.5">Score</th>
                    <th className="py-2.5 pr-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-default)]">
                  {data.runs.map((r, idx) => {
                    const isLatest = idx === 0;
                    const isOver = talk && r.duration_s > talk.target_duration_s * 1.01;
                    const paceHigh = talk && r.avg_wpm > talk.pace_band[1];
                    return (
                      <tr
                        key={r.id}
                        className={isLatest ? "bg-[var(--brand-accent-soft)]/55" : "hover:bg-[var(--surface-subtle)]"}
                      >
                        <td className="py-3.5 pl-3 font-bold text-[var(--text-primary)]">
                          Run {r.run_number}
                          {isLatest && (
                            <span className="ml-2 rounded-full bg-[var(--brand-accent-soft)] px-2.5 py-0.5 text-[11px] font-semibold text-[var(--brand-primary)]">
                              Latest
                            </span>
                          )}
                        </td>
                        <td className="py-3.5 text-[var(--text-secondary)]">{fmtDateShort(r.created_at)}</td>
                        <td className="py-3.5 font-semibold tabular-nums">
                          <span className={isOver ? "text-[var(--status-warn-text)]" : "text-[var(--text-primary)]"}>
                            {fmtClock(r.duration_s)}
                          </span>
                          {isOver && <span className="ml-1 text-[11px] font-medium text-[var(--status-warn-text)]">over</span>}
                        </td>
                        <td className="py-3.5 font-semibold tabular-nums">
                          <span className={paceHigh ? "text-[var(--status-warn-text)]" : "text-[var(--text-primary)]"}>
                            {r.avg_wpm}
                          </span>{" "}
                          <span className="font-normal text-[var(--text-tertiary)]">WPM</span>
                        </td>
                        <td className="py-3.5 font-semibold tabular-nums text-[var(--text-primary)]">{r.filler_count}</td>
                        <td className="py-3.5 font-semibold tabular-nums text-[var(--text-primary)]">{r.freeze_count}</td>
                        <td className="py-3.5 font-semibold tabular-nums text-[var(--text-primary)]">
                          {r.coverage_pct != null ? `${r.coverage_pct}%` : "-"}
                        </td>
                        <td className="py-3.5">
                          <div className="flex items-center gap-2.5">
                            <span className="w-7 font-bold tabular-nums text-[var(--text-primary)]">{r.score}</span>
                            <div className="h-1.5 w-16 overflow-hidden rounded-full bg-[var(--surface-sunken)]">
                              <div
                                className="h-full rounded-full bg-[var(--brand-primary)]"
                                style={{ width: `${r.score}%` }}
                              />
                            </div>
                          </div>
                        </td>
                        <td className="py-3.5 pr-3 text-right">
                          <div className="inline-flex items-center gap-3">
                            <Link
                              href={`/report?id=${r.id}`}
                              className="inline-flex items-center gap-1 font-semibold text-[var(--brand-primary)] hover:underline"
                            >
                              View report <ArrowRight className="h-3.5 w-3.5" />
                            </Link>
                            <button
                              type="button"
                              title="Delete run"
                              onClick={() => setConfirmDeleteRunId(r.id)}
                              className="text-[var(--text-tertiary)] hover:text-[var(--status-alert-text)]"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {confirmDeleteTalk && talk && (() => {
        const count = data?.run_count ?? talk.run_count;
        const desc =
          count === 0
            ? "This will permanently remove this talk and any uploaded slides. This cannot be undone."
            : count === 1
              ? "This will permanently remove this talk, any uploaded slides, and 1 saved rehearsal run. This cannot be undone."
              : `This will permanently remove this talk, any uploaded slides, and all ${count} saved rehearsal runs. This cannot be undone.`;
        return (
          <ConfirmModal
            danger
            busy={deletingTalk}
            title={`Delete "${talk.title}"?`}
            description={desc}
            confirmLabel="Delete talk"
            onCancel={() => setConfirmDeleteTalk(false)}
            onConfirm={() => void handleDeleteTalk()}
          />
        );
      })()}

      {confirmDeleteRunId != null && (
        <ConfirmModal
          danger
          title="Delete this rehearsal run?"
          description="This run and its report will be permanently removed from your local history."
          confirmLabel="Delete run"
          onCancel={() => setConfirmDeleteRunId(null)}
          onConfirm={() => void handleDeleteRun(confirmDeleteRunId)}
        />
      )}
    </div>
  );
}

function DeltaCard({
  label,
  from,
  to,
  unit = "",
  badge,
  tone,
}: {
  label: string;
  from: string;
  to: string;
  unit?: string;
  badge: string;
  tone: "good" | "warn" | "alert" | "neutral";
}) {
  const pill =
    tone === "good"
      ? "bg-[var(--status-good-soft)] text-[var(--status-good-text)]"
      : tone === "warn"
        ? "bg-[var(--status-warn-soft)] text-[var(--status-warn-text)]"
        : tone === "alert"
          ? "bg-[var(--status-alert-soft)] text-[var(--status-alert-text)]"
          : "bg-[var(--surface-sunken)] text-[var(--text-secondary)]";

  return (
    <div className="border-r border-[var(--border-default)] pr-4 last:border-r-0">
      <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">{label}</p>
      <div className="mt-1.5 flex items-baseline gap-1.5">
        <span className="text-[14px] text-[var(--text-tertiary)]">{from}</span>
        <span className="text-[12px] text-[var(--text-tertiary)]">→</span>
        <span className="text-[24px] font-bold tabular-nums text-[var(--text-primary)]">{to}</span>
        {unit && <span className="text-[12px] text-[var(--text-secondary)]">{unit}</span>}
      </div>
      <span className={`mt-2 inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${pill}`}>{badge}</span>
    </div>
  );
}
