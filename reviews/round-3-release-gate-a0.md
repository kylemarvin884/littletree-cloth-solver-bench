# Review round 3, attempt 0: Independent release gate

- Verdict: **PASS**
- Lens: `release-gate`
- Model: `opencode-go/deepseek-v4.1-flash`
- Date: 2026-12-08T08:05:05.503Z
- Policy OK: yes

## Summary

独立复核未发现阻塞项：121 项 pytest 全绿（24.20 s），clothbench validate 5/5 通过；两次 120 帧 hanging 运行分别 21.24 s 与 20.37 s，五个求解器均 120/120 收敛，metrics.csv 与 report.html 字节级一致，且与提交的 site/index.html、docs/report-hanging.html 完全一致；drape 120 帧对五个求解器均未出现超过 1e-9 的机械能上升；wheel 含 3 个 TOML 场景与 LICENSE，离线 venv 安装后 --version、scenes、validate 均正常；版本 1.0.0 在 pyproject、__init__、CHANGELOG、报告与 summary 中一致；README、LICENSE、CONTRIBUTING、SECURITY、CHANGELOG、CI、.gitignore 与打包元数据齐备；源码无网络、密钥或危险调用，报告无 script/link/iframe，仅含 SVG 命名空间 URL，恶意求解器名与场景名均被转义，非法场景/参数/报告名均以 exit 2 失败。剩余均为不阻塞发布的问题，主要是 BUILD.md 中已过时的实测数字、README 一处无出处的示例性引用以及发布卫生/联系信息方面的改进项。

## Tests

- `python -m pytest -q` — **pass**
  
  ```
  121 passed in 24.20s
  ```
- `python -m clothbench validate` — **pass**
  
  ```
  all 5 checks passed; CG max |CG - dense| = 1.366e-14; pin drift 0.0e+00; metrics.csv byte-identical (945 bytes)
  ```
- `python -m clothbench run --scene hanging --frames 120 --out /tmp/cbrev1` — **pass**
  
  ```
  exit 0 in 21.239s; jacobi/gs/sor/cg/pcg all 120/120 converged; metrics.csv 80,981 B, report.html 115,466 B
  ```
- `python -m clothbench run --scene hanging --frames 120 --out /tmp/cbrev2` — **pass**
  
  ```
  exit 0 in 20.370s; same 120/120 convergence
  ```
- `cmp /c/tmp/cbrev1/metrics.csv /c/tmp/cbrev2/metrics.csv; cmp /c/tmp/cbrev1/report.html /c/tmp/cbrev2/report.html` — **pass**
  
  ```
  both byte-identical; summary.json differs only in wall-clock timing fields
  ```
- `cmp /c/tmp/cbrev1/report.html site/index.html; cmp /c/tmp/cbrev1/report.html docs/report-hanging.html` — **pass**
  
  ```
  both committed snapshots byte-identical to the fresh run
  ```
- `python -m pip wheel . --no-deps --no-build-isolation --wheel-dir C:/tmp/cbwheel` — **pass**
  
  ```
  clothbench-1.0.0-py3-none-any.whl (44,637 B); contains all modules, 3 scenes, LICENSE and entry_points
  ```
- `C:/tmp/cbvenv/Scripts/clothbench validate` — **pass**
  
  ```
  installed wheel entry point: clothbench 1.0.0; all 5 checks passed
  ```
- `python -m clothbench run --scene drape --frames 120 --out /c/tmp/cbdrape  (energy checked with awk on total_energy per solver)` — **pass**
  
  ```
  all five solvers 120 frames; 0 increases > 1e-9
  ```
- `python C:/tmp/cb_examples.py` — **pass**
  
  ```
  documented custom solver and policy registration work; hostile solver name rendered escaped in report
  ```
- `python -m clothbench run --scene nope ... ; --report-name ../evil.html ; --tol -1 ; --frames 0 ; --max-iter 0 ; --omega 2 ; --scene plus --scene-file` — **pass**
  
  ```
  all invalid invocations exit 2 with 'error:' and no escaped output file
  ```

