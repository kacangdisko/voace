"use client";

import { useEffect, useRef, useState } from "react";
import { Mic, MicOff } from "lucide-react";

interface MicCheckBarProps {
  selectedDeviceId: string;
  onSelectDevice: (deviceId: string) => void;
  onStart: () => void;
  disabled?: boolean;
}

const BAR_COUNT = 34;

export function MicCheckBar({ selectedDeviceId, onSelectDevice, onStart, disabled }: MicCheckBarProps) {
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [activeLabel, setActiveLabel] = useState("Default Microphone");
  const [status, setStatus] = useState<"ready" | "error">("ready");
  const [errMsg, setErrMsg] = useState("");
  const [pickerOpen, setPickerOpen] = useState(false);
  const [bars, setBars] = useState<number[]>(() => Array(BAR_COUNT).fill(0.14));

  const streamRef = useRef<MediaStream | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function initMic() {
      setStatus("ready");
      setErrMsg("");
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            deviceId: selectedDeviceId ? { exact: selectedDeviceId } : undefined,
            channelCount: 1,
            echoCancellation: false,
            noiseSuppression: false,
            autoGainControl: false,
          },
        });
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;

        const track = stream.getAudioTracks()[0];
        if (track?.label) setActiveLabel(track.label);

        const all = await navigator.mediaDevices.enumerateDevices();
        if (!cancelled) {
          setDevices(all.filter((d) => d.kind === "audioinput"));
        }

        const ctx = new AudioContext();
        ctxRef.current = ctx;
        const src = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 256;
        src.connect(analyser);

        const buf = new Float32Array(analyser.fftSize);

        const tick = () => {
          if (cancelled) return;
          analyser.getFloatTimeDomainData(buf);
          let sum = 0;
          for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
          const rms = Math.sqrt(sum / buf.length);

          const normLevel = Math.min(1, Math.max(0.1, rms * 14));
          setBars((prev) => [...prev.slice(1), normLevel]);
          rafRef.current = requestAnimationFrame(tick);
        };
        rafRef.current = requestAnimationFrame(tick);
      } catch (e) {
        if (!cancelled) {
          setStatus("error");
          setErrMsg(e instanceof Error ? e.message : "Microphone permission denied");
        }
      }
    }

    void initMic();

    return () => {
      cancelled = true;
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      streamRef.current?.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
      void ctxRef.current?.close();
      ctxRef.current = null;
    };
  }, [selectedDeviceId]);

  return (
    <div className="mt-8 border-t border-[var(--border-default)] pt-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        {/* Left: Mic badge + waveform + Change mic */}
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-3">
            <div
              className={`flex h-11 w-11 items-center justify-center rounded-full ${
                status === "error"
                  ? "bg-[var(--status-alert-soft)] text-[var(--status-alert-text)]"
                  : "bg-[var(--brand-accent-soft)] text-[var(--brand-primary)]"
              }`}
            >
              {status === "error" ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
            </div>
            <div>
              <p className="max-w-[240px] truncate text-[14px] font-semibold text-[var(--text-primary)]">
                {activeLabel}
              </p>
              {status === "error" && (
                <p className="text-[12px] font-medium text-[var(--status-alert-text)]">
                  Mic unavailable: {errMsg}
                </p>
              )}
            </div>
          </div>

          {/* Live bar waveform matching Figma */}
          <div className="hidden h-9 items-center gap-[3px] sm:flex" aria-hidden="true">
            {bars.map((val, idx) => {
              const h = Math.round(6 + val * 28);
              const opacity = 0.25 + (idx / BAR_COUNT) * 0.75;
              return (
                <span
                  key={idx}
                  className="w-[3px] rounded-full bg-[#7777c6] transition-[height] duration-75"
                  style={{ height: `${h}px`, opacity }}
                />
              );
            })}
          </div>

          {/* Change mic selector */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setPickerOpen((o) => !o)}
              className="rounded-full px-3 py-1.5 text-[13px] font-semibold text-[var(--text-primary)] transition-colors hover:bg-[var(--surface-subtle)]"
            >
              Change mic
            </button>
            {pickerOpen && (
              <div className="card-elevated absolute bottom-11 left-0 z-20 w-72 rounded-2xl border border-[var(--border-default)] bg-white p-2">
                <p className="px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-tertiary)]">
                  Audio input devices
                </p>
                {devices.length === 0 ? (
                  <p className="px-3 py-2 text-[13px] text-[var(--text-secondary)]">No microphones detected</p>
                ) : (
                  devices.map((d, i) => (
                    <button
                      key={d.deviceId || i}
                      type="button"
                      onClick={() => {
                        onSelectDevice(d.deviceId);
                        setPickerOpen(false);
                      }}
                      className={`block w-full truncate rounded-xl px-3 py-2 text-left text-[13px] font-medium transition-colors ${
                        selectedDeviceId === d.deviceId
                          ? "bg-[var(--brand-accent-soft)] text-[var(--brand-primary)]"
                          : "text-[var(--text-primary)] hover:bg-[var(--surface-subtle)]"
                      }`}
                    >
                      {d.label || `Microphone ${i + 1}`}
                    </button>
                  ))
                )}
              </div>
            )}
          </div>
        </div>

        {/* Right: Enter hint + Start rehearsal pill button */}
        <div className="flex items-center gap-4">
          <span className="hidden items-center gap-1.5 text-[13px] text-[var(--text-tertiary)] md:inline-flex">
            Press
            <kbd className="rounded-md border border-[var(--border-default)] bg-[var(--surface-subtle)] px-2 py-0.5 font-sans text-[12px] font-medium text-[var(--text-secondary)]">
              Enter
            </kbd>
            to start
          </span>
          <button
            type="button"
            disabled={disabled || status === "error"}
            onClick={onStart}
            className="flex h-[52px] items-center gap-2.5 rounded-full bg-[var(--brand-primary)] px-7 text-[16px] font-semibold text-white transition-all hover:bg-[var(--brand-primary-hover)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Mic className="h-5 w-5" />
            <span>Start rehearsal</span>
          </button>
        </div>
      </div>
    </div>
  );
}
