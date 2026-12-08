# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 1.0.x | yes |

## Scope

Cloth Solver Bench is an offline developer tool. It:

- makes no network requests at runtime or during tests;
- requires no credentials, tokens or API keys;
- reads only the scene TOML files you name (plus its bundled scenes) and writes only into the
  `--out` directory you choose;
- generates static HTML/SVG with all user-supplied strings escaped.

There is no server component, no authentication, no database and no executable upload path.

## Reporting a vulnerability

Please report security issues privately using the repository hosting platform's private
security advisory feature, or by contacting the maintainers listed in the repository
metadata. Do not open a public issue for an unfixed vulnerability.

Include:

- the version (`clothbench --version`),
- a minimal scene file and command that reproduces the problem,
- the observed and expected behaviour,
- the impact you believe it has.

We will acknowledge the report and coordinate disclosure. Because the tool is offline and
single-user, the most plausible issues are malformed-input handling (for example, a TOML file
that causes a crash or resource exhaustion) and report injection; both are in scope.

## Out of scope

- Denial of service caused by intentionally huge scene files within the documented limits
  (at most 4096 vertices, at most 100000 frames).
- Vulnerabilities in Python, NumPy or the operating system.
- Accuracy or performance claims; those are engineering issues, not security issues.
