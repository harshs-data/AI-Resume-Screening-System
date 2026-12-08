import { z } from "zod";

export const createFeedbackSchema = z.object({
  resultId: z.coerce.number().int().positive().optional(),
  jobTitle: z
    .string({ required_error: "Job title is required" })
    .trim()
    .min(1, "Job title is required")
    .max(500, "Job title must be at most 500 characters"),
  rating: z.coerce
    .number({ required_error: "Rating is required" })
    .int()
    .min(1, "Rating must be between 1 and 5")
    .max(5, "Rating must be between 1 and 5"),
  comment: z
    .string()
    .trim()
    .max(2000, "Comment must be at most 2000 characters")
    .default(""),
});

export const positiveIntParamSchema = z.coerce.number().int().positive();

export type CreateFeedbackInput = z.infer<typeof createFeedbackSchema>;
