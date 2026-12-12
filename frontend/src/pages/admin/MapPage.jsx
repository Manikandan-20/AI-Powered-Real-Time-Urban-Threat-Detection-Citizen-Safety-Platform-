import { useCallback, useEffect, useMemo, useState } from 'react';
import L from 'leaflet';
import { MapContainer, Marker, Popup, TileLayer } from 'react-leaflet';
import { Camera, MapPin, RefreshCw, ShieldAlert } from 'lucide-react';
import { camerasApi } from '../../api/camerasApi';
import { getApiErrorMessage } from '../../api/client';
import { emergencyApi } from '../../api/emergencyApi';
import { EmptyState } from '../../components/common/EmptyState';
import { ErrorBanner } from '../../components/common/ErrorBanner';
import { StatusBadge } from '../../components/common/StatusBadge';
import {
  formatDateTime,
  parseLocationStringCoordinates,
  extractValidCoordinates,
} from '../../utils/formatters';

function createPinIcon(colorHex) {
  return L.divIcon({
    className: 'custom-map-pin',
    html: `<div style="width:16px;height:16px;border-radius:9999px;background:${colorHex};border:2.5px solid #ffffff;box-shadow:0 2px 6px rgba(0,0,0,0.4);"></div>`,
    iconSize: [16, 16],
    iconAnchor: [8, 8],
    popupAnchor: [0, -8],
  });
}

const CAMERA_ICON = createPinIcon('#2563eb');
const SOS_ICON = createPinIcon('#dc2626');
const REPORT_ICON = createPinIcon('#ea580c');

export function MapPage() {
  const [cameras, setCameras] = useState([]);
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadMapData = useCallback(async () => {
    setError('');
    try {
      const [camData, repData] = await Promise.all([
        camerasApi.list(),
        emergencyApi.listAllReports({ limit: 200 }),
      ]);
      setCameras(camData);
      setReports(repData);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load geographic location data.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadMapData();
  }, [loadMapData]);

  const { mappedPoints, unmappedCameras, unmappedReports } = useMemo(() => {
    const points = [];
    const noCoordsCameras = [];
    const noCoordsReports = [];

    for (const cam of cameras) {
      const coords = parseLocationStringCoordinates(cam.location);
      if (coords) {
        points.push({
          key: `cam-${cam.id}`,
          kind: 'camera',
          coords,
          title: `Camera #${cam.id}: ${cam.name}`,
          subtitle: cam.location,
          status: cam.status,
          timestamp: cam.updated_at,
        });
      } else {
        noCoordsCameras.push(cam);
      }
    }

    for (const rep of reports) {
      const coords = rep.location_consent
        ? extractValidCoordinates(rep.latitude, rep.longitude)
        : null;
      if (coords) {
        points.push({
          key: `rep-${rep.id}`,
          kind: rep.is_sos ? 'sos' : 'report',
          coords,
          title: `${rep.is_sos ? 'Citizen SOS' : 'Emergency Report'} #${rep.id} (${rep.category})`,
          subtitle: rep.manual_address || rep.description,
          status: rep.status,
          timestamp: rep.created_at,
        });
      } else {
        noCoordsReports.push(rep);
      }
    }

    return {
      mappedPoints: points,
      unmappedCameras: noCoordsCameras,
      unmappedReports: noCoordsReports,
    };
  }, [cameras, reports]);

  const mapCenter = mappedPoints.length > 0 ? mappedPoints[0].coords : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Surveillance & Incident Map</h1>
          <p className="text-sm text-slate-500">
            Displays markers only for cameras or emergency reports with verified backend
            coordinates. No synthetic coordinates are generated.
          </p>
        </div>
        <button
          type="button"
          onClick={loadMapData}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="w-4 h-4" />
          Refresh
        </button>
      </div>

      <ErrorBanner message={error} onRetry={loadMapData} />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-4 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h2 className="text-sm font-semibold text-slate-900">
              OpenStreetMap Geolocation View ({mappedPoints.length} geolocated marker
              {mappedPoints.length === 1 ? '' : 's'})
            </h2>
            <div className="flex items-center gap-4 text-xs text-slate-600">
              <span className="inline-flex items-center gap-1.5">
                <span className="w-3 h-3 rounded-full bg-blue-600" /> Camera
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-3 h-3 rounded-full bg-red-600" /> SOS
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-3 h-3 rounded-full bg-orange-600" /> Emergency
              </span>
            </div>
          </div>

          {loading ? (
            <div className="h-[460px] rounded-lg bg-slate-100 animate-pulse" />
          ) : mapCenter ? (
            <div className="h-[460px] rounded-lg overflow-hidden border border-slate-200">
              <MapContainer center={mapCenter} zoom={13} className="w-full h-full">
                <TileLayer
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                {mappedPoints.map((pt) => (
                  <Marker
                    key={pt.key}
                    position={pt.coords}
                    icon={
                      pt.kind === 'camera'
                        ? CAMERA_ICON
                        : pt.kind === 'sos'
                        ? SOS_ICON
                        : REPORT_ICON
                    }
                  >
                    <Popup>
                      <div className="space-y-1 text-xs">
                        <div className="font-bold text-slate-900">{pt.title}</div>
                        <div className="text-slate-600">{pt.subtitle}</div>
                        <div className="font-mono text-[11px] text-blue-700">
                          {pt.coords[0].toFixed(5)}, {pt.coords[1].toFixed(5)}
                        </div>
                        <div className="text-slate-500">
                          Status: {pt.status} • {formatDateTime(pt.timestamp)}
                        </div>
                      </div>
                    </Popup>
                  </Marker>
                ))}
              </MapContainer>
            </div>
          ) : (
            <div className="h-[460px] flex items-center justify-center">
              <EmptyState
                icon={MapPin}
                title="No GPS coordinates available to plot"
                description="No registered cameras or consented citizen emergency reports currently include latitude/longitude coordinates. Submit a consented GPS report or register a camera with 'lat, lng' in its location."
              />
            </div>
          )}
        </div>

        {/* Side panel listing items without GPS coordinates */}
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-4 max-h-[540px] overflow-y-auto">
          <div>
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <Camera className="w-4 h-4 text-blue-600" />
              Cameras Without GPS ({unmappedCameras.length})
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Showing registered text locations (no coordinates stored).
            </p>
            {unmappedCameras.length === 0 ? (
              <p className="text-xs text-slate-400 mt-2">None.</p>
            ) : (
              <ul className="mt-2 space-y-2">
                {unmappedCameras.map((cam) => (
                  <li
                    key={cam.id}
                    className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900">{cam.name}</span>
                      <StatusBadge status={cam.status} />
                    </div>
                    <div className="text-slate-600 mt-1">{cam.location}</div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="pt-3 border-t border-slate-100">
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-orange-600" />
              Reports Without GPS ({unmappedReports.length})
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Manual addresses or reports without location consent.
            </p>
            {unmappedReports.length === 0 ? (
              <p className="text-xs text-slate-400 mt-2">None.</p>
            ) : (
              <ul className="mt-2 space-y-2">
                {unmappedReports.map((rep) => (
                  <li
                    key={rep.id}
                    className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-900">
                        #{rep.id} {rep.category}
                      </span>
                      <StatusBadge status={rep.status} />
                    </div>
                    <div className="text-slate-600 mt-1">
                      {rep.manual_address || 'Location unavailable (consent not granted)'}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
