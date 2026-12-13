import type {
  DefaultsInfo,
  HealthInfo,
  ProfileSummary,
  ProgressData,
  ReportData,
  RunRow,
  Talk,
  User,
} from "./types";

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: "include",
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") detail = data.detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export function getWsUrl(): string {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  // In Next.js dev mode (:3000), connect WebSocket directly to local FastAPI (:8000)
  if (window.location.port === "3000") {
    return `${proto}://${window.location.hostname}:8000/ws`;
  }
  return `${proto}://${window.location.host}/ws`;
}

export const api = {
  health: () => req<HealthInfo>("/api/health"),
  defaults: () => req<DefaultsInfo>("/api/defaults"),

  listProfiles: () => req<{ users: ProfileSummary[] }>("/api/auth/users"),
  me: () => req<{ user: User | null }>("/api/auth/me"),
  register: (name: string) =>
    req<{ user: User }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  switchProfile: (user_id: number) =>
    req<{ user: User }>("/api/auth/switch", {
      method: "POST",
      body: JSON.stringify({ user_id }),
    }),
  deleteProfile: (user_id: number) =>
    req<{ ok: boolean }>(`/api/auth/users/${user_id}`, { method: "DELETE" }),
  logout: () => req<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  updateMe: (body: Partial<Pick<User, "name" | "default_fillers" | "default_pace_band">>) =>
    req<{ user: User }>("/api/auth/me", {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  listTalks: () => req<{ talks: Talk[] }>("/api/talks"),
  createTalk: (body: {
    title?: string;
    lang?: string;
    target_duration_s?: number;
    pace_band?: [number, number];
    script_text?: string;
    hotwords?: string[];
    fillers?: string[];
  }) => req<{ talk: Talk }>("/api/talks", { method: "POST", body: JSON.stringify(body) }),
  getTalk: (id: number) => req<{ talk: Talk }>(`/api/talks/${id}`),
  updateTalk: (
    id: number,
    body: Partial<{
      title: string;
      lang: string;
      target_duration_s: number;
      pace_band: [number, number];
      script_text: string;
      hotwords: string[];
      fillers: string[];
      slides: { slide_index: number; planned_duration_s?: number; speaker_notes?: string }[];
    }>
  ) => req<{ talk: Talk }>(`/api/talks/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteTalk: (id: number) => req<{ ok: boolean }>(`/api/talks/${id}`, { method: "DELETE" }),
  uploadSlides: (talkId: number, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ talk: Talk }>(`/api/talks/${talkId}/slides`, { method: "POST", body: fd });
  },
  clearSlides: (talkId: number) =>
    req<{ talk: Talk }>(`/api/talks/${talkId}/slides`, { method: "DELETE" }),

  listRuns: (talkId?: number) =>
    req<{ runs: RunRow[] }>(talkId ? `/api/runs?talk_id=${talkId}` : "/api/runs"),
  getRun: (runId: number) => req<{ report: ReportData }>(`/api/runs/${runId}`),
  deleteRun: (runId: number) => req<{ ok: boolean }>(`/api/runs/${runId}`, { method: "DELETE" }),
  talkProgress: (talkId: number) => req<ProgressData>(`/api/talks/${talkId}/progress`),
};

export function fmtClock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}:${String(rem).padStart(2, "0")}`;
}

export function fmtClockPad(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

export function fmtDateShort(iso: string): string {
  try {
    const d = new Date(iso);
    return d.toLocaleString("en-GB", {
      weekday: "short",
      day: "numeric",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function fmtBytes(bytes: number | null | undefined): string {
  if (!bytes) return "";
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
