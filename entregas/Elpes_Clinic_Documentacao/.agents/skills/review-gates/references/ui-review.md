# G2 UI review protocol

Screenshots let us check what a written spec can't: whether a title is too small, a divider too dark, or spacing off by a few pixels. Pixel diffs don't work across different implementations, so a vision-capable reviewer compares the screenshots instead.

## Capturing screenshots (implementer)

- **Reference:** start the preview with `python3 -m http.server 4173 --bind 127.0.0.1 --directory frontend-preview`, then open `http://127.0.0.1:4173/#<route>`. The routes are `dashboard`, `agenda`, `mensagens`, `jornada`, `contactos` and `campanhas`.
- **Implementation:** the app route that corresponds to the same screen.
- **Matched state:**
  - same screen, same data and same open overlay or selection
  - clock frozen at 24 September 2026, Europe/Lisbon
  - synthetic fixtures only
  - desktop at 1440×900 and mobile at 390×844
- **Tools:** use `npm run shots -- <state>` once TEE-40 adds it. Until then, use `npx playwright screenshot --viewport-size "1440,900" --timezone Europe/Lisbon <url> <file>`, a short Playwright script for interactions, or your agent's browser tool. The preview's demo date is already fixed. The app must use its fixed-clock hook, and the preview's Google Fonts need a network connection.
- **Save** the files as `.gates/<dir>/ui/<state>-<ref|app>-<desktop|mobile>.png`.
- **Scope:** tell the reviewer exactly which regions this checkpoint built, for example "sidebar and page title only; the content area is not built yet".

## Reviewing (vision reviewer, fresh context)

Act as a perfectionist design reviewer. For each pair:

1. **Check that the states match.** If the two screenshots show different screens, data, selections or overlays, the verdict is `INVALID`. Say what differs so the states can be recaptured.
2. **Compare only the in-scope regions.** Don't report regions that aren't built yet.
3. **List every difference** in:
   - structure, and elements that are missing or extra
   - spacing and alignment
   - text size and weight, judged in proportion to each screenshot's size
   - colors against the tokens in `design.md`
   - borders, radii and bevels
   - icons
   - truncation and wrapping
   - focus, active and selected states
   - mobile layout, the bottom nav and horizontal overflow
4. **Record each difference** as a finding:
   - `severity`: `blocker` if it can be fixed in code (the default), or `note` if it can't be fixed or is intentional. Intentional differences are ones like fictional data, or a documented improvement over the preview in `design.md` or `docs/design/`.
   - `rule`: the related rule: `R-TOKENS` for any deviation from `design.md`, or `R-OVERLAYS`, `R-RESPONSIVE`, `R-A11Y`.
   - `location`: `<state> <viewport>: <region> (x≈<n>%, y≈<n>%)`.
   - `problem`: say what the reference shows and what the implementation shows, with an estimated size where relevant ("title ≈ 25px in reference, ≈ 20px here").
   - `fix`: a concrete CSS or markup change.

Return JSON matching `findings.schema.json`:
- `gate`: `"G2"`.
- `verdict`: `"PASS"` only if there are no blockers, `"CHANGES"` otherwise, or `"INVALID"` if the states didn't match.
- `failure_scenario`: an empty string.
