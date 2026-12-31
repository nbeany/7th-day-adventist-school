import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

// DRF's paginated list endpoints wrap results as
// { count, next, previous, results: [...] }. Every page in this app still
// expects a bare array from a list call, so unwrap it in one place rather
// than touching every page that lists something. Anything that isn't a
// paginated envelope (custom actions, single objects, errors) passes
// through unchanged.
export function unwrapPaginatedResponse<T = any>(data: T): T {
  if (
    data &&
    typeof data === 'object' &&
    Array.isArray((data as any).results) &&
    'count' in (data as any)
  ) {
    return (data as any).results;
  }
  return data;
}

// One refresh at a time. A refresh token works only once, so when several
// requests expire together they must share a single refresh - otherwise the
// second one is refused and signs the person out.
let refreshing: Promise<string> | null = null;

function refreshAccessToken(): Promise<string> {
  refreshing ??= (async () => {
    const used = localStorage.getItem('refresh_token');
    try {
      const { data } = await axios.post(`${API_BASE_URL}/token/refresh/`, { refresh: used });
      localStorage.setItem('access_token', data.access);
      localStorage.setItem('refresh_token', data.refresh);
      return data.access as string;
    } catch (error) {
      // Another tab may have refreshed first; use what it stored.
      const access = localStorage.getItem('access_token');
      if (access && localStorage.getItem('refresh_token') !== used) return access;
      throw error;
    }
  })().finally(() => { refreshing = null; });
  return refreshing;
}

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('access_token');
    if (token && config.headers) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

api.interceptors.response.use(
  (response) => {
    const data = response.data;
    if (data && typeof data === 'object' && Array.isArray(data.results) && 'count' in data) {
      (response as any).pagination = {
        count: data.count,
        next: data.next,
        previous: data.previous,
      };
    }
    response.data = unwrapPaginatedResponse(data);
    return response;
  },
  async (error) => {
    const originalRequest = error.config;

    // If error is 401 and we haven't retried yet
    // (a rejected sign-in is the answer, not an expired session)
    if (error.response?.status === 401 && !originalRequest._retry && originalRequest.url !== '/token/') {
      originalRequest._retry = true;

      if (!localStorage.getItem('refresh_token')) {
        window.location.href = '/login';
        return Promise.reject(error);
      }
      try {
        originalRequest.headers.Authorization = `Bearer ${await refreshAccessToken()}`;
      } catch (refreshError: any) {
        // Signed out only when the server refuses, not when the network drops.
        if (refreshError.response) {
          localStorage.removeItem('access_token');
          localStorage.removeItem('refresh_token');
          window.location.href = '/login';
        }
        return Promise.reject(refreshError);
      }
      return api(originalRequest);
    }
    return Promise.reject(error);
  }
);

export default api;
