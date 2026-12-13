"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Check,
  FileText,
  Mic,
  Minus,
  Pencil,
  Plus,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { MicCheckBar } from "@/components/MicCheckBar";
import { ProfileBadge } from "@/components/Navbar";
import { PlanEditorModal } from "@/components/PlanEditorModal";
import { SlideVisual } from "@/components/SlideVisual";
import { api, fmtBytes, fmtClock, fmtClockPad } from "@/lib/api";
import { useVoace } from "@/lib/store";
import type { FeedbackLevel, TeleprompterMode } from "@/lib/types";

export default function SetupPage() {
  const router = useRouter();
  const {
    user,
    health,
    talks,
    activeTalk,
    draft,
    setDraft,
    selectTalk,
    refreshTalks,
  } = useVoace();

  const fileInputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);

  const [addingHotword, setAddingHotword] = useState(false);
  const [newHotword, setNewHotword] = useState("");
  const [addingFiller, setAddingFiller] = useState(false);
  const [newFiller, setNewFiller] = useState("");
  const [planOpen, setPlanOpen] = useState(false);
  const [creatingTalk, setCreatingTalk] = useState(false);
  const [newTalkModalOpen, setNewTalkModalOpen] = useState(false);
  const [newTalkName, setNewTalkName] = useState("");
  const [renamingTalk, setRenamingTalk] = useState(false);
  const [renameValue, setRenameValue] = useState("");

  const hasSlides = draft.slides.length > 0;
  const notesCount = draft.slides.filter((s) => s.speaker_notes.trim().length > 0).length;
  const hasNotes = notesCount > 0;
  const hasScript = draft.scriptText.trim().length > 0 || hasSlides;
  const scriptWordCount = draft.scriptText.trim() ? draft.scriptText.trim().split(/\s+/).length : 0;

  // Persist talk fields back to SQLite when signed in
  const persistTalk = useCallback(
    async (patch: Parameters<typeof api.updateTalk>[1]) => {
      if (!user || !activeTalk) return;
      try {
        await api.updateTalk(activeTalk.id, patch);
      } catch {
        // local UI remains responsive
      }
    },
    [user, activeTalk]
  );

  // Enter shortcut to start rehearsal (ignore when typing in inputs/textareas or modals)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Enter" || planOpen || newTalkModalOpen || renamingTalk) return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || tag === "BUTTON") return;
      e.preventDefault();
      router.push("/rehearse");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router, planOpen, newTalkModalOpen, renamingTalk]);

  async function handleFileUpload(file: File | undefined | null) {
    if (!file) return;
    setUploadError(null);
    if (!user) {
      setUploadError("Pick or create a local profile first to upload and save slide decks.");
      return;
    }
    setUploading(true);
    try {
      let targetTalkId = activeTalk?.id;
      if (!targetTalkId) {
        const res = await api.createTalk({ title: draft.talkTitle || "My presentation" });
        targetTalkId = res.talk.id;
      }
      const res = await api.uploadSlides(targetTalkId, file);
      await refreshTalks(res.talk.id);
      selectTalk(res.talk);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Failed to parse slides");
    } finally {
      setUploading(false);
    }
  }

  async function handleRemoveSlides() {
    if (!user || !activeTalk) {
      setDraft((p) => ({
        ...p,
        slides: [],
        deckFilename: null,
        deckSizeBytes: null,
        teleprompterMode: p.teleprompterMode === "notes" ? "off" : p.teleprompterMode,
      }));
      return;
    }
    const res = await api.clearSlides(activeTalk.id);
    await refreshTalks(res.talk.id);
    selectTalk(res.talk);
  }

  async function handleCreateTalkSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!user) return;
    const cleanTitle = newTalkName.trim();
    if (!cleanTitle) return;
    setCreatingTalk(true);
    try {
      const res = await api.createTalk({
        title: cleanTitle,
        target_duration_s: 420,
        pace_band: user.default_pace_band,
        fillers: user.default_fillers?.en,
      });
      await refreshTalks(res.talk.id);
      selectTalk(res.talk);
      setNewTalkName("");
      setNewTalkModalOpen(false);
    } finally {
      setCreatingTalk(false);
    }
  }

  async function saveTalkRename() {
    const clean = renameValue.trim();
    setRenamingTalk(false);
    if (!clean || clean === draft.talkTitle) return;
    setDraft((p) => ({ ...p, talkTitle: clean }));
    if (user && activeTalk) {
      await api.updateTalk(activeTalk.id, { title: clean });
      await refreshTalks(activeTalk.id);
    }
  }

  function updateDuration(deltaS: number) {
    const next = Math.max(60, Math.min(3600, draft.targetDurationS + deltaS));
    setDraft((p) => ({ ...p, targetDurationS: next }));
    void persistTalk({ target_duration_s: next });
  }

  function updatePaceMin(val: number) {
    const lo = Math.min(val, draft.paceBand[1] - 10);
    const band: [number, number] = [lo, draft.paceBand[1]];
    setDraft((p) => ({ ...p, paceBand: band }));
    void persistTalk({ pace_band: band });
  }

  function updatePaceMax(val: number) {
    const hi = Math.max(val, draft.paceBand[0] + 10);
    const band: [number, number] = [draft.paceBand[0], hi];
    setDraft((p) => ({ ...p, paceBand: band }));
    void persistTalk({ pace_band: band });
  }

  function addHotwordTerm() {
    const term = newHotword.trim();
    if (!term) return;
    const next = Array.from(new Set([...draft.hotwords, term]));
    setDraft((p) => ({ ...p, hotwords: next }));
    void persistTalk({ hotwords: next });
    setNewHotword("");
    setAddingHotword(false);
  }

  function removeHotwordTerm(term: string) {
    const next = draft.hotwords.filter((h) => h !== term);
    setDraft((p) => ({ ...p, hotwords: next }));
    void persistTalk({ hotwords: next });
  }

  function addFillerTerm() {
    const term = newFiller.trim().toLowerCase();
    if (!term) return;
    const next = Array.from(new Set([...draft.fillers, term]));
    setDraft((p) => ({ ...p, fillers: next }));
    void persistTalk({ fillers: next });
    setNewFiller("");
    setAddingFiller(false);
  }

  function removeFillerTerm(term: string) {
    const next = draft.fillers.filter((f) => f !== term);
    setDraft((p) => ({ ...p, fillers: next }));
    void persistTalk({ fillers: next });
  }

  const firstName = user ? user.name.split(" ")[0] : "there";

  return (
    <div className="mx-auto max-w-[1440px] px-6 py-8 lg:px-14">
      <ProfileBadge />

      {/* Header Row: Greeting + Talk Picker + Engine Ready Pill */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-[36px] font-bold leading-tight tracking-tight text-[var(--text-primary)]">
              Hey, {firstName}!
            </h1>
            {user ? (
              <div className="flex flex-wrap items-center gap-2">
                {talks.length > 0 && !renamingTalk && (
                  <>
                    <select
                      aria-label="Select talk"
                      value={activeTalk?.id ?? ""}
                      onChange={(e) => {
                        const t = talks.find((x) => x.id === Number(e.target.value));
                        if (t) selectTalk(t);
                      }}
                      className="rounded-full border border-[var(--border-default)] bg-[var(--surface-subtle)] px-3.5 py-1.5 text-[13px] font-semibold text-[var(--text-primary)] focus:border-[var(--brand-primary)] focus:outline-none"
                    >
                      {talks.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.title} ({t.run_count} {t.run_count === 1 ? "run" : "runs"})
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() => {
                        setRenameValue(draft.talkTitle);
                        setRenamingTalk(true);
                      }}
                      title="Rename talk"
                      className="inline-flex items-center gap-1 rounded-full border border-[var(--border-default)] bg-white px-3 py-1.5 text-[12px] font-semibold text-[var(--text-secondary)] hover:border-[var(--brand-primary)] hover:text-[var(--brand-primary)]"
                    >
                      <Pencil className="h-3.5 w-3.5" /> Rename
                    </button>
                  </>
                )}
                {renamingTalk && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      void saveTalkRename();
                    }}
                    className="flex items-center gap-1.5"
                  >
                    <input
                      type="text"
                      autoFocus
                      value={renameValue}
                      onChange={(e) => setRenameValue(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Escape") setRenamingTalk(false);
                      }}
                      placeholder="Talk name"
                      className="w-52 rounded-full border border-[var(--brand-primary)] bg-white px-3.5 py-1.5 text-[13px] font-semibold text-[var(--text-primary)] focus:outline-none"
                    />
                    <button
                      type="submit"
                      aria-label="Save talk name"
                      className="flex h-8 w-8 items-center justify-center rounded-full bg-[var(--brand-primary)] text-white hover:opacity-90"
                    >
                      <Check className="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      aria-label="Cancel rename"
                      onClick={() => setRenamingTalk(false)}
                      className="flex h-8 w-8 items-center justify-center rounded-full border border-[var(--border-default)] text-[var(--text-secondary)] hover:bg-[var(--surface-subtle)]"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </form>
                )}
                <button
                  type="button"
                  disabled={creatingTalk}
                  onClick={() => {
                    setNewTalkName("");
                    setNewTalkModalOpen(true);
                  }}
                  className="rounded-full border border-[var(--border-default)] bg-white px-3 py-1.5 text-[12px] font-semibold text-[var(--brand-primary)] hover:bg-[var(--brand-accent-soft)]"
                >
                  + New talk
                </button>
              </div>
            ) : (
              <div className="flex items-center gap-1.5">
                <input
                  type="text"
                  value={draft.talkTitle}
                  onChange={(e) => setDraft((p) => ({ ...p, talkTitle: e.target.value }))}
                  aria-label="Talk name"
                  placeholder="Name this talk"
                  className="rounded-full border border-[var(--border-default)] bg-[var(--surface-subtle)] px-3.5 py-1.5 text-[13px] font-semibold text-[var(--text-primary)] focus:border-[var(--brand-primary)] focus:bg-white focus:outline-none"
                />
              </div>
            )}
          </div>
          <p className="mt-1 text-[16px] text-[var(--text-secondary)]">Let&apos;s practice your speech today.</p>
        </div>

        {/* Engine Status Chip */}
        <div className="flex items-center gap-3 pt-2">
          <span
            className={`inline-flex items-center gap-2 rounded-full px-3 py-1 text-[12px] font-semibold ${
              health?.status === "ready"
                ? "bg-[var(--status-good-soft)] text-[var(--status-good-text)]"
                : "bg-[var(--status-warn-soft)] text-[var(--status-warn-text)]"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                health?.status === "ready" ? "bg-[var(--status-good)]" : "bg-[var(--status-warn)]"
              }`}
            />
            {health?.status === "ready" ? "Engine ready" : "Connecting..."}
          </span>
          <span className="hidden text-[13px] text-[var(--text-tertiary)] sm:inline">
            {health?.engine || "Nemotron Streaming EN (int8, CPU)"}
          </span>
        </div>
      </div>

      {/* Main 2-Column Body */}
      <div className="mt-8 grid gap-10 lg:grid-cols-12">
        {/* LEFT COLUMN (7 cols): Material / Slides + Hotwords + Fillers */}
        <div className="space-y-6 lg:col-span-7">
          {hasSlides ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-[16px] font-semibold text-[var(--text-primary)]">Your slides</h2>
                <div className="flex items-center gap-1.5 text-[12px] text-[var(--text-tertiary)]">
                  <kbd className="rounded border border-[var(--border-default)] bg-[var(--surface-subtle)] px-1.5 py-0.5 font-sans">←</kbd>
                  <kbd className="rounded border border-[var(--border-default)] bg-[var(--surface-subtle)] px-1.5 py-0.5 font-sans">→</kbd>
                  <kbd className="rounded border border-[var(--border-default)] bg-[var(--surface-subtle)] px-2 py-0.5 font-sans">Space</kbd>
                  <span>or your clicker to change slides</span>
                </div>
              </div>

              {/* Deck file card */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--border-default)] bg-[var(--surface-subtle)] px-4 py-3.5">
                <div className="flex items-center gap-3.5">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--brand-accent-soft)] text-[var(--brand-primary)]">
                    <FileText className="h-5 w-5" />
                  </div>
                  <div>
                    <p className="text-[15px] font-semibold text-[var(--text-primary)]">
                      {draft.deckFilename || "Uploaded slide deck"}
                    </p>
                    <p className="text-[13px] text-[var(--text-secondary)]">
                      {draft.slides.length} slides, speaker notes on {notesCount}
                      {draft.deckSizeBytes ? `, ${fmtBytes(draft.deckSizeBytes)}` : ""}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={uploading}
                    onClick={() => fileInputRef.current?.click()}
                    className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border-default)] bg-white px-4 py-1.5 text-[13px] font-semibold text-[var(--text-primary)] hover:bg-[var(--surface-sunken)]"
                  >
                    <Upload className="h-3.5 w-3.5" />
                    {uploading ? "Parsing..." : "Replace"}
                  </button>
                  <button
                    type="button"
                    onClick={handleRemoveSlides}
                    title="Remove slides"
                    className="rounded-full p-2 text-[var(--text-tertiary)] hover:bg-[var(--status-alert-soft)] hover:text-[var(--status-alert-text)]"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>

              {/* 5-column slide thumbnail grid */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-5">
                {draft.slides.map((s) => (
                  <div key={s.slide_index} className="space-y-1.5">
                    <SlideVisual slide={s} compact />
                    <div className="flex items-center justify-between gap-1 text-[11px]">
                      <span className="truncate font-medium text-[var(--text-secondary)]">
                        {s.slide_index}. {s.title}
                      </span>
                      <span className="shrink-0 text-[var(--text-tertiary)]">{fmtClock(s.planned_duration_s)}</span>
                    </div>
                  </div>
                ))}
              </div>

              <div className="flex items-center justify-between text-[13px] text-[var(--text-secondary)]">
                <span>
                  Time per slide is split from your {fmtClock(draft.targetDurationS)} target so we can coach you slide by slide.
                </span>
                <button
                  type="button"
                  onClick={() => setPlanOpen(true)}
                  className="shrink-0 font-semibold text-[var(--brand-primary)] hover:underline"
                >
                  Edit plan
                </button>
              </div>
            </>
          ) : (
            <>
              {/* No-slides view matching Figma 01b */}
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2.5">
                  <h2 className="text-[16px] font-semibold text-[var(--text-primary)]">Your material</h2>
                  <span className="rounded-full bg-[var(--surface-sunken)] px-2.5 py-0.5 text-[12px] font-medium text-[var(--text-secondary)]">
                    Optional
                  </span>
                </div>
                <span className="text-[13px] text-[var(--text-tertiary)]">Nothing uploaded yet</span>
              </div>

              {/* Soft reassuring note */}
              <div className="flex items-center gap-2.5 rounded-xl bg-[var(--brand-accent-soft)] px-4 py-2.5 text-[13px] text-[var(--brand-primary)]">
                <Mic className="h-4 w-4 shrink-0" />
                <span>
                  No slides or script? You can still practice and get live captions, pace, filler, and pause feedback.
                </span>
              </div>

              {/* Dashed Slide Dropzone */}
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragActive(false);
                  void handleFileUpload(e.dataTransfer.files?.[0]);
                }}
                className={`flex flex-wrap items-center justify-between gap-4 rounded-2xl border-2 border-dashed p-5 transition-colors ${
                  dragActive
                    ? "border-[var(--brand-primary)] bg-[var(--brand-accent-soft)]"
                    : "border-[#c7c7e2] bg-[var(--surface-subtle)]"
                }`}
              >
                <div className="flex items-center gap-3.5">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[var(--brand-accent-soft)] text-[var(--brand-primary)]">
                    <Upload className="h-5 w-5" />
                  </div>
                  <div>
                    <p className="text-[14px] font-semibold text-[var(--text-primary)]">
                      Presenting with slides? Drop your .pptx or .pdf
                    </p>
                    <p className="text-[12px] text-[var(--text-secondary)]">
                      Unlocks presenter view, speaker notes, hotwords from slide text and slide-by-slide coaching.
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  disabled={uploading}
                  onClick={() => fileInputRef.current?.click()}
                  className="rounded-full border border-[var(--border-default)] bg-white px-5 py-2 text-[13px] font-semibold text-[var(--text-primary)] hover:bg-[var(--surface-sunken)]"
                >
                  {uploading ? "Parsing..." : "Browse files"}
                </button>
              </div>

              {/* Paste a script */}
              <div>
                <div className="flex flex-wrap items-baseline gap-2">
                  <label htmlFor="script-input" className="text-[14px] font-semibold text-[var(--text-primary)]">
                    Or paste a script
                  </label>
                  <span className="text-[12px] text-[var(--text-tertiary)]">
                    Powers the Full script teleprompter and skip marking
                  </span>
                </div>
                <div className="mt-2 overflow-hidden rounded-2xl border border-[var(--border-default)] bg-[var(--surface-subtle)] focus-within:border-[var(--brand-primary)] focus-within:bg-white">
                  <textarea
                    id="script-input"
                    rows={6}
                    value={draft.scriptText}
                    onChange={(e) => setDraft((p) => ({ ...p, scriptText: e.target.value }))}
                    onBlur={() => void persistTalk({ script_text: draft.scriptText })}
                    placeholder="Paste or type your talk here..."
                    className="w-full resize-none bg-transparent px-4 pt-3.5 text-[14px] text-[var(--text-primary)] placeholder:text-[var(--text-tertiary)] focus:outline-none"
                  />
                  <div className="flex items-center justify-between px-4 pb-3 text-[12px] text-[var(--text-tertiary)]">
                    <span>{scriptWordCount} words</span>
                    <span>Tip: one sentence per line works best</span>
                  </div>
                </div>
              </div>
            </>
          )}

          <input
            ref={fileInputRef}
            type="file"
            accept=".pptx,.pdf"
            className="hidden"
            onChange={(e) => {
              void handleFileUpload(e.target.files?.[0]);
              e.target.value = "";
            }}
          />

          {uploadError && (
            <p className="rounded-xl bg-[var(--status-alert-soft)] px-4 py-2.5 text-[13px] font-medium text-[var(--status-alert-text)]">
              {uploadError}
            </p>
          )}

          {/* Hotwords */}
          <div>
            <div className="flex flex-wrap items-baseline gap-2">
              <h3 className="text-[14px] font-semibold text-[var(--text-primary)]">
                {hasSlides ? "Hotwords from your slides" : "Hotwords"}
              </h3>
              <span className="text-[12px] text-[var(--text-tertiary)]">
                {hasSlides
                  ? "Sent to the speech model so technical terms come out right."
                  : "No slides yet. Add any names or technical terms you plan to say."}
              </span>
            </div>
            <div className="mt-2.5 flex flex-wrap items-center gap-2">
              {draft.hotwords.map((hw) => (
                <span
                  key={hw}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[var(--brand-accent-soft)] px-3 py-1 text-[13px] font-medium text-[var(--brand-primary)]"
                >
                  {hw}
                  <button
                    type="button"
                    onClick={() => removeHotwordTerm(hw)}
                    aria-label={`Remove ${hw}`}
                    className="opacity-60 hover:opacity-100"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
              {addingHotword ? (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    addHotwordTerm();
                  }}
                  className="inline-flex items-center gap-1"
                >
                  <input
                    type="text"
                    autoFocus
                    value={newHotword}
                    onChange={(e) => setNewHotword(e.target.value)}
                    onBlur={addHotwordTerm}
                    placeholder="e.g. BMKG"
                    className="w-32 rounded-full border border-[var(--brand-primary)] bg-white px-3 py-1 text-[13px] focus:outline-none"
                  />
                </form>
              ) : (
                <button
                  type="button"
                  onClick={() => setAddingHotword(true)}
                  className="inline-flex items-center gap-1 rounded-full border border-dashed border-[var(--border-default)] px-3 py-1 text-[13px] font-medium text-[var(--text-secondary)] hover:border-[var(--brand-primary)] hover:text-[var(--brand-primary)]"
                >
                  <Plus className="h-3.5 w-3.5" /> Add term
                </button>
              )}
              {draft.hotwords.length === 0 && !addingHotword && (
                <span className="text-[12px] text-[var(--text-tertiary)]">e.g. BMKG, XGBoost, Tanjung Priok</span>
              )}
            </div>
          </div>

          {/* Fillers to track */}
          <div>
            <h3 className="text-[14px] font-semibold text-[var(--text-primary)]">Fillers to track</h3>
            <div className="mt-2.5 flex flex-wrap items-center gap-2">
              {draft.fillers.map((f) => (
                <span
                  key={f}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[var(--status-warn-soft)] px-3 py-1 text-[13px] font-medium text-[var(--status-warn-text)]"
                >
                  {f}
                  <button
                    type="button"
                    onClick={() => removeFillerTerm(f)}
                    aria-label={`Remove ${f}`}
                    className="opacity-60 hover:opacity-100"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </span>
              ))}
              {addingFiller ? (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    addFillerTerm();
                  }}
                >
                  <input
                    type="text"
                    autoFocus
                    value={newFiller}
                    onChange={(e) => setNewFiller(e.target.value)}
                    onBlur={addFillerTerm}
                    placeholder="filler word"
                    className="w-28 rounded-full border border-[var(--status-warn)] bg-white px-3 py-1 text-[13px] focus:outline-none"
                  />
                </form>
              ) : (
                <button
                  type="button"
                  onClick={() => setAddingFiller(true)}
                  className="inline-flex items-center gap-1 rounded-full border border-dashed border-[var(--border-default)] px-3 py-1 text-[13px] font-medium text-[var(--text-secondary)] hover:border-[var(--status-warn)] hover:text-[var(--status-warn-text)]"
                >
                  <Plus className="h-3.5 w-3.5" /> Add
                </button>
              )}
            </div>
          </div>
        </div>

        {/* RIGHT COLUMN (5 cols): Duration, Pace, Language, Teleprompter, Live feedback */}
        <div className="space-y-6 lg:col-span-5">
          {/* Duration & Pace row */}
          <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
            {/* Target duration */}
            <div>
              <h3 className="text-[14px] font-semibold text-[var(--text-primary)]">Target duration</h3>
              <div className="mt-2.5 flex items-center justify-between rounded-full bg-[var(--surface-sunken)] p-1.5">
                <button
                  type="button"
                  onClick={() => updateDuration(-30)}
                  aria-label="Decrease duration"
                  className="flex h-9 w-9 items-center justify-center rounded-full bg-white text-[var(--text-primary)] shadow-xs hover:bg-[var(--brand-accent-soft)]"
                >
                  <Minus className="h-4 w-4" />
                </button>
                <span className="text-[20px] font-bold tabular-nums text-[var(--text-primary)]">
                  {fmtClockPad(draft.targetDurationS)}
                </span>
                <button
                  type="button"
                  onClick={() => updateDuration(30)}
                  aria-label="Increase duration"
                  className="flex h-9 w-9 items-center justify-center rounded-full bg-white text-[var(--text-primary)] shadow-xs hover:bg-[var(--brand-accent-soft)]"
                >
                  <Plus className="h-4 w-4" />
                </button>
              </div>
              <p className="mt-2 text-[12px] text-[var(--text-tertiary)]">Timer turns amber at 90% of target</p>
            </div>

            {/* Pace target */}
            <div>
              <h3 className="text-[14px] font-semibold text-[var(--text-primary)]">Pace target</h3>
              <div className="mt-2.5 flex items-baseline gap-1.5">
                <span className="text-[20px] font-bold tabular-nums text-[var(--text-primary)]">
                  {draft.paceBand[0]} – {draft.paceBand[1]}
                </span>
                <span className="text-[13px] font-medium text-[var(--text-secondary)]">WPM</span>
              </div>
              <div className="mt-2.5 space-y-1.5">
                <div className="flex items-center gap-2 text-[11px] text-[var(--text-tertiary)]">
                  <span className="w-7">Min</span>
                  <input
                    type="range"
                    min={90}
                    max={180}
                    step={5}
                    value={draft.paceBand[0]}
                    onChange={(e) => updatePaceMin(Number(e.target.value))}
                    className="h-1.5 flex-1 accent-[var(--brand-primary)]"
                  />
                </div>
                <div className="flex items-center gap-2 text-[11px] text-[var(--text-tertiary)]">
                  <span className="w-7">Max</span>
                  <input
                    type="range"
                    min={110}
                    max={220}
                    step={5}
                    value={draft.paceBand[1]}
                    onChange={(e) => updatePaceMax(Number(e.target.value))}
                    className="h-1.5 flex-1 accent-[var(--brand-primary)]"
                  />
                </div>
              </div>
              <p className="mt-1.5 text-[12px] text-[var(--text-tertiary)]">“Slow down” nudge after 10 s above</p>
            </div>
          </div>

          {/* Language */}
          <div>
            <h3 className="text-[14px] font-semibold text-[var(--text-primary)]">Language</h3>
            <div className="mt-2.5 grid grid-cols-2 rounded-full bg-[var(--surface-sunken)] p-1">
              <button
                type="button"
                onClick={() => setDraft((p) => ({ ...p, lang: "en" }))}
                className={`rounded-full py-2.5 text-[14px] font-semibold transition-all ${
                  draft.lang === "en"
                    ? "bg-white text-[var(--text-primary)] shadow-xs"
                    : "text-[var(--text-secondary)]"
                }`}
              >
                English
              </button>
              <button
                type="button"
                disabled={!health?.languages?.includes("id")}
                title={health?.languages?.includes("id") ? "Indonesian with English words mixed in (Whisper engine)" : "Needs a Whisper model in models/"}
                onClick={() => setDraft((p) => ({ ...p, lang: "id" }))}
                className={`rounded-full py-2.5 text-[14px] font-semibold transition-all disabled:cursor-not-allowed disabled:text-[var(--text-tertiary)] ${
                  draft.lang === "id"
                    ? "bg-white text-[var(--text-primary)] shadow-xs"
                    : "text-[var(--text-secondary)]"
                }`}
              >
                Bahasa campur
              </button>
            </div>
          </div>

          {/* Teleprompter */}
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-[14px] font-semibold text-[var(--text-primary)]">Teleprompter</h3>
              <span className="rounded-full bg-[var(--surface-sunken)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--text-secondary)]">
                Optional
              </span>
            </div>
            <div className="mt-2.5 space-y-2.5">
              {(
                [
                  {
                    value: "off" as TeleprompterMode,
                    title: hasSlides ? "Off (just your slides)" : "Off (just you and the room)",
                    desc: hasSlides
                      ? "Closest to the real talk. Recommended once you know your content."
                      : "Closest to the real talk. Recommended.",
                    disabled: false,
                  },
                  {
                    value: "notes" as TeleprompterMode,
                    title: hasNotes ? "Speaker notes" : "Speaker notes (needs slides)",
                    desc: hasNotes
                      ? `Notes for the current slide, taken from your deck (${notesCount} slides with notes).`
                      : "Upload a .pptx with notes (or add notes in Edit plan) to use this.",
                    disabled: !hasNotes,
                  },
                  {
                    value: "script" as TeleprompterMode,
                    title: "Full script",
                    desc: hasScript
                      ? "Follows your lines and flags skipped parts, though it can tempt you to read aloud."
                      : "Paste a script on the left to turn on the line follower.",
                    disabled: !hasScript,
                  },
                ] as const
              ).map((opt) => {
                const selected = draft.teleprompterMode === opt.value;
                return (
                  <button
                    key={opt.value}
                    type="button"
                    disabled={opt.disabled}
                    onClick={() => setDraft((p) => ({ ...p, teleprompterMode: opt.value }))}
                    className={`flex w-full items-start gap-3.5 rounded-2xl border p-4 text-left transition-all ${
                      selected
                        ? "border-[var(--brand-primary)] bg-[var(--brand-accent-soft)]"
                        : opt.disabled
                          ? "cursor-not-allowed border-[var(--border-default)] bg-[var(--surface-subtle)] opacity-55"
                          : "border-[var(--border-default)] bg-white hover:border-[var(--brand-primary)]/50"
                    }`}
                  >
                    <span
                      className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border-2 ${
                        selected ? "border-[var(--brand-primary)]" : "border-[var(--border-default)]"
                      }`}
                    >
                      {selected && <span className="h-2.5 w-2.5 rounded-full bg-[var(--brand-primary)]" />}
                    </span>
                    <div>
                      <p className="text-[14px] font-semibold text-[var(--text-primary)]">{opt.title}</p>
                      <p className="mt-0.5 text-[12px] text-[var(--text-secondary)]">{opt.desc}</p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Live feedback */}
          <div>
            <h3 className="text-[14px] font-semibold text-[var(--text-primary)]">Live feedback</h3>
            <div className="mt-2.5 grid grid-cols-3 rounded-full bg-[var(--surface-sunken)] p-1">
              {(
                [
                  { value: "full" as FeedbackLevel, label: "Full" },
                  { value: "minimal" as FeedbackLevel, label: "Minimal" },
                  { value: "silent" as FeedbackLevel, label: "Silent" },
                ] as const
              ).map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => setDraft((p) => ({ ...p, feedbackLevel: opt.value }))}
                  className={`rounded-full py-2 text-[14px] font-semibold transition-all ${
                    draft.feedbackLevel === opt.value
                      ? "bg-white text-[var(--text-primary)] shadow-xs"
                      : "text-[var(--text-secondary)]"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <p className="mt-2 text-[12px] text-[var(--text-tertiary)]">
              {draft.feedbackLevel === "full"
                ? "Captions, live meters, and gentle nudges while you talk."
                : draft.feedbackLevel === "minimal"
                  ? "Timer and gentle nudges only, with live captions and meters hidden."
                  : "Timer only. You'll see the full analysis after you finish."}
            </p>
          </div>
        </div>
      </div>

      {/* Sticky Mic Check + Start CTA footer */}
      <MicCheckBar
        selectedDeviceId={draft.micDeviceId}
        onSelectDevice={(id) => setDraft((p) => ({ ...p, micDeviceId: id }))}
        onStart={() => router.push("/rehearse")}
      />

      {newTalkModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/35 p-4 backdrop-blur-[2px]"
          onClick={() => !creatingTalk && setNewTalkModalOpen(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="new-talk-title"
            onClick={(e) => e.stopPropagation()}
            className="card-elevated w-full max-w-md rounded-2xl border border-[var(--border-default)] bg-white p-6"
          >
            <div className="flex items-center justify-between">
              <h2 id="new-talk-title" className="text-[18px] font-bold text-[var(--text-primary)]">
                Create a new talk
              </h2>
              <button
                type="button"
                onClick={() => setNewTalkModalOpen(false)}
                aria-label="Close"
                className="rounded-full p-1.5 text-[var(--text-tertiary)] hover:bg-[var(--surface-subtle)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <p className="mt-1 text-[13px] text-[var(--text-secondary)]">
              Give this presentation a name so all your practice runs stay grouped together.
            </p>
            <form onSubmit={handleCreateTalkSubmit} className="mt-5 space-y-4">
              <input
                type="text"
                required
                autoFocus
                value={newTalkName}
                onChange={(e) => setNewTalkName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Escape") setNewTalkModalOpen(false);
                }}
                placeholder="e.g. Thesis defence or Final project pitch"
                className="w-full rounded-xl border border-[var(--border-default)] px-3.5 py-2.5 text-[14px] text-[var(--text-primary)] focus:border-[var(--brand-primary)] focus:outline-none"
              />
              <div className="flex items-center justify-end gap-2.5">
                <button
                  type="button"
                  disabled={creatingTalk}
                  onClick={() => setNewTalkModalOpen(false)}
                  className="rounded-full border border-[var(--border-default)] px-5 py-2 text-[14px] font-semibold text-[var(--text-secondary)] hover:bg-[var(--surface-subtle)]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creatingTalk || !newTalkName.trim()}
                  className="rounded-full bg-[var(--brand-primary)] px-6 py-2 text-[14px] font-semibold text-white hover:opacity-95 disabled:opacity-50"
                >
                  {creatingTalk ? "Creating..." : "Create talk"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {planOpen && hasSlides && (
        <PlanEditorModal
          slides={draft.slides}
          onClose={() => setPlanOpen(false)}
          onSave={async (updated) => {
            const totalS = updated.reduce((s, r) => s + r.planned_duration_s, 0);
            if (user && activeTalk) {
              const res = await api.updateTalk(activeTalk.id, {
                target_duration_s: totalS,
                slides: updated,
              });
              await refreshTalks(res.talk.id);
              selectTalk(res.talk);
            } else {
              setDraft((p) => ({
                ...p,
                targetDurationS: totalS,
                slides: p.slides.map((s) => {
                  const m = updated.find((u) => u.slide_index === s.slide_index);
                  return m ? { ...s, planned_duration_s: m.planned_duration_s, speaker_notes: m.speaker_notes } : s;
                }),
              }));
            }
          }}
        />
      )}
    </div>
  );
}
