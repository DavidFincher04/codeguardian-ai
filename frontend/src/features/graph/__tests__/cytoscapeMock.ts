/**
 * Minimal Cytoscape.js mock for jsdom tests (owner W10).
 *
 * Captures the options passed to `cytoscape()`, exposes elements as mutable
 * records (classes, inline style, position), records every layout run /
 * filter style call / lifecycle method, and lets tests emit canvas taps.
 */

export interface MockElementRecord {
  group: "nodes" | "edges";
  id: string;
  data: Record<string, unknown>;
  classes: Set<string>;
  style: Record<string, string>;
  position: { x: number; y: number } | null;
}

export interface MockStyleCall {
  id: string;
  group: "nodes" | "edges";
  name: string;
  value: string;
}

type TapHandler = (event: unknown) => void;

interface MockHandlerEntry {
  selector: string | null;
  fn: TapHandler;
}

export class MockCollection {
  readonly records: MockElementRecord[];
  readonly instance: MockCytoscapeInstance;

  constructor(records: MockElementRecord[], instance: MockCytoscapeInstance) {
    this.records = records;
    this.instance = instance;
  }

  get length(): number {
    return this.records.length;
  }

  style(name: string, value: string): this {
    for (const record of this.records) {
      record.style[name] = value;
      this.instance.styleCalls.push({
        id: record.id,
        group: record.group,
        name,
        value,
      });
    }
    return this;
  }

  addClass(classes: string): this {
    const next = classes.split(/\s+/).filter(Boolean);
    for (const record of this.records) {
      for (const cls of next) {
        record.classes.add(cls);
      }
    }
    return this;
  }

  removeClass(classes: string): this {
    const next = classes.split(/\s+/).filter(Boolean);
    for (const record of this.records) {
      for (const cls of next) {
        record.classes.delete(cls);
      }
    }
    return this;
  }

  data(key?: string): unknown {
    if (key === undefined) {
      return { ...(this.records[0]?.data ?? {}) };
    }
    return this.records[0]?.data[key];
  }

  id(): string {
    return this.records[0]?.id ?? "";
  }

  position(next?: { x: number; y: number }): unknown {
    if (next !== undefined) {
      for (const record of this.records) {
        record.position = { ...next };
      }
      return this;
    }
    return this.records[0]?.position ?? undefined;
  }

  forEach(callback: (element: MockCollection) => void): void {
    for (const record of this.records) {
      callback(new MockCollection([record], this.instance));
    }
  }
}

export class MockCytoscapeInstance {
  readonly options: Record<string, unknown>;
  readonly records: MockElementRecord[];
  readonly layoutRuns: Record<string, unknown>[] = [];
  readonly styleCalls: MockStyleCall[] = [];
  readonly centerCalls: string[] = [];
  readonly handlers: MockHandlerEntry[] = [];
  batchCount = 0;
  fitCount = 0;
  resizeCount = 0;
  destroyCount = 0;
  zoomValue = 1;

  constructor(options: Record<string, unknown>) {
    this.options = options;
    const elements = (options.elements ?? []) as Array<{
      group?: string;
      data?: Record<string, unknown>;
      classes?: string;
    }>;
    this.records = elements.map((element) => ({
      group: element.group === "edges" ? "edges" : "nodes",
      id: String(element.data?.id ?? ""),
      data: { ...(element.data ?? {}) },
      classes: new Set((element.classes ?? "").split(/\s+/).filter(Boolean)),
      style: {},
      position: null,
    }));
  }

  nodes(): MockCollection {
    return new MockCollection(
      this.records.filter((record) => record.group === "nodes"),
      this,
    );
  }

  edges(selector?: string): MockCollection {
    let records = this.records.filter((record) => record.group === "edges");
    if (selector) {
      const match = /\[type="([^"]+)"\]/.exec(selector);
      if (match) {
        records = records.filter((record) => record.data.type === match[1]);
      }
    }
    return new MockCollection(records, this);
  }

  elements(): MockCollection {
    return new MockCollection(this.records, this);
  }

  $id(id: string): MockCollection {
    return new MockCollection(
      this.records.filter((record) => record.id === id),
      this,
    );
  }

  batch(callback: () => void): void {
    this.batchCount += 1;
    callback();
  }

  on(
    event: string,
    selectorOrHandler: string | TapHandler,
    maybeHandler?: TapHandler,
  ): this {
    if (event === "tap") {
      if (typeof selectorOrHandler === "function") {
        this.handlers.push({ selector: null, fn: selectorOrHandler });
      } else if (maybeHandler) {
        this.handlers.push({ selector: selectorOrHandler, fn: maybeHandler });
      }
    }
    return this;
  }

  layout(options: Record<string, unknown>): { run: () => void } {
    return {
      run: () => {
        this.layoutRuns.push(options);
      },
    };
  }

  fit(_elements?: unknown, _padding?: number): void {
    this.fitCount += 1;
  }

  zoom(value?: number): number | this {
    if (value === undefined) {
      return this.zoomValue;
    }
    this.zoomValue = value;
    return this;
  }

  center(element: MockCollection): void {
    this.centerCalls.push(element.id());
  }

  resize(): void {
    this.resizeCount += 1;
  }

  destroy(): void {
    this.destroyCount += 1;
  }

  /** Test helper: fire Cytoscape tap handlers as a user click would. */
  emitTap(kind: "node" | "edge" | "background", id?: string): void {
    if (kind === "background") {
      for (const handler of this.handlers) {
        if (handler.selector === null) {
          handler.fn({ target: this });
        }
      }
      return;
    }
    const group = kind === "node" ? "nodes" : "edges";
    const record = this.records.find(
      (candidate) => candidate.id === id && candidate.group === group,
    );
    if (!record) {
      throw new Error(`No ${kind} element with id ${String(id)}`);
    }
    const target = new MockCollection([record], this);
    for (const handler of this.handlers) {
      if (handler.selector === kind) {
        handler.fn({ target });
      }
    }
  }

  record(id: string): MockElementRecord | undefined {
    return this.records.find((candidate) => candidate.id === id);
  }

  classesOf(id: string): Set<string> {
    return this.record(id)?.classes ?? new Set<string>();
  }

  styleOf(id: string): Record<string, string> {
    return this.record(id)?.style ?? {};
  }
}

export const cytoscapeMockState = {
  instances: [] as MockCytoscapeInstance[],
  createOptions: [] as Record<string, unknown>[],
};

export function resetCytoscapeMock(): void {
  cytoscapeMockState.instances.length = 0;
  cytoscapeMockState.createOptions.length = 0;
}

export function cytoscapeMock(
  options: Record<string, unknown>,
): MockCytoscapeInstance {
  const instance = new MockCytoscapeInstance(options);
  cytoscapeMockState.instances.push(instance);
  cytoscapeMockState.createOptions.push(options);
  return instance;
}

export function lastCytoscapeInstance(): MockCytoscapeInstance {
  const instance = cytoscapeMockState.instances.at(-1);
  if (!instance) {
    throw new Error("No Cytoscape instance has been created yet");
  }
  return instance;
}
