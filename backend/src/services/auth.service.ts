import crypto from "node:crypto";
import { Prisma, type User } from "@prisma/client";
import bcrypt from "bcryptjs";
import jwt from "jsonwebtoken";
import { env } from "../config/env";
import { prisma } from "../db/prisma";
import { AppError } from "../lib/errors";
import { logger } from "../lib/logger";
import type {
  ForgotPasswordInput,
  LoginInput,
  ResetPasswordInput,
  SignupInput,
} from "../schemas/auth.schema";
import type {
  AuthJwtPayload,
  AuthResult,
  ForgotPasswordResult,
  PublicUser,
  ThemeMode,
} from "../types/auth";

export class AuthError extends AppError {
  constructor(statusCode: number, message: string) {
    super(statusCode, message);
    this.name = "AuthError";
  }
}

export function normalizeTheme(theme: string): ThemeMode {
  return theme === "dark" ? "dark" : "light";
}

export function toPublicUser(user: User): PublicUser {
  return {
    id: user.id,
    name: user.name,
    email: user.email,
    theme: normalizeTheme(user.theme),
    createdAt: user.createdAt.toISOString(),
  };
}

function signAuthToken(user: Pick<User, "id" | "email">): string {
  const payload: AuthJwtPayload = {
    userId: user.id,
    email: user.email,
  };
  return jwt.sign(payload, env.JWT_SECRET, {
    expiresIn: env.JWT_EXPIRES_IN as NonNullable<jwt.SignOptions["expiresIn"]>,
  });
}

function isUniqueConstraintError(err: unknown): boolean {
  return (
    err instanceof Prisma.PrismaClientKnownRequestError &&
    err.code === "P2002"
  );
}

export async function signupUser(input: SignupInput): Promise<AuthResult> {
  const passwordHash = await bcrypt.hash(input.password, 10);

  try {
    const user = await prisma.user.create({
      data: {
        name: input.name,
        email: input.email,
        password: passwordHash,
      },
    });

    logger.info({ userId: user.id, email: user.email }, "User signed up");

    return {
      token: signAuthToken(user),
      user: toPublicUser(user),
    };
  } catch (err) {
    if (isUniqueConstraintError(err)) {
      logger.warn({ email: input.email }, "Duplicate signup attempt");
      throw new AuthError(409, "Email already registered. Please sign in.");
    }
    throw err;
  }
}

export async function loginUser(input: LoginInput): Promise<AuthResult> {
  const user = await prisma.user.findUnique({
    where: { email: input.email },
  });

  if (!user) {
    logger.warn({ email: input.email }, "Login failed: user not found");
    throw new AuthError(401, "Invalid email or password");
  }

  const valid = await bcrypt.compare(input.password, user.password);
  if (!valid) {
    logger.warn({ userId: user.id, email: user.email }, "Login failed: invalid password");
    throw new AuthError(401, "Invalid email or password");
  }

  logger.info({ userId: user.id, email: user.email }, "User logged in");

  return {
    token: signAuthToken(user),
    user: toPublicUser(user),
  };
}

export async function getCurrentUser(userId: number): Promise<PublicUser> {
  const user = await prisma.user.findUnique({
    where: { id: userId },
  });

  if (!user) {
    throw new AuthError(404, "User account not found");
  }

  return toPublicUser(user);
}

export async function requestPasswordReset(
  input: ForgotPasswordInput
): Promise<ForgotPasswordResult> {
  const user = await prisma.user.findUnique({
    where: { email: input.email },
  });

  if (!user) {
    throw new AuthError(404, "No account found with that email address");
  }

  const resetToken = crypto.randomBytes(32).toString("hex");

  await prisma.user.update({
    where: { id: user.id },
    data: { resetToken },
  });

  logger.info({ userId: user.id }, "Password reset token generated");

  return {
    message: "Password reset token generated",
    resetToken,
  };
}

export async function resetUserPassword(
  input: ResetPasswordInput
): Promise<{ message: string }> {
  const user = await prisma.user.findFirst({
    where: { resetToken: input.token },
  });

  if (!user) {
    throw new AuthError(400, "Invalid or expired reset token");
  }

  const passwordHash = await bcrypt.hash(input.password, 10);

  await prisma.user.update({
    where: { id: user.id },
    data: {
      password: passwordHash,
      resetToken: null,
    },
  });

  logger.info({ userId: user.id }, "User password reset completed");

  return { message: "Password reset successfully" };
}
