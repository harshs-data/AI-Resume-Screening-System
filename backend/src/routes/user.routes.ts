import { Router, type NextFunction, type Response } from "express";
import { requireAuth, type AuthenticatedRequest } from "../middleware/auth";
import { validateBody } from "../middleware/validate";
import { updateThemeSchema, type UpdateThemeInput } from "../schemas/user.schema";
import { updateUserTheme } from "../services/user.service";

export const userRouter = Router();

userRouter.use(requireAuth);

userRouter.patch(
  "/theme",
  validateBody(updateThemeSchema),
  async (req: AuthenticatedRequest, res: Response, next: NextFunction) => {
    try {
      if (!req.user) {
        res.status(401).json({ error: "Unauthorized" });
        return;
      }
      const body = req.body as UpdateThemeInput;
      const result = await updateUserTheme(req.user.userId, body.theme);
      res.status(200).json(result);
    } catch (err) {
      next(err);
    }
  }
);
