import { Router, type NextFunction, type Request, type Response } from "express";
import { requireAuth, type AuthenticatedRequest } from "../middleware/auth";
import { uploadResumeMiddleware } from "../middleware/upload";
import { validateBody } from "../middleware/validate";
import { analyzeResumeSchema } from "../schemas/analyze.schema";
import {
  createFeedbackSchema,
  positiveIntParamSchema,
  type CreateFeedbackInput,
} from "../schemas/workspace.schema";
import { getMlStatus } from "../services/ml.service";
import {
  analyzeResume,
  createFeedback,
  getDashboardData,
  getUserResultById,
  listUserFeedback,
  listUserResults,
  listUserResumes,
} from "../services/workspace.service";

export const workspaceRouter = Router();

workspaceRouter.get("/ml/status", async (_req: Request, res: Response) => {
  const status = await getMlStatus();
  res.status(200).json(status);
});

workspaceRouter.get(
  "/dashboard",
  requireAuth,
  async (req: AuthenticatedRequest, res: Response, next: NextFunction) => {
    try {
      if (!req.user) {
        res.status(401).json({ error: "Unauthorized" });
        return;
      }
      const data = await getDashboardData(req.user.userId);
      res.status(200).json(data);
    } catch (err) {
      next(err);
    }
  }
);

workspaceRouter.get(
  "/resumes",
  requireAuth,
  async (req: AuthenticatedRequest, res: Response, next: NextFunction) => {
    try {
      if (!req.user) {
        res.status(401).json({ error: "Unauthorized" });
        return;
      }
      const resumes = await listUserResumes(req.user.userId);
      res.status(200).json({ resumes });
    } catch (err) {
      next(err);
    }
  }
);

workspaceRouter.post(
  "/resumes/analyze",
  requireAuth,
  uploadResumeMiddleware,
  async (req: AuthenticatedRequest, res: Response, next: NextFunction) => {
    try {
      if (!req.user) {
        res.status(401).json({ error: "Unauthorized" });
        return;
      }

      const parsed = analyzeResumeSchema.safeParse(req.body);
      if (!parsed.success) {
        res.status(400).json({
          error: "Validation failed",
          details: parsed.error.flatten().fieldErrors,
        });
        return;
      }

      const result = await analyzeResume(req.user.userId, {
        ...(req.file ? { file: req.file } : {}),
        ...(parsed.data.resumeId !== undefined ? { resumeId: parsed.data.resumeId } : {}),
        countries: parsed.data.countries,
      });

      res.status(201).json({ result });
    } catch (err) {
      next(err);
    }
  }
);

workspaceRouter.get(
  "/results",
  requireAuth,
  async (req: AuthenticatedRequest, res: Response, next: NextFunction) => {
    try {
      if (!req.user) {
        res.status(401).json({ error: "Unauthorized" });
        return;
      }
      const parsedLimit = positiveIntParamSchema.safeParse(req.query.limit);
      const limit = parsedLimit.success ? parsedLimit.data : 20;
      const results = await listUserResults(req.user.userId, limit);
      res.status(200).json({ results });
    } catch (err) {
      next(err);
    }
  }
);

workspaceRouter.get(
  "/results/:id",
  requireAuth,
  async (req: AuthenticatedRequest, res: Response, next: NextFunction) => {
    try {
      if (!req.user) {
        res.status(401).json({ error: "Unauthorized" });
        return;
      }
      const parsedId = positiveIntParamSchema.safeParse(req.params.id);
      if (!parsedId.success) {
        res.status(400).json({ error: "Invalid result ID" });
        return;
      }
      const result = await getUserResultById(req.user.userId, parsedId.data);
      res.status(200).json({ result });
    } catch (err) {
      next(err);
    }
  }
);

workspaceRouter.get(
  "/feedback",
  requireAuth,
  async (req: AuthenticatedRequest, res: Response, next: NextFunction) => {
    try {
      if (!req.user) {
        res.status(401).json({ error: "Unauthorized" });
        return;
      }
      const feedbacks = await listUserFeedback(req.user.userId);
      res.status(200).json({ feedbacks });
    } catch (err) {
      next(err);
    }
  }
);

workspaceRouter.post(
  "/feedback",
  requireAuth,
  validateBody(createFeedbackSchema),
  async (req: AuthenticatedRequest, res: Response, next: NextFunction) => {
    try {
      if (!req.user) {
        res.status(401).json({ error: "Unauthorized" });
        return;
      }
      const feedback = await createFeedback(
        req.user.userId,
        req.body as CreateFeedbackInput
      );
      res.status(201).json({ feedback });
    } catch (err) {
      next(err);
    }
  }
);
