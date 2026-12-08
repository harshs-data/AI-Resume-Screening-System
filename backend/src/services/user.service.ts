import { prisma } from "../db/prisma";
import { AppError } from "../lib/errors";
import { logger } from "../lib/logger";
import type { ThemeMode } from "../types/auth";
import { normalizeTheme } from "./auth.service";

export async function updateUserTheme(
  userId: number,
  theme: ThemeMode
): Promise<{ theme: ThemeMode }> {
  const existing = await prisma.user.findUnique({
    where: { id: userId },
    select: { id: true },
  });

  if (!existing) {
    throw new AppError(404, "User account not found");
  }

  const updated = await prisma.user.update({
    where: { id: userId },
    data: { theme },
    select: { theme: true },
  });

  logger.info({ userId, theme: updated.theme }, "User theme preference updated");

  return { theme: normalizeTheme(updated.theme) };
}
