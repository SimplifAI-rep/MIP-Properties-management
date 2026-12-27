import { useEffect, useState, type ReactNode } from 'react';
import { VerifySpinner } from '../verifyGroups';

/**
 * Two-step button for bulk actions that touch many rows at once.
 * First click arms it, second click runs it; it disarms itself after a few seconds.
 */
export function ConfirmButton({
  label,
  confirmLabel = 'Yes',
  onConfirm,
  disabled = false,
  pending = false,
  className = 'btn-secondary text-xs',
  icon,
}: {
  label: string;
  confirmLabel?: string;
  onConfirm: () => void;
  disabled?: boolean;
  pending?: boolean;
  className?: string;
  /** When set, the first click is an icon button. A second click confirms. */
  icon?: ReactNode;
}) {
  const [armed, setArmed] = useState(false);

  useEffect(() => {
    if (!armed) return;
    const timer = setTimeout(() => setArmed(false), 5000);
    return () => clearTimeout(timer);
  }, [armed]);

  if (pending) return <VerifySpinner />;

  if (!armed) {
    return (
      <button
        type="button"
        className={icon ? 'btn-icon' : className}
        disabled={disabled}
        onClick={() => setArmed(true)}
        aria-label={label}
        title={label}
      >
        {icon ?? label}
      </button>
    );
  }

  if (icon) {
    return (
      <button
        type="button"
        className="btn-icon border-rose-300 text-rose-700 hover:bg-rose-50 dark:border-rose-700 dark:text-rose-300 dark:hover:bg-rose-950/40"
        disabled={disabled}
        aria-label={confirmLabel}
        title={confirmLabel}
        onClick={() => {
          setArmed(false);
          onConfirm();
        }}
      >
        {icon}
      </button>
    );
  }

  return (
    <span className="inline-flex items-center gap-1">
      <button
        type="button"
        className="btn-danger text-xs"
        disabled={disabled}
        onClick={() => {
          setArmed(false);
          onConfirm();
        }}
      >
        {confirmLabel}
      </button>
      <button
        type="button"
        className="btn-secondary text-xs"
        onClick={() => setArmed(false)}
      >
        Cancel
      </button>
    </span>
  );
}
