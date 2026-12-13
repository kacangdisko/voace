"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api } from "./api";
import type {
  DefaultsInfo,
  FeedbackLevel,
  HealthInfo,
  ProfileSummary,
  RehearsalDraft,
  ReportData,
  Talk,
  TeleprompterMode,
  User,
} from "./types";

const DEFAULT_DRAFT: RehearsalDraft = {
  talkId: null,
  talkTitle: "My presentation",
  lang: "en",
  targetDurationS: 420,
  paceBand: [130, 160],
  fillers: ["um", "uh", "like", "basically", "you know", "so", "actually"],
  hotwords: [],
  scriptText: "",
  slides: [],
  deckFilename: null,
  deckSizeBytes: null,
  teleprompterMode: "off",
  feedbackLevel: "full",
  micDeviceId: "",
};

interface VoaceContextValue {
  loading: boolean;
  user: User | null;
  profiles: ProfileSummary[];
  health: HealthInfo | null;
  defaults: DefaultsInfo;
  talks: Talk[];
  activeTalk: Talk | null;
  draft: RehearsalDraft;
  lastReport: ReportData | null;
  refreshAll: () => Promise<void>;
  refreshTalks: (selectId?: number) => Promise<Talk[]>;
  selectTalk: (talk: Talk) => void;
  setDraft: React.Dispatch<React.SetStateAction<RehearsalDraft>>;
  setLastReport: (report: ReportData | null) => void;
  setTeleprompterMode: (mode: TeleprompterMode) => void;
  setFeedbackLevel: (level: FeedbackLevel) => void;
  logout: () => Promise<void>;
}

const VoaceContext = createContext<VoaceContextValue | null>(null);

const REPORT_STORAGE_KEY = "voace_last_report";
const DRAFT_STORAGE_KEY = "voace_rehearsal_draft";

function talkToDraft(talk: Talk, prev: RehearsalDraft): RehearsalDraft {
  const hasNotes = talk.slides.some((s) => s.speaker_notes.trim().length > 0);
  let mode = prev.teleprompterMode;
  if (mode === "notes" && !hasNotes) mode = "off";
  if (mode === "script" && !talk.script_text.trim() && talk.slides.length === 0) mode = "off";

  return {
    ...prev,
    talkId: talk.id,
    talkTitle: talk.title,
    lang: talk.lang,
    targetDurationS: talk.target_duration_s,
    paceBand: talk.pace_band,
    fillers: talk.fillers,
    hotwords: talk.hotwords,
    scriptText: talk.script_text,
    slides: talk.slides,
    deckFilename: talk.deck_filename,
    deckSizeBytes: talk.deck_size_bytes,
    teleprompterMode: mode,
  };
}

