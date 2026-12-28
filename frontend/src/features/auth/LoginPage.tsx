import { useId, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { Alert, Button, Card } from "@/components/ui";
import { getNextFromSearch, authLinkWithNext } from "@/lib/navigation";

import { useAuth } from "./AuthProvider";
import { describeAuthError, type AuthErrorDescription } from "./errors";
import { validateLoginForm, type LoginFieldErrors } from "./validation";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const nextPath = getNextFromSearch(location.search);

  const idPrefix = useId().replace(/:/g, "");
  const emailId = `${idPrefix}-email`;
  const emailErrorId = `${emailId}-error`;
  const passwordId = `${idPrefix}-password`;
  const passwordErrorId = `${passwordId}-error`;

  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<LoginFieldErrors>({});
  const [formError, setFormError] = useState<AuthErrorDescription | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) {
      return;
    }
    setFormError(null);
    const errors = validateLoginForm(email, password);
    setFieldErrors(errors);
    if (errors.email || errors.password) {
      if (errors.email) {
        emailRef.current?.focus();
      } else {
        passwordRef.current?.focus();
      }
      return;
    }

    setIsSubmitting(true);
    try {
      await login({ email: email.trim(), password });
      navigate(nextPath, { replace: true });
    } catch (error) {
      setFormError(describeAuthError(error, "login"));
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="cg-auth-page">
      <Card className="cg-auth-card" padding="lg">
        <div className="cg-auth-card__header">
          <h1>Sign in</h1>
          <p>
            Access your scans, findings and function-level risk explanations.
          </p>
        </div>

        {formError && (
          <div style={{ marginBottom: "var(--space-5)" }}>
            <Alert variant="error" title={formError.title}>
              {formError.message}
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
              aria-describedby={
                fieldErrors.email ? emailErrorId : undefined
              }
              onChange={(event) => {
                setEmail(event.target.value);
                if (fieldErrors.email) {
                  setFieldErrors((prev) => ({ ...prev, email: undefined }));
                }
              }}
            />
            {fieldErrors.email && (
              <p id={emailErrorId} className="cg-field__error" role="alert">
                {fieldErrors.email}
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
              autoComplete="current-password"
              required
              maxLength={128}
              value={password}
              disabled={isSubmitting}
              aria-invalid={fieldErrors.password ? true : undefined}
              aria-describedby={
                fieldErrors.password ? passwordErrorId : undefined
              }
              onChange={(event) => {
                setPassword(event.target.value);
                if (fieldErrors.password) {
                  setFieldErrors((prev) => ({ ...prev, password: undefined }));
                }
              }}
            />
            {fieldErrors.password && (
              <p id={passwordErrorId} className="cg-field__error" role="alert">
                {fieldErrors.password}
              </p>
            )}
          </div>

          <Button type="submit" size="lg" fullWidth isLoading={isSubmitting}>
            {isSubmitting ? "Signing in…" : "Sign in"}
          </Button>
        </form>

        <p className="cg-form__footer">
          New to CodeGuardian AI?{" "}
          <Link to={authLinkWithNext("/register", location.search)}>
            Create an account
          </Link>
        </p>
      </Card>
    </div>
  );
}
