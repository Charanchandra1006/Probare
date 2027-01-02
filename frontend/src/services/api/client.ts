import axios from 'axios';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';

export type SessionOwner = Readonly<{
  sessionId: string;
  userId: string;
  orgId: string | null;
  current: () => boolean;
  token: () => Promise<string | null>;
}>;

// A transport belongs to exactly one verification or mounted workspace.
export function createClient(owner: SessionOwner, signal: AbortSignal, denied: (status: number) => void) {
  const assertCurrent = () => {
    if (signal.aborted || !owner.current()) throw new axios.CanceledError('Session changed');
  };
  const apiClient = axios.create({ baseURL: API_URL, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } });
  apiClient.interceptors.request.use(async config => {
    assertCurrent();
    config.signal = signal;
    const send = axios.getAdapter(config.adapter);
    config.adapter = async request => {
      assertCurrent();
      try {
        return await send(request);
      } catch (error) {
        // Retry only a lost response for a claimed JSON operation, with the
        // same serialized bytes, key and still-current account/project.
        const path = request.url || '';
        const claimed = request.method === 'post'
          ? /^\/projects\/[^/]+\/(bulk\/?|quality-events(\/[^/]+\/(transitions|rebuttal(\/decision)?|rca|corrective-actions|effectiveness-review))?)$/.test(path)
          : request.method === 'patch' && /^\/projects\/[^/]+\/(quality-events|corrective-actions)\/[^/]+$/.test(path);
        if (!claimed || !request.headers['Idempotency-Key'] || !axios.isAxiosError(error)
            || error.response || error.code !== 'ERR_NETWORK') throw error;
        assertCurrent();
        return send(request);
      }
    };
    let token: string | null;
    try {
      token = await owner.token();
    } catch {
      token = null;
    }
    assertCurrent();
    if (!token) {
      denied(401);
      throw new Error('Session unavailable. Please sign in again.');
    }
    config.headers.Authorization = 'Bearer ' + token;
    if (config.data instanceof FormData && config.headers) {
      if (typeof (config.headers as any).delete === 'function') {
        (config.headers as any).delete('Content-Type');
      } else {
        delete config.headers['Content-Type'];
      }
    }

    if ((config.method === 'post' || config.method === 'patch' || config.method === 'put') && !config.headers['Idempotency-Key']) {
      // Use crypto.randomUUID() if available, fallback to a simple generator
      const getUUID = () => {
        if (typeof crypto !== 'undefined' && crypto.randomUUID) {
          return crypto.randomUUID();
        }
        return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
          const r = Math.random() * 16 | 0, v = c === 'x' ? r : (r & 0x3 | 0x8);
          return v.toString(16);
        });
      };
      config.headers['Idempotency-Key'] = getUUID();
    }

    return config;
  });

  apiClient.interceptors.response.use(response => {
    assertCurrent();
    return response;
  }, error => {
    assertCurrent();
    if (error.response) {
      const status = error.response.status;
      if (status === 401 || status === 403) {
        denied(status);
        return Promise.reject(error);
      } else if (status === 409) {
        console.error('CONCURRENT_MODIFICATION: Another user modified this record.');
        window.dispatchEvent(new CustomEvent('probare:toast', {
          detail: {
            type: 'warning',
            title: 'Concurrent Modification',
            description: 'This request conflicts with saved data. Review the refreshed record before trying again.'
          }
        }));
      } else if (status === 413) {
        window.dispatchEvent(new CustomEvent('probare:toast', {
          detail: {
            type: 'warning',
            title: 'File Too Large',
            description: error.response.data?.error?.message || 'The uploaded payload exceeds the maximum allowed limit.'
          }
        }));
      } else if (status === 429) {
        const retryAfter = error.response.headers?.['retry-after'] || error.response.data?.error?.retry_after_seconds;
        window.dispatchEvent(new CustomEvent('probare:toast', {
          detail: {
            type: 'warning',
            title: 'Too Many Requests',
            description: retryAfter
              ? `Rate limit reached. Please retry in ${retryAfter}s.`
              : 'Rate limit reached. Please wait a moment and try again.'
          }
        }));
      } else if (status === 504) {
        window.dispatchEvent(new CustomEvent('probare:toast', {
          detail: {
            type: 'error',
            title: 'Request Timed Out',
            description: 'The server took too long to respond. Please try again.'
          }
        }));
      } else if (status === 503 || status === 502) {
        window.dispatchEvent(new CustomEvent('probare:toast', {
          detail: { type: 'error', title: 'Service Unavailable', description: 'The backend service is temporarily unavailable. Please try again.' }
        }));
      }
    } else if (error.request) {
      // Network error - no response received
      window.dispatchEvent(new CustomEvent('probare:toast', {
        detail: { type: 'error', title: 'Network Error', description: 'Unable to reach the server. Check your connection.' }
      }));
    }
    return Promise.reject(error);
  });
  return apiClient;
}
