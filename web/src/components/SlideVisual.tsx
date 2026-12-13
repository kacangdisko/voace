"use client";

import type { SlideItem } from "@/lib/types";

interface SlideVisualProps {
  slide: SlideItem;
  compact?: boolean;
  fill?: boolean;
  className?: string;
}

export function SlideVisual({ slide, compact = false, fill = false, className = "" }: SlideVisualProps) {
  if (slide.image_path) {
    if (fill) {
      return (
        <div className={`relative flex h-full w-full items-center justify-center ${className}`}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={slide.image_path}
            alt={`Slide ${slide.slide_index}: ${slide.title}`}
            className="max-h-full max-w-full rounded-xl border border-[var(--border-default)] bg-white object-contain shadow-xs"
          />
        </div>
      );
    }
    return (
      <div
        className={`relative aspect-[16/9] w-full overflow-hidden rounded-xl border border-[var(--border-default)] bg-white ${className}`}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={slide.image_path}
          alt={`Slide ${slide.slide_index}: ${slide.title}`}
          className="h-full w-full object-contain bg-white"
        />
      </div>
    );
  }

  const lines = slide.extracted_text
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);
  const isCover = slide.slide_index === 1;

  if (compact) {
    return (
      <div
        className={`relative flex aspect-[16/9] w-full flex-col justify-between overflow-hidden rounded-lg border border-[var(--border-default)] p-2.5 ${
          isCover
            ? "bg-gradient-to-br from-[#162344] to-[#2c3a6e] text-white"
            : "bg-white text-[var(--text-primary)]"
        } ${className}`}
      >
        <div className="line-clamp-2 text-[9px] font-semibold leading-tight">{slide.title}</div>
        {!isCover && lines.length > 0 && (
          <div className="space-y-0.5">
            {lines.slice(0, 3).map((ln, idx) => (
              <p key={idx} className="truncate text-[7px] text-[var(--text-secondary)]">
                {ln}
              </p>
            ))}
          </div>
        )}
        <div
          className={`text-right text-[7px] ${isCover ? "text-white/60" : "text-[var(--text-tertiary)]"}`}
        >
          {slide.slide_index}
        </div>
      </div>
    );
  }

  return (
    <div
      className={`relative flex aspect-[16/9] ${fill ? "max-h-full max-w-full" : "w-full"} flex-col justify-between overflow-hidden rounded-2xl border border-[var(--border-default)] p-8 sm:p-10 ${
        isCover
          ? "bg-gradient-to-br from-[#14203e] via-[#1c2d58] to-[#2a3b70] text-white"
          : "bg-white text-[var(--text-primary)]"
      } ${className}`}
    >
      <div>
        <p
          className={`text-[12px] font-semibold uppercase tracking-[0.08em] ${
            isCover ? "text-sky-200" : "text-[var(--brand-primary)]"
          }`}
        >
          Slide {slide.slide_index}
        </p>
        <h2
          className={`mt-2 font-semibold leading-tight ${
            isCover ? "text-2xl sm:text-4xl" : "text-xl sm:text-3xl"
          }`}
        >
          {slide.title}
        </h2>
        {lines.length > 0 && (
          <ul className="mt-6 space-y-3">
            {lines.slice(0, 6).map((ln, idx) => (
              <li
                key={idx}
                className={`flex items-start gap-3 text-[15px] leading-relaxed sm:text-[17px] ${
                  isCover ? "text-white/85" : "text-[var(--text-secondary)]"
                }`}
              >
                <span
                  className={`mt-2 h-1.5 w-1.5 shrink-0 rounded-full ${
                    isCover ? "bg-sky-300" : "bg-[var(--brand-primary)]"
                  }`}
                />
                <span>{ln}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div
        className={`flex items-center justify-between border-t pt-3 text-[12px] ${
          isCover
            ? "border-white/15 text-white/65"
            : "border-[var(--border-default)] text-[var(--text-tertiary)]"
        }`}
      >
        <span>Text preview (upload .pdf or install LibreOffice for exact .pptx graphics)</span>
        <span>Slide {slide.slide_index}</span>
      </div>
    </div>
  );
}
