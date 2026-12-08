import { Router, type NextFunction, type Request, type Response } from "express";
import { requireAuth, type AuthenticatedRequest } from "../middleware/auth";
import { validateBody } from "../middleware/validate";
import {
  forgotPasswordSchema,
  loginSchema,
  resetPasswordSchema,
  signupSchema,
  type ForgotPasswordInput,
  type LoginInput,
  type ResetPasswordInput,
  type SignupInput,
} from "../schemas/auth.schema";
import {
  getCurrentUser,
  loginUser,
  requestPasswordReset,
  resetUserPassword,
  signupUser,
} from "../services/auth.service";

export const authRouter = Router();

authRouter.post(
  "/signup",
  validateBody(signupSchema),
  async (
    req: Request<Record<string, never>, unknown, SignupInput>,
    res: Response,
    next: NextFunction
  ) => {
    try {
      const result = await signupUser(req.body);
      res.status(201).json(result);
    } catch (err) {
      next(err);
    }
  }
);

authRouter.post(
  "/login",
  validateBody(loginSchema),
  async (
    req: Request<Record<string, never>, unknown, LoginInput>,
    res: Response,
    next: NextFunction
  ) => {
    try {
      const result = await loginUser(req.body);
      res.status(200).json(result);
    } catch (err) {
      next(err);
    }
  }
);

authRouter.get(
  "/me",
  requireAuth,
  async (req: AuthenticatedRequest, res: Response, next: NextFunction) => {
    try {
      if (!req.user) {
        res.status(401).json({ error: "Unauthorized" });
        return;
      }
      const user = await getCurrentUser(req.user.userId);
      res.status(200).json({ user });
    } catch (err) {
      next(err);
    }
  }
);

authRouter.post(
  "/forgot-password",
  validateBody(forgotPasswordSchema),
  async (
    req: Request<Record<string, never>, unknown, ForgotPasswordInput>,
    res: Response,
    next: NextFunction
  ) => {
    try {
      const result = await requestPasswordReset(req.body);
      res.status(200).json(result);
    } catch (err) {
      next(err);
    }
  }
);

authRouter.post(
  "/reset-password",
  validateBody(resetPasswordSchema),
  async (
    req: Request<Record<string, never>, unknown, ResetPasswordInput>,
    res: Response,
    next: NextFunction
  ) => {
    try {
      const result = await resetUserPassword(req.body);
      res.status(200).json(result);
    } catch (err) {
      next(err);
    }
  }
);
