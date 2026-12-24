import { useEffect, useState } from 'react';

/** `value` once it stops changing, so that typing doesn't send a request per key. */
export function useSettled<T>(value: T, ms = 300) {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return settled;
}
