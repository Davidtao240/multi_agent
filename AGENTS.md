# Agent Instructions

This file defines repository-level instructions for AI assistants working in this project.

## Required First Step

Before reading code, running commands, or editing files in this repository, read and follow:

```text
D:\python\mutil_agent_v1\PROJECT_AGENT_RULES.md
```

`PROJECT_AGENT_RULES.md` is a project policy document, not an executable script. Read it as instructions.

## Python Environment

Use this Python interpreter for project commands:

```text
D:/anaconda1/envs/multi_agent_v1/python.exe
```

Examples:

```powershell
& 'D:/anaconda1/envs/multi_agent_v1/python.exe' -m pytest tests/ -q
```

```powershell
D:\anaconda1\envs\multi_agent_v1\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

```powershell
D:\anaconda1\envs\multi_agent_v1\Scripts\streamlit.exe run frontend/streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

## File Safety

Never delete local files or directories without explicit user confirmation.

This especially applies to:

- `C:\`
- `D:\`
- `E:\`

Do not run destructive commands unless the user explicitly requests and confirms them, including:

- recursive deletion
- wildcard deletion
- deleting files outside this repository
- `git reset --hard`
- `git clean -fd`

If deletion is ever necessary, first state the exact absolute path, reason, impact, and recoverability, then wait for explicit confirmation.

## Repository Scope

Default workspace:

```text
D:\python\mutil_agent_v1
```

Do not modify files outside this repository unless the user explicitly asks.

