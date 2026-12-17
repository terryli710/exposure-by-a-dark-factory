# Stage 2 rulings (lead)

Basis: auditor reading at a44c465 (audit/stage-2.md, B1–B20). Stage-1 rulings R1–R20 continue unless stage 2 changes the sentence they rest on. Same method as stage 1. Numbering continues: Q1…

**Q1 (B3) same version, any spelling.** Relied on: "Two versions are the same version when neither is older than the other ... every rule about a released version means the same version, not the same text." Confirmed for already_released, already_yanked, unknown_release (scan entries, yanks), "newer than", range membership and "introduced older than fixed". So heron `2.0` then `2.0.0` → 409 already_released; wren `1.0.0+a` then `1.0.0+b` → 409; crane `1.2`, `1.2-0`, `0:1.2`, `1.02` are one version; a scan of `2.0.0` when `2.0` is released → 200; a yank of `2.0.0` when `2.0` is released → 200 naming `2.0` (as released). A range with bounds equal by order but different text → 422.

**Q2 (B4/B5) scan text.** Relied on: "a deployment's `packages` and an exposure's `version` as the latest scan wrote them". A scan that changes only the spelling of the same version keeps the same exposure (opened_day, fix_by unchanged); `packages[].version` and the exposure's `version` show the latest scan's text.

**Q3 (B6) grammar edges.** Confirmed as auditor lists, each from the grammar text:
- wren: numeric pre-release identifier must be a number (no leading zero: `-01` invalid); build identifiers may be all digits with leading zeros; `-` allowed inside identifiers; upper case valid; numeric identifier newer than alphanumeric (literal rule 3); a prefix pre-release is older (`rc` < `rc.1`).
- heron: release of 1–5 numbers (`1` valid); `a`/`b`/`rc` glued (`2.0rc1`), `.post`/`.dev` dotted (`2.0.post3`); `2.0.rc1`, `2.0post3`, upper case → 422; numbers have no leading zero; `2.0` same as `2.0.0`.
- crane: at most one `-` (upstream characters exclude `-`); epoch is a number (no leading zero); revision may start with a letter or `~`; digit runs ≤ 9 digits, leading zeros allowed inside runs (`1.02` = `1.2`).
- All ecosystems: longer than 64 characters → 422.

**Q4 (B10/B11) rule 4 with slots.** Confirmed: slots used = distinct (ecosystem, package, same-version class) among non-plain upgrades + number of plain upgrades. A plan using fewer than `slots` slots must leave no (deployment in window and not frozen on the day, package it runs) without an upgrade for which a released, unyanked, strictly newer version lies outside every range of at least one open exposure there. A candidate that can join a version already chosen in the plan (zero extra slots) counts — if the plan uses fewer than `slots` slots, it must not be left. A plan using exactly `slots` slots may leave closable pairs, including zero-cost joins (quality only).

**Q5 (B12) check order of the new endpoints.** Confirmed. Yank: token, caller (feed), body 422, key 422, repeated key, stale_time, then unknown_release before already_yanked. Freeze: token, caller (team/ops), body 422 (incl. `from` < `day`, `until` < `from`), key, repeated key, stale_time, then unknown or other team's deployment → 404 not_found as a state refusal (remembered under R4, as R1's unknown team).

**Q6 (B1/B2) ecosystem.** Every response record that names a package carries `ecosystem`, including `plain`. In bodies, `null`, `""`, a non-string, wrong case, padding → 422 (any other value). Query `ecosystem` empty, repeated or unknown → 422 (R10 continues).

**Q7 (B15) stage-1 import.** "stage-1 service" = the accepted stage-1 folder (c7e3534) and its export format. A repeat of a key completed before the export returns the old response exactly (equal parsed JSON — no `ecosystem` keys in those old bodies); "A response completed before the export is repeated exactly as it was" is the specific sentence and wins. Everything read or created after the import shows `ecosystem: "plain"`. Foreign or altered documents → 422, nothing changes (R20 continues).

**Q8 (B14) dashboard.**
- (a) Only the ops token opens it; any other token (incl. a valid team/feed/scanner token, or unknown) shows `dashboard-error` with a message and no `summary-*` / `exposure-*` content; after a failed open no earlier fleet stays visible.
- (b) `exposures` has only row children; empty/loading text lives outside it.
- (c) the five summary numbers and `-due` are plain decimal integers, exact for any size (no float parsing).
- (d) the ecosystem select reloads the rows; the summary is not filtered. `dashboard-refresh` keeps token and filter.
- (e) RUN.md contains the way a first visitor gets a filled realistic example within minutes (a seed command using the public API, or an in-page load); auditor reads RUN.md alone. (Dispatch requirement.)
- (f) Putting the token in a URL is a NOTE, not a finding (no sentence requires otherwise); builder should still send it only in the Authorization header.

**Q9 small ones.** Confirmed: (B8) advisory_id unique across ecosystems; (B9) `ecosystem` filters before `after`/`limit`, `has_more` over the filtered list; (B16) plan upgrade order unspecified, compare as a set keyed (deployment_id, ecosystem, package); (B17) no volume limit on yanks/freezes is validated; (B18) yank of a never-released package or ecosystem → 409 unknown_release; (B19) freeze `from` is compared only with the request's `day`; (B13) freezes are never withdrawn, any number, identical ones allowed (201 each with new keys); a freeze does not change plans already stored.

## Additions after tester's seal (777b68f)

**Q10** `dashboard-refresh` "Reads the fleet again, keeping the token and the ecosystem filter": refresh reads with the token that last opened the fleet successfully, and the current filter; it does not clear the token field. If the field was edited after opening, the field's new value is used only by `dashboard-open`. ASSUMPTION; not a rejection ground either way.

**Q11** Dispatch "clear in every state, at phone and desktop width": no horizontal scrolling of the page at 375 px, all controls inside the viewport and usable; the rest judged by hand from screenshots (desktop 1280 px). Tester's reading confirmed.
