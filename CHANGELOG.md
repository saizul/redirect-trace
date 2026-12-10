# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-10

### Added

- Hop-by-hop redirect tracing with `http.client` (no automatic following), relative `Location` resolution, `--max-hops`, `--method`, `--timeout`, `--user-agent`
- Loop detection with likely causes: Cloudflare Flexible SSL, TLS-terminating proxy without `X-Forwarded-Proto`, WordPress home/siteurl host mismatch, conflicting path rules
- Warnings for http/https flip-flops, www ping-pong, long chains, temporary HTTP to HTTPS redirects and plain-HTTP final pages
- Text and JSON output, `--strict`, exit codes 0/1/2
- Local demo server with good and broken redirect setups
