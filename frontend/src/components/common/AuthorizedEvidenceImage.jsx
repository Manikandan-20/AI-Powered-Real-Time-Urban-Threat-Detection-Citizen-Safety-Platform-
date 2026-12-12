import { useEffect, useState } from 'react';
import { ImageOff } from 'lucide-react';
import { videoApi } from '../../api/videoApi';

export function AuthorizedEvidenceImage({
  evidencePath,
  alt = 'Detection Evidence',
  className = 'w-full h-56 object-contain bg-slate-950 rounded-lg',
}) {
  const [blobUrl, setBlobUrl] = useState(null);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(Boolean(evidencePath));

  useEffect(() => {
    let active = true;
    let currentUrl = null;

    async function load() {
      if (!evidencePath) {
        setLoading(false);
        return;
      }
      setLoading(true);
      setError(false);
      try {
        const url = await videoApi.fetchEvidenceBlobUrl(evidencePath);
        if (!active) {
          if (url) URL.revokeObjectURL(url);
          return;
        }
        currentUrl = url;
        setBlobUrl(url);
      } catch {
        if (active) setError(true);
      } finally {
        if (active) setLoading(false);
      }
    }

    load();
    return () => {
      active = false;
      if (currentUrl) URL.revokeObjectURL(currentUrl);
    };
  }, [evidencePath]);

  if (!evidencePath) {
    return (
      <div className="flex items-center justify-center gap-2 h-40 rounded-lg bg-slate-100 text-slate-500 text-sm">
        <ImageOff className="w-4 h-4" />
        No evidence image attached
      </div>
    );
  }

  if (loading) {
    return <div className="h-48 w-full rounded-lg bg-slate-200 animate-pulse" />;
  }

  if (error || !blobUrl) {
    return (
      <div className="flex items-center justify-center gap-2 h-40 rounded-lg bg-slate-100 text-slate-500 text-sm">
        <ImageOff className="w-4 h-4" />
        Unable to load evidence image ({evidencePath})
      </div>
    );
  }

  return <img src={blobUrl} alt={alt} className={className} />;
}
