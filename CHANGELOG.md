# 变更记录（CHANGELOG）

格式参照 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### Added

- 六个角色定义（`research` / `coding` / `review` / `debug` / `test` / `flash`），
  每个角色独立的沙箱权限与 prompt。
- `harness/agentteam` 编排器：按状态机调用 `codex exec`，prompt 走 stdin、
  结论走 `-o` + `--output-schema`，全过程落盘到 `runs/<run-id>/`。
- 闸门语义：`review` / `test` 的 `verdict` 为唯一通过条件；失败回退 `debug`，
  轮次上限可配置。
- `flash` 角色默认只产出计划，需要 `--allow-flash` 才会进入流水线，且从不执行烧录。
- 离线自测：`tests/fake_codex.py` 假 CLI + 角色/命令构造/结论解析/流水线四组用例。
- 阶段间产物交接（`harness/agentteam/handoff.py`）：每个阶段收尾落成 `artifact.json` / `artifact.md`，下游 prompt 的 `## Handoff from previous stages` 段带的是上游产物正文（plan / verdict / 散文），不是状态字符串。预算 9000 / 6000 / 18000 字符，超预算按行截断并标注。
- run 基线（`harness/agentteam/gitinfo.py` + `baseline.json`）：记录开始时的 `HEAD` 与工作区状态，闸门 prompt 由编排器注入 `git diff --stat <baseline>` 与未跟踪文件清单。
- 测试：新增 `tests/test_handoff.py`（15 例）；`tests/test_pipeline.py` 补 5 例，覆盖「plan 真的进到 coding prompt」「review 拿到编排器算的 diff」「只读角色 commit 判违规」。
- 仓库治理：内核风格提交门禁（含 DCO）、PR 标题与合并清单门禁、分支保护配置、
  建仓脚本与本地钩子。`prepare-commit-msg` 负责补 DCO 签名，因为
  `format.signOff` 在 git 2.55 上实测不生效。

### Fixed

- `research` 的计划从未进入 `coding` 的 prompt：旧版本只拼出 `previous stages: research=pass`，
  下游只能重新猜一遍，等于「声明有交接、实际没交接」。
- 只读角色的越权检查只比 `git status`，它 commit 之后工作区又是干净的；
  现在比 `HEAD` 与相对 run 基线的 diff 摘要，commit 同样判 `violation`。
