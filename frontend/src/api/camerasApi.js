import { apiClient } from './client';

export const camerasApi = {
  async list(params = {}) {
    const { data } = await apiClient.get('/api/cameras/', { params });
    return data;
  },

  async get(cameraId) {
    const { data } = await apiClient.get(`/api/cameras/${cameraId}`);
    return data;
  },

  async create(payload) {
    const { data } = await apiClient.post('/api/cameras/', payload);
    return data;
  },

  async update(cameraId, payload) {
    const { data } = await apiClient.patch(`/api/cameras/${cameraId}`, payload);
    return data;
  },

  async remove(cameraId) {
    await apiClient.delete(`/api/cameras/${cameraId}`);
  },
};
