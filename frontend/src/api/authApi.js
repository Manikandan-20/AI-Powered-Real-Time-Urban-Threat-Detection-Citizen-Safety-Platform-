import { apiClient } from './client';

export const authApi = {
  async login(email, password) {
    const { data } = await apiClient.post('/api/auth/login', { email, password });
    return data;
  },

  async register(full_name, email, password) {
    const { data } = await apiClient.post('/api/auth/register', {
      full_name,
      email,
      password,
    });
    return data;
  },

  async getMe() {
    const { data } = await apiClient.get('/api/auth/me');
    return data;
  },
};
