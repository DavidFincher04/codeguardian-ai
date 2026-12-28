import { describe, expect, it } from "vitest";

import sampleAnalytics from "../../../fixtures/sample-analytics.json";
import sampleFindings from "../../../fixtures/sample-findings.json";
import sampleFunctions from "../../../fixtures/sample-functions.json";
import sampleGraph from "../../../fixtures/sample-graph.json";
import sampleModelCard from "../../../fixtures/sample-model-card.json";
import sampleReport from "../../../fixtures/sample-report.json";
import sampleScanDetail from "../../../fixtures/sample-scan-detail.json";
import sampleScan from "../../../fixtures/sample-scan.json";

import type {
  AnalyticsSummary,
  Finding,
  FunctionGraph,
  FunctionList,
  ModelCard,
  Page,
  ScanDetail,
  ScanListItem,
  ScanReport,
} from "../lib/api/types";

// TypeScript types imported JSON strings as `string` rather than literal unions.
// `Widen` relaxes literal types while keeping every object key, optionality,
// array shape and nested structure checked. Enum values and literal versions are
// validated strictly by the Pydantic smoke tests on the backend.
type Widen<T> = T extends string
  ? string
  : T extends number
    ? number
    : T extends boolean
      ? boolean
      : T extends readonly (infer U)[]
        ? Widen<U>[]
        : T extends object
          ? { [K in keyof T]: Widen<T[K]> }
          : T;

// Compile-time proof that every JSON fixture is structurally assignable to the
// frozen TypeScript mirror in src/lib/api/types.ts (W0 acceptance criterion).
describe("JSON fixtures match the frozen TypeScript types", () => {
  it("sample-scan.json is a ScanListItem", () => {
    const value: Widen<ScanListItem> = sampleScan;
    expect(value.id).toBe("11111111-1111-4111-8111-111111111111");
  });

  it("sample-scan-detail.json is a ScanDetail", () => {
    const value: Widen<ScanDetail> = sampleScanDetail;
    expect(value.files).toHaveLength(5);
  });

  it("sample-findings.json is a Page<Finding>", () => {
    const value: Widen<Page<Finding>> = sampleFindings;
    expect(value.total).toBe(9);
  });

  it("sample-functions.json is a FunctionList", () => {
    const value: Widen<FunctionList> = sampleFunctions;
    expect(value.total).toBe(5);
  });

  it("sample-graph.json is a FunctionGraph", () => {
    const value: Widen<FunctionGraph> = sampleGraph;
    expect(value.graph?.nodes).toHaveLength(13);
  });

  it("sample-report.json is a ScanReport", () => {
    const value: Widen<ScanReport> = sampleReport;
    expect(value.report_version).toBe("1.0");
  });

  it("sample-model-card.json is a ModelCard", () => {
    const value: Widen<ModelCard> = sampleModelCard;
    expect(value.schema_version).toBe("model-card-1");
    expect(sampleModelCard.fixture).toBe(true);
  });

  it("sample-analytics.json is an AnalyticsSummary", () => {
    const value: Widen<AnalyticsSummary> = sampleAnalytics;
    expect(value.scans_total).toBe(1);
  });
});
