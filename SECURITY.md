# Security Policy

## Reporting a Vulnerability

Please do **not** open a public GitHub issue for security vulnerabilities.

Instead, report vulnerabilities privately through GitHub's **Private vulnerability reporting** feature:

1. Go to the **Security** tab of this repository (`https://github.com/UygarYildiz/FlowPilot/security`).
2. Click **Report a vulnerability** to open a private security advisory.
3. Include a clear description of the issue, steps to reproduce, and potential impact.

## Deployment Security Notes

- Always set strong, unique values for `FLOWPILOT_SECRET_KEY` and `FLOWPILOT_ENCRYPTION_KEY` in production.
- Keep `FLOWPILOT_DEMO_MODE=false` in production (demo reset deletes all email and operational data).
- Run behind HTTPS with `FLOWPILOT_ENV=production` so session cookies use `Secure` (`https_only=True`).
- Do not send real customer or personal emails to free-tier LLM endpoints that may use data for training.
