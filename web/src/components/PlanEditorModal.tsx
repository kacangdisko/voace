"use client";

import { useState } from "react";
import { X } from "lucide-react";
import { fmtClock } from "@/lib/api";
import type { SlideItem } from "@/lib/types";

interface PlanEditorModalProps {
  slides: SlideItem[];
  onClose: () => void;
  onSave: (updated: { slide_index: number; planned_duration_s: number; speaker_notes: string }[]) => Promise<void>;
}

export function PlanEditorModal({ slides, onClose, onSave }: PlanEditorModalProps) {
  const [rows, setRows] = useState(() =>
    slides.map((s) => ({
      slide_index: s.slide_index,
      title: s.title,
      planned_duration_s: s.planned_duration_s,
      speaker_notes: s.speaker_notes,
    }))
  );
  const [saving, setSaving] = useState(false);

  const totalS = rows.reduce((sum, r) => sum + r.planned_duration_s, 0);

  async function handleSave() {
    setSaving(true);
    try {
      await onSave(
        rows.map((r) => ({
          slide_index: r.slide_index,
          planned_duration_s: Math.max(5, Number(r.planned_duration_s) || 15),
          speaker_notes: r.speaker_notes,
        }))
      );
      onClose();
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/35 p-4 backdrop-blur-[2px]">
      <div className="card-elevated flex max-h-[85vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-[var(--border-default)] bg-white">
        <div className="flex items-center justify-between border-b border-[var(--border-default)] px-6 py-4">
          <div>
            <h2 className="text-[18px] font-bold text-[var(--text-primary)]">Edit slide timing &amp; speaker notes</h2>
            <p className="text-[13px] text-[var(--text-secondary)]">
              Planned total: <strong className="text-[var(--brand-primary)]">{fmtClock(totalS)}</strong> across{" "}
              {rows.length} slides
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-full p-2 text-[var(--text-secondary)] hover:bg-[var(--surface-subtle)]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-6">
          {rows.map((r, i) => (
            <div key={r.slide_index} className="rounded-xl border border-[var(--border-default)] bg-[var(--surface-subtle)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <span className="text-[14px] font-semibold text-[var(--text-primary)]">
                  {r.slide_index}. {r.title}
                </span>
                <label className="flex items-center gap-2 text-[13px] font-medium text-[var(--text-secondary)]">
                  Plan (seconds)
                  <input
                    type="number"
                    min={5}
                    max={1200}
                    step={5}
                    value={r.planned_duration_s}
                    onChange={(e) => {
                      const val = Math.max(5, Number(e.target.value) || 5);
                      setRows((prev) => prev.map((x, idx) => (idx === i ? { ...x, planned_duration_s: val } : x)));
                    }}
                    className="w-20 rounded-lg border border-[var(--border-default)] bg-white px-2.5 py-1 text-right font-semibold text-[var(--text-primary)]"
                  />
                  <span className="w-10 text-[12px] text-[var(--text-tertiary)]">{fmtClock(r.planned_duration_s)}</span>
                </label>
              </div>
              <textarea
                rows={2}
                value={r.speaker_notes}
                onChange={(e) => {
                  const val = e.target.value;
                  setRows((prev) => prev.map((x, idx) => (idx === i ? { ...x, speaker_notes: val } : x)));
                }}
                placeholder="Speaker notes for this slide (one bullet or sentence per line)..."
                className="mt-2.5 w-full rounded-xl border border-[var(--border-default)] bg-white px-3 py-2 text-[13px] text-[var(--text-primary)] focus:border-[var(--brand-primary)] focus:outline-none"
              />
            </div>
          ))}
        </div>

        <div className="flex items-center justify-end gap-3 border-t border-[var(--border-default)] px-6 py-4">
          <button
            type="button"
            onClick={onClose}
            className="rounded-full border border-[var(--border-default)] px-5 py-2 text-[14px] font-semibold text-[var(--text-secondary)] hover:bg-[var(--surface-subtle)]"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={handleSave}
            className="rounded-full bg-[var(--brand-primary)] px-6 py-2 text-[14px] font-semibold text-white hover:opacity-95 disabled:opacity-50"
          >
            {saving ? "Saving..." : "Save plan"}
          </button>
        </div>
      </div>
    </div>
  );
}
