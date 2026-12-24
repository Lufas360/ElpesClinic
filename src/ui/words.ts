/** The words for each code of the contract, in the order staff choose from. A code without them fails
 * the build. Codes come from the server, so `label` says `unknown` for one this page doesn't know. */
export function words<Code extends string>(byCode: Record<Code, string>, unknown: string) {
  const options = Object.entries(byCode) as [Code, string][];
  const known = new Map<string, string>(options);
  return { options, label: (code: string) => known.get(code) ?? unknown };
}
