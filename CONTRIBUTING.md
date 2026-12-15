# Contributing

The most useful contribution is a traceable case where the method helped, failed, or selected the wrong boundary.

## Before opening an issue

1. Remove confidential company information and personal data.
2. Record the skill version, model, date, evidence cutoff, and search access.
3. Preserve the original prompt and output.
4. Say whether the failure concerns method, boundary, evidence, tools, or human rendering.
5. Include the strongest omitted node, edge, bypass, or counterexample you can name.

Do not submit copyrighted report bodies, API keys, browser sessions, or private datasets. Link to public sources and summarize them in your own words.

Treat every GitHub issue, discussion, and pull request as permanently public. Do not submit confidential, personal, credential-bearing, or otherwise non-public material.

## Pull requests

Keep changes narrow. A new universal rule should fix a repeated cross-domain failure or protect an important invariant. Domain-specific details normally belong in an example or reference, not in the core `SKILL.md`.

Run `python -B scripts/prepublish_check.py` (or `scripts/prepublish-check.ps1` on Windows PowerShell) before opening a pull request.

## Public push checks

Set the repository's commit email to the GitHub-provided noreply address for your account. From the repository root, enable the tracked pre-push hook after checking for any existing hook configuration:

```sh
git config --show-origin --get core.hooksPath
git config --local core.hooksPath .githooks
```

If you already use custom hooks, keep them and call `python -B scripts/check_noreply.py --pre-push REMOTE_URL` from your existing pre-push hook with Git's ref updates on standard input. Replace `REMOTE_URL` with the hook's second argument.

The check requires Python and a full Git checkout. It rejects a push if any newly published commit has an author or committer email outside `users.noreply.github.com`. It reports the commit and field without echoing the email. GitHub CI also checks push and pull request commit ranges for `main`.

