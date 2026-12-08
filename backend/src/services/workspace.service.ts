import { type UserFeedback, type UserResult, type UserResume } from "@prisma/client";
import { prisma } from "../db/prisma";
import { AppError } from "../lib/errors";
import { logger } from "../lib/logger";
import type { CreateFeedbackInput } from "../schemas/workspace.schema";
import type {
  AnalysisDetailDto,
  AnalysisSummaryDto,
  DashboardDto,
  FeedbackDto,
  SavedResumeDto,
} from "../types/workspace";

function parseJsonArray(raw: string): string[] {
  try {
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.map((item) => String(item)) : [];
  } catch {
    return [];
  }
}

interface StoredResultObject {
  results?: unknown;
  skills?: unknown;
  experience?: unknown;
  processingTime?: unknown;
}

function parseResultPayload(raw: string): {
  results: unknown[];
  skills: string[];
  experience: { years: number; method: string } | null;
  processingTime: number | null;
} {
  try {
    const parsed: unknown = JSON.parse(raw);
    if (Array.isArray(parsed)) {
      return {
        results: parsed,
        skills: [],
        experience: null,
        processingTime: null,
      };
    }

    if (typeof parsed === "object" && parsed !== null) {
      const obj = parsed as StoredResultObject;
      const results = Array.isArray(obj.results) ? obj.results : [];
      const skills = Array.isArray(obj.skills) ? obj.skills.map(String) : [];
      const exp =
        typeof obj.experience === "object" &&
        obj.experience !== null &&
        "years" in obj.experience
          ? {
              years: Number((obj.experience as { years: unknown }).years) || 0,
              method: String((obj.experience as { method?: unknown }).method ?? "extracted"),
            }
          : null;
      const processingTime =
        typeof obj.processingTime === "number" ? obj.processingTime : null;

      return { results, skills, experience: exp, processingTime };
    }
  } catch {
    // Fall back to empty payload if stored JSON is malformed
  }

  return { results: [], skills: [], experience: null, processingTime: null };
}

function toSavedResumeDto(row: UserResume): SavedResumeDto {
  return {
    id: row.id,
    filename: row.filename,
    filepath: row.filepath,
    uploadedAt: row.uploadedAt.toISOString(),
  };
}

function toAnalysisSummaryDto(
  row: UserResult & { resume?: { filename: string } | null }
): AnalysisSummaryDto {
  return {
    id: row.id,
    resumeId: row.resumeId,
    filename: row.resume?.filename ?? null,
    countries: parseJsonArray(row.countries),
    totalJobs: row.totalJobs,
    topScore: row.topScore,
    domain: row.domain,
    createdAt: row.createdAt.toISOString(),
  };
}

function toFeedbackDto(row: UserFeedback): FeedbackDto {
  return {
    id: row.id,
    resultId: row.resultId,
    jobTitle: row.jobTitle,
    rating: row.rating,
    comment: row.comment,
    createdAt: row.createdAt.toISOString(),
  };
}

export async function listUserResumes(userId: number): Promise<SavedResumeDto[]> {
  const rows = await prisma.userResume.findMany({
    where: { userId },
    orderBy: { uploadedAt: "desc" },
  });
  return rows.map(toSavedResumeDto);
}

export async function listUserResults(
  userId: number,
  limit = 20
): Promise<AnalysisSummaryDto[]> {
  const safeLimit = Math.min(Math.max(limit, 1), 100);
  const rows = await prisma.userResult.findMany({
    where: { userId },
    include: { resume: { select: { filename: true } } },
    orderBy: { createdAt: "desc" },
    take: safeLimit,
  });
  return rows.map(toAnalysisSummaryDto);
}

export async function getUserResultById(
  userId: number,
  resultId: number
): Promise<AnalysisDetailDto> {
  const row = await prisma.userResult.findFirst({
    where: { id: resultId, userId },
    include: { resume: { select: { filename: true } } },
  });

  if (!row) {
    throw new AppError(404, "Analysis result not found");
  }

  const parsed = parseResultPayload(row.resultJson);

  return {
    ...toAnalysisSummaryDto(row),
    results: parsed.results,
    skills: parsed.skills,
    experience: parsed.experience,
    processingTime: parsed.processingTime,
  };
}

export async function getDashboardData(userId: number): Promise<DashboardDto> {
  const [resumes, recentRows, totalAnalyses, bestAggregate] = await Promise.all([
    prisma.userResume.findMany({
      where: { userId },
      orderBy: { uploadedAt: "desc" },
    }),
    prisma.userResult.findMany({
      where: { userId },
      include: { resume: { select: { filename: true } } },
      orderBy: { createdAt: "desc" },
      take: 5,
    }),
    prisma.userResult.count({ where: { userId } }),
    prisma.userResult.aggregate({
      where: { userId },
      _max: { topScore: true },
    }),
  ]);

  const recentResults = recentRows.map(toAnalysisSummaryDto);

  return {
    stats: {
      totalAnalyses,
      savedResumes: resumes.length,
      topScore: bestAggregate._max.topScore ?? 0,
      latestDomain: recentResults[0]?.domain ?? "—",
    },
    resumes: resumes.map(toSavedResumeDto),
    recentResults,
  };
}

export async function createFeedback(
  userId: number,
  input: CreateFeedbackInput
): Promise<FeedbackDto> {
  if (input.resultId !== undefined) {
    const ownedResult = await prisma.userResult.findFirst({
      where: { id: input.resultId, userId },
      select: { id: true },
    });
    if (!ownedResult) {
      throw new AppError(404, "Referenced analysis result not found");
    }
  }

  const feedback = await prisma.userFeedback.create({
    data: {
      userId,
      resultId: input.resultId ?? null,
      jobTitle: input.jobTitle,
      rating: input.rating,
      comment: input.comment,
    },
  });

  logger.info(
    { userId, feedbackId: feedback.id, rating: feedback.rating },
    "User feedback submitted"
  );

  return toFeedbackDto(feedback);
}

export async function listUserFeedback(userId: number): Promise<FeedbackDto[]> {
  const rows = await prisma.userFeedback.findMany({
    where: { userId },
    orderBy: { createdAt: "desc" },
  });
  return rows.map(toFeedbackDto);
}
