export type ThemeMode = "light" | "dark";

export interface PublicUser {
  id: number;
  name: string;
  email: string;
  theme: ThemeMode;
  createdAt: string;
}

export interface AuthJwtPayload {
  userId: number;
  email: string;
}

export interface AuthResult {
  token: string;
  user: PublicUser;
}

export interface ForgotPasswordResult {
  message: string;
  resetToken: string;
}
