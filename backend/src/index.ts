import cors from "cors";
import express, { type NextFunction, type Request, type Response } from "express";
import { env } from "./config/env";
import { checkDatabaseHealth, connectDatabase, disconnectDatabase } from "./db/prisma";
import { AppError } from "./lib/errors";
import { httpLogger, logger } from "./lib/logger";
import { authRouter } from "./routes/auth.routes";
import { userRouter } from "./routes/user.routes";
import { workspaceRouter } from "./routes/workspace.routes";

const app = express();

app.use(
  cors({
    origin: env.CORS_ORIGIN,
    credentials: true,
  })
);
app.use(express.json({ limit: "1mb" }));
app.use(httpLogger);

app.get("/health", async (_req: Request, res: Response) => {
  try {
    await checkDatabaseHealth();
    res.status(200).json({ status: "ok", database: "connected" });
  } catch (err) {
    logger.error({ err }, "Health check failed");
    res.status(503).json({ status: "error", database: "disconnected" });
  }
});

app.use("/api/auth", authRouter);
app.use("/api/user", userRouter);
app.use("/api", workspaceRouter);

app.use((err: Error, _req: Request, res: Response, _next: NextFunction) => {
  if (err instanceof AppError) {
    res.status(err.statusCode).json({ error: err.message });
    return;
  }

  logger.error({ err }, "Unhandled server error");
  res.status(500).json({ error: "Internal server error" });
});

async function bootstrap(): Promise<void> {
  await connectDatabase();

  const server = app.listen(env.PORT, () => {
    logger.info({ port: env.PORT, env: env.NODE_ENV }, "Backend server listening");
  });

  const shutdown = async () => {
    server.close();
    await disconnectDatabase();
    process.exit(0);
  };

  process.on("SIGINT", shutdown);
  process.on("SIGTERM", shutdown);
}

bootstrap().catch((err) => {
  logger.fatal({ err }, "Failed to start backend server");
  process.exit(1);
});
