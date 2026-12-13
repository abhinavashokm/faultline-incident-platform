"use client";

import * as React from "react";
import { Check, ChevronDown, Mail, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { NotificationChannel } from "../types";

interface NotificationChannelSelectProps {
  channels: NotificationChannel[];
  value: string[];
  onChange: (value: string[]) => void;
  disabled?: boolean;
  hasError?: boolean;
}

export function NotificationChannelSelect({
  channels,
  value = [],
  onChange,
  disabled = false,
  hasError = false,
}: NotificationChannelSelectProps) {
  const [isOpen, setIsOpen] = React.useState(false);
  const containerRef = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    }

    if (isOpen) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [isOpen]);

  const toggleChannel = (channelId: string) => {
    if (disabled) return;
    if (value.includes(channelId)) {
      onChange(value.filter((id) => id !== channelId));
    } else {
      onChange([...value, channelId]);
    }
  };

  const removeChannel = (e: React.MouseEvent, channelId: string) => {
    e.stopPropagation();
    if (disabled) return;
    onChange(value.filter((id) => id !== channelId));
  };

  const selectedChannels = channels.filter((c) => value.includes(c.id));

  return (
    <div className="relative w-full" ref={containerRef}>
      <div
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-haspopup="listbox"
        aria-expanded={isOpen}
        onClick={() => !disabled && setIsOpen((prev) => !prev)}
        onKeyDown={(e) => {
          if (disabled) return;
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            setIsOpen((prev) => !prev);
          }
        }}
        className={cn(
          "flex min-h-9 w-full cursor-pointer items-center justify-between rounded-md border bg-card px-3 py-1 text-body-sm shadow-level-1 transition-colors",
          hasError
            ? "border-error focus:outline-none focus:ring-2 focus:ring-error/20"
            : "border-border hover:border-border-hover focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary-subdued",
          disabled && "cursor-not-allowed bg-muted opacity-50",
          isOpen && "border-primary ring-2 ring-primary-subdued",
        )}
      >
        <div className="flex flex-1 flex-wrap items-center gap-1.5 pr-2">
          {selectedChannels.length === 0 ? (
            <span className="select-none text-body-sm text-text-muted">Select channels</span>
          ) : (
            selectedChannels.map((channel) => (
              <span
                key={channel.id}
                className="inline-flex h-6 items-center gap-1.5 rounded-md border border-border bg-muted px-2 text-xs font-medium text-text-primary"
              >
                <Mail className="h-3 w-3 shrink-0 text-primary" />
                <span className="max-w-[160px] truncate">{channel.name}</span>
                <button
                  type="button"
                  onClick={(e) => removeChannel(e, channel.id)}
                  disabled={disabled}
                  className="rounded-sm p-0.5 text-text-secondary transition-colors hover:bg-canvas hover:text-text-primary"
                >
                  <X className="h-3 w-3" />
                  <span className="sr-only">Remove {channel.name}</span>
                </button>
              </span>
            ))
          )}
        </div>
        <ChevronDown
          className={cn(
            "h-4 w-4 shrink-0 text-text-secondary transition-transform duration-200",
            isOpen && "rotate-180",
          )}
        />
      </div>

      {isOpen && (
        <div
          role="listbox"
          aria-multiselectable="true"
          className="absolute z-50 mt-1 max-h-60 w-full overflow-auto rounded-lg border border-border bg-card p-1 shadow-level-3 animate-in fade-in-50 zoom-in-95"
        >
          {channels.length === 0 ? (
            <div className="py-3 px-4 text-center text-body-sm text-text-muted">
              No enabled notification channels available
            </div>
          ) : (
            channels.map((channel) => {
              const isSelected = value.includes(channel.id);
              return (
                <div
                  key={channel.id}
                  role="option"
                  aria-selected={isSelected}
                  onClick={() => toggleChannel(channel.id)}
                  className={cn(
                    "flex items-center justify-between rounded-md px-3 py-2 text-body-sm cursor-pointer transition-colors select-none",
                    isSelected
                      ? "bg-primary/10 text-primary font-medium"
                      : "text-text-primary hover:bg-canvas",
                  )}
                >
                  <div className="flex items-center gap-2.5 min-w-0 pr-2">
                    <div
                      className={cn(
                        "flex h-4 w-4 shrink-0 items-center justify-center rounded border transition-colors",
                        isSelected
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-border bg-card",
                      )}
                    >
                      {isSelected && <Check className="h-3 w-3 stroke-[3]" />}
                    </div>
                    <div className="flex min-w-0 flex-col">
                      <span className="truncate font-medium text-text-primary">{channel.name}</span>
                      <span className="truncate text-[11px] text-text-secondary">
                        {channel.destination}
                      </span>
                    </div>
                  </div>
                  <span className="shrink-0 rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] uppercase text-text-muted">
                    {channel.channelType || channel.channel_type || "email"}
                  </span>
                </div>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}
