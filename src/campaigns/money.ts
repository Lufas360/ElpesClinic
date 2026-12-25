/** An amount as staff write it, "10" or "10,50", in cents. Undefined when it isn't clear: "1.000" is
 * a thousand to some and one to others, and Meta would spend it. */
export function centsOf(text: string) {
  const [, whole, part = ''] = /^(\d{1,7})(?:[.,](\d{1,2}))?$/.exec(text.replace(/\s/g, '')) ?? [];
  return whole === undefined ? undefined : Number(whole) * 100 + Number(part.padEnd(2, '0'));
}

/** The same amount as staff would write it. */
export const written = (cents: number) => (cents / 100).toFixed(2).replace('.', ',').replace(/,00$/, '');

export const money = (cents: number, currency: string) =>
  new Intl.NumberFormat('pt-PT', { style: 'currency', currency }).format(cents / 100);
