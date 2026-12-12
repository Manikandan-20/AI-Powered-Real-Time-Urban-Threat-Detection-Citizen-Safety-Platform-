import { apiClient } from './client';

export const usersApi = {
  async list(params = {}) {
    const { data } = await apiClient.get('/api/users/', { params });
    return data;
  },

  async create(payload) {
    const { data } = await apiClient.post('/api/users/', payload);
    return data;
  },

  async update(userId, payload) {
    const { data } = await apiClient.patch(`/api/users/${userId}`, payload);
    return data;
  },
};
