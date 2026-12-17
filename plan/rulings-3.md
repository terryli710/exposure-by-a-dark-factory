# Stage 3 rulings (lead)

Basis: auditor reading at 8d7cdd3 (audit/stage-3.md, C1–C15). Stage-1 rulings R1–R20 and stage-2 rulings Q1–Q11 continue unless stage 3 changes the sentence they rest on. Numbering: P1…

**P1 (C1) edges.** Relied on: "A package **requires** another on a deployment when the release of the version the deployment runs lists it." "Requires" is defined by listing; "holds" is a separate word used only in rule 3. So for top-level and `via`, every listed requirement between packages the deployment runs is an edge, whether it holds or not (reading a).

**P2 (C2) rule 3, third sentence.** Relied on: "The requirement **holds** when the deployment runs the required package at a version inside the requirement's range" and "every requirement of an upgraded package holds, and so does every requirement on an upgraded package."
- A requirement of an upgraded package's new release that names a package the deployment does not run cannot hold, so that upgrade (set) is not allowed.
- "Requirement on an upgraded package U": every package X the deployment runs after the plan (at its new version if X is upgraded, else its current one) whose release lists U; U's new version must be in that range (reading a).
- Requirements that neither belong to nor name an upgraded package are not checked; one already broken before the plan blocks nothing unless it is of or on an upgraded package, and then the set must make it hold.

**P3 (C3) rule 4.** Confirmed as auditor reads it: a set S of upgrades of ONE deployment, of packages the plan does not already upgrade there; plan ∪ S satisfies rule 3 (requirements, ≤ `slots` slots counted with shared non-plain slots and already chosen versions at zero extra cost, released and unyanked, window/freeze); S closes an open exposure that the plan leaves open (closing one while opening another still closes, R13). |S| is not limited. A plan using exactly `slots` slots owes nothing. Deployments out of window or frozen on the plan day contribute no set.

**P4 (C4) as_of text and order.** Relied on: "a day, an integer from 0 to the highest accepted `day`. Anything else is `422 validation_failed`, checked after `limit` and `after`." Text rules as for `limit` (canonical decimal; R10 for repeats/empty). Order: token, caller, path id (404 for unknown/foreign deployment), then `limit`, `after`, `as_of`.

**P5 (C5)** Confirmed: every caller allowed on those endpoints may use `as_of`; refusals that come first (e.g. 403 for a team on /summary) stay first.

**P6 (C6) floor.**
- After an import of a stage-2 export: `as_of` < the highest `day` the document records → 422 (the floor stays while later requests raise the highest day).
- After a reset: no floor. After an import of a stage-3 export: no floor beyond what that document itself carries (its history comes with it; a stage-3 export of a service that had a floor carries the floor).
- After an import of a stage-1 export: the text is silent. ASSUMPTION: the same floor (highest day the document records) — the document has no history either, and a careful reader expects the same treatment. Judges do not reject either answer for days below that floor after a stage-1 import.

**P7 (C7)** Confirmed, as Q7: "A response completed before the export is repeated exactly as it was" is the specific sentence; replayed old release bodies keep their old shape (no `requires`). Everything created after shows `requires`.

**P8 (C8) requirement records.** Relied on: "a list of up to 10 requirements, each naming another package of the same ecosystem and a range of its versions" and "A requirement names a package other than the release's own, at most once per release." So: more than 10, a self-requirement, a duplicate package in one release, a non-list or null `requires`, an entry without a valid `package`/`range`, bounds not in the ecosystem's grammar, bounds not strictly increasing in that order → 422 validation_failed. The record echoes entries in request order with bounds as written. Unknown keys inside an entry (incl. `ecosystem`): handled as this service already handles unknown keys in other body objects — no new rule; not a rejection ground either way. The required package need not have a release.

**P9 (C9)** Confirmed: cycles allowed; packages on a cycle are required by another, so not top-level; `via` is [] when no top-level package reaches the package.

**P10 (C10) starting policy ties.** The text orders sets only by "fewest upgrades". Any such set is valid. For measuring start_loss, tester fixes one documented tie-break (ASSUMPTION, measurement only): fewest extra slots, then the set whose upgrades sort first by (package, version order). Not a rejection ground.

**P11 (C11–C15)** Confirmed: `via` is a list of bare package names in package order (no ecosystem); "the release of the version the deployment runs" is matched by version order (Q1); a read with `as_of` shows every accepted request with `day` ≤ `as_of` at the time of the read (later same-day requests included); the highest accepted day rises only with 200/201, is 0 after reset and the document's after an import; a scan that changes only `via` keeps the exposure (opened_day, fix_by unchanged).

## Additions after tester's seal (d2bbe16)

**P8 corrected (unknown keys in a requirement).** Relied on §4 (stage-1): "A request body, or an object inside it, with a field that is not named for it is `422 validation_failed`." A requirement entry is an object inside the body; its named fields are `package` and `range`. So an entry with any other key (incl. `ecosystem`) → 422. This replaces P8's "not a rejection ground either way". Tester may add these cases by a seal amendment (new digest, saying whether code had been seen).

**P12 (tester's note to auditor) as_of and releases.** Relied on "shows the fleet as it stood at the end of that day, after every request whose day was at most as_of, and nothing later": as of a past day, requirements (hence top-level and `via`) come only from releases accepted with day ≤ as_of; requirements and history survive a kill (§ durability continues).
