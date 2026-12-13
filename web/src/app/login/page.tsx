"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Trash2, UserPlus, Users } from "lucide-react";
import { api } from "@/lib/api";
import { useVoace } from "@/lib/store";
import type { ProfileSummary } from "@/lib/types";

export default function LoginPage() {
  const router = useRouter();
  const { profiles, user, refreshAll } = useVoace();
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api.register(name);
      await refreshAll();
      router.push("/setup");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create profile");
    } finally {
      setBusy(false);
    }
  }

  async function handleSelect(profile: ProfileSummary) {
    setError(null);
    setBusy(true);
    try {
      await api.switchProfile(profile.id);
      await refreshAll();
      router.push("/setup");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not switch profile");
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(e: React.MouseEvent, profile: ProfileSummary) {
    e.stopPropagation();
    setError(null);
    setBusy(true);
    try {
      await api.deleteProfile(profile.id);
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete profile");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-[1000px] px-6 py-12 lg:px-10">
      <div className="mb-8">
        <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-[var(--text-tertiary)]">
          Local profiles saved on this device
        </p>
        <h1 className="mt-1 text-[34px] font-bold tracking-tight text-[var(--text-primary)]">
          Who is practicing today?
        </h1>
        <p className="mt-1.5 text-[15px] text-[var(--text-secondary)]">
          Pick your name below or create a new profile to keep each person&apos;s talks, slides, and history separate.
        </p>
      </div>

      <div className="grid gap-8 lg:grid-cols-12">
        {/* Saved local profiles */}
        <section className="lg:col-span-6">
          <div className="rounded-2xl border border-[var(--border-default)] bg-[var(--surface-subtle)] p-6">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-[16px] font-semibold text-[var(--text-primary)]">
                <Users className="h-5 w-5 text-[var(--brand-primary)]" />
                <span>Saved profiles</span>
              </div>
              <span className="rounded-full bg-white px-2.5 py-0.5 text-[12px] font-medium text-[var(--text-secondary)]">
                {profiles.length} total
              </span>
            </div>

            {profiles.length === 0 ? (
              <p className="mt-5 rounded-xl border border-dashed border-[var(--border-default)] bg-white p-5 text-[14px] text-[var(--text-secondary)]">
                No profiles saved yet. Type your name on the right to get started.
              </p>
            ) : (
              <div className="mt-4 space-y-2.5">
                {profiles.map((p) => {
                  const isCurrent = user?.id === p.id;
                  return (
                    <div
                      key={p.id}
                      onClick={() => !busy && void handleSelect(p)}
                      role="button"
                      tabIndex={0}
                      onKeyDown={(e) => {
                        if ((e.key === "Enter" || e.key === " ") && !busy) {
                          e.preventDefault();
                          void handleSelect(p);
                        }
                      }}
                      className={`flex w-full cursor-pointer items-center justify-between rounded-xl border bg-white px-4 py-3 text-left transition-all ${
                        isCurrent
                          ? "border-[var(--brand-primary)] bg-[var(--brand-accent-soft)]"
                          : "border-[var(--border-default)] hover:border-[var(--brand-primary)]"
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <span className="flex h-10 w-10 items-center justify-center rounded-full bg-[var(--brand-primary)] text-[14px] font-semibold text-white">
                          {p.name.slice(0, 1).toUpperCase()}
                        </span>
                        <div className="flex items-center gap-2">
                          <span className="text-[15px] font-semibold text-[var(--text-primary)]">{p.name}</span>
                          {isCurrent && (
                            <span className="rounded-full bg-[var(--status-good-soft)] px-2 py-0.5 text-[11px] font-semibold text-[var(--status-good-text)]">
                              Active
                            </span>
                          )}
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          disabled={busy}
                          title={`Delete ${p.name}`}
                          onClick={(e) => void handleDelete(e, p)}
                          className="rounded-full p-1.5 text-[var(--text-tertiary)] hover:bg-[var(--status-alert-soft)] hover:text-[var(--status-alert-text)]"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                        <ArrowRight className="h-4 w-4 text-[var(--text-secondary)]" />
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            <div className="mt-6 border-t border-[var(--border-default)] pt-4">
              <button
                type="button"
                onClick={() => router.push("/setup")}
                className="flex w-full items-center justify-center gap-2 rounded-full border border-[var(--border-default)] bg-white py-2.5 text-[14px] font-semibold text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-sunken)]"
              >
                Continue as guest (history not saved)
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        </section>

        {/* Create new profile card (Name only) */}
        <section className="lg:col-span-6">
          <div className="card-elevated rounded-2xl border border-[var(--border-default)] bg-white p-6">
            <h2 className="text-[18px] font-bold text-[var(--text-primary)]">Create a new profile</h2>
            <p className="mt-1 text-[13px] text-[var(--text-secondary)]">
              Everything stays right here on this computer. No email or password needed.
            </p>

            <form onSubmit={handleCreate} className="mt-6 space-y-4">
              <div>
                <label htmlFor="profile-name" className="block text-[13px] font-semibold text-[var(--text-primary)]">
                  Your name
                </label>
                <input
                  id="profile-name"
                  type="text"
                  required
                  autoFocus
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Jack or Participant 1"
                  className="mt-1.5 w-full rounded-xl border border-[var(--border-default)] px-3.5 py-3 text-[15px] focus:border-[var(--brand-primary)] focus:outline-none"
                />
              </div>

              {error && (
                <p className="rounded-xl bg-[var(--status-alert-soft)] px-3.5 py-2.5 text-[13px] font-medium text-[var(--status-alert-text)]">
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={busy}
                className="flex h-[48px] w-full items-center justify-center gap-2 rounded-full bg-[var(--brand-primary)] text-[15px] font-semibold text-white transition-opacity hover:opacity-95 disabled:opacity-60"
              >
                <UserPlus className="h-4 w-4" />
                <span>{busy ? "Creating..." : "Create profile and start"}</span>
              </button>
            </form>
          </div>
        </section>
      </div>
    </div>
  );
}
