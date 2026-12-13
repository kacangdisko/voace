export interface User {
  id: number;
  name: string;
  default_fillers: Record<string, string[]>;
  default_pace_band: [number, number];
  created_at: string;
}

export interface ProfileSummary {
  id: number;
  name: string;
  created_at: string;
}

export interface SlideItem {
  id?: number;
  talk_id?: number;
  slide_index: number;
  title: string;
  planned_duration_s: number;
  speaker_notes: string;
  extracted_text: string;
  image_path: string | null;
}

export interface Talk {
  id: number;
  user_id: number;
  title: string;
  lang: "en" | "id";
  target_duration_s: number;
  pace_band: [number, number];
  script_text: string;
  hotwords: string[];
  fillers: string[];
  deck_filename: string | null;
  deck_size_bytes: number | null;
  slides: SlideItem[];
  run_count: number;
  created_at: string;
  updated_at: string;
}

export interface HealthInfo {
  status: string;
  engine: string;
  engine_short: string;
  languages: string[];
  libreoffice_available: boolean;
}

export interface DefaultsInfo {
  fillers: Record<string, string[]>;
  pace_band: [number, number];
}

export type TeleprompterMode = "off" | "notes" | "script";
export type FeedbackLevel = "full" | "minimal" | "silent";

export interface RehearsalDraft {
  talkId: number | null;
  talkTitle: string;
  lang: "en" | "id";
  targetDurationS: number;
  paceBand: [number, number];
  fillers: string[];
  hotwords: string[];
  scriptText: string;
  slides: SlideItem[];
  deckFilename: string | null;
  deckSizeBytes: number | null;
  teleprompterMode: TeleprompterMode;
  feedbackLevel: FeedbackLevel;
  micDeviceId: string;
}

export interface TranscriptWord {
  text: string;
  start: number;
  end: number;
  conf: number | null;
  filler: boolean;
  hotword?: boolean;
  unclear?: boolean;
  slide_index?: number | null;
}

export interface PauseItem {
  start: number;
  end: number;
  kind: "good" | "long" | "freeze";
  duration?: number;
  hesitation?: boolean;
  slide_index?: number | null;
}

export interface MetricsMsg {
  type: "metrics";
  elapsed: number;
  slide_index: number;
  slide_elapsed: number;
  wpm: number | null;
  sps: number | null;
  fillers: {
    total: number;
    per_min: number;
    by_word: Record<string, number>;
  };
  pauses: {
    good: number;
    long: number;
    freeze: number;
  };
  recent_pauses?: PauseItem[];
  speaking: boolean;
  rms: number;
  lag_ms: number;
  rtf: number | null;
}

export interface TeleprompterLine {
  index: number;
  slide_index: number | null;
  text: string;
  status?: "covered" | "skipped";
}

export interface TeleprompterState {
  mode: TeleprompterMode;
  current_idx: number;
  covered_indices: number[];
  skipped_indices: number[];
  coverage_pct: number;
  total_lines: number;
}

export interface SlideBreakdownRow {
  slide_index: number;
  title: string;
  image_path: string | null;
  start: number | null;
  end: number | null;
  actual_s: number;
  planned_s: number;
  wpm: number;
  fillers: number;
  freezes: number;
  pauses: number;
  skipped_notes: { index: number; slide_index: number | null; text: string }[];
  timing_tier: "on_plan" | "bit_off" | "way_off";
  status_label: string;
  status_tone: "good" | "warn" | "alert";
}

export interface SlideInsight {
  tone: "good" | "warn" | "alert";
  slide_index: number;
  image_path: string | null;
  title: string;
  detail: string;
}

export interface FocusTip {
  tone: "good" | "warn" | "alert";
  icon: "alert" | "mic" | "gauge" | "target";
  title: string;
  detail: string;
}

export interface ReportData {
  id: number;
  talk_id?: number | null;
  user_id?: number | null;
  saved?: boolean;
  created_at: string;
  talk_title: string;
  run_number: number;
  lang: string;
  feedback_level: FeedbackLevel;
  teleprompter_mode: TeleprompterMode;
  engine_label: string;
  target_duration_s: number;
  duration: number;
  word_count: number;
  avg_wpm: number;
  avg_sps: number;
  pace_band: [number, number];
  pace_timeline: { t: number; wpm: number; sps: number }[];
  score: number;
  verdict: string;
  verdict_note: string;
  fillers: {
    total: number;
    per_min: number;
    by_word: Record<string, number>;
  };
  pauses: {
    counts: { good: number; long: number; freeze: number };
    items: PauseItem[];
    longest?: PauseItem | null;
  };
  hesitations: number;
  hotwords: string[];
  slides_breakdown: SlideBreakdownRow[];
  slide_insights: SlideInsight[];
  slide_summary: { on_plan: number; total: number; way_off: number };
  slide_events: { slide_index: number; t: number }[];
  teleprompter: {
    enabled: boolean;
    mode: TeleprompterMode;
    coverage_pct: number | null;
    covered_count?: number;
    total_count?: number;
    skipped_items: { index: number; slide_index: number | null; text: string }[];
    lines: TeleprompterLine[];
  };
  focus_tips: FocusTip[];
  rtf: number | null;
  transcript: TranscriptWord[];
}

export interface RunRow {
  id: number;
  talk_id: number | null;
  user_id: number | null;
  run_number: number;
  lang: string;
  feedback_level: string;
  teleprompter_mode: string;
  engine_label: string;
  duration_s: number;
  score: number;
  avg_wpm: number;
  avg_sps: number;
  filler_count: number;
  freeze_count: number;
  hesitation_count: number;
  coverage_pct: number | null;
  rtf: number | null;
  created_at: string;
}

export interface ProgressData {
  talk: Talk;
  run_count: number;
  deltas: {
    first_run: number;
    latest_run: number;
    score: { from: number; to: number; diff: number };
    fillers: { from: number; to: number; pct: number };
    avg_wpm: { from: number; to: number; in_target: boolean };
    freezes: { from: number; to: number; diff: number };
    coverage: { from: number | null; to: number | null; diff: number | null };
    hesitations: { from: number; to: number; diff: number };
  } | null;
  trend: {
    run_id: number;
    run_number: number;
    created_at: string;
    score: number;
    fillers: number;
    pace: number;
    pauses: number;
    coverage: number | null;
  }[];
  focus_for_next_run: FocusTip[];
  runs: RunRow[];
}
