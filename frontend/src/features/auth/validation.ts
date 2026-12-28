/** Client-side auth form validation helpers (owner W8). */

export const PASSWORD_MIN_LENGTH = 8;
export const PASSWORD_MAX_LENGTH = 128;
export const EMAIL_MAX_LENGTH = 254;
export const DISPLAY_NAME_MAX_LENGTH = 80;

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function isValidEmail(value: string): boolean {
  const trimmed = value.trim();
  return (
    trimmed.length > 0 &&
    trimmed.length <= EMAIL_MAX_LENGTH &&
    EMAIL_PATTERN.test(trimmed)
  );
}

export function validateEmail(value: string): string | undefined {
  if (value.trim() === "") {
    return "Enter your email address.";
  }
  if (!isValidEmail(value)) {
    return "Enter a valid email address, such as name@example.com.";
  }
  return undefined;
}

export function validateLoginPassword(value: string): string | undefined {
  if (value === "") {
    return "Enter your password.";
  }
  return undefined;
}

export function validateNewPassword(value: string): string | undefined {
  if (value.length === 0) {
    return "Create a password.";
  }
  if (value.length < PASSWORD_MIN_LENGTH) {
    return `Password must be at least ${PASSWORD_MIN_LENGTH} characters.`;
  }
  if (value.length > PASSWORD_MAX_LENGTH) {
    return `Password must be ${PASSWORD_MAX_LENGTH} characters or fewer.`;
  }
  return undefined;
}

export function validateConfirmPassword(
  password: string,
  confirmPassword: string,
): string | undefined {
  if (confirmPassword === "") {
    return "Re-enter your password to confirm it.";
  }
  if (password !== confirmPassword) {
    return "Passwords do not match.";
  }
  return undefined;
}

export function validateDisplayName(value: string): string | undefined {
  if (value.trim().length > DISPLAY_NAME_MAX_LENGTH) {
    return `Display name must be ${DISPLAY_NAME_MAX_LENGTH} characters or fewer.`;
  }
  return undefined;
}

export interface LoginFieldErrors {
  email?: string;
  password?: string;
}

export function validateLoginForm(
  email: string,
  password: string,
): LoginFieldErrors {
  const errors: LoginFieldErrors = {};
  const emailError = validateEmail(email);
  if (emailError) {
    errors.email = emailError;
  }
  const passwordError = validateLoginPassword(password);
  if (passwordError) {
    errors.password = passwordError;
  }
  return errors;
}

export interface RegisterFieldErrors extends LoginFieldErrors {
  displayName?: string;
  confirmPassword?: string;
}

export function validateRegisterForm(input: {
  email: string;
  displayName: string;
  password: string;
  confirmPassword: string;
}): RegisterFieldErrors {
  const errors: RegisterFieldErrors = {};
  const emailError = validateEmail(input.email);
  if (emailError) {
    errors.email = emailError;
  }
  const displayNameError = validateDisplayName(input.displayName);
  if (displayNameError) {
    errors.displayName = displayNameError;
  }
  const passwordError = validateNewPassword(input.password);
  if (passwordError) {
    errors.password = passwordError;
  }
  const confirmError = validateConfirmPassword(
    input.password,
    input.confirmPassword,
  );
  if (confirmError) {
    errors.confirmPassword = confirmError;
  }
  return errors;
}
