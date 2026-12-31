# Security Policy

## Supported versions

Only the `main` branch is supported. There are no versioned releases;
fixes land on `main` and deploy from there.

## Reporting a vulnerability

Please report vulnerabilities privately through [GitHub's private
vulnerability reporting](../../security/advisories/new) on this repository.
Do not open a public issue for anything that could be exploited before a
fix exists.

You can expect an acknowledgement within a few days. This is a small
public-interest project maintained in spare time — there is no formal
response-time guarantee, but genuine reports are treated as priority work.

## What counts as a vulnerability here

Worth reporting, for example:

- A leaked credential anywhere in the repository history or generated
  output (CI scans for this with gitleaks, but scanners miss things)
- Injection paths: crafted Federal Register or model-generated content
  that could execute scripts, inject markup, or otherwise abuse readers
  of the generated site
- Prompt-injection handling flaws that cause the pipeline to emit
  fabricated dates, deadlines, or instructions presented as official
- Anything that could make the site display a wrong participation
  deadline — wrong in either direction is a correctness bug, but if you
  find a way to cause it deliberately, that is a security report

Not security issues: ordinary content errors in summaries (use a normal
issue), rate-limit or cost observations, and AI-generated-text critique.

## Scope notes for researchers

- The Federal Register API and DigitalOcean inference API are third-party
  services; vulnerabilities in them belong to their operators.
- No user accounts, forms, or personal data exist in this project. The
  inference API key is server-side only and never ships in generated
  output — if you ever find it there, that is a critical report.
