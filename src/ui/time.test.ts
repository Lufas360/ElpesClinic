import { describe, expect, it } from 'vitest';
import { lisbonDay, longDay, shownDay, since } from './time';

describe('since', () => {
  it.each([
    ['2026-09-24T08:59:30Z', 'Agora'],
    ['2026-09-24T09:00:30Z', 'Agora'], // a server clock slightly ahead
    ['2026-09-24T08:59:00Z', 'Há 1 min'],
    ['2026-09-24T08:01:00Z', 'Há 59 min'],
    ['2026-09-24T08:00:00Z', 'Hoje, 09:00'],
    ['2026-09-23T23:00:00Z', 'Hoje, 00:00'],
    ['2026-09-23T22:59:00Z', 'Ontem, 23:59'],
    ['2026-09-22T23:00:00Z', 'Ontem, 00:00'],
    ['2026-09-22T22:59:00Z', '22/09/2026'],
    ['2025-09-24T09:00:00Z', '24/09/2025'],
  ])('shows %s as "%s" at 10:00 in Lisbon', (instant, shown) => {
    expect(since(instant, Date.parse('2026-09-24T09:00:00Z'))).toBe(shown);
  });

  it.each([
    ['2026-03-29T12:00:00Z', '2026-03-29T23:30:00Z', 'Ontem, 13:00'], // the day had 23 hours
    ['2026-10-25T00:30:00Z', '2026-10-26T00:10:00Z', 'Ontem, 01:30'], // the day had 25 hours
  ])('counts days, not hours, when the clock changes', (instant, now, shown) => {
    expect(since(instant, Date.parse(now))).toBe(shown);
  });
});

it('takes the day from Lisbon, and shows it the Portuguese way', () => {
  expect(lisbonDay(Date.parse('2026-09-24T23:30:00Z'))).toBe('2026-09-25');
  expect(lisbonDay(Date.parse('2026-01-24T23:30:00Z'))).toBe('2026-01-24');
  expect(shownDay('2026-09-25')).toBe('25/09/2026');
  expect(longDay(Date.parse('2026-09-23T23:30:00Z'))).toBe('quinta-feira, 24 set 2026');
  expect(longDay(Date.parse('2026-02-01T12:00:00Z'))).toBe('domingo, 1 fev 2026');
});
