# Cloth Solver Bench：布料仿真迭代求解器基准台

## 1. 背景（Background）

2026-12-08 的 Hacker News 热榜第 1 位是 **《Neural Deformable Optimizer: a learned iterative solver for cloth simulation》**（榜单第 1 位，24 小时内更新）。这项工作把布料仿真中"每帧求解一个大规模线性/非线性系统"的迭代过程，交给一个学习得到的优化器来完成——它替换的不是布料模型，而是**求解器本身**。

这类研究要落地，必须回答一个工程问题：**新求解器到底比经典迭代法好多少，好在什么维度？** 残差收敛速度、达标的迭代次数、每帧耗时、能量稳定性、约束（钉住点）漂移——这些都必须在同一套场景、同一套容差、同一套度量下测量，否则"更快"只是宣传语。

当前公开讨论集中在方法本身，缺少一个可复现、可扩展、离线运行的**经典求解器基线台**。本项目补的就是这一层：它不是论文复现，也不是新闻摘要，而是一个把"布料 + 隐式时间步 + 迭代求解器"这条链路做成可测量对象的开发者工具。任何自研求解器（包括学习型求解器）都可以作为一个策略插进来，和基线在同一标尺上比较。

证据链接（原文照抄）：

- https://news.ycombinator.com/item?id=50803387
- https://zhoujingyu.com/nedo/

## 2. 问题（Problem）

布料仿真常用隐式欧拉推进，每帧需要求解

```
A x = b,   A = M/dt² + (1 + β/dt) K
```

其中 `M` 是质量矩阵，`K` 是弹簧刚度矩阵（结构 / 剪切 / 弯曲弹簧叠加），`β` 是刚度阻尼系数。`A` 对称正定，但规模随网格平方增长、条件数随刚度与时间步恶化。工程实践里没人真的求逆，而是用 Jacobi、Gauss-Seidel/SOR、共轭梯度（CG）、预条件 CG 等迭代法，在容差内截断。

问题在于：

1. **没有统一标尺。** 不同项目里 dt、刚度、弹簧拓扑、容差、初值都不同，"迭代 12 次收敛"无法横向比较。
2. **只看迭代次数会误判。** 每次迭代的成本不同（Jacobi 可向量化、GS 串行），必须同时记录残差、真实误差和墙钟时间。
3. **正确性容易被性能优化牺牲。** 钉住点漂移、能量暴涨、弹簧撕裂在视觉上不一定明显，但会污染基准结论。
4. **学习型求解器缺少插拔点。** 研究代码往往把求解器和积分器焊死，无法与基线逐帧对齐比较。

## 3. 目标用户（Target user）

- 做布料 / 软体仿真、想给自研求解器找基线的**图形学与物理仿真开发者**。
- 想把"迭代求解器"作为教学案例的**课程助教与学生**（可复现、可画图、无 GPU 依赖）。
- 需要评估"换求解器值不值"的**引擎 / 工具链工程师**。

## 4. 范围（Scope）

### 做（In）

- 规则网格质量-弹簧布料：结构、剪切、弯曲三类弹簧，可配置刚度；支持四角 / 单边钉住。
- 隐式欧拉时间推进，线性弹簧 + 可选刚度阻尼，钉住点用 Dirichlet 条件处理；矩阵**不显式组装**，用弹簧邻接做 matrix-free 乘法。
- 五个求解器：Jacobi、Gauss-Seidel、SOR（可配 ω）、CG、Jacobi 预条件 CG；统一接口 `solve(A_op, b, x0, tol, max_iter) -> SolveResult`。
- 逐帧度量：迭代次数、相对残差、与稠密直接解的真实误差、墙钟时间、钉住点漂移、机械能（动能 + 弹性能 + 重力势能）。
- 场景配置用 TOML（Python 3.11 `tomllib`，零额外依赖），内置 3 个确定性场景。
- CLI：`run` 生成 CSV + JSON 汇总 + 自包含 HTML 报告（内联 SVG 图表与形变网格图），`validate` 与稠密直接解对比，`scenes` 列出场景。
- 学习型求解器的插拔点：`Policy` 协议（决定迭代次数 / 步长 / 提前退出），附带 3 个基线策略（固定次数、残差触发、自适应重启），不需要任何训练或网络。
- 测试、GitHub Actions CI、README、MIT LICENSE、pyproject 元数据。

### 不做（Out）

- 不训练神经网络，不复现 NDO 的模型结构与论文指标（避免无依据的数字）。
- 不做自碰撞、摩擦、弯曲非线性（StVK / 共旋）、GPU 后端、实时渲染。
- 不提供 Web 服务、不上传数据、不调用任何外部 API。
- 不做动画播放器；报告是静态 SVG 快照与曲线。

## 5. 技术方案（Technical approach）

### 5.1 离散模型

- 网格 `n × n`，静止间距 `h`，顶点质量 `m = ρ h²`，集中于顶点。
- 弹簧集合：结构边 `(i, i+1)`、`(i, i+n)`；剪切对角 `(i, i+n+1)`、`(i+1, i+n)`；弯曲边 `(i, i+2)`、`(i, i+2n)`。每类独立刚度 `k_struct / k_shear / k_bend`。
- 弹簧力 `f_ij = k (‖x_i − x_j‖ − L0) * unit(x_i − x_j)`；基准台在**线性化**意义下使用刚度算子 `K`：`(K x)_i = Σ_j k_ij (x_i − x_j)`，从而每帧矩阵恒定、右端项变化——这正是比较迭代求解器的干净设置。
- 钉住点：求解时把对应行/列从算子中屏蔽，右端项置为钉住坐标，未知量固定不更新（保持对称正定）。

