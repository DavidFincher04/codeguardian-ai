import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { describeAuthError } from "@/features/auth/errors";
import {
  DISPLAY_NAME_MAX_LENGTH,
  isValidEmail,
  validateConfirmPassword,
  validateDisplayName,
  validateEmail,
  validateLoginForm,
  validateNewPassword,
  validateRegisterForm,
} from "@/features/auth/validation";
import { ApiError } from "@/lib/api";

import {
  anonymousHandler,
  errorResponse,
  jsonResponse,
  mockFetch,
  renderRoutes,
  testUser,
} from "./testUtils";

function postCalls(
  fetchMock: ReturnType<typeof mockFetch>,
  suffix: string,
): Array<[string, RequestInit]> {
  return (fetchMock.mock.calls as unknown as Array<[string, RequestInit]>).filter(
    ([url, init]) => url.endsWith(suffix) && init?.method === "POST",
  );
}

async function openLogin() {
  renderRoutes("/login");
  await screen.findByRole("heading", { level: 1, name: "Sign in" });
}

async function openRegister() {
  renderRoutes("/register");
  await screen.findByRole("heading", { level: 1, name: "Create account" });
}

describe("LoginPage", () => {
  it("validates required fields client-side, links errors with aria-describedby and focuses the first invalid field", async () => {
    const fetchMock = mockFetch(anonymousHandler());
    const user = userEvent.setup();
    await openLogin();

    await user.click(screen.getByRole("button", { name: "Sign in" }));

    const email = screen.getByLabelText("Email");
    const password = screen.getByLabelText("Password");
    const emailError = screen.getByText("Enter your email address.");
    const passwordError = screen.getByText("Enter your password.");

    expect(email).toHaveAttribute("aria-invalid", "true");
    expect(email).toHaveAttribute("aria-describedby", emailError.id);
    expect(password).toHaveAttribute("aria-invalid", "true");
    expect(password).toHaveAttribute("aria-describedby", passwordError.id);
    expect(email).toHaveFocus();
    expect(emailError).toHaveAttribute("role", "alert");
    expect(passwordError).toHaveAttribute("role", "alert");
    expect(email).toHaveAttribute("type", "email");
    expect(email).toHaveAttribute("autocomplete", "email");
    expect(password).toHaveAttribute("type", "password");
    expect(password).toHaveAttribute("autocomplete", "current-password");

    await user.type(email, "not-an-email");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(
      await screen.findByText(
        "Enter a valid email address, such as name@example.com.",
      ),
    ).toBeInTheDocument();

    expect(postCalls(fetchMock, "/auth/login")).toHaveLength(0);
  });

  it("shows a disabled loading state while signing in", async () => {
    let resolveLogin: ((response: Response) => void) | undefined;
    mockFetch((url, init) => {
      if (url.endsWith("/auth/me")) {
        return errorResponse(401, "UNAUTHENTICATED", "Not signed in.");
      }
      if (url.endsWith("/auth/login") && init.method === "POST") {
        return new Promise<Response>((resolve) => {
          resolveLogin = resolve;
        });
      }
      return errorResponse(404, "NOT_FOUND", "Not found.");
    });
    const user = userEvent.setup();
    await openLogin();

    const email = screen.getByLabelText("Email");
    const password = screen.getByLabelText("Password");
    await user.type(email, "analyst@example.com");
    await user.type(password, "password123");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    const busyButton = await screen.findByRole("button", {
      name: "Signing in…",
    });
    expect(busyButton).toBeDisabled();
    expect(busyButton).toHaveAttribute("aria-busy", "true");
    expect(email).toBeDisabled();
    expect(password).toBeDisabled();

    await act(async () => {
      resolveLogin?.(jsonResponse(testUser));
    });

    expect(
      await screen.findByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("location")).toHaveTextContent("/app");
  });

  it("maps INVALID_CREDENTIALS to an accessible alert and re-enables the form", async () => {
    mockFetch(
      anonymousHandler((url, init) => {
        if (url.endsWith("/auth/login") && init.method === "POST") {
          return errorResponse(401, "INVALID_CREDENTIALS", "Bad credentials.");
        }
        return undefined;
      }),
    );
    const user = userEvent.setup();
    await openLogin();

    await user.type(screen.getByLabelText("Email"), "analyst@example.com");
    await user.type(screen.getByLabelText("Password"), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Sign in failed");
    expect(alert).toHaveTextContent(
      "The email or password is incorrect. Check both fields and try again.",
    );
    expect(alert).not.toHaveTextContent("Bad credentials.");
    expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
    expect(screen.getByLabelText("Email")).toHaveValue("analyst@example.com");
    expect(screen.getByLabelText("Password")).toHaveValue("wrong-password");
  });

  it("maps RATE_LIMITED, VALIDATION_ERROR and NETWORK_ERROR", async () => {
    const cases = [
      {
        name: "rate limited",
        handler: () =>
          errorResponse(429, "RATE_LIMITED", "Too many requests."),
        expected: "Too many attempts. Wait a moment before trying again.",
      },
      {
        name: "validation error",
        handler: () =>
          errorResponse(422, "VALIDATION_ERROR", "Email is required."),
        expected: "Email is required.",
      },
      {
        name: "network error",
        handler: () => {
          throw new TypeError("Failed to fetch");
        },
        expected:
          "Unable to reach the server. Check your connection and try again.",
      },
      {
        name: "generic error",
        handler: () =>
          errorResponse(500, "INTERNAL_ERROR", "Something broke."),
        expected: "Something broke.",
      },
    ];

    for (const testCase of cases) {
      mockFetch(
        anonymousHandler((url, init) => {
          if (url.endsWith("/auth/login") && init.method === "POST") {
            return testCase.handler();
          }
          return undefined;
        }),
      );
      const user = userEvent.setup();
      const view = renderRoutes("/login");
      await screen.findByRole("heading", { level: 1, name: "Sign in" });

      await user.type(screen.getByLabelText("Email"), "analyst@example.com");
      await user.type(screen.getByLabelText("Password"), "password123");
      await user.click(screen.getByRole("button", { name: "Sign in" }));

      const alert = await screen.findByRole("alert");
      expect(alert, testCase.name).toHaveTextContent(testCase.expected);
      expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
      view.unmount();
    }
  });

  it("returns to a safe internal next path after signing in", async () => {
    const fetchMock = mockFetch(
      anonymousHandler((url, init) => {
        if (url.endsWith("/auth/login") && init.method === "POST") {
          return jsonResponse(testUser);
        }
        return undefined;
      }),
    );
    const user = userEvent.setup();
    renderRoutes("/login?next=%2Fapp%2Fscans%2F42%3Ftab%3Dfindings");
    await screen.findByRole("heading", { level: 1, name: "Sign in" });

    await user.type(screen.getByLabelText("Email"), "analyst@example.com");
    await user.type(screen.getByLabelText("Password"), "password123");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "Scan workspace" }),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/app/scans/42?tab=findings",
      ),
    );

    const calls = postCalls(fetchMock, "/auth/login");
    expect(calls).toHaveLength(1);
    const init = calls[0]?.[1];
    expect(JSON.parse(String(init?.body))).toEqual({
      email: "analyst@example.com",
      password: "password123",
    });
  });

  it("ignores an external next target and lands on /app", async () => {
    mockFetch(
      anonymousHandler((url, init) => {
        if (url.endsWith("/auth/login") && init.method === "POST") {
          return jsonResponse(testUser);
        }
        return undefined;
      }),
    );
    const user = userEvent.setup();
    renderRoutes("/login?next=https%3A%2F%2Fevil.example%2Fsteal");
    await screen.findByRole("heading", { level: 1, name: "Sign in" });

    await user.type(screen.getByLabelText("Email"), "analyst@example.com");
    await user.type(screen.getByLabelText("Password"), "password123");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("location")).toHaveTextContent("/app");
  });

  it("preserves next on the link to registration", async () => {
    mockFetch(anonymousHandler());
    renderRoutes("/login?next=%2Fapp%2Fscans%2F9");
    await screen.findByRole("heading", { level: 1, name: "Sign in" });

    expect(
      screen.getByRole("link", { name: "Create an account" }),
    ).toHaveAttribute("href", "/register?next=%2Fapp%2Fscans%2F9");
  });
});

