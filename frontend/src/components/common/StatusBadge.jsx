import { formatLabel, getSeverityBadgeClass, getStatusBadgeClass } from '../../utils/formatters';

export function SeverityBadge({ severity }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold tracking-wide ${getSeverityBadgeClass(
        severity
      )}`}
    >
      {formatLabel(severity)}
    </span>
  );
}

export function StatusBadge({ status }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold tracking-wide ${getStatusBadgeClass(
        status
      )}`}
    >
      {formatLabel(status)}
    </span>
  );
}