### 5.2 时间推进

```
v_{n+1} = (x_{n+1} − x_n)/dt
A x_{n+1} = b,  A = M/dt² + (1 + β/dt) K
b = M (x_n/dt² + v_n/dt) + f_ext + (β/dt) K x_n
```

`f_ext` 为重力（可配 `g`）。首帧 `v_0 = 0`。热启动：上一帧解作为 `x0`，报告里同时给出冷启动与热启动两列，避免"偷跑"造成的乐观数字。

### 5.3 求解器

| 求解器 | 说明 | 每迭代成本 |
| --- | --- | --- |
| Jacobi | 对角预条件的一次 Richardson 迭代，可向量化 | 1 次 SpMV |
| Gauss-Seidel | 逐顶点原地更新（按索引序） | 1 次邻域扫描 |
| SOR | GS + 过松弛 `ω ∈ (0,2)` | 1 次邻域扫描 |
| CG | 标准共轭梯度，matrix-free | 1 次 SpMV + 向量运算 |
| PCG(Jacobi) | 对角预条件 CG | 1 次 SpMV + 对角缩放 |

统一签名：`solve(op, b, x0, tol, max_iter, **kw) -> SolveResult(iterations, rel_residual, history, seconds)`。收敛判据 `‖r‖₂ / ‖b‖₂ ≤ tol`。

### 5.4 度量与报告

- 每帧每求解器：迭代数、残差、真实误差（相对 `numpy.linalg.solve` 的稠密解，仅小网格开启）、耗时、钉住点最大漂移、能量。
- `report/` 输出：
  - `metrics.csv`（确定性，无时间戳，便于 diff 与回归）；
  - `summary.json`（按求解器聚合：中位迭代数、p95 耗时、是否全部收敛）；
  - `report.html`（自包含：内联 CSS + 内联 SVG；含收敛曲线、每帧迭代柱状图、能量曲线、末帧网格线框）。
- SVG 由纯 Python 字符串模板生成，坐标数值格式化到固定小数位，保证可复现。

### 5.5 目录结构

```
pyproject.toml
README.md  LICENSE
configs/{tiny,hanging,flag}.toml
src/clothbench/{__init__,mesh,scene,operators,solvers,policy,stepper,metrics,report,cli}.py
tests/test_{mesh,operators,solvers,stepper,policy,report,cli}.py
.github/workflows/ci.yml
docs/report-snapshot.html
```

## 6. 里程碑（Milestones，约 90 分钟）

| 时间 | 内容 | 产出 |
| --- | --- | --- |
| 0–15 min | 仓库骨架、pyproject、mesh + scene 解析 | `mesh.py`, `scene.py`, 场景 TOML |
| 15–35 min | 弹簧算子、SPD 检查、五个求解器 | `operators.py`, `solvers.py` |
| 35–50 min | 隐式推进、钉住点、能量与漂移度量 | `stepper.py`, `metrics.py` |
| 50–65 min | CLI `run/validate/scenes`、CSV/JSON/HTML 报告 | `cli.py`, `report.py` |
| 65–80 min | 测试（不变量、与直接解对比、CLI 冒烟）、CI | `tests/`, `ci.yml` |
| 80–90 min | README、示例报告快照、全量冒烟 | 文档与可复现输出 |

## 7. 风险（Risks）

- **钉住点破坏对称正定。** 缓解：屏蔽行列而非加大惩罚项；测试直接断言与直接解一致。
- **CG 在病态网格上不收敛。** 缓解：默认容差 1e-6、`max_iter = 4 × 顶点数`，报告显式标注未收敛项，不让 NaN/无穷进入汇总。
- **性能数字受机器影响。** 缓解：只报告本机耗时并同时给迭代数；不宣称跨机器比较。
- **"学习型求解器"被过度承诺。** 缓解：只提供 `Policy` 插拔点与 3 个非学习基线策略，明确写"不训练模型、不复现论文指标"。
- **HTML 报告注入 / 转义。** 缓解：所有场景名与字符串走 `html.escape`；SVG 数值走 float 格式化。
- **时间预算紧。** 缓解：不做 3D 渲染、不做碰撞；报告图形限 4 张 SVG。

## 8. 验收标准（Acceptance criteria）

1. `python -m pip install -e .` 后，`clothbench run --scene hanging --frames 120 --out out/` 在 30 秒内完成，生成 `metrics.csv`、`summary.json`、`report.html`，且所有求解器要么达到 `tol=1e-6`，要么在汇总里明确标 `converged=false`（不得静默通过）。
2. `pytest` 全绿，且包含：钉住点在 120 帧后位移 ≤ 1e-12；阻尼场景机械能单调不增（容差 1e-9）；10×10 网格上 CG 与 `numpy.linalg.solve` 的最大绝对差 ≤ 1e-8。
3. CG 在 20×20 `hanging` 场景上的迭代数显著少于 Jacobi（有量测断言，留出裕度）。
4. 同一命令连跑两次，`metrics.csv` 字节级一致（确定性）。
5. 干净环境（仅 `numpy` + `pytest`）可运行；无网络访问、无密钥、无 GPU；`README` 中的快速开始命令可逐条复现。
