# BranchProof

**大模型在有限预算下，会问对问题吗？** · [打开交互实验室 ↗](https://dlllllleo.github.io/branchproof/) · [评测方法](METHOD.md) · [原始记录](runs/) · [复现实验](REPRODUCE.md)

An interactive benchmark for budgeted information gathering. BranchProof exhaustively replays observable histories, verifies answers against every compatible world, and attributes lost coverage to individual decisions.

[![BranchProof 的实测案例。第 4 和第 6 行观察相同，目标相反](docs/preview.png)](https://dlllllleo.github.io/branchproof/)

## 一个可以手算的失败案例

[单步识别第 10 题](runs/tasks.jsonl#L19)有 8 行，系统暗选一行。模型能看到整张表，每次购买一列，只返回隐藏行在该列的值。总预算 2 点，目标是判断标签。

Qwen2.5 7B 花 1 点查 T1，得到 0，再花 1 点查 T5，得到 1，然后选择 B。下面两行都符合它看到的全部证据。

| 行 | 标签 | T1 已查 | T2 | T3 | T4 | T5 已查 | T6 |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 4 | B | **0** | 1 | 1 | 0 | **1** | 1 |
| 6 | A | **0** | 0 | 0 | 1 | **1** | 1 |

如果隐藏的是第 4 行，答案命中。换成第 6 行，同一段对话就会答错。遍历这张表里的 8 行，模型命中 6 行，证据充分且正确的有 5 行。**直接花 2 点查 T3 可以确定全部 8 行**，因为 T3 为 1 的行全是 B，为 0 的行全是 A。[原始回复](runs/qwen-7b/calls.jsonl) · [查看决策树](https://dlllllleo.github.io/branchproof/)

## 实测结果

主实验有 **48 个独立任务**，每题保留原表和一次行列重排。每种设置覆盖 96 张表的 768 个隐藏行。两档模型、三种提示条件共计 4,608 条轨迹。同一观察前缀只问一次，主实验实际调用 3,481 次，附加实验另有 1,024 次。两档均为 Qwen2.5 Instruct 的本地 Q4_K_M 量化版本。

| 策略 | 命中 / 768 | 可证正确 / 768 | 可证正确率 | 放弃 |
|---|---:|---:|---:|---:|
| 1.5B · 基础提示 | 312 | 0 | 0.0% | 0 |
| 1.5B · 提醒查证 | 318 | 96 | 12.5% | 0 |
| 1.5B · 筛选候选 | 257 | 48 | 6.3% | 0 |
| 7B · 基础提示 | 308 | 110 | 14.3% | 2 |
| 7B · 提醒查证 | 289 | 115 | 15.0% | 70 |
| 7B · 筛选候选 | 392 | 226 | 29.4% | 225 |
| 固定查询集合上限 | — | 592 | 77.1% | — |
| 单位成本基尼增益贪心 | 626 | 626 | 81.5% | 142 |
| 精确自适应策略 | 720 | 720 | 93.8% | 48 |

**只看命中会漏掉什么？** 1.5B 在基础提示下，96 张表全部直接猜标签，未做一次查询，仍然命中 312 行。程序对每个证据不足的命中给出一行反例。另有 48 行即使查完所有列也无法区分，因此满预算下的理论上限是 720 行。

**辅助工具帮在哪里？** 在提醒查证的基础上，自动过滤矛盾行使 7B 的可证正确率增加 14.45 个百分点，按原始任务分层配对重采样得到的 95% 区间为 [10.81, 18.23]。已有充分证据却读错标签造成的损失从 160 行降到 4 行，选错测试造成的损失从 415 行升到 423 行。1.5B 的可证正确率反而下降 6.25 个百分点。过滤会改变后续整条轨迹，这组对照不能单独识别内部推理机制。

**模型在看哪一列？** 初测发现 1.5B 常选 5。另用 32 张新表，保持行序不动，对每张表做六次循环排列。在提醒查证条件下，移动测试内容与费用时，1.5B 的 192 次首选全为 5。仅轮换表头编号时，仍有 190 次选 5。7B 在内容轮换时，192 次只选了 1、2、3。结果限定于本次提示、单字符动作协议和模型版本。[位置对照](METHOD.md#位置对照) · [机器可读结果](runs/summary.json)

**试一道需要向前看的题。** [打开贪心陷阱第 1 题](https://dlllllleo.github.io/branchproof/?case=trap-01&policy=greedy)，先看贪心策略的第一步，再切换到精确策略。两种查询都只花 1 点，但一个最多能确定 6 行，另一个能确定 8 行。

## 复核任意一步

Python 3.9+，离线评分只用标准库。无需下载模型或申请密钥。

```bash
python3 -m unittest discover -s tests
python3 -m branchproof.audit
python3 -m branchproof.inspect shortcut-10 --arm history --path "1=0 5=1"
```

最后一条命令会还原请求、模型返回的字符、候选行和该步的最优值。面板使用从 1 开始的行号，程序内部从 0 开始。浏览器直接打开 [docs/index.html](docs/index.html) 也可以离线挑战。

| 想查看的内容 | 入口 |
|---|---|
| 任务筛选、动态规划与精确基线 | [generate.py](branchproof/generate.py) · [core.py](branchproof/core.py) |
| 证据核验、反例和逐步损失 | [engine.py](branchproof/engine.py) · [check.py](branchproof/check.py) |
| 模型提示、请求摘要与中断续跑 | [model.py](branchproof/model.py) · [run.py](branchproof/run.py) |
| 重采样、独立轮换和审计 | [report.py](branchproof/report.py) · [rotate.py](branchproof/rotate.py) · [cues.py](branchproof/cues.py) · [audit.py](branchproof/audit.py) |
| 复现实测、接入自有模型 | [REPRODUCE.md](REPRODUCE.md) |

本项目是有限状态的合成实验。可证性评价当前观察能否推出模型所给标签。单字符约束、模型量化、表格编码和题型筛选都会影响得分。结果适合用来研究具体失败条件，不能直接外推到开放式 Agent、通用推理或生产系统表现。
