import { Prisma, type User } from "@prisma/client";
import bcrypt from "bcryptjs";
import jwt from "jsonwebtoken";
import { env } from "../config/env";
import { prisma } from "../db/prisma";
import { logger } from "../lib/logger";
import type { LoginInput, SignupInput } from "../schemas/auth.schema";
import type { AuthJwtPayload, AuthResult, PublicUser, ThemeMode } from "../types/auth";

export class AuthError extends Error {
  constructor(
    public readonly statusCode: number,
    message: string
  ) {
    super(message);
    this.name = "AuthError";
  }
}

function normalizeTheme(theme: string): ThemeMode {
  return theme === "dark" ? "dark" : "light";
}

function toPublicUser(user: User): PublicUser {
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
