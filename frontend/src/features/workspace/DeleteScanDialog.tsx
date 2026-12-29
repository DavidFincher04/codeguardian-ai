import {
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent,
} from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";

import { Alert, Button } from "@/components/ui";
import { ApiError, api, queryKeys } from "@/lib/api";

import dialogStyles from "./ScanWorkspacePage.module.css";

export interface DeleteScanDialogProps {
  scanId: string;
  onClose: () => void;
}

function describeDeleteError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "NOT_FOUND") {
      return "This scan no longer exists. It may already have been deleted.";
    }
    if (error.code === "NETWORK_ERROR") {
      return "Unable to reach the server. Check your connection and try again.";
    }
    return "The scan could not be deleted. Please try again.";
  }
  return "The scan could not be deleted. Please try again.";
}

export function DeleteScanDialog({ scanId, onClose }: DeleteScanDialogProps) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const titleId = `${useId().replace(/:/g, "")}-delete-title`;
  const descriptionId = `${useId().replace(/:/g, "")}-delete-description`;
  const panelRef = useRef<HTMLDivElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const deleteMutation = useMutation({
    mutationFn: () => api.scans.delete(scanId),
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: queryKeys.scan.detail(scanId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.scans.all() });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.analytics.summary(),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.findings.all(scanId),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.functions.list(scanId),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.report.json(scanId),
      });
      navigate("/app", { replace: true });
    },
    onError: (error) => {
      setDeleteError(describeDeleteError(error));
    },
  });

  useEffect(() => {
    previousFocusRef.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    cancelRef.current?.focus();
    return () => {
      const previous = previousFocusRef.current;
      if (previous && previous.isConnected) {
        previous.focus();
      }
    };
  }, []);

  const isDeleting = deleteMutation.isPending;

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      if (!isDeleting) {
        onClose();
      }
      return;
    }
    if (event.key !== "Tab") {
      return;
    }
    const panel = panelRef.current;
    if (!panel) {
      return;
    }
    const focusable = Array.from(
      panel.querySelectorAll<HTMLElement>(
        'button:not(:disabled), [href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])',
      ),
    ).filter((element) => element.tabIndex >= 0);
    if (focusable.length === 0) {
      event.preventDefault();
      return;
    }
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };

  const handleBackdropMouseDown = (event: MouseEvent<HTMLDivElement>) => {
    if (event.target === event.currentTarget && !isDeleting) {
      onClose();
    }
  };

  return (
    <div
      className={dialogStyles.dialogOverlay}
      onMouseDown={handleBackdropMouseDown}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descriptionId}
        className={dialogStyles.dialogPanel}
        onKeyDown={handleKeyDown}
      >
        <h2 id={titleId} className={dialogStyles.dialogTitle}>
          Delete this scan?
        </h2>
        <p id={descriptionId} className={dialogStyles.dialogText}>
          This permanently deletes the scan, its files, findings and functions.
          This action cannot be undone.
        </p>
        {deleteError && (
          <Alert
            variant="error"
            title="Could not delete scan"
            className={dialogStyles.dialogError}
          >
            {deleteError}
          </Alert>
        )}
        <div className={dialogStyles.dialogActions}>
          <Button
            ref={cancelRef}
            variant="secondary"
            onClick={onClose}
            disabled={isDeleting}
          >
            Cancel
          </Button>
          <Button
            variant="danger"
            isLoading={isDeleting}
            onClick={() => {
              setDeleteError(null);
              deleteMutation.mutate();
            }}
          >
            Delete permanently
          </Button>
        </div>
      </div>
    </div>
  );
}
