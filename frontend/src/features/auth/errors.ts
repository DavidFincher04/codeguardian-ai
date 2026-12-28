/** Maps auth API failures to safe, human-readable messages (owner W8). */

import { ApiError } from "@/lib/api";

export type AuthMode = "login" | "register";

export interface AuthErrorDescription {
  title: string;
  message: string;
}

export function describeAuthError(
  error: unknown,
  mode: AuthMode,
): AuthErrorDescription {
  const title = mode === "login" ? "Sign in failed" : "Could not create account";

  if (error instanceof ApiError) {
    switch (error.code) {
      case "INVALID_CREDENTIALS":
      case "UNAUTHENTICATED":
        return {
          title,
          message: "The email or password is incorrect. Check both fields and try again.",
        };
      case "EMAIL_TAKEN":
        return {
          title,
          message:
            "An account with this email already exists. Sign in instead or use a different email address.",
        };
      case "RATE_LIMITED":
        return {
          title,
          message:
            "Too many attempts. Wait a moment before trying again.",
        };
      case "VALIDATION_ERROR": {
        const serverMessage = error.message.trim();
        return {
          title,
          message:
            serverMessage && serverMessage.length <= 300
              ? serverMessage
              : "Check the details you entered and try again.",
        };
      }
      case "NETWORK_ERROR":
        return {
          title,
          message:
            "Unable to reach the server. Check your connection and try again.",
        };
      default: {
        const serverMessage = error.message.trim();
        return {
          title,
          message:
            serverMessage && serverMessage.length <= 300
              ? serverMessage
              : "Something went wrong. Please try again.",
        };
      }
    }
  }

  return {
    title,
    message: "Something went wrong. Please try again.",
  };
}
