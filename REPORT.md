# Cloth Solver Bench：布料仿真迭代求解器基准台 · 项目报告

> 一个离线、确定性的 Python 开发者工具，用同一套质量-弹簧布料场景与隐式欧拉推进，对 Jacobi、Gauss-Seidel、SOR、CG、PCG 五类迭代求解器做逐帧基准：记录迭代次数、相对残差、与稠密直接解的真实误差、耗时、钉住点漂移与机械能，并输出 CSV、JSON 汇总和自包含 SVG 报告。它同时提供 Policy 插拔点，让自研或学习型求解器能与经典基线在同一标尺下比较，但不训练模型、不复现论文指标。

- 项目 ID：`p-mxe7zxe7-7f393c`
- 状态：**已发布**
- 生成时间：2026-12-08 08:05:36 UTC
- 模型：`opencode-go/deepseek-v4.1-flash`（全程锁定，无其他模型）
- 项目类型：devtool / Python
- 本地目录：`projects/2026-12-08-cloth-solver-bench`

## 为什么做这个项目

《Neural Deformable Optimizer: a learned iterative solver for cloth simulation》登上 Hacker News 趋势榜首（榜单第 1 位、24 小时内更新），讨论焦点是用学习到的优化器替换布料仿真的迭代求解，而这类方法的可信度只能靠与经典求解器在统一场景、统一容差下的逐帧对比来建立；当前缺少这样的公开基线台，因此现在构建它最有价值。

**问题**：布料隐式仿真每帧需求解 A x = b（A 为质量矩阵加刚度矩阵，对称正定），工程上用 Jacobi、GS/SOR、CG、PCG 截断迭代。但各项目的网格、时间步、刚度、容差与初值互不相同，迭代次数无法横向比较；只看迭代次数会忽略每次迭代成本差异；钉住点漂移、能量暴涨等正确性问题又容易被性能优化掩盖。自研或学习型求解器还缺少与基线对齐的插拔点。

**目标用户**：图形学与物理仿真开发者（为自研求解器找基线）、需要可复现教学案例的课程助教与学生、评估换求解器是否值得的引擎与工具链工程师。

### 热点证据