## Blocking findings

- none

## Non-blocking findings

- BUILD.md: Build log numbers are stale: it claims report.html is 115,330 B and the 120-frame run took 5.92/5.95 s; the committed snapshot and fresh runs are 115,466 B and 20.4–21.2 s on the same stated environment. The <30 s acceptance line still holds, but these figures should be refreshed or explicitly marked historical before release.
- README.md: "Papers and engines report '12 iterations to converge'" is an unsourced illustrative quotation that can read as a measured field-wide benchmark; rephrase without the specific number to stay consistent with the project's no-paper-metrics promise and the hard rule against invented quotes.
- .gitignore: .littletree/ is not ignored and contains absolute paths with the local username (e.g. .littletree/report.json); a wholesale git add would publish internal agent logs and personal filesystem paths. Add .littletree/ (and decide on reviews/) to .gitignore or exclude them from the release artifact.
- pyproject.toml: No Project-URL/Homepage or maintainer contact is declared, while SECURITY.md tells reporters to contact 'the maintainers listed in the repository metadata'. Add real repository/contact URLs once known; do not invent them.
- site/index.html; docs/report-hanging.html: site/index.html is a valid self-contained static page, but docs/ has no index.html and there is no Pages workflow; a GitHub Pages source set to /docs would 404. Add docs/index.html (or a deployment workflow) if Pages deployment is intended.
- src/clothbench/cli.py: --report-name is validated only after run_benchmark completes (around line 177), so an invalid name wastes a full benchmark run; validate it before starting the run.
- src/clothbench/report.py: The results table's 'Iterations mean' includes non-converged frames, but the caption only says 'over the whole run'; summary.json exposes mean_converged and an explanatory note, so the report caption should state the same distinction.
- src/clothbench/report.py: For custom --scene-file runs, the scene source (possibly an absolute path) is embedded in the report/summary 'Scene (...)' field; prefer a basename or relative path to avoid leaking local paths into shared artifacts.
- src/clothbench/report.py: SVG tick labels use a fixed 12 px font and scale with the chart on narrow viewports, becoming very small on mobile; consider a minimum readable size or a reflowed chart at the 640 px breakpoint.

## Checked

- Read README.md, LICENSE, CONTRIBUTING.md, SECURITY.md, CHANGELOG.md, BUILD.md, FIXES.md, pyproject.toml, .gitignore, .github/workflows/ci.yml
- Inspected src/clothbench modules (cli, bench, scene, operators, solvers, stepper, policy, metrics, report) and tests
- Ran the full pytest suite (121 passed), clothbench validate (5/5), and the documented 120-frame quickstart twice
- Verified metrics.csv and report.html determinism and byte-equality with site/index.html and docs/report-hanging.html
- Checked 120-frame convergence, pin drift, dense-reference error, and drape energy monotonicity for all five solvers
- Built the wheel, inspected contents/metadata, installed offline into a venv, and exercised the console entry point
- Verified version 1.0.0 consistency across pyproject, package, changelog, report and summary
- Exercised invalid CLI inputs, path traversal on --report-name, and an all-pinned scene (clean exit 2)
- Executed README custom-solver and custom-policy examples; confirmed hostile solver name is HTML-escaped
- Checked report is single-file, has no script/link/iframe or non-SVG URLs, no timestamps, LF endings on all outputs
- Scanned for secrets, network calls, subprocess/eval/pickle, absolute paths in project source/docs, and reviewed .littletree contents
- Confirmed previous blocking findings (older B1–B3: timing scope, non-UTF-8 scenes, policy budget clamping) are covered by code and passing tests

## Raw review output

