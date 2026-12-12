import { apiClient } from './client';

export const videoApi = {
  async upload(file, cameraId, onUploadProgress) {
    const formData = new FormData();
    formData.append('file', file);
    if (cameraId !== null && cameraId !== undefined && cameraId !== '') {
      formData.append('camera_id', String(cameraId));
    }
    const { data } = await apiClient.post('/api/video/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
      onUploadProgress,
    });
    return data;
  },

  async getModelsStatus() {
    const { data } = await apiClient.get('/api/video/models/status');
    return data;
  },

  async listJobs(params = {}) {
    const { data } = await apiClient.get('/api/video/jobs', { params });
    return data;
  },

  async getJob(jobId) {
    const { data } = await apiClient.get(`/api/video/jobs/${jobId}`);
    return data;
  },

  async triggerProcess(jobId) {
    const { data } = await apiClient.post(`/api/video/jobs/${jobId}/process`);
    return data;
  },

  async fetchEvidenceBlobUrl(evidencePath) {
    if (!evidencePath) return null;
    const filename = String(evidencePath).replace(/\\/g, '/').split('/').pop();
    const response = await apiClient.get(`/api/video/evidence/${encodeURIComponent(filename)}`, {
      responseType: 'blob',
    });
    return URL.createObjectURL(response.data);
  },
};
