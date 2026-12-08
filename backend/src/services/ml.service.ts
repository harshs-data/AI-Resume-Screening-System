import fs from "node:fs/promises";
import { env } from "../config/env";
import { AppError } from "../lib/errors";
import { logger } from "../lib/logger";

export interface MlStatusResponse {
  status: string;
  modelsReady: boolean;
  resumeStore: number;
  countries: string[];
}

export interface MlAnalyzeResponse {
  filename: string;
  skills: string[];
  experience: {
    years: number;
    method: string;
  };
  domain: {
    domain_label: string;
    domain_score: number;
  };
  results: unknown[];
  total_jobs: number;
  countries: string[];
  processing_time: number;
}

interface RawMlStatus {
  status?: unknown;
  models_ready?: unknown;
  resume_store?: unknown;
  countries?: unknown;
}

export async function getMlStatus(): Promise<MlStatusResponse> {
  try {
    const response = await fetch(`${env.ML_SERVICE_URL}/api/status`, {
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) {
      return { status: "degraded", modelsReady: false, resumeStore: 0, countries: [] };
    }
    const data = (await response.json()) as RawMlStatus;
    return {
      status: typeof data.status === "string" ? data.status : "ok",
      modelsReady: Boolean(data.models_ready),
      resumeStore: typeof data.resume_store === "number" ? data.resume_store : 0,
      countries: Array.isArray(data.countries) ? data.countries.map(String) : [],
    };
  } catch {
    return { status: "offline", modelsReady: false, resumeStore: 0, countries: [] };
  }
}

export async function analyzeWithMlService(params: {
  filePath: string;
  originalFilename: string;
  countries: string[];
}): Promise<MlAnalyzeResponse> {
  let fileBuffer: Buffer;
  try {
    fileBuffer = await fs.readFile(params.filePath);
  } catch {
    throw new AppError(404, "Saved resume file could not be read from disk");
  }

  const formData = new FormData();
  const blob = new Blob([new Uint8Array(fileBuffer)]);
  formData.append("resume", blob, params.originalFilename);
  for (const country of params.countries) {
    formData.append("countries", country);
  }

  let response: Response;
  try {
    response = await fetch(`${env.ML_SERVICE_URL}/analyze`, {
      method: "POST",
      body: formData,
      signal: AbortSignal.timeout(180_000),
    });
  } catch (err) {
    logger.error({ err }, "Failed to reach Python ML service");
    throw new AppError(
      502,
      "Python ML service is unreachable. Ensure app.py is running on port 5001."
    );
  }

  const payload = (await response.json().catch(() => ({}))) as {
    error?: unknown;
  } & Partial<MlAnalyzeResponse>;

  if (!response.ok) {
    const message =
      typeof payload.error === "string"
        ? payload.error
        : "Resume analysis failed in ML service";
    throw new AppError(response.status >= 400 && response.status < 500 ? response.status : 502, message);
  }

  if (!Array.isArray(payload.results) || !payload.domain) {
    throw new AppError(502, "Unexpected response format from ML service");
  }

  return {
    filename: payload.filename ?? params.originalFilename,
    skills: Array.isArray(payload.skills) ? payload.skills : [],
    experience: payload.experience ?? { years: 0, method: "unknown" },
    domain: payload.domain,
    results: payload.results,
    total_jobs: typeof payload.total_jobs === "number" ? payload.total_jobs : payload.results.length,
    countries: Array.isArray(payload.countries) ? payload.countries : params.countries,
    processing_time: typeof payload.processing_time === "number" ? payload.processing_time : 0,
  };
}
