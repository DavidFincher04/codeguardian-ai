import { useId, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { Alert, Button, Card } from "@/components/ui";
import { getNextFromSearch, authLinkWithNext } from "@/lib/navigation";

import { useAuth } from "./AuthProvider";
import { describeAuthError, type AuthErrorDescription } from "./errors";
import {
  DISPLAY_NAME_MAX_LENGTH,
  PASSWORD_MAX_LENGTH,
  PASSWORD_MIN_LENGTH,
  validateRegisterForm,
  type RegisterFieldErrors,
} from "./validation";

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const nextPath = getNextFromSearch(location.search);

  const idPrefix = useId().replace(/:/g, "");
  const emailId = `${idPrefix}-email`;
  const displayNameId = `${idPrefix}-display-name`;
  const passwordId = `${idPrefix}-password`;
  const confirmId = `${idPrefix}-confirm-password`;

  const emailRef = useRef<HTMLInputElement>(null);
  const displayNameRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const confirmRef = useRef<HTMLInputElement>(null);

  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<RegisterFieldErrors>({});
  const [formError, setFormError] = useState<AuthErrorDescription | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const passwordLengthMet =
    password.length >= PASSWORD_MIN_LENGTH &&
    password.length <= PASSWORD_MAX_LENGTH;
  const passwordMatchMet =
    password.length > 0 && confirmPassword.length > 0 && password === confirmPassword;

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) {
      return;
    }
    setFormError(null);
    const errors = validateRegisterForm({
      email,
      displayName,
      password,
      confirmPassword,
    });
    setFieldErrors(errors);
    if (
      errors.email ||
      errors.displayName ||
      errors.password ||
      errors.confirmPassword
    ) {
      if (errors.email) {
        emailRef.current?.focus();
      } else if (errors.displayName) {
        displayNameRef.current?.focus();
      } else if (errors.password) {
        passwordRef.current?.focus();
      } else {
        confirmRef.current?.focus();
      }
      return;
    }

    setIsSubmitting(true);
    try {
      const trimmedName = displayName.trim();
      await register({
        email: email.trim(),
        password,
        ...(trimmedName ? { display_name: trimmedName } : {}),
      });
      navigate(nextPath, { replace: true });
    } catch (error) {
      setFormError(describeAuthError(error, "register"));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="cg-auth-page">
      <Card className="cg-auth-card" padding="lg">
        <div className="cg-auth-card__header">
          <h1>Create account</h1>
          <p>
            Create an account to run scans, review findings and open reports.
          </p>
        </div>

        {formError && (
          <div style={{ marginBottom: "var(--space-5)" }}>
            <Alert variant="error" title={formError.title}>
              {formError.message}
              {formError.message.includes("already exists") && (
                <>
                  {" "}
                  <Link to={authLinkWithNext("/login", location.search)}>
                    Sign in
                  </Link>
                </>
              )}
            </Alert>
          </div>
        )}

        <form className="cg-form" onSubmit={handleSubmit} noValidate>
          <div className="cg-field">
            <label className="cg-field__label" htmlFor={emailId}>
              Email
            </label>
            <input
              ref={emailRef}
              id={emailId}
              name="email"
              type="email"
              className="cg-input"
              autoComplete="email"
              inputMode="email"
              placeholder="you@example.com"
              required
              maxLength={254}
              value={email}
              disabled={isSubmitting}
              aria-invalid={fieldErrors.email ? true : undefined}
              aria-describedby={fieldErrors.email ? `${emailId}-error` : undefined}
              onChange={(event) => {
                setEmail(event.target.value);
                if (fieldErrors.email) {
                  setFieldErrors((prev) => ({ ...prev, email: undefined }));
                }
              }}
            />
            {fieldErrors.email && (
              <p id={`${emailId}-error`} className="cg-field__error" role="alert">
                {fieldErrors.email}
              </p>
            )}
          </div>

          <div className="cg-field">
            <label className="cg-field__label" htmlFor={displayNameId}>
              <span>Display name</span>
              <span className="cg-field__optional">Optional</span>
            </label>
            <input
              ref={displayNameRef}
              id={displayNameId}
              name="display_name"
              type="text"
              className="cg-input"
              autoComplete="name"
              maxLength={DISPLAY_NAME_MAX_LENGTH}
              placeholder="How should we address you?"
              value={displayName}
              disabled={isSubmitting}
              aria-invalid={fieldErrors.displayName ? true : undefined}
              aria-describedby={
                fieldErrors.displayName ? `${displayNameId}-error` : undefined
              }
              onChange={(event) => {
                setDisplayName(event.target.value);
                if (fieldErrors.displayName) {
                  setFieldErrors((prev) => ({
                    ...prev,
                    displayName: undefined,
                  }));
                }
              }}
            />
            {fieldErrors.displayName && (
              <p
                id={`${displayNameId}-error`}
                className="cg-field__error"
                role="alert"
              >
                {fieldErrors.displayName}
              </p>
            )}
          </div>

          <div className="cg-field">
            <label className="cg-field__label" htmlFor={passwordId}>
              Password
            </label>
            <input
              ref={passwordRef}
              id={passwordId}
              name="password"
              type="password"
              className="cg-input"
              autoComplete="new-password"
              required
              minLength={PASSWORD_MIN_LENGTH}
              maxLength={PASSWORD_MAX_LENGTH}
              value={password}
              disabled={isSubmitting}
              aria-invalid={fieldErrors.password ? true : undefined}
              aria-describedby={`${passwordId}-requirements${
                fieldErrors.password ? ` ${passwordId}-error` : ""
              }`}
              onChange={(event) => {
                setPassword(event.target.value);
                if (fieldErrors.password) {
                  setFieldErrors((prev) => ({ ...prev, password: undefined }));
                }
                if (fieldErrors.confirmPassword) {
                  setFieldErrors((prev) => ({
                    ...prev,
                    confirmPassword: undefined,
                  }));
                }
              }}
            />
            <ul
              id={`${passwordId}-requirements`}
              className="cg-password-requirements"
              aria-label="Password requirements"
            >
              <li data-met={passwordLengthMet}>
                {PASSWORD_MIN_LENGTH}–{PASSWORD_MAX_LENGTH} characters
              </li>
              <li data-met={passwordMatchMet}>
                Both password fields match
              </li>
            </ul>
            {fieldErrors.password && (
              <p id={`${passwordId}-error`} className="cg-field__error" role="alert">
                {fieldErrors.password}
              </p>
            )}
          </div>

          <div className="cg-field">
            <label className="cg-field__label" htmlFor={confirmId}>
              Confirm password
            </label>
            <input
              ref={confirmRef}
              id={confirmId}
              name="confirm_password"
              type="password"
              className="cg-input"
              autoComplete="new-password"
              required
              maxLength={PASSWORD_MAX_LENGTH}
              value={confirmPassword}
              disabled={isSubmitting}
              aria-invalid={fieldErrors.confirmPassword ? true : undefined}
              aria-describedby={
                fieldErrors.confirmPassword ? `${confirmId}-error` : undefined
              }
              onChange={(event) => {
                setConfirmPassword(event.target.value);
                if (fieldErrors.confirmPassword) {
                  setFieldErrors((prev) => ({
                    ...prev,
                    confirmPassword: undefined,
                  }));
                }
              }}
            />
            {fieldErrors.confirmPassword && (
              <p id={`${confirmId}-error`} className="cg-field__error" role="alert">
                {fieldErrors.confirmPassword}
              </p>
            )}
          </div>

          <Button type="submit" size="lg" fullWidth isLoading={isSubmitting}>
            {isSubmitting ? "Creating account…" : "Create account"}
          </Button>
        </form>

        <p className="cg-form__footer">
          Already have an account?{" "}
          <Link to={authLinkWithNext("/login", location.search)}>Sign in</Link>
        </p>
      </Card>
    </div>
  );
}
