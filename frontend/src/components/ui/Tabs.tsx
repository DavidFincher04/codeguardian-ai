import {
  forwardRef,
  useId,
  useRef,
  useState,
  type HTMLAttributes,
  type KeyboardEvent,
  type ReactNode,
} from "react";

import { cx } from "@/lib/cx";

export interface TabItem {
  id: string;
  label: ReactNode;
  content?: ReactNode;
  disabled?: boolean;
}

export interface TabsProps
  extends Omit<HTMLAttributes<HTMLDivElement>, "onChange" | "defaultValue"> {
  tabs: TabItem[];
  /** Controlled active tab id. */
  value?: string;
  /** Initial active tab id when uncontrolled. */
  defaultValue?: string;
  onChange?: (value: string) => void;
  /** Accessible name for the tablist. */
  ariaLabel?: string;
  idPrefix?: string;
  panelClassName?: string;
}

export const Tabs = forwardRef<HTMLDivElement, TabsProps>(function Tabs(
  {
    tabs,
    value,
    defaultValue,
    onChange,
    ariaLabel = "Tabs",
    idPrefix,
    panelClassName,
    className,
    ...rest
  },
  ref,
) {
  const generatedId = useId().replace(/:/g, "");
  const prefix = idPrefix ?? `cg-tabs-${generatedId}`;
  const firstEnabledId = tabs.find((tab) => !tab.disabled)?.id ?? "";
  const [internalValue, setInternalValue] = useState(
    defaultValue ?? firstEnabledId,
  );
  const tabRefs = useRef(new Map<string, HTMLButtonElement>());
  const requested = value ?? internalValue;
  const activeTab =
    tabs.find((tab) => tab.id === requested && !tab.disabled) ??
    tabs.find((tab) => tab.id === firstEnabledId);

  const selectTab = (id: string) => {
    if (value === undefined) {
      setInternalValue(id);
    }
    if (id !== activeTab?.id) {
      onChange?.(id);
    }
  };

  const handleKeyDown = (
    event: KeyboardEvent<HTMLButtonElement>,
    currentId: string,
  ) => {
    const enabled = tabs.filter((tab) => !tab.disabled);
    if (enabled.length === 0) {
      return;
    }
    const currentIndex = enabled.findIndex((tab) => tab.id === currentId);
    let nextIndex = currentIndex;
    switch (event.key) {
      case "ArrowRight":
        nextIndex = (currentIndex + 1) % enabled.length;
        break;
      case "ArrowLeft":
        nextIndex = (currentIndex - 1 + enabled.length) % enabled.length;
        break;
      case "Home":
        nextIndex = 0;
        break;
      case "End":
        nextIndex = enabled.length - 1;
        break;
      default:
        return;
    }
    event.preventDefault();
    const nextTab = enabled[nextIndex];
    if (!nextTab) {
      return;
    }
    selectTab(nextTab.id);
    tabRefs.current.get(nextTab.id)?.focus();
  };

  return (
    <div ref={ref} className={cx("cg-tabs", className)} {...rest}>
      <div className="cg-tabs__list" role="tablist" aria-label={ariaLabel}>
        {tabs.map((tab) => {
          const selected = tab.id === activeTab?.id;
          const tabId = `${prefix}-tab-${tab.id}`;
          const panelId = `${prefix}-panel-${tab.id}`;
          return (
            <button
              key={tab.id}
              ref={(node) => {
                if (node) {
                  tabRefs.current.set(tab.id, node);
                } else {
                  tabRefs.current.delete(tab.id);
                }
              }}
              type="button"
              role="tab"
              id={tabId}
              aria-selected={selected}
              aria-controls={tab.content !== undefined ? panelId : undefined}
              tabIndex={selected ? 0 : -1}
              disabled={tab.disabled}
              className={cx("cg-tabs__tab", selected && "cg-tabs__tab--active")}
              onClick={() => selectTab(tab.id)}
              onKeyDown={(event) => handleKeyDown(event, tab.id)}
            >
              {tab.label}
            </button>
          );
        })}
      </div>
      {activeTab && activeTab.content !== undefined && (
        <div
          role="tabpanel"
          id={`${prefix}-panel-${activeTab.id}`}
          aria-labelledby={`${prefix}-tab-${activeTab.id}`}
          tabIndex={0}
          className={cx("cg-tabs__panel", panelClassName)}
        >
          {activeTab.content}
        </div>
      )}
    </div>
  );
});
