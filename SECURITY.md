# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 3.x | Yes |
| 2.x and 1.x | No (upgrade to 3.x, see [CHANGELOG.md](CHANGELOG.md)) |

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

Report them privately with GitHub's private vulnerability reporting: on the repository page open
**Security -> Report a vulnerability** (<https://github.com/JesusRosaB/SynthDataFactory/security/advisories/new>).
Include the version, a description, reproduction steps and the impact you expect. You should get an
answer within a few days; this is a volunteer-maintained project, so there is no formal SLA.

## What is (and is not) in scope

SynthDataFactory is a test-data generator meant for a trusted network. The protections that exist, and
the limitations that are known and documented on purpose, are listed in
[docs/SECURITY.md](docs/SECURITY.md). Please read its "NOT guaranteed" section before reporting; a
documented limitation is not a vulnerability, although a way around a documented protection is.
