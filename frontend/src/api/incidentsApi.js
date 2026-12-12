import { apiClient } from './client';

export const incidentsApi = {
  async list(params = {}) {
    const cleanParams = Object.fromEntries(
      Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
    );
    const { data } = await apiClient.get('/api/incidents/', { params: cleanParams });
    return data;
  },

  async get(incidentId) {
    const { data } = await apiClient.get(`/api/incidents/${incidentId}`);
    return data;
  },

  async create(payload) {
    const { data } = await apiClient.post('/api/incidents/', payload);
    return data;
  },

  async update(incidentId, payload) {
    const { data } = await apiClient.patch(`/api/incidents/${incidentId}`, payload);
    return data;
  },

  async updateStatus(incidentId, status) {
    const { data } = await apiClient.patch(`/api/incidents/${incidentId}/status`, { status });
    return data;
  },

  async remove(incidentId) {
    await apiClient.delete(`/api/incidents/${incidentId}`);
  },
};
