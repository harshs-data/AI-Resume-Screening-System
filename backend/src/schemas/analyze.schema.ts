import { z } from "zod";

const countriesPreprocess = z.preprocess((raw) => {
  if (Array.isArray(raw)) {
    return raw.map((item) => String(item).trim()).filter(Boolean);
  }
  if (typeof raw === "string") {
    const trimmed = raw.trim();
    if (!trimmed) return [];
    if (trimmed.startsWith("[")) {
      try {
        const parsed: unknown = JSON.parse(trimmed);
        if (Array.isArray(parsed)) {
          return parsed.map((item) => String(item).trim()).filter(Boolean);
        }
      } catch {
        return [];
      }
    }
    return trimmed
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
  }
  return [];
}, z.array(z.string().min(1)).default(["India", "United States", "United Kingdom"]));

export const analyzeResumeSchema = z.object({
  resumeId: z.coerce.number().int().positive().optional(),
  countries: countriesPreprocess.transform((list) =>
    list.length > 0 ? list : ["India", "United States", "United Kingdom"]
  ),
});

export type AnalyzeResumeInput = z.infer<typeof analyzeResumeSchema>;
