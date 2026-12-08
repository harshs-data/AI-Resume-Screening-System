export interface SavedResumeDto {
  id: number;
  filename: string;
  filepath: string;
  uploadedAt: string;
}

export interface AnalysisSummaryDto {
  id: number;
  resumeId: number | null;
  filename: string | null;
  countries: string[];
  totalJobs: number;
  topScore: number;
  domain: string;
  createdAt: string;
}

export interface AnalysisDetailDto extends AnalysisSummaryDto {
  results: unknown[];
  skills: string[];
  experience: { years: number; method: string } | null;
  processingTime: number | null;
}

export interface DashboardDto {
  stats: {
    totalAnalyses: number;
    savedResumes: number;
    topScore: number;
    latestDomain: string;
  };
  resumes: SavedResumeDto[];
  recentResults: AnalysisSummaryDto[];
}

export interface FeedbackDto {
  id: number;
  resultId: number | null;
  jobTitle: string;
  rating: number;
  comment: string;
  createdAt: string;
}
