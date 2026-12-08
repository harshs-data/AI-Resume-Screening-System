import { z } from "zod";

export const updateThemeSchema = z.object({
  theme: z.enum(["light", "dark"], {
    required_error: "Theme is required",
    invalid_type_error: "Theme must be 'light' or 'dark'",
  }),
});

export type UpdateThemeInput = z.infer<typeof updateThemeSchema>;
