import { apiClient } from './client';

export const analyticsApi = {
  async getDashboard(days = 14, weeks = 8) {
    const { data } = await apiClient.get('/api/analytics/dashboard', {
      params: { days, weeks },
    });
    return data;
  },

  async getHealth() {
    const { data } = await apiClient.get('/health');
    return data;
  },
};
