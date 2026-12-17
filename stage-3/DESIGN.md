# Dashboard design (GET /dashboard)

## Users and main task
The operations on-call engineer for a fleet of a few dozen to a few hundred deployments.
They open the page at the start of a shift or after an alert. The main task: see how much
risk the fleet carries today, and which exposures to act on first (exploited or overdue).
Then check the full list, by ecosystem, when planning upgrades with a team.

## Layout
- Header: product name, the token field (password type, always reachable), Open, and
  Refresh. Refresh is disabled until a successful open. The header stays one line on
  desktop and two short lines on a phone; it is the only control area.
- Summary cards (unfiltered fleet figures): day, risk, open exposures, overdue (amber),
  exploited open (red). After a Refresh, each card also shows how much the figure moved
  since the last read, so the person sees the trend and not only the level.
- "Act first": its own short list over all pages of exposures. It holds exploited and
  overdue items, sorted by exploited-and-overdue, then overdue days, then due day, at most
  8. Each item says why it is urgent ("Exploited and overdue 21 days", "Exploited — due day
  40") and names the deployment, package, version and advisory. On a phone it comes before
  the full list, so the first screen shows the summary and the top urgent items.
- "Open exposures": the exact list (container `exposures` holds only rows, in the
  service's order) with the ecosystem select. The select reloads only the rows. The summary
  stays unfiltered (Q8). On desktop it is a 6-column table. On a phone each row becomes a
  compact card: deployment + state badge, advisory + due day, package + version.

## States
| State | What the person sees |
|---|---|
| Before open | A welcome panel that explains what to type, and that the token stays in the request header and is never stored. |
| Loading | "Loading…" status text. Buttons stay usable. A later answer replaces an earlier one (sequence guard). |
| Wrong token (401/403) | A red message, "That token is not the operations token…". No fleet is shown, including a stale one from an earlier open (Q8). |
| Other error / service down | A separate problem message (element `problem`, not `dashboard-error`, which is only for a token that is not the ops token) with the reason. The fleet (summary cards, rows, Act first) is hidden, so nothing stale is shown. Refresh stays enabled and tries again with the token that opened the fleet. |
| Empty fleet / empty filter | Cards show zeros. The list shows "No open exposures" (for the filter, it names the ecosystem). "Act first" says nothing is exploited or overdue. |
| Filled | Cards, Act first, and the list. |

## Visual rules
- System font stack. Monospace only for versions. No external fonts, scripts or images.
- Colour carries meaning only together with words: red = exploited, amber = overdue,
  green = open. Each badge carries its word.
- No horizontal scrolling at 375 px (Q11). Long versions wrap anywhere inside their cell.
- Numbers are shown exactly. Integers are kept as strings from the raw JSON, and deltas are
  computed with BigInt.

## Realistic example
`seed_example.py` (see RUN.md): payments, warehouse, storefront and data teams.
Deployments such as pay-api-prod and ledger-prod. Packages in heron, wren, crane and plain,
with versions like 1:1.2.11.dfsg-2 and 3.0.13-1~deb1. Ten advisories EXP-2026-0114…0182 at
day 40.

## Revisions (screenshots at 375 and 1280 px, Playwright)
1. First look (filled): the table read well on desktop. On a phone each row card used five
   lines (version and due day each on their own line), so the list was very long.
   Exploited rows that were also overdue showed only "exploited", which hid the overdue
   state. Changed: phone cards use two columns (advisory | due, package | version), down
   to three lines. An "overdue" badge is added beside "exploited" when both hold (the
   `-state` badge keeps the single state word).
2. Second look (wren filter, wrong token, before open): the filter text names the
   ecosystem ("All 3 open exposures in wren"). The wrong-token state shows no fleet. The
   welcome panel explains the token. scrollWidth = 375 and 1280 at the two widths, with
   no external requests. Kept as is.
3. Third look (auditor's screen notes on 2a7713b, all states again at 375 and 1280 px):
   after a failed read that was not a token refusal, the earlier fleet stayed visible under
   the problem message, against the "service down" row above. Now the fleet is hidden and
   Refresh brings it back. The empty list said its message twice ("Nothing to show" in the
   sub-heading and "No open exposures" below the rows). Now it is said once, by the text
   outside the `exposures` container, and the sub-heading is hidden. "Overdue 1 days" now
   reads "Overdue 1 day". The problem text now puts the browser's reason in parentheses
   ("The fleet could not be read (Failed to fetch). Try Refresh in a moment.").
