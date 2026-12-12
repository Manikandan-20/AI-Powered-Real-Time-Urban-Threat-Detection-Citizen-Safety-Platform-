import { apiClient } from './client';

export const alertsApi = {
  async list(params = {}) {
    const cleanParams = Object.fromEntries(
      Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined && v !== false)
    );
    const { data } = await apiClient.get('/api/alerts/', { params: cleanParams });
    return data;
  },

  async getUnreadCount() {
    const { data } = await apiClient.get('/api/alerts/unread-count');
    return data;
  },

  async markAsRead(alertId) {
    const { data } = await apiClient.patch(`/api/alerts/${alertId}/read`);
    return data;
  },

  async markAllRead() {
    const { data } = await apiClient.patch('/api/alerts/read-all');
    return data;
  },
};
