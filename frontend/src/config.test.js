const ENV_VAR = 'REACT_APP_API_BASE_URL';
const originalBaseUrl = process.env[ENV_VAR];

// config.js reads the env var at module scope, so each case re-imports it under
// a controlled value. This keeps the suite independent of any local .env file.
function loadConfig(baseUrl) {
  if (baseUrl === undefined) {
    delete process.env[ENV_VAR];
  } else {
    process.env[ENV_VAR] = baseUrl;
  }
  jest.resetModules();
  // eslint-disable-next-line global-require
  return require('./config');
}

afterEach(() => {
  if (originalBaseUrl === undefined) {
    delete process.env[ENV_VAR];
  } else {
    process.env[ENV_VAR] = originalBaseUrl;
  }
  jest.resetModules();
});

describe('apiUrl without a configured base URL', () => {
  it('keeps an absolute path relative', () => {
    const { apiUrl } = loadConfig('');

    expect(apiUrl('/api/health')).toBe('/api/health');
  });

  it('normalizes a path without a leading slash', () => {
    const { apiUrl } = loadConfig('   ');

    expect(apiUrl('api/health')).toBe('/api/health');
  });

  it('does not duplicate slashes for a normalized path', () => {
    const { apiUrl } = loadConfig(undefined);

    expect(apiUrl('/api/documents/upload')).toBe('/api/documents/upload');
  });
});

describe('apiUrl with a configured base URL', () => {
  it('prefixes the base URL', () => {
    const { API_BASE_URL, apiUrl } = loadConfig('http://127.0.0.1:8000');

    expect(API_BASE_URL).toBe('http://127.0.0.1:8000');
    expect(apiUrl('/api/health')).toBe('http://127.0.0.1:8000/api/health');
  });

  it('strips trailing slashes and pads a bare path', () => {
    const { apiUrl } = loadConfig('http://127.0.0.1:8000///');

    expect(apiUrl('api/health')).toBe('http://127.0.0.1:8000/api/health');
  });
});
