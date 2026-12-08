# 路线图（ROADMAP）

这份文件的用途有两个：记录**借鉴了哪些开源项目、借了什么、明确不借什么**，
以及下一个里程碑到底是什么。已经做完的事写在 `CHANGELOG.md` 里，这里只写没做的。

## 1. 现状

| 能力 | 状态 |
| --- | --- |
| 六个角色的职责、沙箱与 prompt | 已实现 |
| 固定状态机 + `review` / `test` 结构化闸门 + `debug` 回退上限 | 已实现 |
| 阶段间产物交接（plan / verdict 正文进下游 prompt） | 已实现 |
| run 基线 + 编排器计算的 `git diff --stat` | 已实现 |
| 只读角色越权检查（含偷偷 commit） | 已实现 |
| 离线自测（88 例，无需模型与网络） | 已实现 |
| 断点续跑 / 单阶段重试 | 未做 |
| 每阶段独立 `git worktree` | 未做 |
| 并行闸门（review 与 test 同时跑） | 未做 |
| token / 成本账 | 未做 |
| 任务队列（一次接多个任务） | 未做 |

## 2. 参考项目

原则：**只借结构性做法，不借框架**。这个项目的价值是「闸门能说不」，
而多数 agent 框架优化的是「agents 多聊天」，目标不同。

| 项目 | 借了什么 | 明确不借 |
| --- | --- | --- |
| [github/spec-kit](https://github.com/github/spec-kit) | 阶段之间以**文件产物**交接（spec → plan → tasks → implement），`converge` 反复收敛直到一致 | slash-command / CLI 形态；它服务于单一 agent 的交互式流程，这里是无人值守的编排 |
| [bmad-code-org/BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD) | 固定 persona + 文档作为唯一事实来源 | 那套重文档流程（PM/architect/QA 的全套模板），对单人维护太重 |
| [steveyegge/gastown](https://github.com/steveyegge/gastown) | 每个 agent 独立 worktree、工作队列（多任务并行） | 整套 workspace manager 与它的运行时；等有并行需求再谈 |
| [dagger/container-use](https://github.com/dagger/container-use) | agent 不碰真实 checkout | 容器编排依赖；嵌入式场景更常见的阻碍是工具链而不是隔离 |
| [openai/codex](https://github.com/openai/codex) | `codex exec resume` / `fork`（延续会话）、`--json`（事件与 token 用量）、`--worktree`（托管 worktree） | ——它是被编排的对象，参数集在 `harness/agentteam/codex.py` 里冻结 |
| [microsoft/autogen](https://github.com/microsoft/autogen) / [crewAI](https://github.com/crewAIInc/crewAI) / [claude-flow](https://github.com/ruvnet/claude-flow) | 读它们的多 agent 拓扑，确认我们不需要通用编排引擎 | 通用编排库本身：引入后闸门语义要重新实现一遍，且与「不自动提交」的约束冲突 |

一句话总结：**交接学 spec-kit / BMAD，隔离学 gastown，能力直接吃 codex CLI 自带的**。

## 3. 下一个里程碑（v0.3：断点续跑）

现在跑到第 5 个阶段失败，前面的产物只能靠人读 `manifest.json`；重跑要从
`research` 开始，等于把这几个小时重花一遍。

目标：

1. `python -m agentteam resume <run-id>`：从 `manifest.json` 里第一个非 `pass`
   的阶段接着跑，复用已落盘的 `artifact.json`。
2. `--from <role>`：显式从某个阶段开始（改任务后重跑 `coding` 用得上）。
3. 续跑必须**重新记录 baseline**（`baseline.json` 追加而不是覆盖），否则
   diff 会跨 run 累积，闸门会审到上一次的改动。
4. 自测：假 CLI 在第 N 阶段崩溃 → `resume` → 阶段序号连续、产物被复用、
   总阶段数不超 `MAX_STAGES`。

刻意不做：自动重试（一个阶段失败先要人看一眼，重试只会把同样的错重花一遍钱）。

## 4. 之后的候选（按价值排序，不确定是否要做）

| 里程碑 | 内容 | 触发条件 |
| --- | --- | --- |
| v0.4 | 每个 run 一个 `codex exec --worktree`，失败就丢，目标仓库永不被弄脏 | 开始对真实仓库跑或多人共用时 |
| v0.5 | `review` 与 `test` 并行（两者都只读/只改测试，互不依赖），任一失败才进 `debug` | 单次 run 时间成为抱怨点时 |
| v0.6 | 解析 `codex exec --json` 的 `turn.completed`，把每阶段 token 与总耗时写进 manifest | 有人问「一次 run 花了多少」时 |
| v0.7 | 每个角色独立 `--model`（研究用小模型、编码用大模型） | 成本或质量出现明显差异时 |
| v0.8 | 任务队列：一次投多个任务，按 `MAX_STAGES` 分片 | 真正批量使用时 |

## 5. 判断标准

加任何功能前问三个问题：

1. 它会不会让闸门更容易被绕过？
2. 它能不能在离线自测里被证明（`tests/` 不需要模型）？
3. 失败时，人能不能从 `runs/<run-id>/` 里看出是谁、在哪一步、为什么？

三个都答不上来的功能，先不加。
