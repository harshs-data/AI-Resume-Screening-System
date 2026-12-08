import fs from "node:fs";
import path from "node:path";
import type { NextFunction, Request, Response } from "express";
import multer from "multer";
import { env } from "../config/env";
import { AppError } from "../lib/errors";
import type { AuthenticatedRequest } from "./auth";

const ALLOWED_EXTENSIONS = new Set([".pdf", ".docx", ".txt"]);
const MAX_FILE_SIZE_BYTES = 16 * 1024 * 1024;

const storage = multer.diskStorage({
  destination(req, _file, cb) {
    const authReq = req as AuthenticatedRequest;
    const userFolder = authReq.user ? String(authReq.user.userId) : "anonymous";
    const targetDir = path.join(env.UPLOAD_DIR, userFolder);
    fs.mkdirSync(targetDir, { recursive: true });
    cb(null, targetDir);
  },
  filename(_req, file, cb) {
    const safeName = file.originalname.replace(/[^a-zA-Z0-9._-]/g, "_");
    cb(null, `${Date.now()}_${safeName}`);
  },
});

const uploader = multer({
  storage,
  limits: { fileSize: MAX_FILE_SIZE_BYTES },
  fileFilter(_req, file, cb) {
    const ext = path.extname(file.originalname).toLowerCase();
    if (!ALLOWED_EXTENSIONS.has(ext)) {
      cb(new AppError(400, "Only PDF, DOCX, and TXT files are supported"));
      return;
    }
    cb(null, true);
  },
});

export function uploadResumeMiddleware(
  req: Request,
  res: Response,
  next: NextFunction
): void {
  const handler = uploader.single("resume");
  handler(req, res, (err: unknown) => {
    if (!err) {
      next();
      return;
    }
    if (err instanceof multer.MulterError) {
      if (err.code === "LIMIT_FILE_SIZE") {
        next(new AppError(400, "Resume file exceeds the 16 MB limit"));
        return;
      }
      next(new AppError(400, err.message));
      return;
    }
    next(err);
  });
}
