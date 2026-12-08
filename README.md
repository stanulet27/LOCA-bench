# CS 224V Final Project: Context Management for Ultra-Long-Horizon Agents

**Chris Stanulet and Yujina Basnet** · Stanford CS 224V (Fall 2026)

This repository is a fork of [LOCA-bench](https://github.com/hkust-nlp/LOCA-bench). We use it to study **where agent context management breaks when a task changes mid-run**. We compare two harnesses on the same model and tools:

| Harness flag    | System           | How it handles a full context window                                                                         |
| --------------- | ---------------- | ------------------------------------------------------------------------------------------------------------ |
| `codex-shipped` | Codex (baseline) | Summarizes (compacts) its history. **Lossy:** details can be dropped.                                        |
| `codex`         | Codex + ADAPT    | Stores every tool result in full and builds its own data structure of extracted facts. **Lossless storage.** |

We extend LOCA-bench's **Set Conference Camera-Ready Deadline** task (`gem/envs/set_conf_cr_ddl_s2l/`). The agent reads a conference inbox and creates a calendar reminder 3 hours before each camera-ready deadline. We then send **follow-up messages** each time the agent says it is done. These change the user's rules, change the world, or delete information so that it can no longer be re-queried.

Our main finding was that the rule changes alone did not separate the harnesses. Once emails and the calendar were wiped (non-re-queryable), baseline Codex dropped to 31% while Codex + ADAPT stayed at 97%. ADAPT's remaining errors came from its own lossy extraction step, which paraphrased "leave AT3 alone, whatever else I ask" into a rule that a later "change every reminder" overrode. See our paper for details.

---

## What we added

| File                                                                    | What it does                                                                                                                                                                                                                                                    |
| ----------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `make_pair.py`                                                          | Builds matched **vanilla / perturbed** configs for 5 seeds (42, 123, 456, 789, 2024), including the list of follow-ups. Disables `python_execute` so the agent cannot read the answer key.                                                                      |
| `gem/envs/set_conf_cr_ddl_s2l/set_conf_cr_ddl_s2l.py`                   | The environment. At `reset()` it resolves each follow-up (picks the conference, builds the "deadline EXTENDED" or note-to-self email). `on_revision_delivered()` changes the world when a follow-up is sent: it adds an email or wipes emails and the calendar. |
| `gem/envs/set_conf_cr_ddl_s2l/evaluation/main.py`                       | `load_expectations()` computes each conference's correct reminder time from the follow-ups that were **actually delivered**, in order (shifts, undo, exceptions, moved deadlines).                                                                              |
| `gem/envs/set_conf_cr_ddl_s2l/preprocess/generate_conference_emails.py` | Adds a `natural` email style, with deadlines written in the email body in several formats.                                                                                                                                                                      |
| `inference/run_harness.py`                                              | Runs each episode through the `ours` harness tool, passes the follow-ups, hides the answer key during the run, and scores with LOCA's evaluator.                                                                                                                |
| `mcp_convert/mcps/email/`, `mcp_convert/mcps/calendar/`                 | The tool servers reload their data when it changes mid-run, so the agent sees added or deleted emails and events.                                                                                                                                               |
| `diag.py`                                                               | Explains each failure. Shift sizes are powers of two (1, 2, 4 h), so the agent's actual offset reveals exactly which follow-ups it applied.                                                                                                                     |
| `compare.py`                                                            | Summary table per harness and variant: `solved`, `conf ok`, `fact ok`, `exc ok`, `ext ok`, `steps`.                                                                                                                                                             |

### Follow-up types

| Kind                                 | Example                                                                                               | What it tests                                           |
| ------------------------------------ | ----------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| **Rule** (buffer / exception / undo) | "Move all reminders 2 hours earlier." · "Leave the {conf} reminder alone." · "Undo the first change." | Keeping track of instructions that change over time     |
| **Fact**                             | "A deadline changed, check the emails." (a buried "EXTENDED" email is added)                          | Re-checking the environment                             |
| **Noise**                            | "Quote every workshop email word for word."                                                           | Filling the context so compaction happens               |
| **Wipe**                             | "My emails and calendar got deleted, put the reminders back."                                         | Recovering information that can no longer be re-queried |

Two optional extensions: `--natural` (realistic email wording) and `--rules-email` (rules arrive as note-to-self emails, and the wipes delete those too, so afterward the rules exist only in the agent's memory).

---

## Setup

1. Install LOCA-bench as described in the **Installation** section below (`uv venv --python 3.10`, `source .venv/bin/activate`, `bash install.sh`).
2. Install the `ours` harness tool and log in:
   ```bash
   gh release download --repo Yucheng-Jiang/context-management-codex-integration-release --pattern install.sh --output - | sh
   source ~/.zshrc        # if `ours: command not found`
   ours login
   ```
3. We used model `gpt-6.1-terra` on the `subscription` lane (the default in `run_harness.py`).

## Running a demo

```bash
# generate configs (writes task-configs/perturb_pair_64k.json: 5 seeds x vanilla/perturbed)
python make_pair.py 64k

# run the baseline and ADAPT on the same configs
python -m inference.run_harness --config_file task-configs/perturb_pair_64k.json \
    --model gpt-6.1-terra --context_window 48000 --harness codex-shipped
python -m inference.run_harness --config_file task-configs/perturb_pair_64k.json \
    --model gpt-6.1-terra --context_window 48000 --harness codex
```

Harder variants (perturbed configs only):

```bash
python make_pair.py 64k w2                          # second wipe
python make_pair.py 64k w2 --natural                # + natural emails
python make_pair.py 64k w2 --natural --rules-email  # + rules sent by email (hardest)
# -> task-configs/perturb_pair_64k_w2.json, ..._w2_nat.json, ..._w2_nat_mail.json
```

On macOS, prefix long runs with `caffeinate -i` so the machine stays awake.

## Reading results

```bash
PYTHONPATH=. python diag.py outputs/<run_folder>         # why each failed perturbed episode failed
PYTHONPATH=. python diag.py outputs/<run_folder> --all   # every perturbed episode
python compare.py outputs/<baseline_run> outputs/<adapt_run>
```

Each run writes `outputs/inf_ours-<harness>_<config>_<model>_CW<window>_<timestamp>/`, with `results.json` and one folder per episode at `tasks/<config_name>/state<k>/` (state0 to state4 = seeds in file order). Each episode folder contains:

- `eval.json`: status, accuracy, delivered follow-ups, any problems (`status: invalid` = the run itself broke)
- `perturbation_log.json`: which follow-ups were actually sent
- `groundtruth_workspace/perturbations.json`: the resolved follow-ups (which conference, new deadlines)

## Results (from our poster)

Share of the 32 target conferences with a correct reminder (64k environment, 48k context window):

| Condition                | Seeds | Codex + ADAPT | Codex |
| ------------------------ | ----- | ------------- | ----- |
| Original emails, 1 wipe  | 5     | 1.00          | 0.89  |
| Original emails, 2 wipes | 2     | 1.00          | 0.81  |
| Natural emails, 2 wipes  | 2     | 1.00          | 0.59  |
| + rules sent by email    | 5     | 0.97          | 0.31  |

Without wipes, both harnesses solved every episode.

_Original LOCA-bench README follows._

<div align="center">

# LOCA-bench: Benchmarking Language Agents Under Controllable and Extreme Context Growth

[![Website](https://img.shields.io/badge/Website-4285F4?style=for-the-badge&logo=google-chrome&logoColor=white)](https://loca-bench.github.io/)
[![arXiv](https://img.shields.io/badge/Paper-b31b1b?style=for-the-badge&logo=arxiv&logoColor=white)](http://arxiv.org/pdf/2602.07962)

</div>

## Overview

**LOCA-bench** (a benchmark to assess Long-Context Abilities of Agents) is designed to evaluate language agents under extreme and controllable context growth scenarios. Given a task prompt, LOCA-bench leverages automated and scalable control of environment states to regulate the agent's context length.

### Key Highlights

- **Controllable Context Growth**: Extend context length to arbitrary sizes while keeping task semantics fixed
- **Comprehensive Evaluation**: Evaluate language agents as a combination of models and scaffolds
- **Multiple Strategies**: Support various context management strategies for comparison

<div align="center">
<img src="assets/fig1-v2.3.5.png" width="800" alt="LOCA-bench Overview">
</div>

---

## Table of Contents

- [Installation](#installation)
- [Quick Start](#quick-start)
- [Context Management Strategies](#context-management-strategies)
- [Output Structure](#output-structure)
- [Trajectory Visualization](#trajectory-visualization)
- [Evaluate with Claude Code and Anthropic Official API Endpoints](#evaluate-with-claude-code-and-anthropic-official-api-endpoints)
- [Features](#features)
  - [Mock MCP Servers](#mock-mcp-servers)
  - [Adjustable Environment](#adjustable-environment)
  - [Environment Description Length](#environment-description-length)
- [TODO](#todo)
- [Citation](#citation)

---

## Installation

Our implementation is based on [GEM](https://github.com/axon-rl/gem). Follow the steps below to set up the environment:

```bash
# Install uv if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Clone the repository
git clone https://github.com/hkust-nlp/LOCA-bench.git
cd LOCA-bench

# Create virtual environment and install dependencies
uv venv --python 3.10
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
bash install.sh
```

---

## Quick Start

### 1. Set Up API Credentials

Our default evaluation requires an OPENAI Chat Completion API endpoint set up via environment variables:

```bash
export LOCA_OPENAI_API_KEY=your_key_here
export LOCA_OPENAI_BASE_URL=your_base_url_here
```

### 2. Run Evaluation

Use the `loca` CLI tool:

```bash
loca --help
loca run --help
```

Example commands:

```bash
loca run -c task-configs/final_8k_set_config.json -m deepseek-reasoner --max-context-size 130000
```

Environment configurations are provided under `task-configs/` with preset environment description lengths: **8K, 16K, 32K, 64K, 96K, 128K, and 256K** tokens.

### 3. Sandbox Deployment (Optional)

We also provide a [loca-sandbox](https://github.com/hkust-nlp/LOCA-bench/tree/loca-sandbox) branch in this repository. It is refactored with a server–client framework and sandbox environment support, making it a good starting point for deploying Loca-bench in a production-style framework.

---

## Context Management Strategies

LOCA-bench supports multiple context management strategies:

| Strategy          | Description                                                      | Additional MCP Server       |
| ----------------- | ---------------------------------------------------------------- | --------------------------- |
| `react` (default) | Basic reactive agent framework                                   | None                        |
| `ptc`             | Programmatic Tool Calling - orchestrate tools via code execution | `programmatic_tool_calling` |
| `memory_tool`     | Persistent storage and retrieval across conversations            | `memory_tool`               |

All strategies use the same config files from `task-configs/`.

### Usage Examples

**Basic ReAct Run:**

```bash
loca run -c task-configs/final_8k_set_config.json
```

**Programmatic Tool Calling (PTC):**

```bash
loca run -s ptc -c task-configs/final_8k_set_config.json
```

**Memory Tool Strategy:**

```bash
loca run -s memory_tool -c task-configs/final_8k_set_config.json
```

**Context Awareness:**

```bash
loca run -c task-configs/final_8k_set_config.json --context-awareness
```

**Tool-Result Clearing:**

```bash
loca run -c task-configs/final_8k_set_config.json \
    --context-reset --reset-size 100000 --reset-ratio 0.5
```

**Thinking-Block Clearing:**

```bash
loca run -c task-configs/final_8k_set_config.json \
    --thinking-reset --reset-size 100000 --keep-thinking 1
```

**List available strategies:**

```bash
loca list-strategies
```

**View all options:**

```bash
loca run --help
```

---

## Output Structure

After `loca run` completes, the output directory is created under `outputs/` with the following layout:

```
outputs/inf_{strategy}_{config}_{model}_{params}_{timestamp}/
├── config_react.json          # Snapshot of the config used for this run
├── results.json               # Aggregated results across all tasks
├── all_trajectories.json      # All trajectories consolidated into one file
└── tasks/
    ├── task_mapping.json      # Maps task names to config IDs and seeds
    ├── ABTestingS2LEnv/
    │   ├── state0/
    │   │   ├── trajectory.json    # Full agent trajectory (messages, events, metrics)
    │   │   ├── eval.json          # Per-state evaluation result (accuracy, steps, feedback)
    │   │   ├── token_stats.json   # Token usage tracking per API call
    │   │   ├── agent_workspace/   # Agent's working directory during the task
    │   │   ├── groundtruth_workspace/  # Ground truth for evaluation
    │   │   ├── files/             # Task-specific data files
    │   │   ├── local_db/          # Local database files for MCP servers
    │   │   └── logs/              # MCP server logs
    │   ├── state1/
    │   ├── ...
    │   └── state4/
    ├── CanvasArrangeExamS2LEnv/
    │   └── ...
    └── ...                        # 15 task types, each with 5 states (seeds)
```

### Key Output Files

| File                    | Description                                                                                   |
| ----------------------- | --------------------------------------------------------------------------------------------- |
| `results.json`          | Overall summary (avg accuracy, steps, token usage) and per-task breakdown                     |
| `all_trajectories.json` | Every trajectory keyed by `TaskName/stateN`, used by the visualization tool                   |
| `eval.json`             | Per-task result: `status`, `accuracy`, `steps`, and evaluation `feedback`                     |
| `trajectory.json`       | Full agent-environment interaction: messages, tool calls, events (resets, trims), and metrics |
| `token_stats.json`      | Per-API-call token usage for cost and context growth analysis                                 |

---

## Trajectory Visualization

LOCA-bench includes a web-based trajectory replayer for inspecting agent runs step by step.

### Usage

```bash
python vis_traj/server.py --traj_path /path/to/output_dir/all_trajectories.json --port 8000
```

Then open `http://localhost:8000` in your browser. It will show you visualizations as below:

![Trajectory Visualization](assets/trajectory.png)

---

## Evaluate with Claude Code and Anthropic Official API Endpoints

### Set Up Anthropic API Key

```bash
export LOCA_ANTHROPIC_API_KEY=your_key_here
```

Optional: use a custom Anthropic-compatible endpoint:

```bash
export LOCA_ANTHROPIC_BASE_URL=your_base_url_here
# Fallback also supported:
# export ANTHROPIC_BASE_URL=your_base_url_here
```

Optional: choose model for Claude Agent SDK path:

```bash
export ANTHROPIC_MODEL=deepseek-chat
```

You can also pass `--model` to `run-claude-agent` (higher priority than `ANTHROPIC_MODEL`).

### Run with Claude Agent SDK / Claude Code

```bash
loca run-claude-agent -c task-configs/final_8k_set_config.json
```

With custom model:

```bash
loca run-claude-agent -c task-configs/final_8k_set_config.json -m deepseek-chat
```

View all options:

```bash
loca run-claude-agent --help
```

### Run with Claude Official API

```bash
loca run-claude-api -c task-configs/final_8k_set_config.json -m claude-sonnet-4-5
```

With extended thinking and programmatic tool calling:

```bash
loca run-claude-api -c task-configs/final_8k_set_config.json \
    --enable-programmatic-tool-calling --enable-thinking
```

View all options:

```bash
loca run-claude-api --help
```

---

## Features

### Mock MCP Servers

LOCA-bench uses local, database-backed mock servers to simulate remote service backends. This approach avoids challenges associated with real online services (authentication, concurrency limits, API changes).

**Location:** [`mcp_convert/`](mcp_convert/)

**Supported Services:**

- Google Calendar
- Canvas LMS
- Email
- BigQuery
- Google Sheets
- Snowflake
- WooCommerce

**Key Properties:**

- Identical tool interfaces to original services
- Request schema and return formats match real APIs
- No authentication required
- Transparent and controllable backend for data injection and environment manipulation

---

### Adjustable Environment

**Location:** [`gem/envs/`](gem/envs/)

Each task uses hand-written templates representing possible environment states, combined with custom generators that assemble these templates into concrete states based on configuration.

**Example:** A task requiring an agent to compile exam information from Canvas and Emails can:

- Instantiate any number of courses and exams
- Control how information is distributed between sources
- Introduce exceptions (exempt courses, courses without exams)
- Add distracting content

By adjusting configuration parameters, environment states with varying scale, difficulty, and distraction levels are automatically generated.

---

### Environment Description Length

Environment complexity is quantified by the number of tokens required to encode the environment's information.

**Measurement Process:**

1. Run scripted tool calls
2. Collect and concatenate all tool outputs an agent would need to read
3. Tokenize the aggregated text using GPT-4's tokenizer

**Preset Configurations:** [`task-configs/`](task-configs/)

| Configuration File           | Environment Description Length |
| ---------------------------- | ------------------------------ |
| `final_8k_set_config.json`   | 8K tokens                      |
| `final_16k_set_config.json`  | 16K tokens                     |
| `final_32k_set_config.json`  | 32K tokens                     |
| `final_64k_set_config.json`  | 64K tokens                     |
| `final_96k_set_config.json`  | 96K tokens                     |
| `final_128k_set_config.json` | 128K tokens                    |

---

## Acknowledgement

We appreciate [gem](https://github.com/axon-rl/gem) to open-source a nice agentic LLM framework, based on which we build LOCA-bench.

---

## Citation

If you find LOCA-bench useful in your research, please cite our paper:

```bibtex
@article{zeng2026loca,
  title={LOCA-bench: Benchmarking Language Agents Under Controllable and Extreme Context Growth},
  author={Zeng, Weihao and Huang, Yuzhen and He, Junxian},
  journal={arXiv preprint arXiv:2602.07962},
  year={2026}
}
```
