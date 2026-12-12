import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import {
  CheckCircle2,
  Cpu,
  Eye,
  FileVideo,
  Play,
  RefreshCw,
  UploadCloud,
  AlertTriangle,
  X,
} from 'lucide-react';
import { camerasApi } from '../../api/camerasApi';
import { getApiErrorMessage } from '../../api/client';
import { incidentsApi } from '../../api/incidentsApi';
import { videoApi } from '../../api/videoApi';
import { AuthorizedEvidenceImage } from '../../components/common/AuthorizedEvidenceImage';
import { EmptyState } from '../../components/common/EmptyState';
import { ErrorBanner } from '../../components/common/ErrorBanner';
import { TableSkeleton } from '../../components/common/LoadingSkeleton';
import { SeverityBadge, StatusBadge } from '../../components/common/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/constants';
import { formatBytes, formatDateTime, formatLabel } from '../../utils/formatters';

const ALLOWED_EXTENSIONS = ['.mp4', '.avi', '.mov', '.mkv', '.webm'];
const MAX_MB = 200;

export function VideoDetectionPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === ROLES.ADMIN;

  const [modelsStatus, setModelsStatus] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [cameras, setCameras] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Upload state
  const [selectedFile, setSelectedFile] = useState(null);
  const [selectedCameraId, setSelectedCameraId] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);

  // Selected job detail
  const [selectedJob, setSelectedJob] = useState(null);
  const [jobIncidents, setJobIncidents] = useState([]);
  const [detailLoading, setDetailLoading] = useState(false);
  const [reprocessingId, setReprocessingId] = useState(null);
  const [downloadingVideo, setDownloadingVideo] = useState(false);

  const loadData = useCallback(async () => {
    setError('');
    try {
      const [models, jobList, camList] = await Promise.all([
        videoApi.getModelsStatus(),
        videoApi.listJobs({ limit: 50 }),
        camerasApi.list(),
      ]);
      setModelsStatus(models);
      setJobs(jobList);
      setCameras(camList);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load video processing data.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Poll job list automatically while any job is PENDING or PROCESSING
  useEffect(() => {
    const hasActiveJob = jobs.some(
      (j) => j.status === 'PENDING' || j.status === 'PROCESSING'
    );
    if (!hasActiveJob) return undefined;

    const timer = setInterval(async () => {
      try {
        const updatedJobs = await videoApi.listJobs({ limit: 50 });
        setJobs(updatedJobs);
        if (selectedJob) {
          const refreshed = await videoApi.getJob(selectedJob.id);
          setSelectedJob(refreshed);
        }
      } catch {
        // Ignore transient poll errors
      }
    }, 3000);

    return () => clearInterval(timer);
  }, [jobs, selectedJob]);

  const handleFileSelect = (e) => {
    const file = e.target.files?.[0];
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const lower = file.name.toLowerCase();
    const validExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
    if (!validExt) {
      toast.error(`Unsupported file type. Allowed: ${ALLOWED_EXTENSIONS.join(', ')}`);
      e.target.value = '';
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      toast.error(`File exceeds maximum size limit of ${MAX_MB} MB.`);
      e.target.value = '';
      return;
    }
    setSelectedFile(file);
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      toast.error('Please select a CCTV video file first.');
      return;
    }
    setUploading(true);
    setUploadProgress(0);
    try {
      const resp = await videoApi.upload(selectedFile, selectedCameraId, (evt) => {
        if (evt.total) {
          setUploadProgress(Math.round((evt.loaded * 100) / evt.total));
        }
      });
      toast.success(resp.message || 'Video uploaded and queued.');
      setSelectedFile(null);
      setUploadProgress(0);
      await loadData();
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Video upload failed.'));
    } finally {
      setUploading(false);
    }
  };

  const openJobDetail = async (jobId) => {
    setDetailLoading(true);
    try {
      const [detail, allIncidents] = await Promise.all([
        videoApi.getJob(jobId),
        incidentsApi.list({ limit: 200 }),
      ]);
      setSelectedJob(detail);
      setJobIncidents(allIncidents.filter((inc) => inc.video_job_id === jobId));
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to load job details.'));
    } finally {
      setDetailLoading(false);
    }
  };

  const handleReprocess = async (jobId) => {
    setReprocessingId(jobId);
    try {
      await videoApi.triggerProcess(jobId);
      toast.success(`Reprocessing queued for job #${jobId}.`);
      await loadData();
      if (selectedJob?.id === jobId) {
        await openJobDetail(jobId);
      }
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to trigger reprocessing.'));
    } finally {
      setReprocessingId(null);
    }
  };

  const handleDownloadAnnotatedVideo = async (annotatedPath) => {
    if (!annotatedPath) return;
    setDownloadingVideo(true);
    try {
      const blobUrl = await videoApi.fetchEvidenceBlobUrl(annotatedPath);
      if (blobUrl) {
        const a = document.createElement('a');
        a.href = blobUrl;
        a.download = String(annotatedPath).replace(/\\/g, '/').split('/').pop() || 'annotated.mp4';
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(blobUrl), 5000);
      }
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to download annotated video.'));
    } finally {
      setDownloadingVideo(false);
    }
  };

  const fireStatus = modelsStatus?.fire_detection || modelsStatus?.fire_smoke_detection;
  const smokeStatus = modelsStatus?.smoke_detection || modelsStatus?.fire_smoke_detection;

  const modelCards = modelsStatus
    ? [
        {
          title: 'Person Detection (YOLO11)',
          data: modelsStatus.person_detection,
          ready: modelsStatus.person_detection?.status === 'ready',
          meta: modelsStatus.person_detection?.device_name
            ? `Device: ${modelsStatus.person_detection.device_name} (conf ≥ ${modelsStatus.person_detection.confidence_threshold})`
            : null,
        },
        {
          title: 'Crowd Density Analysis',
          data: modelsStatus.crowd_detection,
          ready: modelsStatus.crowd_detection?.status === 'ready',
          meta: `LOW ≤ ${modelsStatus.crowd_detection?.low_max} | MED ≤ ${modelsStatus.crowd_detection?.medium_max}`,
        },
        {
          title: 'Fire Detection',
          data: fireStatus,
          ready: fireStatus?.status === 'ready',
          meta: `Custom YOLO (conf ≥ ${fireStatus?.confidence_threshold ?? 0.5})`,
        },
        {
          title: 'Smoke Detection',
          data: smokeStatus,
          ready: smokeStatus?.status === 'ready',
          meta: `Custom YOLO (conf ≥ ${smokeStatus?.confidence_threshold ?? 0.5})`,
        },
        {
          title: 'Temporal Violence Detection',
          data: modelsStatus.violence_detection,
          ready: modelsStatus.violence_detection?.status === 'ready',
          meta: `Arch: ${modelsStatus.violence_detection?.architecture} (clip=${modelsStatus.violence_detection?.clip_length})`,
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Video Upload & AI Threat Detection</h1>
          <p className="text-sm text-slate-500">
            Upload CCTV footage for asynchronous AI processing, inspect detection summaries, and
            verify saved evidence frames.
          </p>
        </div>
        <button
          type="button"
          onClick={loadData}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="w-4 h-4" />
          Refresh
        </button>
      </div>

      <ErrorBanner message={error} onRetry={loadData} />

      {/* AI Model Readiness Cards */}
      {modelsStatus && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4">
          {modelCards.map(({ title, data, ready, meta }) => (
            <div
              key={title}
              className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-2">
                  <span className="text-sm font-semibold text-slate-900 flex items-center gap-1.5">
                    <Cpu className="w-4 h-4 text-blue-600" />
                    {title}
                  </span>
                  {ready ? (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-100 text-emerald-800">
                      <CheckCircle2 className="w-3 h-3" />
                      Ready
                    </span>
                  ) : data?.status === 'model_load_failed' ? (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-red-100 text-red-800">
                      <AlertTriangle className="w-3 h-3" />
                      Load Failed
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-100 text-amber-800">
                      <AlertTriangle className="w-3 h-3" />
                      Weights Needed
                    </span>
                  )}
                </div>
                {meta && <div className="text-xs font-medium text-slate-700 mb-1">{meta}</div>}
                <p className="text-xs text-slate-500 leading-relaxed">
                  {data?.detail || `Status: ${data?.status}`}
                </p>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Upload Form (Admin only) */}
      {isAdmin ? (
        <form
          onSubmit={handleUpload}
          className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4"
        >
          <div className="flex items-center gap-2">
            <UploadCloud className="w-5 h-5 text-blue-600" />
            <h2 className="text-base font-semibold text-slate-900">Upload CCTV Video</h2>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
            <div className="md:col-span-2">
              <label className="block text-sm font-medium text-slate-700 mb-1.5">
                Video File ({ALLOWED_EXTENSIONS.join(', ')}, max {MAX_MB} MB)
              </label>
              <input
                type="file"
                accept={ALLOWED_EXTENSIONS.join(',')}
                onChange={handleFileSelect}
                className="block w-full text-sm text-slate-600 file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-sm file:font-semibold file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100 border border-slate-300 rounded-lg p-1"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1.5">
                Link Camera (Optional)
              </label>
              <select
                value={selectedCameraId}
                onChange={(e) => setSelectedCameraId(e.target.value)}
                className="w-full px-3 py-2.5 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
              >
                <option value="">No specific camera</option>
                {cameras.map((cam) => (
                  <option key={cam.id} value={cam.id}>
                    #{cam.id} — {cam.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {uploading && (
            <div className="space-y-1">
              <div className="flex justify-between text-xs font-medium text-slate-600">
                <span>Uploading video to server...</span>
                <span>{uploadProgress}%</span>
              </div>
              <div className="w-full h-2 bg-slate-200 rounded-full overflow-hidden">
                <div
                  className="h-full bg-blue-600 transition-all"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
            </div>
          )}

          <div className="flex items-center justify-between gap-4">
            <div className="text-xs text-slate-500">
              {selectedFile
                ? `Selected: ${selectedFile.name} (${formatBytes(selectedFile.size)})`
                : 'No file selected.'}
            </div>
            <button
              type="submit"
              disabled={uploading || !selectedFile}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold disabled:opacity-50"
            >
              <UploadCloud className="w-4 h-4" />
              {uploading ? 'Uploading...' : 'Upload & Process'}
            </button>
          </div>
        </form>
      ) : (
        <div className="bg-slate-50 border border-slate-200 rounded-xl px-4 py-3 text-xs text-slate-600">
          Operators can monitor video job results and evidence frames. Video uploads require an
          Administrator account.
        </div>
      )}

      {/* Jobs Table */}
      {loading ? (
        <TableSkeleton rows={5} />
      ) : jobs.length === 0 ? (
        <EmptyState
          icon={FileVideo}
          title="No video processing jobs yet"
          description="Upload a CCTV video file above to trigger YOLO11 person detection and crowd density analysis."
        />
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">Video Processing Jobs</h2>
            <span className="text-xs text-slate-500">{jobs.length} job(s)</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-semibold">Job</th>
                  <th className="px-4 py-3 font-semibold">File</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold">Frames</th>
                  <th className="px-4 py-3 font-semibold">Max People</th>
                  <th className="px-4 py-3 font-semibold">Crowd Level</th>
                  <th className="px-4 py-3 font-semibold">Created</th>
                  <th className="px-4 py-3 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {jobs.map((job) => (
                  <tr key={job.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-mono text-xs text-slate-500">#{job.id}</td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{job.original_filename}</div>
                      <div className="text-xs text-slate-400">
                        {formatBytes(job.file_size_bytes)}
                        {job.camera_id ? ` • Camera #${job.camera_id}` : ''}
                      </div>
                      {job.error_message && (
                        <div className="text-xs text-red-600 mt-1">{job.error_message}</div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={job.status} />
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      {job.processed_frames} / {job.total_frames}
                    </td>
                    <td className="px-4 py-3 font-semibold text-slate-900">
                      {job.max_person_count}
                    </td>
                    <td className="px-4 py-3">
                      {job.crowd_density_level ? (
                        <span className="px-2 py-0.5 rounded text-xs font-semibold bg-slate-100 text-slate-800">
                          {job.crowd_density_level}
                        </span>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      {formatDateTime(job.created_at)}
                    </td>
                    <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => openJobDetail(job.id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium text-blue-700 hover:bg-blue-50"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        Inspect
                      </button>
                      {isAdmin && job.status !== 'PROCESSING' && (
                        <button
                          type="button"
                          disabled={reprocessingId === job.id}
                          onClick={() => handleReprocess(job.id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
                        >
                          <Play className="w-3.5 h-3.5" />
                          Reprocess
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Job Details Modal */}
      {selectedJob && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 max-w-3xl w-full max-h-[90vh] overflow-y-auto p-6 space-y-5">
            <div className="flex items-start justify-between border-b border-slate-100 pb-4">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-lg font-bold text-slate-900">
                    Video Job #{selectedJob.id} — {selectedJob.original_filename}
                  </h3>
                  <StatusBadge status={selectedJob.status} />
                </div>
                <p className="text-xs text-slate-500 mt-1">
                  Uploaded {formatDateTime(selectedJob.created_at)}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedJob(null)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {detailLoading ? (
              <TableSkeleton rows={3} />
            ) : (
              <>
                {selectedJob.error_message && (
                  <ErrorBanner message={`Processing Error: ${selectedJob.error_message}`} />
                )}

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                    <div className="text-xs text-slate-500">Analyzed / Total</div>
                    <div className="text-base font-bold text-slate-900">
                      {selectedJob.processed_frames} / {selectedJob.total_frames}
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                    <div className="text-xs text-slate-500">Duration / FPS</div>
                    <div className="text-base font-bold text-slate-900">
                      {selectedJob.duration_seconds}s ({selectedJob.fps} fps)
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                    <div className="text-xs text-slate-500">Max / Avg People</div>
                    <div className="text-base font-bold text-slate-900">
                      {selectedJob.max_person_count} / {selectedJob.avg_person_count}
                    </div>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                    <div className="text-xs text-slate-500">Crowd Level</div>
                    <div className="text-base font-bold text-slate-900">
                      {selectedJob.crowd_density_level || '—'}
                    </div>
                  </div>
                </div>

                {selectedJob.parsed_summary && (
                  <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="font-semibold text-slate-800 text-sm">
                        AI Pipeline Summary
                      </div>
                      {selectedJob.parsed_summary.annotated_video_path && (
                        <button
                          type="button"
                          disabled={downloadingVideo}
                          onClick={() =>
                            handleDownloadAnnotatedVideo(
                              selectedJob.parsed_summary.annotated_video_path
                            )
                          }
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold disabled:opacity-50"
                        >
                          <FileVideo className="w-3.5 h-3.5" />
                          {downloadingVideo ? 'Preparing...' : 'Download Annotated Video'}
                        </button>
                      )}
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-slate-600">
                      <div>
                        Device:{' '}
                        <span className="font-semibold text-slate-900">
                          {selectedJob.parsed_summary.person_inference_device_name || 'N/A'}
                        </span>
                      </div>
                      <div>
                        Person Detections:{' '}
                        <span className="font-semibold text-slate-900">
                          {selectedJob.parsed_summary.total_person_detections ?? '—'}
                        </span>
                      </div>
                      <div>
                        Unique Tracked:{' '}
                        <span className="font-semibold text-slate-900">
                          {selectedJob.parsed_summary.unique_tracked_persons ?? '—'}
                        </span>
                      </div>
                      <div>
                        Processing Time:{' '}
                        <span className="font-semibold text-slate-900">
                          {selectedJob.parsed_summary.processing_duration_seconds != null
                            ? `${selectedJob.parsed_summary.processing_duration_seconds}s (${selectedJob.parsed_summary.processing_fps ?? '—'} fps)`
                            : '—'}
                        </span>
                      </div>
                      <div>
                        Peak GPU VRAM:{' '}
                        <span className="font-semibold text-slate-900">
                          {selectedJob.parsed_summary.peak_gpu_memory_mb != null
                            ? `${selectedJob.parsed_summary.peak_gpu_memory_mb} MB`
                            : 'N/A'}
                        </span>
                      </div>
                      <div>
                        Incidents Created:{' '}
                        <span className="font-semibold text-slate-900">
                          {selectedJob.parsed_summary.incidents_created ?? 0}
                        </span>
                      </div>
                      <div>
                        Fire Detections:{' '}
                        <span className="font-semibold text-slate-900">
                          {selectedJob.parsed_summary.fire_detections_count ?? 'Not Configured'}
                        </span>
                      </div>
                      <div>
                        Smoke Detections:{' '}
                        <span className="font-semibold text-slate-900">
                          {selectedJob.parsed_summary.smoke_detections_count ?? 'Not Configured'}
                        </span>
                      </div>
                      <div>
                        Violence Detections:{' '}
                        <span className="font-semibold text-slate-900">
                          {selectedJob.parsed_summary.violence_detections_count ?? 'Not Configured'}
                        </span>
                      </div>
                    </div>
                  </div>
                )}

                <div>
                  <h4 className="text-sm font-semibold text-slate-900 mb-3">
                    Detected Incidents & Saved Evidence ({jobIncidents.length})
                  </h4>
                  {jobIncidents.length === 0 ? (
                    <div className="text-xs text-slate-500 p-4 bg-slate-50 rounded-lg border border-slate-200">
                      No incidents were created for this video job.
                    </div>
                  ) : (
                    <div className="space-y-4">
                      {jobIncidents.map((inc) => (
                        <div
                          key={inc.id}
                          className="border border-slate-200 rounded-xl p-4 space-y-3"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <span className="font-semibold text-sm text-slate-900">
                                #{inc.id} {formatLabel(inc.incident_type)}
                              </span>
                              <SeverityBadge severity={inc.severity} />
                              <StatusBadge status={inc.status} />
                            </div>
                            {inc.confidence_score !== null && inc.confidence_score !== undefined && (
                              <span className="text-xs font-mono text-slate-600">
                                Confidence: {(inc.confidence_score * 100).toFixed(1)}%
                              </span>
                            )}
                          </div>
                          <p className="text-xs text-slate-600">{inc.description}</p>
                          {inc.evidence_path && (
                            <AuthorizedEvidenceImage
                              evidencePath={inc.evidence_path}
                              alt={`Evidence for incident ${inc.id}`}
                            />
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
