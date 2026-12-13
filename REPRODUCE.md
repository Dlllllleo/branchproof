# 复现实验

## 离线复核

默认在仓库根目录运行，Python 3.9 及以上，无需外部依赖、显卡、账户或网络。发布环境为 macOS arm64，Python 3.9.6。

```bash
python3 -m unittest discover -s tests
python3 -m branchproof.audit
python3 -m branchproof.audit --dump audit.json
python3 -m branchproof.inspect shortcut-10 --run runs/qwen-7b --arm history --path '1=0 5=1'
```

- audit 会按种子生成表格、还原每个请求、重走所有分支、验证反例、独立穷举最优值和同分最低成本，并逐字节比对汇总文件、公开题目和浏览器数据。默认只读，维护者用 --write 刷新这些派生文件。
- --dump 额外导出机器可读的完整树和逐行核验结果。节点中 loss 的单位是丢失的可证行数。相容集合 rows、反例 witness、原始表行号 world 从 0 开始，动作编号从 1 开始。
- inspect 省略 --path 可比较整棵模型树与最优树。指定空字符串表示根节点。模型组可选 plain、history、filtered。
- runs 下每个目录有一份 config.json，另有主实验 calls.jsonl、内容轮换 rotations.jsonl、表头与菜单轮换 cues.jsonl。记录保存原始输出字符、终止原因、服务端模型别名、构建指纹、token 计数、首个使用位置与请求 SHA-256，不含访问密钥、主机地址或服务端生成的 ID。完全相同的请求只保留第一条响应。请求摘要基于按键排序的紧凑 UTF-8 JSON。
- docs/index.html 可双击打开。可选浏览器测试需要 Node.js、Playwright 和 Chromium。设置 CHROME 为自有浏览器可执行路径，或使用 Playwright 已安装的 Chromium。先生成 audit.json，再运行下面的测试。

```bash
AUDIT=audit.json node tests/ui.cjs
```

## 重新推理

实测使用 [llama.cpp b13171](https://github.com/ggml-org/llama.cpp/releases/tag/b13171)，响应中的构建指纹为 b13171-88405c1af。模型文件使用上游 Qwen2.5 Instruct 的 Q4_K_M 版本。7B 两个分片从 ModelScope 下载，并按 Hugging Face 对应版本的 LFS 摘要逐个核对。仓库仅含合成题、评测代码和实验记录，不分发权重。

| 模型与版本 | 文件名 | SHA-256 |
|---|---|---|
| [1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9) | qwen2.5-1.5b-instruct-q4_k_m.gguf | 6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e |
| [7B](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/tree/bb5d59e06d9551d752d08b292a50eb208b07ab1f) | qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf | dfce12e3862a5283ccfb88221b48480e58745165de856439950d0f22590580db |
| [7B](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/tree/bb5d59e06d9551d752d08b292a50eb208b07ab1f) | qwen2.5-7b-instruct-q4_k_m-00002-of-00002.gguf | 539cf93f78e887edea1c04e2d7d8cdaca9d01dae9c9025bcb8accbe29df3d72a |

示例使用两个放在同一目录的 7B 分片，启动时指定第一个。若用 1.5B，替换模型文件名、模型别名和写入目录。llama-server 应可从当前终端启动。

```bash
llama-server -m qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf -a qwen-7b --host 127.0.0.1 --port 18957 -c 4096 -np 1 -ngl 99 --seed 42 --no-webui
```

另开终端，回到仓库根目录执行。前三条需要模型服务。指定新目录可以避免误用已有的请求缓存。

```bash
python3 -m branchproof.run scratch/replica --model qwen-7b --base-url http://127.0.0.1:18957/v1
python3 -m branchproof.rotate scratch/replica --base-url http://127.0.0.1:18957/v1
python3 -m branchproof.cues scratch/replica --base-url http://127.0.0.1:18957/v1
python3 -m branchproof.audit --run scratch/replica
python3 -m branchproof.rotate scratch/replica
python3 -m branchproof.cues scratch/replica
```

请求固定 temperature=0、seed=42、max_tokens=4。服务端使用模型内置对话模板和单槽推理，按当前合法字符集合做语法约束。运行命令可以中断续跑。重放发布记录应得到相同得分。重新推理时，硬件、量化版本、提示缓存和推理内核的差异均可能改变输出。采集时两个本地服务有部分运行时间重叠，未用运行时长比较模型。

## 接入其他模型

适用于兼容 OpenAI Chat Completions 且支持相应生成参数的接口。服务需要鉴权时，把密钥放入进程环境变量 BRANCHPROOF_KEY，仅向信任的接口发送。自有服务不支持 llama.cpp 语法参数时增加 --no-grammar。该条件须单独报告。解析器去除两端空白后只接受一个合法字符，失败会终止该分支并计入无效。HTTP 错误不会伪装成模型回答。

```bash
python3 -m branchproof.run scratch/small --model my-model --base-url http://127.0.0.1:8080/v1 --no-grammar --seed 77 --per-family 1
python3 -m branchproof.audit --run scratch/small
```

主实验每个题型可设置任意正样本数。附加轮换协议始终使用固定的 32 张新表，仅比较第一步。发布实验全部使用本机推理。
