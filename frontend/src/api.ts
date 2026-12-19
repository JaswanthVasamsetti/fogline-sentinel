// The production build can point at an HTTP API stage ending in /api.
// Local development continues to use Vite's /api proxy.
export const API_BASE = (import.meta.env.VITE_API_BASE_URL || '/api').replace(/\/+$/, '');
