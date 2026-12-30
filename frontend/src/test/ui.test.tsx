import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import {
  Alert,
  Badge,
  Button,
  Card,
  ConfidenceBadge,
  EmptyState,
  ErrorState,
  PageHeader,
  RiskBandBadge,
  SeverityBadge,
  Spinner,
  Tabs,
} from "@/components/ui";
import { ApiError } from "@/lib/api";

describe("Button", () => {
  it("defaults to type=button, forwards clicks and applies variant/size classes", async () => {
    const onClick = vi.fn();
    const user = userEvent.setup();
    render(
      <Button variant="secondary" size="sm" onClick={onClick}>
        Save
      </Button>,
    );

    const button = screen.getByRole("button", { name: "Save" });
    expect(button).toHaveAttribute("type", "button");
    expect(button).toHaveClass("cg-btn", "cg-btn--secondary", "cg-btn--sm");
    expect(button).not.toHaveAttribute("aria-busy");
    await user.click(button);
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("is disabled and busy while loading, blocking clicks", async () => {
    const onClick = vi.fn();
    const user = userEvent.setup();
    const { rerender } = render(
      <Button onClick={onClick}>Submit</Button>,
    );
    rerender(
      <Button onClick={onClick} isLoading>
        Submit
      </Button>,
    );

    const button = screen.getByRole("button", { name: "Submit" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    await user.click(button);
    expect(onClick).not.toHaveBeenCalled();

    rerender(
      <Button onClick={onClick} loading>
        Submit
      </Button>,
    );
    expect(screen.getByRole("button", { name: "Submit" })).toBeDisabled();
  });

  it("supports explicit disabled, type=submit and full width", () => {
    render(
      <Button type="submit" disabled fullWidth>
        Send
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Send" });
    expect(button).toHaveAttribute("type", "submit");
    expect(button).toBeDisabled();
    expect(button).toHaveClass("cg-btn--full");
  });
});

describe("Alert", () => {
  it("uses role=alert for error and warning variants", () => {
    render(
      <>
        <Alert variant="error" title="Failure">
          Something went wrong
        </Alert>
        <Alert variant="warning" title="Careful">
          Double check this
        </Alert>
      </>,
    );
    const alerts = screen.getAllByRole("alert");
    expect(alerts).toHaveLength(2);
    expect(alerts[0]).toHaveTextContent("Failure");
    expect(alerts[0]).toHaveTextContent("Something went wrong");
    expect(alerts[1]).toHaveTextContent("Careful");
  });

  it("uses role=status for info and success variants", () => {
    render(
      <>
        <Alert variant="info">FYI</Alert>
        <Alert variant="success" title="Saved">
          All good
        </Alert>
      </>,
    );
    const statuses = screen.getAllByRole("status");
    expect(statuses).toHaveLength(2);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(statuses[1]).toHaveTextContent("Saved");
  });

  it("renders an accessible dismiss button when onDismiss is provided", async () => {
    const onDismiss = vi.fn();
    const user = userEvent.setup();
    render(
      <Alert variant="info" onDismiss={onDismiss} dismissLabel="Close notice">
        Dismiss me
      </Alert>,
    );

    await user.click(screen.getByRole("button", { name: "Close notice" }));
    expect(onDismiss).toHaveBeenCalledTimes(1);
  });
});

describe("Tabs", () => {
  const tabs = [
    { id: "overview", label: "Overview", content: <p>Overview panel</p> },
    { id: "findings", label: "Findings", content: <p>Findings panel</p> },
    { id: "graph", label: "Graph", content: <p>Graph panel</p> },
  ];

  it("renders accessible tablist, tab and tabpanel wiring and selects on click", async () => {
    const user = userEvent.setup();
    render(<Tabs tabs={tabs} ariaLabel="Scan sections" />);

    const tablist = screen.getByRole("tablist", { name: "Scan sections" });
    const overview = within(tablist).getByRole("tab", { name: "Overview" });
    const findings = within(tablist).getByRole("tab", { name: "Findings" });

    expect(overview).toHaveAttribute("aria-selected", "true");
    expect(overview).toHaveAttribute("tabindex", "0");
    expect(findings).toHaveAttribute("aria-selected", "false");
    expect(findings).toHaveAttribute("tabindex", "-1");

    const panel = screen.getByRole("tabpanel");
    expect(panel).toHaveTextContent("Overview panel");
    expect(panel).toHaveAttribute("aria-labelledby", overview.id);
    expect(overview).toHaveAttribute("aria-controls", panel.id);

    await user.click(findings);
    expect(findings).toHaveAttribute("aria-selected", "true");
    expect(overview).toHaveAttribute("aria-selected", "false");
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Findings panel");
  });

  it("supports ArrowRight, ArrowLeft, Home and End with wraparound and focus movement", async () => {
    const user = userEvent.setup();
    render(<Tabs tabs={tabs} defaultValue="overview" />);

    const overview = screen.getByRole("tab", { name: "Overview" });
    const findings = screen.getByRole("tab", { name: "Findings" });
    const graph = screen.getByRole("tab", { name: "Graph" });

    overview.focus();
    await user.keyboard("{ArrowRight}");
    expect(findings).toHaveFocus();
    expect(findings).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Findings panel");

    await user.keyboard("{ArrowRight}");
    expect(graph).toHaveFocus();
    expect(graph).toHaveAttribute("aria-selected", "true");

    await user.keyboard("{ArrowRight}");
    expect(overview).toHaveFocus();
    expect(overview).toHaveAttribute("aria-selected", "true");

    await user.keyboard("{ArrowLeft}");
    expect(graph).toHaveFocus();
    expect(graph).toHaveAttribute("aria-selected", "true");

    await user.keyboard("{Home}");
    expect(overview).toHaveFocus();
    expect(overview).toHaveAttribute("aria-selected", "true");

    await user.keyboard("{End}");
    expect(graph).toHaveFocus();
    expect(graph).toHaveAttribute("aria-selected", "true");
  });

  it("skips disabled tabs during keyboard navigation", async () => {
    const user = userEvent.setup();
    render(
      <Tabs
        tabs={[
          { id: "a", label: "A", content: "Panel A" },
          { id: "b", label: "B", content: "Panel B", disabled: true },
          { id: "c", label: "C", content: "Panel C" },
        ]}
      />,
    );

    const a = screen.getByRole("tab", { name: "A" });
    const c = screen.getByRole("tab", { name: "C" });
    expect(screen.getByRole("tab", { name: "B" })).toBeDisabled();

    a.focus();
    await user.keyboard("{ArrowRight}");
    expect(c).toHaveFocus();
    expect(c).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Panel C");

    await user.keyboard("{ArrowLeft}");
    expect(a).toHaveFocus();
  });

  it("supports controlled usage via value and onChange", async () => {
    const onChange = vi.fn();
    function Controlled() {
      const [value, setValue] = useState("a");
      return (
        <Tabs
          tabs={[
            { id: "a", label: "A", content: "Panel A" },
            { id: "b", label: "B", content: "Panel B" },
          ]}
          value={value}
          onChange={(next) => {
            onChange(next);
            setValue(next);
          }}
        />
      );
    }
    const user = userEvent.setup();
    render(<Controlled />);

    await user.click(screen.getByRole("tab", { name: "B" }));
    expect(onChange).toHaveBeenCalledWith("b");
    expect(screen.getByRole("tab", { name: "B" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("tabpanel")).toHaveTextContent("Panel B");
  });
});

describe("feedback primitives", () => {
  it("renders Spinner as a polite status with a visually hidden label", () => {
    render(<Spinner size="lg" />);
    const spinner = screen.getByRole("status");
    expect(spinner).toHaveClass("cg-spinner", "cg-spinner--lg");
    expect(spinner).toHaveAttribute("aria-live", "polite");
    expect(screen.getByText("Loading")).toHaveClass("cg-visually-hidden");

    render(<Spinner label="Checking your session" />);
    expect(
      screen.getByRole("status", { name: "Checking your session" }),
    ).toBeInTheDocument();
  });

  it("renders EmptyState with a configurable heading level and action", () => {
    render(
      <EmptyState
        title="No scans yet"
        description="Create a scan to get started."
        headingLevel={3}
        action={<Button>New scan</Button>}
      />,
    );
    expect(
      screen.getByRole("heading", { level: 3, name: "No scans yet" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Create a scan to get started.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New scan" })).toBeInTheDocument();
  });

  it("derives ErrorState content from an ApiError and calls onRetry", async () => {
    const onRetry = vi.fn();
    const user = userEvent.setup();
    render(
      <ErrorState
        error={
          new ApiError(409, {
            code: "SCAN_NOT_READY",
            message: "The scan is still running.",
            details: null,
          })
        }
        onRetry={onRetry}
      />,
    );

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Something went wrong");
    expect(alert).toHaveTextContent("The scan is still running.");
    expect(alert).toHaveTextContent("SCAN_NOT_READY");

    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("renders Card and PageHeader structure", () => {
    render(
      <>
        <PageHeader
          title="Findings"
          description="Rule evidence and risk signals"
          eyebrow="Scan results"
          actions={<Button>Export</Button>}
        />
        <Card variant="outlined" padding="lg">
          Card body
        </Card>
      </>,
    );
    expect(
      screen.getByRole("heading", { level: 1, name: "Findings" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Rule evidence and risk signals")).toBeInTheDocument();
    expect(screen.getByText("Scan results")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export" })).toBeInTheDocument();
    expect(screen.getByText("Card body")).toHaveClass(
      "cg-card",
      "cg-card--outlined",
      "cg-card--padding-lg",
    );
  });
});

describe("badges", () => {
  it("renders SeverityBadge labels and semantic class per severity", () => {
    const { rerender } = render(<SeverityBadge severity="critical" />);
    expect(screen.getByText("Critical")).toHaveClass(
      "cg-badge--severity-critical",
    );
    rerender(<SeverityBadge severity="high" showDot={false} />);
    expect(screen.getByText("High")).toBeInTheDocument();
    rerender(<SeverityBadge severity="info" label="Informational" />);
    expect(screen.getByText("Informational")).toBeInTheDocument();
  });

  it("renders RiskBandBadge with rounded probability percentages", () => {
    const { rerender } = render(
      <RiskBandBadge band="high" probability={0.8731} />,
    );
    expect(screen.getByText("High (demo) · 87%")).toHaveClass(
      "cg-badge--risk-high",
    );
    rerender(<RiskBandBadge band="low" probability={null} />);
    expect(screen.getByText("Low risk")).toBeInTheDocument();
    rerender(<RiskBandBadge band="medium" probability={0} />);
    expect(screen.getByText("Medium risk · 0%")).toBeInTheDocument();
  });

  it("renders insufficient evidence for a null risk band and keeps a11y attributes", () => {
    const { rerender } = render(
      <RiskBandBadge band={null} aria-label="Risk band: insufficient evidence" />,
    );
    const badge = screen.getByText("Insufficient evidence");
    expect(badge).toHaveAttribute("aria-label", "Risk band: insufficient evidence");
    expect(badge).toHaveClass("cg-badge--risk-insufficient");
    expect(badge).not.toHaveClass("cg-badge--risk-high");
    rerender(<RiskBandBadge band={null} label="Not scored" />);
    expect(screen.getByText("Not scored")).toBeInTheDocument();
  });

  it("renders ConfidenceBadge with a fallback for unrated values", () => {
    const { rerender } = render(<ConfidenceBadge confidence="high" />);
    expect(screen.getByText("High confidence")).toHaveClass(
      "cg-badge--confidence-high",
    );
    rerender(<ConfidenceBadge confidence={null} />);
    expect(screen.getByText("Unrated")).toHaveClass(
      "cg-badge--confidence-unrated",
    );
  });

  it("renders a generic Badge with tone and dot colour", () => {
    render(
      <Badge tone="accent" size="sm" dot dotColor="#123456">
        Beta
      </Badge>,
    );
    const badge = screen.getByText("Beta");
    expect(badge).toHaveClass("cg-badge--accent", "cg-badge--sm");
    const dot = badge.querySelector(".cg-badge__dot") as HTMLElement;
    expect(dot).toHaveStyle({ backgroundColor: "#123456" });
  });
});
