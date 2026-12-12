import { apiClient } from './client';

export const emergencyApi = {
  async submitSos(payload) {
    const { data } = await apiClient.post('/api/emergency/sos', payload);
    return data;
  },

  async submitReport(payload) {
    const { data } = await apiClient.post('/api/emergency/report', payload);
    return data;
  },

  async getMyReports(params = {}) {
    const { data } = await apiClient.get('/api/emergency/my-reports', { params });
    return data;
  },

  async listAllReports(params = {}) {
    const cleanParams = Object.fromEntries(
      Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined && v !== false)
    );
    const { data } = await apiClient.get('/api/emergency/reports', { params: cleanParams });
    return data;
  },

  async getReport(reportId) {
    const { data } = await apiClient.get(`/api/emergency/reports/${reportId}`);
    return data;
  },

  async updateStatus(reportId, status) {
    const { data } = await apiClient.patch(`/api/emergency/reports/${reportId}/status`, { status });
    return data;
  },
};
