"use client";

import { forwardRef, useState, type ComponentProps } from "react";
import { Controller, useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff, Info } from "lucide-react";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { NotificationChannel } from "../types";
import type { UpdateWebhookChannelPayload } from "../api/alertRulesApi";
import { ALERT_RULE_NAME_MAX_LENGTH, RESERVED_WEBHOOK_HEADERS_REGEX } from "../constants";

const reservedHeaders = RESERVED_WEBHOOK_HEADERS_REGEX;

const webhookSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Channel name is required.")
    .max(ALERT_RULE_NAME_MAX_LENGTH, `Use ${ALERT_RULE_NAME_MAX_LENGTH} characters or fewer.`),
  url: z
    .string()
    .trim()
    .min(1, "Webhook URL is required.")
    .url("Enter a valid URL.")
    .pipe(
      z.string().refine((value) => {
        const url = new URL(value);
        return url.protocol === "https:" && !url.username && !url.password && !value.includes("#");
      }, "Use an HTTPS URL without embedded credentials or a fragment."),
    ),
  enabled: z.boolean(),
  auth: z.discriminatedUnion("type", [
    z.object({ type: z.literal("none") }),
    z.object({ type: z.literal("keep") }),
    z.object({
      type: z.literal("bearer"),
      value: z
        .string()
        .refine(
          (value) => value.trim().length > 0 && /^[ -~]+$/.test(value),
          "Enter a token using printable ASCII characters.",
        ),
    }),
    z.object({
      type: z.literal("header"),
      name: z
        .string()
        .min(1, "Header name is required.")
        .regex(/^[A-Za-z0-9-]+$/, "Use only letters, digits, and hyphens.")
        .refine((value) => !reservedHeaders.test(value), "This header name is reserved."),
      value: z
        .string()
        .refine(
          (value) => value.trim().length > 0 && /^[ -~]+$/.test(value),
          "Enter a header value using printable ASCII characters.",
        ),
    }),
  ]),
});

type WebhookFormData = z.infer<typeof webhookSchema>;

const authOptions: { value: WebhookFormData["auth"]["type"]; label: string }[] = [
  { value: "keep", label: "Keep saved authentication" },
  { value: "none", label: "None" },
  { value: "bearer", label: "Bearer token" },
  { value: "header", label: "Custom header" },
];