export function VoaceProvider({ children }: { children: React.ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [user, setUser] = useState<User | null>(null);
  const [profiles, setProfiles] = useState<ProfileSummary[]>([]);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [defaults, setDefaults] = useState<DefaultsInfo>({
    fillers: { en: DEFAULT_DRAFT.fillers, id: DEFAULT_DRAFT.fillers },
    pace_band: [130, 160],
  });
  const [talks, setTalks] = useState<Talk[]>([]);
  const [activeTalkId, setActiveTalkId] = useState<number | null>(null);
  const [draft, setDraftState] = useState<RehearsalDraft>(DEFAULT_DRAFT);
  const [lastReport, setLastReportState] = useState<ReportData | null>(null);

  const setDraft: React.Dispatch<React.SetStateAction<RehearsalDraft>> = useCallback((updater) => {
    setDraftState((prev) => {
      const next = typeof updater === "function" ? updater(prev) : updater;
      try {
        sessionStorage.setItem(DRAFT_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // ignore
      }
      return next;
    });
  }, []);

  const setLastReport = useCallback((report: ReportData | null) => {
    setLastReportState(report);
    try {
      if (report) sessionStorage.setItem(REPORT_STORAGE_KEY, JSON.stringify(report));
      else sessionStorage.removeItem(REPORT_STORAGE_KEY);
    } catch {
      // ignore
    }
  }, []);

  const selectTalk = useCallback(
    (talk: Talk) => {
      setActiveTalkId(talk.id);
      setDraft((prev) => talkToDraft(talk, prev));
    },
    [setDraft]
  );

  const refreshTalks = useCallback(
    async (selectId?: number): Promise<Talk[]> => {
      try {
        const res = await api.listTalks();
        const list = res.talks;
        setTalks(list);
        const chosen =
          (selectId ? list.find((t) => t.id === selectId) : null) ||
          (activeTalkId ? list.find((t) => t.id === activeTalkId) : null) ||
          list[0] ||
          null;
        if (chosen) {
          setActiveTalkId(chosen.id);
          setDraft((prev) => talkToDraft(chosen, prev));
        } else {
          setActiveTalkId(null);
          setDraft((prev) => ({ ...DEFAULT_DRAFT, micDeviceId: prev.micDeviceId }));
        }
        return list;
      } catch {
        setTalks([]);
        setActiveTalkId(null);
        return [];
      }
    },
    [activeTalkId, setDraft]
  );

  const refreshAll = useCallback(async () => {
    setLoading(true);
    try {
      const [hRes, dRes, pRes, meRes] = await Promise.allSettled([
        api.health(),
        api.defaults(),
        api.listProfiles(),
        api.me(),
      ]);

      if (hRes.status === "fulfilled") setHealth(hRes.value);
      if (dRes.status === "fulfilled") setDefaults(dRes.value);
      if (pRes.status === "fulfilled") setProfiles(pRes.value.users);

      const u = meRes.status === "fulfilled" ? meRes.value.user : null;
      setUser(u);

      if (u) {
        const tRes = await api.listTalks().catch(() => ({ talks: [] as Talk[] }));
        let list = tRes.talks;
        if (list.length === 0) {
          const created = await api.createTalk({
            title: "My presentation",
            target_duration_s: 420,
            pace_band: u.default_pace_band,
            fillers: u.default_fillers?.en || DEFAULT_DRAFT.fillers,
          });
          list = [created.talk];
        }
        setTalks(list);
        setActiveTalkId(list[0].id);
        setDraft((prev) => talkToDraft(list[0], prev));
      } else {
        setTalks([]);
        setActiveTalkId(null);
        setDraft((prev) => ({ ...prev, talkId: null }));
      }
    } finally {
      setLoading(false);
    }
  }, [setDraft]);

  useEffect(() => {
    try {
      const savedDraft = sessionStorage.getItem(DRAFT_STORAGE_KEY);
      if (savedDraft) setDraftState((prev) => ({ ...prev, ...JSON.parse(savedDraft) }));
      const savedReport = sessionStorage.getItem(REPORT_STORAGE_KEY);
      if (savedReport) setLastReportState(JSON.parse(savedReport));
    } catch {
      // ignore
    }
    void refreshAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const logout = useCallback(async () => {
    await api.logout();
    setUser(null);
    setTalks([]);
    setActiveTalkId(null);
    setDraft((prev) => ({ ...DEFAULT_DRAFT, micDeviceId: prev.micDeviceId }));
  }, [setDraft]);

  const activeTalk = talks.find((t) => t.id === activeTalkId) || null;

  return (
    <VoaceContext.Provider
      value={{
        loading,
        user,
        profiles,
        health,
        defaults,
        talks,
        activeTalk,
        draft,
        lastReport,
        refreshAll,
        refreshTalks,
        selectTalk,
        setDraft,
        setLastReport,
        setTeleprompterMode: (mode) => setDraft((p) => ({ ...p, teleprompterMode: mode })),
        setFeedbackLevel: (level) => setDraft((p) => ({ ...p, feedbackLevel: level })),
        logout,
      }}
    >
      {children}
    </VoaceContext.Provider>
  );
}

export function useVoace() {
  const ctx = useContext(VoaceContext);
  if (!ctx) throw new Error("useVoace must be used within VoaceProvider");
  return ctx;
}
