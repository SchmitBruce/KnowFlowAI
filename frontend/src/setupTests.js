import '@testing-library/jest-dom';
import { TextDecoder, TextEncoder } from 'util';

// jsdom does not always expose the encoding globals that fetch/SSE parsing uses.
if (typeof global.TextEncoder === 'undefined') {
  global.TextEncoder = TextEncoder;
}
if (typeof global.TextDecoder === 'undefined') {
  global.TextDecoder = TextDecoder;
}

// `send()` deliberately starts streaming without blocking the click, so its
// state updates land after the event's act() scope closes. React then warns once
// per update (dozens per streamed answer) while the tests still assert the
// settled UI. Filter that single warning; every other console.error still fails
// the run as usual.
const originalConsoleError = console.error;

beforeAll(() => {
  console.error = (...args) => {
    const first = args[0];
    if (typeof first === 'string' && first.includes('not wrapped in act')) return;
    originalConsoleError(...args);
  };
});

afterAll(() => {
  console.error = originalConsoleError;
});