const SecretInput = forwardRef<HTMLInputElement, ComponentProps<typeof Input>>(function SecretInput(
  { id, disabled, ...props },
  ref,
) {
  const [visible, setVisible] = useState(false);
  return (
    <div className="relative">
      <Input
        {...props}
        ref={ref}
        id={id}
        disabled={disabled}
        type={visible ? "text" : "password"}
        autoComplete="off"
        spellCheck={false}
        className="pr-10"
      />
      <Button
        type="button"
        variant="ghost"
        size="icon"
        disabled={disabled}
        aria-label={visible ? "Hide value" : "Show value"}
        aria-controls={id}
        className="absolute right-0 top-0 h-9 w-9"
        onClick={() => setVisible(!visible)}
      >
        {visible ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
      </Button>
    </div>
  );
});

function FieldError({ id, message }: { id: string; message?: string }) {
  return message ? (
    <p id={id} role="alert" className="text-xs text-error">
      {message}
    </p>
  ) : null;
}

type WebhookChannelFormProps = {
  formId: string;
  channelName: string;
  onChannelNameChange: (name: string) => void;
  editingChannel?: NotificationChannel;
  onSave: (payload: UpdateWebhookChannelPayload) => Promise<void>;
};

export function WebhookChannelForm({
  formId,
  channelName,
  onChannelNameChange,
  onSave,
  editingChannel,
}: WebhookChannelFormProps) {
  const {
    control,
    register,
    watch,
    resetField,
    setError,
    clearErrors,
    handleSubmit,
    getFieldState,
    formState,
  } = useForm<WebhookFormData>({
    resolver: zodResolver(webhookSchema),
    mode: "onBlur",
    defaultValues: {
      name: channelName,
      url: editingChannel?.destination ?? "",
      auth: { type: editingChannel ? "keep" : "none" },
      enabled: editingChannel?.enabled ?? true,
    },
  });
  const { errors, isSubmitting } = formState;
  const authType = watch("auth.type");
  const destinationChanged = !!editingChannel && watch("url").trim() !== editingChannel.destination;
  const authChoiceError = getFieldState("auth.type", formState).error;
  const headerNameError = getFieldState("auth.name", formState).error;
  const authValueError = getFieldState("auth.value", formState).error;

  return (
    <form
      id={formId}
      noValidate
      onSubmit={handleSubmit(async ({ name, url, enabled, auth }) => {
        if (editingChannel && url !== editingChannel.destination && auth.type === "keep") {
          setError(
            "auth.type",
            { message: "Choose None, Bearer token, or Custom header for the new URL." },
            { shouldFocus: true },
          );
          return;
        }
        await onSave({
          name,
          channel_type: "webhook",
          destination: url,
          enabled,
          ...(auth.type === "keep" ? {} : { auth: auth.type === "none" ? null : auth }),
        });
      })}
    >
      <fieldset disabled={isSubmitting} className="min-w-0 space-y-4">
        <Field
          label="Channel Name"
          htmlFor="webhook-name"
          error={errors.name?.message}
          errorId="webhook-name-error"
        >
          <Input
            id="webhook-name"
            placeholder="e.g. Platform SRE Leads"
            required
            aria-invalid={!!errors.name}
            aria-describedby={errors.name ? "webhook-name-error" : undefined}
            {...register("name", { onChange: (event) => onChannelNameChange(event.target.value) })}
          />
        </Field>

        <Field
          label="Webhook URL"
          htmlFor="webhook-url"
          description="Faultline sends a signed POST request to this URL."
          descriptionId="webhook-url-help"
          alwaysShowDescription
          error={errors.url?.message}
          errorId="webhook-url-error"
        >
          <Input
            id="webhook-url"
            type="url"
            placeholder="https://example.com/webhook"
            required
            aria-invalid={!!errors.url}
            aria-describedby={
              errors.url ? "webhook-url-help webhook-url-error" : "webhook-url-help"
            }
            {...register("url", { onChange: () => clearErrors("auth.type") })}
          />
        </Field>

        <fieldset
          className="space-y-2"
          aria-describedby={authChoiceError ? "webhook-auth-error" : undefined}
        >
          <legend className="text-sm font-medium">Authentication</legend>
          {destinationChanged && (
            <p className="text-xs text-muted-foreground">Choose authentication for the new URL.</p>
          )}
          <Controller
            control={control}
            name="auth.type"
            render={({ field }) => (
              <div
                className="flex flex-wrap gap-2"
                role="radiogroup"
                aria-invalid={!!authChoiceError}
              >
                {authOptions
                  .filter(
                    ({ value }) => value !== "keep" || (editingChannel && !destinationChanged),
                  )
                  .map(({ value, label }) => (
                    <label
                      key={value}
                      className="flex cursor-pointer items-center gap-2 rounded-md border border-border px-3 py-2 text-body-sm"
                    >
                      <input
                        type="radio"
                        className="accent-primary"
                        name={field.name}
                        value={value}
                        checked={field.value === value}
                        ref={value === "none" ? field.ref : undefined}
                        onBlur={field.onBlur}
                        onChange={() => {
                          resetField("auth.name", { defaultValue: "" });
                          resetField("auth.value", { defaultValue: "" });
                          field.onChange(value);
                          clearErrors("auth.type");
                        }}
                      />
                      {label}
                    </label>
                  ))}
              </div>
            )}
          />
          <FieldError id="webhook-auth-error" message={authChoiceError?.message} />
        </fieldset>

        {authType === "header" && (
          <Field
            label="Header name"
            htmlFor="webhook-header-name"
            error={headerNameError?.message}
            errorId="webhook-header-name-error"
          >
            <Input
              id="webhook-header-name"
              required
              aria-invalid={!!headerNameError}
              aria-describedby={headerNameError ? "webhook-header-name-error" : undefined}
              {...register("auth.name")}
            />
          </Field>
        )}
        {(authType === "bearer" || authType === "header") && (
          <Field
            key={authType}
            label={authType === "bearer" ? "Token" : "Header value"}
            htmlFor="webhook-auth-value"
            error={authValueError?.message}
            errorId="webhook-auth-value-error"
          >
            <SecretInput
              id="webhook-auth-value"
              required
              disabled={isSubmitting}
              aria-invalid={!!authValueError}
              aria-describedby={authValueError ? "webhook-auth-value-error" : undefined}
              {...register("auth.value")}
            />
          </Field>
        )}

        <Label className="flex w-fit cursor-pointer items-center gap-2.5">
          <span className="relative inline-flex">
            <input
              type="checkbox"
              role="switch"
              className="peer sr-only"
              {...register("enabled")}
            />
            <span
              aria-hidden="true"
              className="h-5 w-9 rounded-full bg-muted-foreground/50 transition-colors peer-checked:bg-primary peer-focus-visible:ring-2 peer-focus-visible:ring-primary peer-disabled:opacity-50"
            />
            <span
              aria-hidden="true"
              className="absolute left-0.5 top-0.5 h-4 w-4 rounded-full bg-white transition-transform peer-checked:translate-x-4"
            />
          </span>
          Enabled
        </Label>

        <div className="p-3 rounded-lg bg-muted/50 border border-border flex items-start gap-2.5">
          <Info className="h-4 w-4 text-primary flex-shrink-0 mt-0.5" />
          <p className="text-xs text-muted-foreground">
            {editingChannel
              ? "Choose an authentication option if you change the webhook URL. The signing secret is retained."
              : "Requests are signed with HMAC-SHA256. A signing secret is generated after you save and shown only once."}
          </p>
        </div>
      </fieldset>
    </form>
  );
}
