import { z } from "zod";

import {
  FULL_NAME_MAX_LENGTH,
  FULL_NAME_MIN_LENGTH,
  OTP_CODE_LENGTH,
  PASSWORD_MIN_LENGTH,
} from "./constants";

export const loginSchema = z.object({
  email: z
    .string()
    .min(1, "Work email is required")
    .email("Please enter a valid work email address"),
  password: z.string().min(1, "Password is required"),
  remember: z.boolean().default(false).optional(),
});

export type LoginFormData = z.infer<typeof loginSchema>;

export const signupSchema = z
  .object({
    name: z
      .string()
      .min(FULL_NAME_MIN_LENGTH, `Full name must be at least ${FULL_NAME_MIN_LENGTH} characters`)
      .max(FULL_NAME_MAX_LENGTH, "Name is too long"),
    email: z
      .string()
      .min(1, "Work email is required")
      .email("Please enter a valid work email address"),
    password: z
      .string()
      .min(PASSWORD_MIN_LENGTH, `Password must be at least ${PASSWORD_MIN_LENGTH} characters`)
      .regex(/[A-Z]/, "Include at least one uppercase letter")
      .regex(/[0-9]/, "Include at least one number"),
    confirmPassword: z.string().min(1, "Please confirm your password"),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: "Passwords do not match",
    path: ["confirmPassword"],
  });

export type SignupFormData = z.infer<typeof signupSchema>;

export const verifyOtpSchema = z.object({
  code: z
    .string()
    .length(OTP_CODE_LENGTH, `Passcode must be exactly ${OTP_CODE_LENGTH} digits`)
    .regex(/^\d+$/, "Passcode must contain numbers only"),
});

export type VerifyOtpFormData = z.infer<typeof verifyOtpSchema>;
