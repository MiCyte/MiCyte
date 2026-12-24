# Contributing to MiCyte

MiCyte is a database and its tools, meant to run on a machine you control. It is
**AGPL-3.0**: if you run a modified version where other people can reach it, they are
entitled to your source.

## Read this first: you are looking at a CUT

This repository is **generated**. It is exported from a larger private tree by a publisher
that runs a release gate over every file. A release clones this repository, **replaces
everything but `.git`** with the export, and adds ONE commit, `MiCyte <version>`, on top of the
history. That has one consequence that will otherwise waste your afternoon:

> **A change made only in this repository is undone by the next release.** Its commit stays in
> the history; its files are overwritten by the export.

So a pull request here is a *proposal*, not a merge. It is accepted by landing the same change
in the upstream tree and re-cutting — after which your change appears here, in the release that
carries it. That release commit is the maintainers': the publisher writes one commit per
release and does not carry each contributor's authorship into it, so your pull request is the
record of your contribution. We will say on it which release carried your change, and link the
release. If that trade is not acceptable to you, say so in the issue before you write the
patch; we would rather discuss the design than waste your work.

## Where a change belongs

| | |
|---|---|
| `micyte/` | the software. The only tree a contribution changes. |
| `micyte/tests/` | the suite. It runs in THIS checkout, with no host behind it. |
| `docs/` | contracts, standards, the wiki. |
| `scripts/` | the six tools that ship: the release gate, the archetype and package locks, the invariant audit and its repair, the publisher. |

Two rules hold the shape up, and both are enforced by tests upstream:

1. **`micyte` depends on nothing of the hoster's.** It installs on a machine that has no
   hosting application, no client, no account. A change that reaches for one is refused.
2. **Three registers, and they are not interchangeable.** A workbench **tool** renders against
   the document in focus. A **routine** is a condition-triggered writer, and its runner
   authorizes its writes. A **channel** is an outward-facing session surface, read-only by
   construction. Registering one as another is a `TypeError`, with the reason in the message —
   because a taxonomy nothing enforces is a naming convention.

## Running the tests

```
python -m pip install -e .
python -m pytest micyte/tests -q
ruff check micyte
```

The suite must pass in a bare checkout. If a test needs a host, a live store or a credential,
it does not belong here — that is the property that makes this repository checkable by you.

## Opening an issue

Use a form; they exist to collect the thing that is usually missing.

- **Defect** — what you expected, what happened, and the smallest input that produces it.
- **App** — which app, and what it did. An app is a declared set of tools; naming it
  is how a maintainer finds the right modules.

The single most useful sentence in a bug report is the one that tells us how to make the
failure happen. A report we cannot reproduce can be read, considered, and not fixed.

## Opening a pull request

- One concern per PR, and say which issue it answers.
- `<type>(<scope>): <summary>` for the commit subject — `feat` `fix` `refactor` `docs` `chore`
  `test` `ci`.
- A behaviour change arrives with a test that **fails before it and passes after**. Not a test
  that exercises the happy path: the one that would have caught the defect.
- Sign off your commits (`git commit -s`). It is the
  [Developer Certificate of Origin](https://developercertificate.org/) — a statement that you
  wrote the patch, or have the right to contribute it. There is no CLA; we are not asking for
  your copyright.

## What will be turned down, and why it is not personal

- A change that makes `micyte` need a host.
- A new dependency, unless it replaces more code than it adds.
- A refactor with no behaviour change and no test, in a tree somebody is actively working in.
- A fix to a symptom when the cause is one layer down. A default that makes a broken link look
  right is worse than the broken link, because now nobody can find it.
