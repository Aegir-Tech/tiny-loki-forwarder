# Changelog

All notable changes to this project will be documented in this file.

This project uses semantic versioning. Release tags use the
`vMAJOR.MINOR.PATCH` format.

## Unreleased

- Preserve file offsets until a log push succeeds, so authentication and other
  delivery failures retry their rejected log lines.

- Added verified HTTPS client-certificate authentication with configurable CA,
  certificate, and key paths; authenticated connections reject redirects.

- Added Dependabot configuration for weekly dependency and GitHub Actions
  update PRs.
- Documented dependency update posture.

## 0.1.0

- Initial public release baseline.
