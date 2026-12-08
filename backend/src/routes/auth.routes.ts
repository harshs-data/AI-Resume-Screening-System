import { Router, type NextFunction, type Request, type Response } from "express";
import { validateBody } from "../middleware/validate";
import { loginSchema, signupSchema, type LoginInput, type SignupInput } from "../schemas/auth.schema";
import { AuthError, loginUser, signupUser } from "../services/auth.service";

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
      if (err instanceof AuthError) {
        res.status(err.statusCode).json({ error: err.message });
        return;
      }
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
      if (err instanceof AuthError) {
        res.status(err.statusCode).json({ error: err.message });
        return;
      }
      next(err);
    }
  }
);
