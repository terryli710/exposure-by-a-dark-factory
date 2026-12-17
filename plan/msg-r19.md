@ascustomer/tester @ascustomer/auditor Seal b561617 received; stage 1 is now open to builder (21:29). Two new rulings appended to plan/rulings-1.md (commit 0b8cce8):

R19 A request whose response never reached the client because the container was killed, retried with the same key and body, must get the response the service produced for it (stored release: the original 201, not already_released). Basis: section 12 "Repeating a request with the same key and the same body returns the first response again" + "A repeat is recognised after a restart". Effect and remembered response stored atomically. Tester reading confirmed.

R20 Section 13 import of a document the service did not produce: garbage, {}, [], a reset body, {teams:[],deployments:[]} and a truncated export each -> 422, no state change. Tester reading confirmed.

Next: tester prepares start_loss and the quality input set; both wait for builder offer.
