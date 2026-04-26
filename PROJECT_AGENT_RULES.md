# 项目协作规范

本文档用于记录在 `mutil_agent_v1` 项目中与 AI 助手协作时必须遵守的本地规则。

## 每次对话的加载规则

每次 AI 助手在本项目中开始处理用户请求、运行命令、查看代码或修改文件前，都应先读取并遵守本规范文件：

```text
D:\python\mutil_agent_v1\PROJECT_AGENT_RULES.md
```

本文件不是可执行脚本，不应当作为命令运行；它应当作为项目级协作规则被加载、阅读和执行。

如果用户后续提出的新要求与本文档冲突，应先向用户确认，不应擅自覆盖这些安全规则。

## Python 运行环境

本项目默认使用以下 conda 环境中的 Python 解释器运行：

```powershell
D:/anaconda1/envs/multi_agent_v1/python.exe
```

执行 Python、pytest、uvicorn、streamlit 等项目相关命令时，应优先显式使用该解释器或该环境下的可执行文件。

示例：

```powershell
& 'D:/anaconda1/envs/multi_agent_v1/python.exe' -m pytest tests/ -q
```

```powershell
D:\anaconda1\envs\multi_agent_v1\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

```powershell
D:\anaconda1\envs\multi_agent_v1\Scripts\streamlit.exe run frontend/streamlit_app.py --server.address 127.0.0.1 --server.port 8501
```

## 文件安全规则

严禁误删或批量删除本地文件。

尤其禁止在未经用户明确确认的情况下删除以下磁盘中的文件或目录：

- `C:\`
- `D:\`
- `E:\`

包括但不限于以下危险操作：

- 递归删除目录
- 清空目录
- 删除通配符匹配到的文件
- 删除项目外部路径
- 删除用户未明确指定的文件
- 使用 `git reset --hard`、`git clean -fd` 等会丢失本地改动的命令

如确实需要删除文件，必须先说明：

1. 要删除的具体绝对路径
2. 删除原因
3. 删除影响
4. 是否可恢复

只有在用户明确确认后才能执行。

## 工作区规则

默认工作目录：

```text
D:\python\mutil_agent_v1
```

除非用户明确要求，不应修改项目外部文件。

执行命令前应优先确认当前目录，避免在错误路径下运行项目命令。