| 来源 | 标题 | 链接 |
| --- | --- | --- |
| newsnow/hackernews | Neural Deformable Optimizer: a learned iterative solver for cloth simulation | [打开](https://news.ycombinator.com/item?id=50803387) |
| hackernews/hackernews | Neural Deformable Optimizer: a learned iterative solver for cloth simulation | [打开](https://zhoujingyu.com/nedo/) |

**趋势聚合**：该主题聚合了 2 条条目，来源为 hackernews；综合评分 **0.7563**。评分拆解：来源 0.938、榜单 1、时效 1、跨来源 0、可工程化 0、娱乐化降权 0。

选择理由：
- 高权重来源
- 榜单第 1 位
- 24 小时内更新

## 价值的依据

- **趋势依据**：上述证据链接来自抓取时的公开榜单，报告不补写未抓取到的事实。
- **需求依据**：项目把一次性新闻话题转化为可重复使用的工具，目标用户和成功标准在计划中预先定义。
- **工程依据**：构建测试通过；已完成 3 个审查视角，结论为全部通过；审查结论、阻塞问题和修复记录保存在 `reviews/`。
- **可验证性**：所有核心功能都有可执行入口和测试；发布仓库包含 README、许可证、CI 和变更记录。
- **局限**：趋势热度不等于市场需求；本报告不声称收入、用户量或性能优势。

## 项目价值

- **目标用户**：图形学与物理仿真开发者（为自研求解器找基线）、需要可复现教学案例的课程助教与学生、评估换求解器是否值得的引擎与工具链工程师。
- **核心价值**：把布料、隐式时间步与迭代求解器组成的链路变成可测量对象：一条命令得到可复现的逐帧指标与可视化报告，换求解器或改参数即可量化差异。成功信号是同一场景下能稳定复现各求解器的收敛迭代数与误差，并用稠密直接解验证正确性。
- **使用场景**：
  - 可配置的质量-弹簧布料场景（结构/剪切/弯曲弹簧、钉住点、重力、阻尼、时间步），用 TOML 声明且确定性生成
  - 五个统一接口的迭代求解器（Jacobi、GS、SOR、CG、PCG-Jacobi），支持冷启动与热启动、容差与最大迭代数
  - 逐帧基准度量：迭代数、相对残差、对稠密直接解的真实误差、耗时、钉住点漂移、机械能
  - 一条命令生成 metrics.csv、summary.json 与自包含 SVG 的 HTML 报告（收敛曲线、每帧迭代数、能量曲线、末帧网格）
  - Policy 插拔点，让自研或学习型求解器与经典基线在同一场景、同一容差下逐帧比较
- **成功标准**：
  - clothbench run --scene hanging --frames 120 --out out/ 在 30 秒内完成并生成 metrics.csv、summary.json、report.html；未达容差的求解器在汇总中被显式标记 converged=false
  - pytest 全绿，且断言 120 帧后钉住点位移不超过 1e-12、阻尼场景机械能单调不增（容差 1e-9）、10×10 网格上 CG 解与 numpy.linalg.solve 的最大绝对差不超过 1e-8
  - 20×20 hanging 场景下 CG 的迭代次数显著低于 Jacobi（按量测断言并留出裕度）
  - 同一命令连续运行两次，metrics.csv 字节级一致，报告不含时间戳等非确定字段
  - 在仅安装 numpy 与 pytest 的干净环境中，README 的快速开始命令可逐条复现，且运行期无网络访问

## 项目介绍

一个离线、确定性的 Python 开发者工具，用同一套质量-弹簧布料场景与隐式欧拉推进，对 Jacobi、Gauss-Seidel、SOR、CG、PCG 五类迭代求解器做逐帧基准：记录迭代次数、相对残差、与稠密直接解的真实误差、耗时、钉住点漂移与机械能，并输出 CSV、JSON 汇总和自包含 SVG 报告。它同时提供 Policy 插拔点，让自研或学习型求解器能与经典基线在同一标尺下比较，但不训练模型、不复现论文指标。

**核心功能**

- 可配置的质量-弹簧布料场景（结构/剪切/弯曲弹簧、钉住点、重力、阻尼、时间步），用 TOML 声明且确定性生成
- 五个统一接口的迭代求解器（Jacobi、GS、SOR、CG、PCG-Jacobi），支持冷启动与热启动、容差与最大迭代数
- 逐帧基准度量：迭代数、相对残差、对稠密直接解的真实误差、耗时、钉住点漂移、机械能
- 一条命令生成 metrics.csv、summary.json 与自包含 SVG 的 HTML 报告（收敛曲线、每帧迭代数、能量曲线、末帧网格）
- Policy 插拔点，让自研或学习型求解器与经典基线在同一场景、同一容差下逐帧比较

**技术栈**：Python 3.11+, NumPy, argparse (stdlib), tomllib (stdlib), pytest, GitHub Actions

**范围外**：训练神经网络或复现论文的模型结构与指标；自碰撞、摩擦、StVK 或共旋等非线性弯曲模型；GPU 后端、实时渲染、动画播放器；Web 服务、外部 API、任何需要密钥或联网的功能

**快速开始**

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
python -m pip install -e .
```

**项目结构**：源码、测试、文档和 CI 均位于仓库根目录；详细说明见 `README.md`。

## 审查记录

| 轮次 | 视角 | 结论 | 阻塞问题 | 摘要 |
| ---: | --- | --- | ---: | --- |
| 1 | `correctness` | 通过 | 0 | 121 项 pytest 全绿，clothbench validate 5/5 通过；默认 120 帧 hanging 场景约 14–20 秒完成，五个求解器均为 120/120 收敛并生成 metrics.csv、timing.csv、summary.json、report.html，同一命令两次运行的 metrics.csv 与 report.html 字节一致，提交的 site/docs 快照也与新运行一致。独立重建 A_ff 后，matrix-free apply 与稠密矩阵最大差 1.8e-12、对称差 0、最小特征值 224.3，手写 Cholesky 与 numpy.linalg.solve 差 5.0e-16，CG 与稠密解差 4.6e-14；120 帧 pin drift 为 0，drape 能量对五个求解器均单调下降，20×20 上 Jacobi 迭代 259–300 而 CG 为 20–23；干净副本 pytest 121 通过，wheel 含三个 TOML，venv 安装后运行与 validate 均成功。计划中的功能、CLI、报告、Policy 插拔点与验收标准均已实现，未发现阻塞性缺陷；剩余为非阻塞的边界与文档问题，已在 non_blocking 中列明。 |
| 2 | `security-product` | 通过 | 0 | 独立复核后未发现任何阻塞级安全、隐私或产品缺陷。全仓库扫描未发现硬编码密钥、令牌、私钥、cookie、个人数据、外连 URL、subprocess/urllib/pickle/eval 等危险调用；唯一运行时依赖是 NumPy（BSD 兼容），项目为完整 MIT 许可。生成的 report.html/site/docs 快照只含 SVG 命名空间 URL（不会发起请求），无 <script>/<link>/<iframe>、无追踪器、无时间戳；我用带 `<img onerror=...>` 的自定义求解器名做端到端渲染，报告仅出现转义后的 `&lt;img`，且 5 个内置 solver 颜色/虚线属性均来自固定常量，场景名又被 `[A-Za-z0-9][A-Za-z0-9_.-]{0,63}` 正则限制，XSS 面已闭合。场景 TOML 解析对 grid≤64×64/4096 顶点、frames≤100000、有限数值、未知键、越界/重复钉点全部校验；`--report-name` 拒绝 `/`、`\`、`..`、盘符与绝对路径（测试参数化覆盖）。README/BUILD/FIXES/CHANGELOG 与实现逐条比对：121 个 pytest 全部通过（实测 121 passed），`clothbench validate` 5/5 通过，默认 120 帧 hanging 运行 21.1s（<30s 验收线）且 5 个求解器 120/120 收敛，两次运行的 metrics.csv 与 report.html 字节一致，新生成的 report.html 与提交的 site/index.html、docs/report-hanging.html 完全字节相同，说明快照数字不是编造的；drape 场景下五个求解器的机械能均单调不增。站点为语义化单列布局，含 skip link、aria-labelledby、表格 caption/scope、SVG role=img+title/desc、640px 媒体查询与横向滚动表格，键盘与移动端可用，对比度（#047857/#b91c1c/#475569 等）均满足 AA。仅余若干非阻塞改进项：生成产物会写入用户指定的绝对场景路径、BUILD.md 中 report.html 字节数与实际不符、一处内部 docstring 仍写 4 色、`--report-name` 在完整基准跑完后才校验、报告均值列未注明含未收敛帧、窄屏图表刻度字号偏小。 |
| 3 | `release-gate` | 通过 | 0 | 独立复核未发现阻塞项：121 项 pytest 全绿（24.20 s），clothbench validate 5/5 通过；两次 120 帧 hanging 运行分别 21.24 s 与 20.37 s，五个求解器均 120/120 收敛，metrics.csv 与 report.html 字节级一致，且与提交的 site/index.html、docs/report-hanging.html 完全一致；drape 120 帧对五个求解器均未出现超过 1e-9 的机械能上升；wheel 含 3 个 TOML 场景与 LICENSE，离线 venv 安装后 --version、scenes、validate 均正常；版本 1.0.0 在 pyproject、__init__、CHANGELOG、报告与 summary 中一致；README、LICENSE、CONTRIBUTING、SECURITY、CHANGELOG、CI、.gitignore 与打包元数据齐备；源码无网络、密钥或危险调用，报告无 script/link/iframe，仅含 SVG 命名空间 URL，恶意求解器名与场景名均被转义，非法场景/参数/报告名均以 exit 2 失败。剩余均为不阻塞发布的问题，主要是 BUILD.md 中已过时的实测数字、README 一处无出处的示例性引用以及发布卫生/联系信息方面的改进项。 |

**测试与验证**

- 构建阶段自动化测试：`python -m pytest -q -p no:cacheprovider` → **pass**
- 审查 R1 `correctness`：`python -m pytest -q` → **pass**
- 审查 R1 `correctness`：`python -m clothbench validate` → **pass**
- 审查 R1 `correctness`：`clothbench run --scene hanging --frames 120 --out out_review/a` → **pass**
- 审查 R1 `correctness`：`clothbench run --scene hanging --frames 120 --out out_review/b; cmp out_review/a/metrics.csv out_review/b/metrics.csv; cmp out_review/a/report.html out_review/b/report.html` → **pass**
- 审查 R1 `correctness`：`cd out_review/cleanrepo && python -m pytest -q` → **pass**
- 审查 R1 `correctness`：`PIP_NO_INDEX=1 out_review/venv/Scripts/python -m pip install --no-build-isolation -e . && clothbench run --scene hanging --frames 5 --out q && clothbench validate` → **pass**
- 审查 R1 `correctness`：`clothbench run --scene hanging --frames 2 --solvers cg --tol 1e-30 --max-iter 1 --dense-limit 0 --out out_review/nonconv` → **pass**
- 审查 R1 `correctness`：`clothbench run --scene hanging --frames 2 --solvers cg --max-iter 2 --policy adaptive --dense-limit 0 --out out_review/adapt` → **pass**
- 审查 R1 `correctness`：`clothbench run --scene-file out_review/bad.toml --out out_review/badout` → **pass**
- 审查 R1 `correctness`：`python out_review/check.py` → **pass**
- 审查 R1 `correctness`：`python out_review/hard.py` → **pass**
- 审查 R2 `security-product`：`python -m pytest -q` → **pass**
- 审查 R2 `security-product`：`python -m clothbench validate` → **pass**
- 审查 R2 `security-product`：`python -m clothbench run --scene hanging --frames 120 --out out-review` → **pass**
- 审查 R2 `security-product`：`cmp out-review/report.html site/index.html` → **pass**
- 审查 R2 `security-product`：`cmp out-review/metrics.csv out-review2/metrics.csv && cmp out-review/report.html out-review2/report.html` → **pass**
- 审查 R2 `security-product`：`python -c "<inject solver name '<img src=x onerror=alert(1)>' and render_report>"` → **pass**
- 审查 R2 `security-product`：`python -c "<drape 120 frames energy monotonicity for jacobi,gs,sor,cg,pcg>"` → **pass**
- 审查 R2 `security-product`：`python -c "<render report/summary for a scene loaded from a temp path>"` → **pass**
- 审查 R3 `release-gate`：`python -m pytest -q` → **pass**
- 审查 R3 `release-gate`：`python -m clothbench validate` → **pass**
- 审查 R3 `release-gate`：`python -m clothbench run --scene hanging --frames 120 --out /tmp/cbrev1` → **pass**
- 审查 R3 `release-gate`：`python -m clothbench run --scene hanging --frames 120 --out /tmp/cbrev2` → **pass**
- 审查 R3 `release-gate`：`cmp /c/tmp/cbrev1/metrics.csv /c/tmp/cbrev2/metrics.csv; cmp /c/tmp/cbrev1/report.html /c/tmp/cbrev2/report.html` → **pass**
- 审查 R3 `release-gate`：`cmp /c/tmp/cbrev1/report.html site/index.html; cmp /c/tmp/cbrev1/report.html docs/report-hanging.html` → **pass**
- 审查 R3 `release-gate`：`python -m pip wheel . --no-deps --no-build-isolation --wheel-dir C:/tmp/cbwheel` → **pass**
- 审查 R3 `release-gate`：`C:/tmp/cbvenv/Scripts/clothbench validate` → **pass**
- 审查 R3 `release-gate`：`python -m clothbench run --scene drape --frames 120 --out /c/tmp/cbdrape  (energy checked with awk on total_energy per solver)` → **pass**
- 审查 R3 `release-gate`：`python C:/tmp/cb_examples.py` → **pass**
- 审查 R3 `release-gate`：`python -m clothbench run --scene nope ... ; --report-name ../evil.html ; --tol -1 ; --frames 0 ; --max-iter 0 ; --omega 2 ; --scene plus --scene-file` → **pass**

**计划阶段验收标准**

- [x] clothbench run --scene hanging --frames 120 --out out/ 在 30 秒内完成并生成 metrics.csv、summary.json、report.html；未达容差的求解器在汇总中被显式标记 converged=false
- [x] pytest 全绿，且断言 120 帧后钉住点位移不超过 1e-12、阻尼场景机械能单调不增（容差 1e-9）、10×10 网格上 CG 解与 numpy.linalg.solve 的最大绝对差不超过 1e-8
- [x] 20×20 hanging 场景下 CG 的迭代次数显著低于 Jacobi（按量测断言并留出裕度）
- [x] 同一命令连续运行两次，metrics.csv 字节级一致，报告不含时间戳等非确定字段
- [x] 在仅安装 numpy 与 pytest 的干净环境中，README 的快速开始命令可逐条复现，且运行期无网络访问

审查采用独立上下文：构建者、修复者和审查者分离；审查者禁止修改项目文件，文件指纹变化会使审查失效。未通过审查的项目不会发布。

## 发布信息

- GitHub 仓库：https://github.com/kylemarvin884/littletree-cloth-solver-bench
- Release：https://github.com/kylemarvin884/littletree-cloth-solver-bench/releases/tag/v1.0.0
- GitHub Pages：https://kylemarvin884.github.io/littletree-cloth-solver-bench/
- Cloudflare Pages：—
- 版本：`v1.0.0`
- 可见性：`public`
- 许可证：`MIT`

- 发布说明：`RELEASE_NOTES.md`
- 变更记录：`CHANGELOG.md`
- 报告文件：`REPORT.md`（本文件）


## 数据来源与局限

**来源状态**

| 来源 | 状态 | 条目 | 最近检查 | 说明 |
| --- | --- | ---: | --- | --- |
| hackernews | 正常 | 25 | 2026-12-08 04:49:27 UTC | — |
| newsnow | 正常 | 436 | 2026-12-08 04:49:29 UTC | — |
| worldmonitor | 降级 | 0 | 2026-12-08 04:49:46 UTC | fetch failed |

- 主要来源：[NewsNow](https://newsnow.busiyi.world/)、[World Monitor](https://www.worldmonitor.app/dashboard)。
- World Monitor 在不同网络环境下可能被阻断或只返回未水合页面；此时状态标记为“降级”，不会用编造内容补齐。
- 热点标题和链接是抓取时的快照，可能随后被修改或删除。
- 项目由 AI agent 生成并审查，可能存在未被发现的缺陷；发布前已执行仓库内测试和三轮独立审查，但不构成任何明示或暗示的担保。
- 本项目不针对任何私人个体，不包含付费数据、抓取绕过或隐私侵犯逻辑。

## 风险与后续

- **已知风险**：钉住点的行/列屏蔽若处理不当会破坏对称正定，导致 CG 行为异常，因此用 matrix-free 屏蔽并以稠密直接解做回归验证；病态网格上 CG 可能达到 max_iter 仍不收敛，因此显式标记、禁止 NaN/Inf 进入汇总、默认 max_iter = 4×顶点数；墙钟耗时依赖机器、不能跨机器比较，因此报告同时给出迭代数，并声明耗时仅为本机观测；学习型求解器容易被过度解读，因此只提供 Policy 接口与三个非学习基线策略，文档明确不训练模型、不复现论文指标；90 分钟预算内范围膨胀，因此锁定 3 个场景、4 张 SVG、无碰撞与无 3D 渲染
- **后续维护**：按 `CONTRIBUTING.md` 提交问题；安全报告遵循 `SECURITY.md`。
- **数据更新**：热点只用于立项，项目本身不依赖新闻接口即可运行。