```text
<<<LITTLETREE_REVIEW>>>
{
  "verdict": "pass",
  "summary": "独立复核未发现阻塞项：121 项 pytest 全绿（24.20 s），clothbench validate 5/5 通过；两次 120 帧 hanging 运行分别 21.24 s 与 20.37 s，五个求解器均 120/120 收敛，metrics.csv 与 report.html 字节级一致，且与提交的 site/index.html、docs/report-hanging.html 完全一致；drape 120 帧对五个求解器均未出现超过 1e-9 的机械能上升；wheel 含 3 个 TOML 场景与 LICENSE，离线 venv 安装后 --version、scenes、validate 均正常；版本 1.0.0 在 pyproject、__init__、CHANGELOG、报告与 summary 中一致；README、LICENSE、CONTRIBUTING、SECURITY、CHANGELOG、CI、.gitignore 与打包元数据齐备；源码无网络、密钥或危险调用，报告无 script/link/iframe，仅含 SVG 命名空间 URL，恶意求解器名与场景名均被转义，非法场景/参数/报告名均以 exit 2 失败。剩余均为不阻塞发布的问题，主要是 BUILD.md 中已过时的实测数字、README 一处无出处的示例性引用以及发布卫生/联系信息方面的改进项。",
  "tests": [
    {
      "command": "python -m pytest -q",
      "status": "pass",
      "output": "121 passed in 24.20s"
    },
    {
      "command": "python -m clothbench validate",
      "status": "pass",
      "output": "all 5 checks passed; CG max |CG - dense| = 1.366e-14; pin drift 0.0e+00; metrics.csv byte-identical (945 bytes)"
    },
    {
      "command": "python -m clothbench run --scene hanging --frames 120 --out /tmp/cbrev1",
      "status": "pass",
      "output": "exit 0 in 21.239s; jacobi/gs/sor/cg/pcg all 120/120 converged; metrics.csv 80,981 B, report.html 115,466 B"
    },
    {
      "command": "python -m clothbench run --scene hanging --frames 120 --out /tmp/cbrev2",
      "status": "pass",
      "output": "exit 0 in 20.370s; same 120/120 convergence"
    },
    {
      "command": "cmp /c/tmp/cbrev1/metrics.csv /c/tmp/cbrev2/metrics.csv; cmp /c/tmp/cbrev1/report.html /c/tmp/cbrev2/report.html",
      "status": "pass",
      "output": "both byte-identical; summary.json differs only in wall-clock timing fields"
    },
    {
      "command": "cmp /c/tmp/cbrev1/report.html site/index.html; cmp /c/tmp/cbrev1/report.html docs/report-hanging.html",
      "status": "pass",
      "output": "both committed snapshots byte-identical to the fresh run"
    },
    {
      "command": "python -m pip wheel . --no-deps --no-build-isolation --wheel-dir C:/tmp/cbwheel",
      "status": "pass",
      "output": "clothbench-1.0.0-py3-none-any.whl (44,637 B); contains all modules, 3 scenes, LICENSE and entry_points"
    },
    {
      "command": "C:/tmp/cbvenv/Scripts/clothbench validate",
      "status": "pass",
      "output": "installed wheel entry point: clothbench 1.0.0; all 5 checks passed"
    },
    {
      "command": "python -m clothbench run --scene drape --frames 120 --out /c/tmp/cbdrape  (energy checked with awk on total_energy per solver)",
      "status": "pass",
      "output": "all five solvers 120 frames; 0 increases > 1e-9"
    },
    {
      "command": "python C:/tmp/cb_examples.py",
      "status": "pass",
      "output": "documented custom solver and policy registration work; hostile solver name rendered escaped in report"
    },
    {
      "command": "python -m clothbench run --scene nope ... ; --report-name ../evil.html ; --tol -1 ; --frames 0 ; --max-iter 0 ; --omega 2 ; --scene plus --scene-file",
      "status": "pass",
      "output": "all invalid invocations exit 2 with 'error:' and no escaped output file"
    }
  ],
  "blocking": [],
  "non_blocking": [
    {
      "file": "BUILD.md",
      "issue": "Build log numbers are stale: it claims report.html is 115,330 B and the 120-frame run took 5.92/5.95 s; the committed snapshot and fresh runs are 115,466 B and 20.4–21.2 s on the same stated environment. The <30 s acceptance line still holds, but these figures should be refreshed or explicitly marked historical before release."
    },
    {
      "file": "README.md",
      "issue": "\"Papers and engines report '12 iterations to converge'\" is an unsourced illustrative quotation that can read as a measured field-wide benchmark; rephrase without the specific number to stay consistent with the project's no-paper-metrics promise and the hard rule against invented quotes."
    },
    {
      "file": ".gitignore",
      "issue": ".littletree/ is not ignored and contains absolute paths with the local username (e.g. .littletree/report.json); a wholesale git add would publish internal agent logs and personal filesystem paths. Add .littletree/ (and decide on reviews/) to .gitignore or exclude them from the release artifact."
    },
    {
      "file": "pyproject.toml",
      "issue": "No Project-URL/Homepage or maintainer contact is declared, while SECURITY.md tells reporters to contact 'the maintainers listed in the repository metadata'. Add real repository/contact URLs once known; do not invent them."
    },
    {
      "file": "site/index.html; docs/report-hanging.html",
      "issue": "site/index.html is a valid self-contained static page, but docs/ has no index.html and there is no Pages workflow; a GitHub Pages source set to /docs would 404. Add docs/index.html (or a deployment workflow) if Pages deployment is intended."
    },
    {
      "file": "src/clothbench/cli.py",
      "issue": "--report-name is validated only after run_benchmark completes (around line 177), so an invalid name wastes a full benchmark run; validate it before starting the run."
    },
    {
      "file": "src/clothbench/report.py",
      "issue": "The results table's 'Iterations mean' includes non-converged frames, but the caption only says 'over the whole run'; summary.json exposes mean_converged and an explanatory note, so the report caption should state the same distinction."
    },
    {
      "file": "src/clothbench/report.py",
      "issue": "For custom --scene-file runs, the scene source (possibly an absolute path) is embedded in the report/summary 'Scene (...)' field; prefer a basename or relative path to avoid leaking local paths into shared artifacts."
    },
    {
      "file": "src/clothbench/report.py",
      "issue": "SVG tick labels use a fixed 12 px font and scale with the chart on narrow viewports, becoming very small on mobile; consider a minimum readable size or a reflowed chart at the 640 px breakpoint."
    }
  ],
  "checked": [
    "Read README.md, LICENSE, CONTRIBUTING.md, SECURITY.md, CHANGELOG.md, BUILD.md, FIXES.md, pyproject.toml, .gitignore, .github/workflows/ci.yml",
    "Inspected src/clothbench modules (cli, bench, scene, operators, solvers, stepper, policy, metrics, report) and tests",
    "Ran the full pytest suite (121 passed), clothbench validate (5/5), and the documented 120-frame quickstart twice",
    "Verified metrics.csv and report.html determinism and byte-equality with site/index.html and docs/report-hanging.html",
    "Checked 120-frame convergence, pin drift, dense-reference error, and drape energy monotonicity for all five solvers",
    "Built the wheel, inspected contents/metadata, installed offline into a venv, and exercised the console entry point",
    "Verified version 1.0.0 consistency across pyproject, package, changelog, report and summary",
    "Exercised invalid CLI inputs, path traversal on --report-name, and an all-pinned scene (clean exit 2)",
    "Executed README custom-solver and custom-policy examples; confirmed hostile solver name is HTML-escaped",
    "Checked report is single-file, has no script/link/iframe or non-SVG URLs, no timestamps, LF endings on all outputs",
    "Scanned for secrets, network calls, subprocess/eval/pickle, absolute paths in project source/docs, and reviewed .littletree contents",
    "Confirmed previous blocking findings (older B1–B3: timing scope, non-UTF-8 scenes, policy budget clamping) are covered by code and passing tests"
  ],
  "policy_ok": true
}
<<<END_LITTLETREE_REVIEW>>>

```
