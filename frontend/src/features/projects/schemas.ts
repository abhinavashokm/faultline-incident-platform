import { z } from "zod";
import {
  DEFAULT_PROJECT_ENVIRONMENT,
  DEFAULT_PROJECT_PLATFORM,
  isReservedProjectSlug,
  PROJECT_EDIT_NAME_MAX_LENGTH,
  PROJECT_NAME_MAX_LENGTH,
  PROJECT_NAME_MIN_LENGTH,
  PROJECT_SLUG_MIN_LENGTH,
} from "./constants";

export const createProjectSchema = z.object({
  name: z
    .string()
    .min(
      PROJECT_NAME_MIN_LENGTH,
      `Project name must be at least ${PROJECT_NAME_MIN_LENGTH} characters`,
    )
    .max(
      PROJECT_NAME_MAX_LENGTH,
      `Project name must be under ${PROJECT_NAME_MAX_LENGTH} characters`,
    ),
  slug: z
    .string()
    .min(PROJECT_SLUG_MIN_LENGTH, `Slug must be at least ${PROJECT_SLUG_MIN_LENGTH} characters`)
    .regex(/^[a-z0-9-]+$/, "Slug must only contain lowercase letters, numbers, and hyphens")
    .refine((slug) => !isReservedProjectSlug(slug), {
      message: "This slug is reserved and cannot be used as a project identifier",
    }),
  description: z.string().optional(),
  environment: z.string().optional().default(DEFAULT_PROJECT_ENVIRONMENT),
  platform: z.string().optional().default(DEFAULT_PROJECT_PLATFORM),
});

export type CreateProjectFormData = z.infer<typeof createProjectSchema>;

export const editProjectSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Enter a project name")
    .max(PROJECT_EDIT_NAME_MAX_LENGTH, `Use ${PROJECT_EDIT_NAME_MAX_LENGTH} characters or fewer`),
  description: z.string(),
});

export type EditProjectFormData = z.infer<typeof editProjectSchema>;
