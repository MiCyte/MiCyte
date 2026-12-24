## What this changes, and why

<!-- One paragraph. The defect or the capability, not the diff. -->

Closes #

## The gate

<!-- `scripts/health_gate.sh` is the only verification that counts here. A commit is not a
     deploy, and a gate can print FAIL and still exit zero — so paste the verdict line. -->

```
GATE: PASS (<full-sha>, tree clean)
```

- [ ] The sha above is the sha of this branch's tip, and the tree was clean when it ran.
- [ ] Nothing else was running, and no file was edited while it ran.

## The test that would have caught this

<!-- Name it. A behaviour change with no failing-first test is a claim nothing resolves.
     "The suite still passes" is not this field. -->

## What this touches

- [ ] `micyte/` — **this is cut to a public repository.** No live id, no client, no secret.
- [ ] `fnd_app/` — the hosting application.
- [ ] A live datum write. If so: the backup, and the reader it was verified through.
- [ ] A surface. If so: the screenshot. For a visual change the screenshot IS the test.

## Anything an operator must decide

<!-- Architecture, billing or security. Say it here rather than deciding it in a diff. -->
