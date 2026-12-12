import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import {
  CheckCircle2,
  LocateFixed,
  MapPin,
  RefreshCw,
  Send,
  ShieldAlert,
  Siren,
} from 'lucide-react';
import { getApiErrorMessage } from '../../api/client';
import { emergencyApi } from '../../api/emergencyApi';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { EmptyState } from '../../components/common/EmptyState';
import { ErrorBanner } from '../../components/common/ErrorBanner';
import { TableSkeleton } from '../../components/common/LoadingSkeleton';
import { StatusBadge } from '../../components/common/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import { EMERGENCY_CATEGORIES, PROTOTYPE_NOTICE } from '../../utils/constants';
import { formatDateTime } from '../../utils/formatters';

export function CitizenPortalPage() {
  const { user } = useAuth();

  const [myReports, setMyReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // SOS state
  const [sosModalOpen, setSosModalOpen] = useState(false);
  const [sosCategory, setSosCategory] = useState('Personal safety');
  const [sosDescription, setSosDescription] = useState(
    'Immediate citizen SOS assistance requested.'
  );
  const [sosSending, setSosSending] = useState(false);

  // Emergency Report form state
  const [category, setCategory] = useState('Personal safety');
  const [description, setDescription] = useState('');
  const [manualAddress, setManualAddress] = useState('');
  const [locationConsent, setLocationConsent] = useState(false);
  const [coords, setCoords] = useState(null);
  const [locating, setLocating] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const loadMyReports = useCallback(async () => {
    setError('');
    try {
      const data = await emergencyApi.getMyReports();
      setMyReports(data);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load your emergency reports.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadMyReports();
  }, [loadMyReports]);

  const requestBrowserLocation = () => {
    if (!navigator.geolocation) {
      toast.error('Geolocation is not supported by your browser. Enter a manual address instead.');
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setCoords({
          latitude: Number(position.coords.latitude.toFixed(6)),
          longitude: Number(position.coords.longitude.toFixed(6)),
        });
        setLocationConsent(true);
        setLocating(false);
        toast.success('GPS coordinates captured with your permission.');
      },
      (geoErr) => {
        setLocating(false);
        setLocationConsent(false);
        setCoords(null);
        toast.error(
          geoErr.message || 'Location permission denied. Please enter a manual address.'
        );
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  };

  const handleToggleConsent = (checked) => {
    setLocationConsent(checked);
    if (!checked) {
      setCoords(null);
    } else if (!coords) {
      requestBrowserLocation();
    }
  };

  const handleConfirmSos = async () => {
    setSosSending(true);
    try {
      const hasConsentedCoords = Boolean(locationConsent && coords);
      const payload = {
        category: sosCategory,
        description: sosDescription.trim() || 'Immediate citizen SOS assistance requested.',
        location_consent: hasConsentedCoords,
        ...(hasConsentedCoords
          ? { latitude: coords.latitude, longitude: coords.longitude }
          : {}),
        ...(manualAddress.trim() ? { manual_address: manualAddress.trim() } : {}),
      };
      await emergencyApi.submitSos(payload);
      toast.success('SOS alert sent to the administrator dashboard.');
      setSosModalOpen(false);
      await loadMyReports();
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to send SOS request.'));
    } finally {
      setSosSending(false);
    }
  };

  const handleSubmitReport = async (e) => {
    e.preventDefault();
    if (description.trim().length < 5) {
      toast.error('Please enter a description of at least 5 characters.');
      return;
    }

    const hasConsentedCoords = Boolean(locationConsent && coords);
    if (!hasConsentedCoords && !manualAddress.trim()) {
      toast.error('Provide either consented GPS coordinates or a manual address.');
      return;
    }

    setSubmitting(true);
    try {
      const payload = {
        category,
        description: description.trim(),
        location_consent: hasConsentedCoords,
        ...(hasConsentedCoords
          ? { latitude: coords.latitude, longitude: coords.longitude }
          : {}),
        ...(manualAddress.trim() ? { manual_address: manualAddress.trim() } : {}),
      };
      await emergencyApi.submitReport(payload);
      toast.success('Emergency report submitted to the administrator dashboard.');
      setDescription('');
      await loadMyReports();
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to submit emergency report.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Citizen Safety Portal</h1>
          <p className="text-sm text-slate-500">
            Welcome, {user?.full_name}. Submit SOS alerts, report local hazards, and track your
            report statuses.
          </p>
        </div>
        <button
          type="button"
          onClick={loadMyReports}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="w-4 h-4" />
          Refresh History
        </button>
      </div>

      {/* Mandatory Prototype Notice */}
      <div className="bg-amber-50 border border-amber-200 text-amber-900 rounded-xl px-4 py-3 text-xs leading-relaxed">
        <strong>Important Academic Prototype Notice:</strong> {PROTOTYPE_NOTICE}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* SOS & Location Card */}
        <div className="space-y-6">
          <div className="bg-white rounded-2xl border-2 border-red-200 p-6 shadow-xs text-center space-y-4">
            <div className="w-14 h-14 mx-auto rounded-full bg-red-100 text-red-600 flex items-center justify-center">
              <Siren className="w-8 h-8" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-slate-900">SOS Dashboard Alert</h2>
              <p className="text-xs text-slate-500 mt-1">
                Sends a critical priority alert immediately to the UrbanGuard administrator
                dashboard.
              </p>
            </div>

            <div className="text-left space-y-2">
              <label className="block text-xs font-medium text-slate-700">SOS Category</label>
              <select
                value={sosCategory}
                onChange={(e) => setSosCategory(e.target.value)}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              >
                {EMERGENCY_CATEGORIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
              <label className="block text-xs font-medium text-slate-700">
                SOS Message (Optional)
              </label>
              <input
                type="text"
                value={sosDescription}
                onChange={(e) => setSosDescription(e.target.value)}
                maxLength={2000}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              />
            </div>

            <button
              type="button"
              onClick={() => setSosModalOpen(true)}
              className="w-full py-3.5 px-5 rounded-xl bg-red-600 hover:bg-red-700 text-white font-bold text-base shadow-lg shadow-red-600/25 flex items-center justify-center gap-2 transition-colors"
            >
              <Siren className="w-5 h-5" />
              TRIGGER SOS ALERT
            </button>
          </div>

          {/* Privacy-respecting Location Card */}
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3">
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <MapPin className="w-4 h-4 text-blue-600" />
              Location Sharing (Consent Required)
            </h3>

            <label className="flex items-start gap-2.5 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={locationConsent}
                onChange={(e) => handleToggleConsent(e.target.checked)}
                className="mt-0.5 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
              />
              <span>
                I consent to sharing my browser GPS coordinates with the administrator dashboard
                for this submission.
              </span>
            </label>

            {locationConsent && (
              <div className="space-y-2">
                <button
                  type="button"
                  disabled={locating}
                  onClick={requestBrowserLocation}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-50 text-blue-700 hover:bg-blue-100 text-xs font-semibold"
                >
                  <LocateFixed className="w-3.5 h-3.5" />
                  {locating ? 'Locating...' : coords ? 'Refresh GPS' : 'Capture Browser GPS'}
                </button>
                {coords && (
                  <div className="flex items-center gap-1.5 text-xs text-emerald-700 font-mono bg-emerald-50 px-3 py-1.5 rounded-lg border border-emerald-200">
                    <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                    {coords.latitude}, {coords.longitude}
                  </div>
                )}
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Manual Address / Landmark
              </label>
              <input
                type="text"
                maxLength={512}
                value={manualAddress}
                onChange={(e) => setManualAddress(e.target.value)}
                placeholder="e.g., Gate 2, Civic Market Avenue"
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
              />
              <p className="text-[11px] text-slate-400 mt-1">
                Required when GPS location sharing is disabled.
              </p>
            </div>
          </div>
        </div>

        {/* Emergency Report Submission + History */}
        <div className="lg:col-span-2 space-y-6">
          <form
            onSubmit={handleSubmitReport}
            className="bg-white rounded-xl border border-slate-200 p-6 shadow-xs space-y-4"
          >
            <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <ShieldAlert className="w-5 h-5 text-blue-600" />
              Submit Emergency Report
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  Emergency Category
                </label>
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="w-full px-3 py-2.5 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
                >
                  {EMERGENCY_CATEGORIES.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </div>
              <div className="flex items-end text-xs text-slate-500 pb-2">
                {locationConsent && coords
                  ? `Using GPS (${coords.latitude}, ${coords.longitude})`
                  : manualAddress.trim()
                  ? `Using manual address: ${manualAddress.trim()}`
                  : 'Enter a manual address or enable GPS consent on the left.'}
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Incident Description
              </label>
              <textarea
                rows={3}
                required
                minLength={5}
                maxLength={2000}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Describe what happened, visible hazards, and nearby landmarks..."
                className="w-full px-3.5 py-2.5 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
              />
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold disabled:opacity-60"
              >
                <Send className="w-4 h-4" />
                {submitting ? 'Submitting...' : 'Submit Report to Dashboard'}
              </button>
            </div>
          </form>

          {/* My Reports History */}
          <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-xs space-y-4">
            <h2 className="text-base font-bold text-slate-900">
              My Submitted Reports ({myReports.length})
            </h2>

            <ErrorBanner message={error} onRetry={loadMyReports} />

            {loading ? (
              <TableSkeleton rows={4} />
            ) : myReports.length === 0 ? (
              <EmptyState
                icon={ShieldAlert}
                title="No reports submitted yet"
                description="Your SOS alerts and submitted emergency reports will appear here for live status tracking."
              />
            ) : (
              <div className="space-y-3">
                {myReports.map((rep) => (
                  <div
                    key={rep.id}
                    className="p-4 rounded-xl border border-slate-200 bg-slate-50/50 space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs text-slate-500">#{rep.id}</span>
                        <span className="font-semibold text-sm text-slate-900">
                          {rep.category}
                        </span>
                        {rep.is_sos && (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-red-600 text-white">
                            SOS
                          </span>
                        )}
                      </div>
                      <StatusBadge status={rep.status} />
                    </div>
                    <p className="text-sm text-slate-700">{rep.description}</p>
                    <div className="text-xs text-slate-500 flex flex-wrap gap-4">
                      <span>Submitted: {formatDateTime(rep.created_at)}</span>
                      {rep.location_consent && rep.latitude !== null && rep.longitude !== null && (
                        <span className="font-mono text-blue-700">
                          GPS: {rep.latitude.toFixed(5)}, {rep.longitude.toFixed(5)}
                        </span>
                      )}
                      {rep.manual_address && <span>Address: {rep.manual_address}</span>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      <ConfirmDialog
        open={sosModalOpen}
        title="Confirm SOS Alert"
        message={`Send a CRITICAL SOS alert (${sosCategory}) to the UrbanGuard administrator dashboard? Note: This prototype notifies platform administrators only and does not call external emergency services.`}
        confirmText="Send SOS Now"
        loading={sosSending}
        onConfirm={handleConfirmSos}
        onCancel={() => setSosModalOpen(false)}
      />
    </div>
  );
}
