import * as React from "react";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

export interface FieldProps {
  label: React.ReactNode;
  htmlFor?: string;
  required?: boolean;
  optional?: boolean;
  hint?: React.ReactNode;
  description?: React.ReactNode;
  error?: string;
  errorId?: string;
  descriptionId?: string;
  alwaysShowDescription?: boolean;
  className?: string;
  children: React.ReactNode;
}

export function Field({
  label,
  htmlFor,
  required,
  optional,
  hint,
  description,
  error,
  errorId,
  descriptionId,
  alwaysShowDescription = false,
  className,
  children,
}: FieldProps) {
  const showDescription = Boolean(description) && (!error || alwaysShowDescription);

  return (
    <div className={cn("space-y-1.5 text-left", className)}>
      <div className="flex items-center justify-between gap-2">
        <Label htmlFor={htmlFor} className="text-label-md font-medium text-text-primary">
          {label}
          {required && (
            <span className="ml-0.5 text-error" aria-hidden="true">
              *
            </span>
          )}
          {optional && (
            <span className="ml-1 text-xs font-normal text-text-muted">(Optional)</span>
          )}
        </Label>
        {hint && <span className="text-[11px] text-text-muted">{hint}</span>}
      </div>

      {children}

      {showDescription && (
        <p id={descriptionId} className="text-xs text-text-muted">
          {description}
        </p>
      )}
      {error && (
        <p id={errorId} role="alert" className="text-xs text-error">
          {error}
        </p>
      )}
    </div>
  );
}