describe("RegisterPage", () => {
  it("validates email, password length and confirmation with inline errors", async () => {
    const fetchMock = mockFetch(anonymousHandler());
    const user = userEvent.setup();
    await openRegister();

    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(
      screen.getByText("Enter your email address."),
    ).toBeInTheDocument();
    expect(screen.getByText("Create a password.")).toBeInTheDocument();
    expect(
      screen.getByText("Re-enter your password to confirm it."),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveFocus();
    expect(postCalls(fetchMock, "/auth/register")).toHaveLength(0);

    await user.type(screen.getByLabelText("Email"), "new@example.com");
    await user.type(screen.getByLabelText("Password"), "short");
    await user.type(screen.getByLabelText("Confirm password"), "short");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    const password = screen.getByLabelText("Password");
    const shortError = await screen.findByText(
      "Password must be at least 8 characters.",
    );
    expect(password).toHaveAttribute("aria-invalid", "true");
    expect(password).toHaveAttribute(
      "aria-describedby",
      expect.stringContaining(shortError.id),
    );
    expect(password).toHaveAttribute(
      "aria-describedby",
      expect.stringContaining("requirements"),
    );
    expect(password).toHaveFocus();
    expect(postCalls(fetchMock, "/auth/register")).toHaveLength(0);

    await user.clear(password);
    await user.type(password, "password123");
    const confirm = screen.getByLabelText("Confirm password");
    await user.clear(confirm);
    await user.type(confirm, "password124");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    const mismatch = await screen.findByText("Passwords do not match.");
    expect(confirm).toHaveAttribute("aria-invalid", "true");
    expect(confirm).toHaveAttribute("aria-describedby", mismatch.id);
    expect(confirm).toHaveFocus();
    expect(postCalls(fetchMock, "/auth/register")).toHaveLength(0);
  });

  it("updates the password requirement indicators as the user types", async () => {
    mockFetch(anonymousHandler());
    const user = userEvent.setup();
    await openRegister();

    const requirements = screen.getByRole("list", {
      name: "Password requirements",
    });
    const items = requirements.querySelectorAll("li");
    expect(items[0]).toHaveAttribute("data-met", "false");
    expect(items[1]).toHaveAttribute("data-met", "false");

    await user.type(screen.getByLabelText("Password"), "password123");
    expect(items[0]).toHaveAttribute("data-met", "true");
    expect(items[1]).toHaveAttribute("data-met", "false");

    await user.type(screen.getByLabelText("Confirm password"), "password123");
    expect(items[1]).toHaveAttribute("data-met", "true");
  });

  it("registers with a trimmed display name and navigates to the safe next path", async () => {
    const created = {
      ...testUser,
      id: "00000000-0000-4000-8000-000000000009",
      email: "new@example.com",
      display_name: "New Analyst",
    };
    const fetchMock = mockFetch(
      anonymousHandler((url, init) => {
        if (url.endsWith("/auth/register") && init.method === "POST") {
          return jsonResponse(created, { status: 201 });
        }
        return undefined;
      }),
    );
    const user = userEvent.setup();
    renderRoutes("/register?next=%2Fapp%2Fscan%2Fnew");
    await screen.findByRole("heading", { level: 1, name: "Create account" });

    await user.type(screen.getByLabelText("Email"), " new@example.com ");
    await user.type(screen.getByLabelText(/Display name/), "  New Analyst  ");
    await user.type(screen.getByLabelText("Password"), "password123");
    await user.type(
      screen.getByLabelText("Confirm password"),
      "password123",
    );
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "New scan" }),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/app/scan/new",
      ),
    );

    const calls = postCalls(fetchMock, "/auth/register");
    expect(calls).toHaveLength(1);
    expect(JSON.parse(String(calls[0]?.[1].body))).toEqual({
      email: "new@example.com",
      password: "password123",
      display_name: "New Analyst",
    });
  });

  it("omits display_name when the optional field is blank", async () => {
    const created = {
      ...testUser,
      id: "00000000-0000-4000-8000-000000000010",
      email: "new@example.com",
      display_name: null,
    };
    const fetchMock = mockFetch(
      anonymousHandler((url, init) => {
        if (url.endsWith("/auth/register") && init.method === "POST") {
          return jsonResponse(created, { status: 201 });
        }
        return undefined;
      }),
    );
    const user = userEvent.setup();
    await openRegister();

    await user.type(screen.getByLabelText("Email"), "new@example.com");
    await user.type(screen.getByLabelText(/Display name/), "   ");
    await user.type(screen.getByLabelText("Password"), "password123");
    await user.type(
      screen.getByLabelText("Confirm password"),
      "password123",
    );
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeInTheDocument();
    const calls = postCalls(fetchMock, "/auth/register");
    const body = JSON.parse(String(calls[0]?.[1].body)) as Record<
      string,
      unknown
    >;
    expect(body).toEqual({
      email: "new@example.com",
      password: "password123",
    });
    expect("display_name" in body).toBe(false);
  });

  it("maps EMAIL_TAKEN to an alert with a sign-in link that preserves next", async () => {
    mockFetch(
      anonymousHandler((url, init) => {
        if (url.endsWith("/auth/register") && init.method === "POST") {
          return errorResponse(
            409,
            "EMAIL_TAKEN",
            "An account with this email already exists.",
          );
        }
        return undefined;
      }),
    );
    const user = userEvent.setup();
    renderRoutes("/register?next=%2Fapp%2Fscans%2F5");
    await screen.findByRole("heading", { level: 1, name: "Create account" });

    await user.type(screen.getByLabelText("Email"), "taken@example.com");
    await user.type(screen.getByLabelText("Password"), "password123");
    await user.type(
      screen.getByLabelText("Confirm password"),
      "password123",
    );
    await user.click(screen.getByRole("button", { name: "Create account" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Could not create account");
    expect(alert).toHaveTextContent("An account with this email already exists.");
    const signInLink = within(alert).getByRole("link", { name: "Sign in" });
    expect(signInLink).toHaveAttribute(
      "href",
      "/login?next=%2Fapp%2Fscans%2F5",
    );
  });

  it("maps VALIDATION_ERROR and NETWORK_ERROR on registration", async () => {
    const cases = [
      {
        handler: () =>
          errorResponse(422, "VALIDATION_ERROR", "Password is too weak."),
        expected: "Password is too weak.",
      },
      {
        handler: () => {
          throw new TypeError("Failed to fetch");
        },
        expected:
          "Unable to reach the server. Check your connection and try again.",
      },
      {
        handler: () =>
          errorResponse(429, "RATE_LIMITED", "Too many attempts."),
        expected: "Too many attempts. Wait a moment before trying again.",
      },
    ];

    for (const testCase of cases) {
      mockFetch(
        anonymousHandler((url, init) => {
          if (url.endsWith("/auth/register") && init.method === "POST") {
            return testCase.handler();
          }
          return undefined;
        }),
      );
      const user = userEvent.setup();
      const view = renderRoutes("/register");
      await screen.findByRole("heading", { level: 1, name: "Create account" });

      await user.type(screen.getByLabelText("Email"), "new@example.com");
      await user.type(screen.getByLabelText("Password"), "password123");
      await user.type(
        screen.getByLabelText("Confirm password"),
        "password123",
      );
      await user.click(screen.getByRole("button", { name: "Create account" }));

      const alert = await screen.findByRole("alert");
      expect(alert).toHaveTextContent(testCase.expected);
      expect(screen.getByRole("button", { name: "Create account" })).toBeEnabled();
      view.unmount();
    }
  });

  it("preserves next on the link to sign in", async () => {
    mockFetch(anonymousHandler());
    renderRoutes("/register?next=%2Fapp%2Fscans%2F7");
    await screen.findByRole("heading", { level: 1, name: "Create account" });

    const footer = screen
      .getByText("Already have an account?")
      .closest("p") as HTMLElement;
    expect(within(footer).getByRole("link", { name: "Sign in" })).toHaveAttribute(
      "href",
      "/login?next=%2Fapp%2Fscans%2F7",
    );
  });
});

describe("describeAuthError", () => {
  const apiError = (status: number, code: string, message = "Server message.") =>
    new ApiError(status, { code, message, details: null });

  it("maps known error codes to safe messages", () => {
    for (const code of ["INVALID_CREDENTIALS", "UNAUTHENTICATED"]) {
      const login = describeAuthError(apiError(401, code), "login");
      expect(login.title).toBe("Sign in failed");
      expect(login.message).toContain("email or password is incorrect");

      const register = describeAuthError(apiError(401, code), "register");
      expect(register.title).toBe("Could not create account");
      expect(register.message).toContain("email or password is incorrect");
    }

    const taken = describeAuthError(apiError(409, "EMAIL_TAKEN"), "register");
    expect(taken.message).toContain("already exists");

    const limited = describeAuthError(apiError(429, "RATE_LIMITED"), "login");
    expect(limited.message).toContain("Too many attempts");

    const validation = describeAuthError(
      apiError(422, "VALIDATION_ERROR", "Email is invalid."),
      "register",
    );
    expect(validation.message).toBe("Email is invalid.");

    const longValidation = describeAuthError(
      apiError(422, "VALIDATION_ERROR", "x".repeat(301)),
      "login",
    );
    expect(longValidation.message).toBe(
      "Check the details you entered and try again.",
    );

    const network = describeAuthError(apiError(0, "NETWORK_ERROR"), "login");
    expect(network.message).toContain("Unable to reach the server");

    const generic = describeAuthError(
      apiError(500, "INTERNAL_ERROR", "Unexpected failure."),
      "login",
    );
    expect(generic.message).toBe("Unexpected failure.");

    const longGeneric = describeAuthError(
      apiError(500, "INTERNAL_ERROR", "y".repeat(301)),
      "login",
    );
    expect(longGeneric.message).toBe(
      "Something went wrong. Please try again.",
    );

    const unknown = describeAuthError(new Error("boom"), "login");
    expect(unknown.message).toBe("Something went wrong. Please try again.");
  });
});

describe("auth validation helpers", () => {
  it("validates emails", () => {
    expect(isValidEmail("analyst@example.com")).toBe(true);
    expect(isValidEmail("  analyst@example.com  ")).toBe(true);
    expect(isValidEmail("")).toBe(false);
    expect(isValidEmail("not-an-email")).toBe(false);
    expect(isValidEmail("missing@domain")).toBe(false);
    expect(isValidEmail("a b@example.com")).toBe(false);
    expect(isValidEmail(`${"a".repeat(250)}@example.com`)).toBe(false);
    expect(validateEmail("")).toBe("Enter your email address.");
    expect(validateEmail("bad")).toBe(
      "Enter a valid email address, such as name@example.com.",
    );
    expect(validateEmail("ok@example.com")).toBeUndefined();
  });

  it("validates password and confirmation rules", () => {
    expect(validateNewPassword("")).toBe("Create a password.");
    expect(validateNewPassword("short")).toBe(
      "Password must be at least 8 characters.",
    );
    expect(validateNewPassword("a".repeat(129))).toBe(
      "Password must be 128 characters or fewer.",
    );
    expect(validateNewPassword("a".repeat(8))).toBeUndefined();
    expect(validateNewPassword("a".repeat(128))).toBeUndefined();

    expect(validateConfirmPassword("password123", "")).toBe(
      "Re-enter your password to confirm it.",
    );
    expect(validateConfirmPassword("password123", "different")).toBe(
      "Passwords do not match.",
    );
    expect(validateConfirmPassword("password123", "password123")).toBeUndefined();
  });

  it("validates the optional display name", () => {
    expect(validateDisplayName("")).toBeUndefined();
    expect(validateDisplayName("a".repeat(DISPLAY_NAME_MAX_LENGTH))).toBeUndefined();
    expect(validateDisplayName("a".repeat(DISPLAY_NAME_MAX_LENGTH + 1))).toBe(
      "Display name must be 80 characters or fewer.",
    );
  });

  it("aggregates login and register form errors", () => {
    expect(validateLoginForm("", "")).toEqual({
      email: "Enter your email address.",
      password: "Enter your password.",
    });
    expect(validateLoginForm("a@b.co", "anything")).toEqual({});

    expect(
      validateRegisterForm({
        email: "bad",
        displayName: "a".repeat(81),
        password: "short",
        confirmPassword: "other",
      }),
    ).toEqual({
      email: "Enter a valid email address, such as name@example.com.",
      displayName: "Display name must be 80 characters or fewer.",
      password: "Password must be at least 8 characters.",
      confirmPassword: "Passwords do not match.",
    });
    expect(
      validateRegisterForm({
        email: "a@b.co",
        displayName: "",
        password: "password123",
        confirmPassword: "password123",
      }),
    ).toEqual({});
  });
});
