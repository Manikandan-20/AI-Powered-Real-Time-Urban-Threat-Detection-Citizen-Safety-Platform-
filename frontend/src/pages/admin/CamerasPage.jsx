import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { Camera, Edit2, Eye, Plus, RefreshCw, Trash2, X } from 'lucide-react';
import { camerasApi } from '../../api/camerasApi';
import { getApiErrorMessage } from '../../api/client';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { EmptyState } from '../../components/common/EmptyState';
import { ErrorBanner } from '../../components/common/ErrorBanner';
import { TableSkeleton } from '../../components/common/LoadingSkeleton';
import { StatusBadge } from '../../components/common/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import { CAMERA_SOURCE_TYPES, CAMERA_STATUSES, ROLES } from '../../utils/constants';
import { formatDateTime } from '../../utils/formatters';

const INITIAL_FORM = {
  name: '',
  location: '',
  stream_url: '',
  source_type: 'UPLOAD',
  status: 'ACTIVE',
  is_active: true,
};

export function CamerasPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === ROLES.ADMIN;

  const [cameras, setCameras] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [modalOpen, setModalOpen] = useState(false);
  const [editingCamera, setEditingCamera] = useState(null);
  const [form, setForm] = useState(INITIAL_FORM);
  const [saving, setSaving] = useState(false);

  const [detailCamera, setDetailCamera] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const loadCameras = useCallback(async () => {
    setError('');
    try {
      const data = await camerasApi.list();
      setCameras(data);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load cameras.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadCameras();
  }, [loadCameras]);

  const openCreateModal = () => {
    setEditingCamera(null);
    setForm(INITIAL_FORM);
    setModalOpen(true);
  };

  const openEditModal = (cam) => {
    setEditingCamera(cam);
    setForm({
      name: cam.name,
      location: cam.location,
      stream_url: cam.stream_url || '',
      source_type: cam.source_type,
      status: cam.status,
      is_active: cam.is_active,
    });
    setModalOpen(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (form.name.trim().length < 2 || form.location.trim().length < 2) {
      toast.error('Camera name and location must be at least 2 characters.');
      return;
    }
    setSaving(true);
    try {
      const payload = {
        name: form.name.trim(),
        location: form.location.trim(),
        stream_url: form.stream_url.trim() ? form.stream_url.trim() : null,
        source_type: form.source_type,
        status: form.status,
        is_active: form.is_active,
      };
      if (editingCamera) {
        await camerasApi.update(editingCamera.id, payload);
        toast.success('Camera updated.');
      } else {
        await camerasApi.create(payload);
        toast.success('Camera registered.');
      }
      setModalOpen(false);
      await loadCameras();
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to save camera.'));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await camerasApi.remove(deleteTarget.id);
      toast.success(`Camera "${deleteTarget.name}" deleted.`);
      setDeleteTarget(null);
      if (detailCamera?.id === deleteTarget.id) setDetailCamera(null);
      await loadCameras();
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to delete camera.'));
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">CCTV Camera Registry</h1>
          <p className="text-sm text-slate-500">
            Manage surveillance camera metadata and upload/RTSP source configurations.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={loadCameras}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="w-4 h-4" />
            Refresh
          </button>
          {isAdmin && (
            <button
              type="button"
              onClick={openCreateModal}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold"
            >
              <Plus className="w-4 h-4" />
              Register Camera
            </button>
          )}
        </div>
      </div>

      <ErrorBanner message={error} onRetry={loadCameras} />

      <div className="bg-blue-50 border border-blue-200 text-blue-900 rounded-xl px-4 py-3 text-xs leading-relaxed">
        <strong>Note on stream support:</strong> Video threat inference currently processes uploaded
        CCTV video files via the Video & AI Detection module. RTSP URLs can be stored here for
        future live-worker integration, and live streaming playback is not enabled on this prototype.
      </div>

      {loading ? (
        <TableSkeleton rows={5} />
      ) : cameras.length === 0 ? (
        <EmptyState
          icon={Camera}
          title="No cameras registered"
          description={
            isAdmin
              ? 'Register a CCTV camera to tag uploaded footage and track locations.'
              : 'No cameras have been registered by an administrator yet.'
          }
          action={
            isAdmin && (
              <button
                type="button"
                onClick={openCreateModal}
                className="px-4 py-2 rounded-lg bg-blue-600 text-white text-sm font-semibold hover:bg-blue-700"
              >
                Register First Camera
              </button>
            )
          }
        />
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-semibold">ID</th>
                  <th className="px-4 py-3 font-semibold">Name</th>
                  <th className="px-4 py-3 font-semibold">Location</th>
                  <th className="px-4 py-3 font-semibold">Source Type</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold">Updated</th>
                  <th className="px-4 py-3 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {cameras.map((cam) => (
                  <tr key={cam.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-mono text-xs text-slate-500">#{cam.id}</td>
                    <td className="px-4 py-3 font-semibold text-slate-900">{cam.name}</td>
                    <td className="px-4 py-3 text-slate-600">{cam.location}</td>
                    <td className="px-4 py-3">
                      <span className="px-2 py-0.5 rounded text-xs font-medium bg-slate-100 text-slate-700">
                        {cam.source_type}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={cam.status} />
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      {formatDateTime(cam.updated_at)}
                    </td>
                    <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => setDetailCamera(cam)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-700 hover:bg-slate-100"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        Details
                      </button>
                      {isAdmin && (
                        <>
                          <button
                            type="button"
                            onClick={() => openEditModal(cam)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium text-blue-700 hover:bg-blue-50"
                          >
                            <Edit2 className="w-3.5 h-3.5" />
                            Edit
                          </button>
                          <button
                            type="button"
                            onClick={() => setDeleteTarget(cam)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium text-red-700 hover:bg-red-50"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                            Delete
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Camera Detail Modal */}
      {detailCamera && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <div className="bg-white rounded-xl shadow-2xl border border-slate-200 max-w-lg w-full p-6">
            <div className="flex items-center justify-between pb-4 border-b border-slate-100">
              <h3 className="text-lg font-bold text-slate-900">
                Camera #{detailCamera.id}: {detailCamera.name}
              </h3>
              <button
                type="button"
                onClick={() => setDetailCamera(null)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <dl className="mt-4 space-y-3 text-sm">
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Location</dt>
                <dd className="font-medium text-slate-900 text-right">{detailCamera.location}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Source Type</dt>
                <dd className="font-medium text-slate-900">{detailCamera.source_type}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Stream URL</dt>
                <dd className="font-mono text-xs text-slate-700 break-all text-right">
                  {detailCamera.stream_url || 'Not configured'}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Status</dt>
                <dd><StatusBadge status={detailCamera.status} /></dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Active Flag</dt>
                <dd className="font-medium">{detailCamera.is_active ? 'Enabled' : 'Disabled'}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Created At</dt>
                <dd className="text-slate-700">{formatDateTime(detailCamera.created_at)}</dd>
              </div>
            </dl>
          </div>
        </div>
      )}

      {/* Create / Edit Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <div className="bg-white rounded-xl shadow-2xl border border-slate-200 max-w-lg w-full p-6">
            <div className="flex items-center justify-between pb-4 border-b border-slate-100">
              <h3 className="text-lg font-bold text-slate-900">
                {editingCamera ? `Edit Camera #${editingCamera.id}` : 'Register New Camera'}
              </h3>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSave} className="mt-4 space-y-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Camera Name</label>
                <input
                  type="text"
                  required
                  minLength={2}
                  maxLength={120}
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="e.g., Central Station North Gate"
                  className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Location / Address (optional lat,lng if known)
                </label>
                <input
                  type="text"
                  required
                  minLength={2}
                  maxLength={255}
                  value={form.location}
                  onChange={(e) => setForm({ ...form, location: e.target.value })}
                  placeholder="e.g., Sector 4 Plaza or 33.6844, 73.0479"
                  className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">Source Type</label>
                  <select
                    value={form.source_type}
                    onChange={(e) => setForm({ ...form, source_type: e.target.value })}
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
                  >
                    {CAMERA_SOURCE_TYPES.map((t) => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1">Status</label>
                  <select
                    value={form.status}
                    onChange={(e) => setForm({ ...form, status: e.target.value })}
                    className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
                  >
                    {CAMERA_STATUSES.map((s) => (
                      <option key={s} value={s}>{s}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Stream URL (optional, for future RTSP integration)
                </label>
                <input
                  type="text"
                  maxLength={512}
                  value={form.stream_url}
                  onChange={(e) => setForm({ ...form, stream_url: e.target.value })}
                  placeholder="rtsp://..."
                  className="w-full px-3.5 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
              </div>

              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={form.is_active}
                  onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
                  className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                />
                Camera enabled for monitoring
              </label>

              <div className="flex justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setModalOpen(false)}
                  className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-lg hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  className="px-4 py-2 text-sm font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-60"
                >
                  {saving ? 'Saving...' : editingCamera ? 'Save Changes' : 'Register Camera'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Camera"
        message={`Are you sure you want to delete camera "${deleteTarget?.name}"? Associated incidents will remain in the database with camera_id unlinked.`}
        confirmText="Delete Camera"
        loading={deleting}
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
