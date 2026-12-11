"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { usePathname, useSearchParams } from "next/navigation";

import {
  NAV_PROGRESS_FINISH_DELAY_MS,
  NAV_PROGRESS_INITIAL_PERCENT,
  NAV_PROGRESS_MAX_PERCENT,
  NAV_PROGRESS_MID_THRESHOLD_HIGH,
  NAV_PROGRESS_MID_THRESHOLD_LOW,
  NAV_PROGRESS_SAFETY_TIMEOUT_MS,
  NAV_PROGRESS_STEP_FAST,
  NAV_PROGRESS_STEP_MEDIUM,
  NAV_PROGRESS_STEP_SLOW,
  NAV_PROGRESS_TRICKLE_MS,
} from "@/lib/constants";

const NAVIGATION_START_EVENT = "faultline:navigation-start";

export function startNavigationProgress() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(NAVIGATION_START_EVENT));
  }
}

export function NavigationProgress() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [visible, setVisible] = useState(false);
  const [progress, setProgress] = useState(0);

  const trickleTimerRef = useRef<number | null>(null);
  const finishTimerRef = useRef<number | null>(null);
  const safetyTimerRef = useRef<number | null>(null);

  const clearTimers = useCallback(() => {
    if (trickleTimerRef.current !== null) {
      window.clearInterval(trickleTimerRef.current);
      trickleTimerRef.current = null;
    }
    if (finishTimerRef.current !== null) {
      window.clearTimeout(finishTimerRef.current);
      finishTimerRef.current = null;
    }
    if (safetyTimerRef.current !== null) {
      window.clearTimeout(safetyTimerRef.current);
      safetyTimerRef.current = null;
    }
  }, []);

  const complete = useCallback(() => {
    clearTimers();
    setProgress(100);
    finishTimerRef.current = window.setTimeout(() => {
      setVisible(false);
      setProgress(0);
    }, NAV_PROGRESS_FINISH_DELAY_MS);
  }, [clearTimers]);

  const start = useCallback(() => {
    clearTimers();
    setVisible(true);
    setProgress(NAV_PROGRESS_INITIAL_PERCENT);

    trickleTimerRef.current = window.setInterval(() => {
      setProgress((prev) => {
        if (prev >= NAV_PROGRESS_MAX_PERCENT) return prev;
        const step =
          prev < NAV_PROGRESS_MID_THRESHOLD_LOW
            ? NAV_PROGRESS_STEP_FAST
            : prev < NAV_PROGRESS_MID_THRESHOLD_HIGH
              ? NAV_PROGRESS_STEP_MEDIUM
              : NAV_PROGRESS_STEP_SLOW;
        return Math.min(NAV_PROGRESS_MAX_PERCENT, prev + step);
      });
    }, NAV_PROGRESS_TRICKLE_MS);

    safetyTimerRef.current = window.setTimeout(() => {
      complete();
    }, NAV_PROGRESS_SAFETY_TIMEOUT_MS);
  }, [clearTimers, complete]);

  useEffect(() => {
    complete();
    return clearTimers;
  }, [pathname, searchParams, complete, clearTimers]);

  useEffect(() => {
    const handleCustomStart = () => start();

    const handleLinkClick = (event: MouseEvent) => {
      if (
        event.defaultPrevented ||
        event.button !== 0 ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey
      ) {
        return;
      }

      const target = event.target as HTMLElement | null;
      const anchor = target?.closest("a[href]") as HTMLAnchorElement | null;
      if (!anchor) return;
      if (anchor.target && anchor.target !== "_self") return;
      if (anchor.hasAttribute("download")) return;

      const rawHref = anchor.getAttribute("href");
      if (!rawHref || rawHref.startsWith("#")) return;

      try {
        const nextUrl = new URL(anchor.href, window.location.href);
        if (nextUrl.origin !== window.location.origin) return;
        const current = `${window.location.pathname}${window.location.search}`;
        const next = `${nextUrl.pathname}${nextUrl.search}`;
        if (current === next) return;
        start();
      } catch {
        // Ignore malformed URLs
      }
    };

    window.addEventListener(NAVIGATION_START_EVENT, handleCustomStart);
    document.addEventListener("click", handleLinkClick, true);

    return () => {
      window.removeEventListener(NAVIGATION_START_EVENT, handleCustomStart);
      document.removeEventListener("click", handleLinkClick, true);
    };
  }, [start]);

  if (!visible) return null;

  return (
    <div
      aria-hidden="true"
      className="pointer-events-none fixed inset-x-0 top-0 z-[100] h-0.5 bg-transparent"
    >
      <div
        className="h-full bg-primary transition-[width] duration-150 ease-out shadow-[0_0_8px_hsl(var(--primary)/0.5)]"
        style={{ width: `${progress}%` }}
      />
    </div>
  );
}
