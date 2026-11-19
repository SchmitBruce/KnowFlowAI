const configuredBaseUrl = (process.env.REACT_APP_API_BASE_URL || '').trim();

export const API_BASE_URL = configuredBaseUrl.replace(/\/+$/, '');

export function apiUrl(path) {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}
