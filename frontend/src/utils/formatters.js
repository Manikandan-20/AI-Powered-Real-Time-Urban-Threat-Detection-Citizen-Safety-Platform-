export function formatDateTime(isoString) {
  if (!isoString) return '—';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return String(isoString);
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}

export function formatBytes(bytes) {
  if (bytes === null || bytes === undefined) return '—';
  if (bytes === 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB'];
  const idx = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / 1024 ** idx).toFixed(idx === 0 ? 0 : 2)} ${units[idx]}`;
}

export function formatLabel(value) {
  if (!value) return '—';
  return String(value).replace(/_/g, ' ');
}

export function getSeverityBadgeClass(severity) {
  switch ((severity || '').toUpperCase()) {
    case 'CRITICAL':
      return 'bg-red-100 text-red-800 border border-red-200';
    case 'HIGH':
      return 'bg-orange-100 text-orange-800 border border-orange-200';
    case 'MEDIUM':
      return 'bg-amber-100 text-amber-800 border border-amber-200';
    case 'LOW':
      return 'bg-emerald-100 text-emerald-800 border border-emerald-200';
    default:
      return 'bg-slate-100 text-slate-700 border border-slate-200';
  }
}

export function getStatusBadgeClass(status) {
  switch ((status || '').toUpperCase()) {
    case 'ACTIVE':
    case 'COMPLETED':
    case 'RESOLVED':
    case 'READY':
      return 'bg-emerald-100 text-emerald-800 border border-emerald-200';
    case 'OPEN':
    case 'PENDING':
    case 'FAILED':
    case 'INACTIVE':
      return 'bg-red-100 text-red-800 border border-red-200';
    case 'IN_PROGRESS':
    case 'PROCESSING':
    case 'ACKNOWLEDGED':
    case 'MAINTENANCE':
      return 'bg-amber-100 text-amber-800 border border-amber-200';
    case 'DISMISSED':
    default:
      return 'bg-slate-100 text-slate-700 border border-slate-200';
  }
}

export function extractValidCoordinates(lat, lng) {
  if (lat === null || lat === undefined || lng === null || lng === undefined) {
    return null;
  }
  const numLat = Number(lat);
  const numLng = Number(lng);
  if (
    Number.isFinite(numLat) &&
    Number.isFinite(numLng) &&
    numLat >= -90 &&
    numLat <= 90 &&
    numLng >= -180 &&
    numLng <= 180
  ) {
    return [numLat, numLng];
  }
  return null;
}

export function parseLocationStringCoordinates(locationText) {
  if (!locationText || typeof locationText !== 'string') return null;
  const match = locationText.match(/(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)/);
  if (!match) return null;
  return extractValidCoordinates(match[1], match[2]);
}

export function exportToCsv(filename, rows) {
  if (!rows || rows.length === 0) return false;
  const headers = Object.keys(rows[0]);
  const escape = (val) => {
    const str = val === null || val === undefined ? '' : String(val);
    return `"${str.replace(/"/g, '""')}"`;
  };
  const csvContent = [
    headers.map(escape).join(','),
    ...rows.map((row) => headers.map((h) => escape(row[h])).join(',')),
  ].join('\r\n');

  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
  return true;
}
