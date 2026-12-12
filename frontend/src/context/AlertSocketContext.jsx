import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import toast from 'react-hot-toast';
import { alertsApi } from '../api/alertsApi';
import { WS_BASE_URL } from '../api/client';
import { ROLES } from '../utils/constants';
import { formatLabel } from '../utils/formatters';
import { useAuth } from './AuthContext';

const AlertSocketContext = createContext(null);

export function AlertSocketProvider({ children }) {
  const { user, token, isAuthenticated } = useAuth();
  const [wsStatus, setWsStatus] = useState('disconnected'); // disconnected | connecting | connected
  const [unreadCount, setUnreadCount] = useState(0);
  const [latestAlert, setLatestAlert] = useState(null);

  const wsRef = useRef(null);
  const reconnectTimerRef = useRef(null);
  const pingTimerRef = useRef(null);
  const attemptRef = useRef(0);

  const isPrivileged =
    isAuthenticated &&
    user &&
    (user.role === ROLES.ADMIN || user.role === ROLES.OPERATOR);

  const refreshUnreadCount = useCallback(async () => {
    if (!isPrivileged) {
      setUnreadCount(0);
      return;
    }
    try {
      const res = await alertsApi.getUnreadCount();
      setUnreadCount(res.unread_count ?? 0);
    } catch {
      // Keep current count on transient polling failure
    }
  }, [isPrivileged]);

  useEffect(() => {
    refreshUnreadCount();
  }, [refreshUnreadCount]);

  useEffect(() => {
    if (!isPrivileged || !token) {
      setWsStatus('disconnected');
      return undefined;
    }

    let cancelled = false;

    const cleanupTimers = () => {
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      if (pingTimerRef.current) {
        clearInterval(pingTimerRef.current);
        pingTimerRef.current = null;
      }
    };

    const connect = () => {
      if (cancelled) return;
      cleanupTimers();
      setWsStatus('connecting');

      const wsUrl = `${WS_BASE_URL}/ws/alerts?token=${encodeURIComponent(token)}`;
      const socket = new WebSocket(wsUrl);
      wsRef.current = socket;

      socket.onopen = () => {
        if (cancelled) return;
        attemptRef.current = 0;
        setWsStatus('connected');
        pingTimerRef.current = setInterval(() => {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send('ping');
          }
        }, 25000);
      };

      socket.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          if (payload?.event === 'new_alert' && payload.data) {
            const alert = payload.data;
            setLatestAlert(alert);
            setUnreadCount((prev) => prev + 1);

            const isCritical = alert.severity === 'CRITICAL';
            const toastMsg = `${formatLabel(alert.alert_type)} (${alert.severity}): ${alert.message}`;
            if (isCritical) {
              toast.error(toastMsg, { duration: 6000 });
            } else {
              toast(toastMsg, { duration: 4500 });
            }
          }
        } catch {
          // Ignore malformed frame
        }
      };

      socket.onerror = () => {
        // Error triggers onclose; handled there
      };

      socket.onclose = () => {
        cleanupTimers();
        if (cancelled) return;
        setWsStatus('disconnected');
        const delayMs = Math.min(30000, 1500 * 2 ** Math.min(attemptRef.current, 4));
        attemptRef.current += 1;
        reconnectTimerRef.current = setTimeout(connect, delayMs);
      };
    };

    connect();

    return () => {
      cancelled = true;
      cleanupTimers();
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [isPrivileged, token]);

  const value = {
    wsStatus,
    unreadCount,
    setUnreadCount,
    latestAlert,
    refreshUnreadCount,
  };

  return (
    <AlertSocketContext.Provider value={value}>
      {children}
    </AlertSocketContext.Provider>
  );
}

export function useAlertSocket() {
  const ctx = useContext(AlertSocketContext);
  if (!ctx) {
    throw new Error('useAlertSocket must be used inside AlertSocketProvider');
  }
  return ctx;
}
