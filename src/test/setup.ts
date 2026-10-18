import '@testing-library/jest-dom/vitest';
import { beforeEach, afterEach, vi } from 'vitest';

beforeEach(() => {
  localStorage.clear();
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-09-24T09:00:00Z'));
});
afterEach(() => vi.useRealTimers());

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
