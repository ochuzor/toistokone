# Add VPS deployment readiness

## Problem

The local classroom account system lacks production cookie settings, hosted operations, account administration, and recoverable backups.

## Desired behavior

A small Linux VPS can safely serve invite-only learners over HTTPS, while an owner manages learner accounts in the app and can recover recent local backups.

## Scope

- Production host/cookie configuration, Caddy and systemd templates.
- `ADMIN_USERNAME` startup configuration for the sole administrator; a blank value disables administration.
- Admin-managed temporary learner passwords, forced first-login password change, and deactivation.
- Restrict content health and vocabulary recommendations to administrators.
- Daily 14-day SQLite/course-input backups and restore documentation.

## Constraints

One VPS, Caddy TLS, no Docker, public registration, email, or off-server backup service.

## Acceptance criteria

- Production sessions are secure and host headers are restricted.
- Only active admins can manage learner accounts.
- Learners must replace temporary passwords before practice.
- Daily snapshots include account, progress, content, and course inputs for 14 days.

## Status

Implemented.
