import '@testing-library/jest-dom/vitest';

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

// jsdom has no layout, and so nothing to scroll.
Element.prototype.scrollIntoView ??= () => {};
window.scrollTo = () => {};
