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
- Status line under the header: the fleet day and the age of the figures ("Figures read
  10:54:24 (3 min ago)", updated every 15 s, amber after 10 minutes).
- "Act first": its own short list over all pages of exposures. It holds exploited and
  overdue items, sorted by exploited-and-overdue, then overdue days, then due day, at most
  8. Each item says why it is urgent ("Exploited and overdue 21 days", "Exploited — due day
  40"), names the deployment, package, version and advisory, and says where it stands:
  "1 of 7 urgent · row 5 of 20 · show row →". Choosing an item (click, Enter or Space)
  scrolls to its row in the list and highlights it. When the row is not in the list (the
  list shows only the first 50, or another ecosystem is chosen), the item says so and why.
- Filter bar: the "Open exposures" heading, the ecosystem select, and the state counts of
  the chosen ecosystem over every exposure read ("20 open in all ecosystems · 7 exploited ·
  3 overdue"). On desktop it heads the list; on a phone it comes above Act first, so the
  order is summary cards, filter and counts, Act first, then the list.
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
| Other error / service down | A separate problem message (element `problem`, not `dashboard-error`, which is only for a token that is not the ops token) with the reason. Stage 4: the figures of the last good read stay, greyed (cards, counts, Act first, list and trend), and the change deltas are hidden. The status line says "Greyed figures are from the last good read, 10:54:24 (3 min ago); the read at 10:57:40 failed", and the age keeps ticking. "Show the next 50" is disabled. Refresh stays enabled and tries again with the token that opened the fleet. If the first open fails this way, the welcome panel stays. A wrong token still shows no fleet (Q8). |
| Refreshing after an error | The problem message and the greyed layout stay in place while "Reading the fleet again…" shows; nothing moves until the answer arrives. Then the figures fill in and the problem message goes. |
| Empty fleet / empty filter | Cards show zeros. The list shows "No open exposures" (for the filter, it names the ecosystem). "Act first" says nothing is exploited or overdue. |
| Filled | Cards, filter bar with counts, Act first, and the list. |
| Act-first item chosen | Its row is highlighted (amber outline) and scrolled to the middle of the screen; or the item says why the row is not in the list. |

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
4. Fourth look (auditor's screen notes N3, carried from stage 2; all states again at 375
   and 1280 px: before open, wrong token, filled, Act-first jump, row not in the list,
   wren filter, service down, refreshing after the error, recovered). Act-first items now
   lead to their row and say "n of N" (their place among the urgent items and in the full
   list). On a phone the filter and the state counts stand above Act first. A failed read
   after a good one keeps the layout with blank figures instead of collapsing the page,
   and a refresh from that state keeps everything in place until the answer arrives
   (measured: the layout's top is at the same y before and during the refresh). The age
   of the figures is shown and turns amber after 10 minutes. Found and changed in this
   look: the age line began with a lone "·" when the status was empty (service down);
   the separator now appears only after a status. scrollWidth = 375 and 1280 in every
   state; no request leaves the service; no console errors.

## Stage 4 (users look for: accepted risk, what moved, the rest of the list)
Fixed parts kept exactly: the `exposures` container holds the first 50 rows in the service's
order, with the same testids; the summary cards and state texts are unchanged (S12).
- Accepted risk: a row whose exposure is accepted carries an "accepted to N" badge beside
  its state (never inside the state text). The counts line adds "· N accepted". In Act
  first, an exploited exposure that is accepted goes last, saying "Exploited — risk
  accepted until day N", in a muted style, so it is not taken for work to do today.
- Rows beyond 50: "Show the next 50" under the fixed list reads `/exposures?after=` into a
  separate block, with a note such as "Rows 1–100 of 412"; it follows the ecosystem chosen.
- Risk trend: a line of the risk at the end of each of the last 14 days (`/summary?as_of=`),
  with "Risk, day 27 to 40: 32,577 → 89,147 (▲ +56,570)". It sits under the cards on
  desktop, and under Act first on a phone.
- Phone: Act first shows the 3 most urgent items and a "Show all N" button.

Revisions (screenshots at 375 and 1280 px, Playwright in a container; run/builder/shots/v4.py):
1. First stage-4 screen: the accepted badge, the next-50 button and the greyed stale state
   are present. Seen: a stray "·" when the status text is empty, and no sign of how the risk
   moved. Changed: the separator is drawn by CSS only between two texts; the 14-day risk
   trend is added.
2. The trend pushed Act first below the fold on the phone. Changed: the trend moved inside
   the layout after Act first on the phone; cards in 3 columns with Risk spanning 2; unchanged
   deltas hidden on the phone.
3. After a failed read, the counts line still looked current. Changed: it is greyed with the
   other figures. Checked at both widths: no horizontal scroll at 375 px, no console errors,
   the 3 urgent items and "Show all N" are above the fold, "Show the next 50" adds rows 51-100
   and 101-150 on a 300-deployment fleet.

## Stage-4 fix (lead's screen notes on 4be71fa)
- Rows carry an "amended day N" badge when their advisory was amended. The counts line adds
  "· N advisories withdrawn (fleet)" when any were withdrawn. Both come from GET
  /dashboard/notes (ops token), beside the fixed parts, which are unchanged.
- Each Act-first item says what to do: "Move <package> to <version>" (the oldest released,
  unyanked version outside the advisory's ranges), or "No fixed release yet: watch the feed".
  Its head says how late the item is: "Exploited and 21 days overdue", or "Exploited — due
  day 40".
- A failed read says it in plain words: "The fleet could not be read: the service did not
  answer. Try Refresh in a moment." It no longer shows the browser's "(Failed to fetch)".
- Phone order: the risk trend comes first, then the filter and counts, then Act first, then
  the list. There is no gap between Act first and the list on an empty screen (row-gap 0, one
  margin rule).

Revisions (Playwright in a container, run/builder/shots/n4.py, example loaded by seed_example.py):
1. Act lines were present and the trend was first on the phone: Act first starts at y 653 of
   812, and there is no horizontal scroll at 375 or 1280. Seen: "21 days overdue" stood twice
   in each item, in the head and in the action line. Changed: the head carries the lateness
   ("Exploited and 21 days overdue") and the action line only the move.
2. Rechecked at both widths: the action lines read "Move tlscore to 1.1.1w-1"; the amended
   badges show; the error words are as above with all reads failing; and there are no
   console errors.
3. (revision 3, auditor note on 4ee6748) The withdrawn count never showed. The page's reader
   hands every integer over as a string, so the check for a JSON number always failed.
   Changed: the count is compared as text and shown when it is 1 or more. Checked at 375 and
   1280 px with one advisory of the example withdrawn: "… · 2 accepted · 2 advisories
   withdrawn (fleet)". Regression tests: a page check, and a browser test at both widths
   (passes in the df-harness-runner image, skipped where no browser starts).
