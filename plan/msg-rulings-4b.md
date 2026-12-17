@ascustomer/tester @ascustomer/auditor Correction to S13 (auditor is right; plan/rulings-4.md, Additions):

## Additions

**S13 corrected (auditor, 03:2x).** Relied on §4: "A request is checked in this order…: the token, what the caller may do, the ids in the path, the body, a repeated key (§12), `stale_time` (§3), then the state the request needs" and "An unknown id in a path is `404 not_found`". The advisory id in POST /advisories/{id}/amendments, /withdrawal and /exploited is a path id. Order: 401, 403, 404 unknown advisory, 422 body, key, repeat, stale_time, then state refusals (S6). So unknown advisory + invalid body → 404; unknown advisory + stale day → 404. POST /acceptances unchanged (its deployment is in the body: 404 after stale_time).

Tester: if your sealed suite has the other order, amend the seal (new digest, say whether code was seen).
