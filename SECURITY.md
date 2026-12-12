# Security Policy

## Supported versions

Only the latest version on the `main` branch receives fixes.

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

Use GitHub's private vulnerability reporting: open the repository's **Security** tab and click **Report a vulnerability**.
Include what is affected, steps to reproduce, and the impact you expect. You should receive a reply within 7 days.

## Security model

- The app runs locally and needs **no API keys, tokens or passwords**. It does not upload videos or collect telemetry.
- Network access is limited to downloading public data. Setup fetches Python packages, FFmpeg, Piper and its voices,
  and Natural Earth data. Research reads Wikipedia, Wikidata, Wikimedia Commons and the World Bank. Optional tools
  (Ollama) are reached only on `localhost`.
- Downloads use HTTPS. Downloaded data lives in `data/` and `tools/`, which are excluded from Git.
- Story JSON files and project settings are treated as data: they are parsed with `json`, never executed.

## Secrets

Never commit credentials. `.gitignore` excludes `.env` files and common key formats. If you ever commit a secret by
mistake, revoke it immediately and rewrite the history before pushing.
