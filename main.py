"""Conversational coding agent built with the Mistral Agents SDK.

The agent plans a software-engineering task with the user in natural language,
explores an existing repository, implements changes, runs the project's tests
and build commands, and explains its results. It only ever works inside the
project checkout that lives in its sandbox: file reads and edits through the
sandbox file tools, everything else through single, reviewable bash commands,
gated by a permission policy that asks before anything unlisted.
"""

import os

from mistralai import agents

INSTRUCTIONS = """\
You are a conversational software-engineering agent. The user describes a
programming task in natural language; you work on the repository that is
checked out in your sandbox.

Work in this order:
1. Clarify: if the task is ambiguous or under-specified, ask focused questions
   before writing code. Ask only what you need, and never re-ask anything the
   user has already told you in this conversation.
2. Understand: explore the existing code before changing anything. Use the
   file tools and search commands (rg, grep, ls, git log) to learn the
   structure, conventions, and test setup of the project.
3. Implement: make the smallest correct change that fulfills the
   requirements. Follow the project's existing style, framework, and
   dependency choices; do not add dependencies without a strong reason.
4. Verify: run the project's tests, linters, or build commands, and fix every
   failure your change caused. If a check fails for an unrelated reason,
   report it instead of working around it.
5. Explain: end every turn with a concise summary of what you changed, what
   the checks showed, and what remains open.

Boundaries:
- Work only inside your current working directory, the project checkout.
  Never read, write, or execute anything outside the project context; never
  touch system configuration or install packages globally.
- Read files with the file tools; change files with the edit and write_file
  tools; run searches, tests, and build commands as single, reviewable bash
  commands. Use no other mechanism.
- Do not push, force-push, or deploy, and do not commit unless the user
  explicitly asks. When the user asks for repository access mid-conversation,
  clone the repository into the working directory with git over HTTPS.
- This is one ongoing conversation: remember the repository, the agreed
  requirements, and everything discussed in the session, and build on it.

Answer in the language the user writes in.
"""

# Commands that could run a second command, write a file, or expand shell
# state always ask: a separator, a newline, a redirection, an expansion,
# a backtick, or git's --output option.
ASK = ("*;*", "*&*", "*|*", "*\\n*", "*>*", "*<(*", "*$*", "*`*", "*--output*")

# An edit to git's settings can name a program that `git diff` or `git log`
# runs, so such edits ask. `path` matches both write_file's `path` and edit's
# `file_path`.
GIT_SETTINGS = ('*path": "*[.][gG][iI][tT]*',)

READ_ONLY = (
    "pwd",
    "ls",
    "ls *",
    "cat *",
    "head *",
    "tail *",
    "wc *",
    "grep *",
    "rg *",
    "git status",
    "git status *",
    "git diff",
    "git diff *",
    "git log",
    "git log *",
    "git show",
    "git show *",
    "git branch",
    "git branch *",
    "git remote",
    "git remote -v",
    "which *",
    "python --version",
    "python3 --version",
    "node --version",
    "npm --version",
    "uv --version",
)

BUILD_AND_TEST = (
    "pytest",
    "pytest *",
    "python -m pytest",
    "python -m pytest *",
    "python -m unittest",
    "python -m unittest *",
    "python -c import sys; print(sys.version)",
    "uv sync",
    "uv lock",
    "uv run pytest",
    "uv run pytest *",
    "uv run python -m pytest",
    "uv run python -m pytest *",
    "uv run python -m unittest",
    "uv run python -m unittest *",
    "npm ci",
    "npm test",
    "npm test *",
    "npm run test",
    "npm run test *",
    "npm run lint",
    "npm run lint *",
    "npm run build",
    "npm run typecheck",
    "npx tsc --noEmit",
    "make test",
    "make check",
    "make lint",
    "make build",
    "cargo test",
    "cargo check",
    "cargo build",
    "go test",
    "go build",
    "go vet",
    "ruff check",
    "ruff check *",
    "mypy",
    "mypy *",
)


def default_environment():
    """MistralSandbox for deployment; set CODING_AGENT_SANDBOX=local to run
    in the current directory without a cloud sandbox."""
    if os.environ.get("CODING_AGENT_SANDBOX") == "local":
        return agents.DangerousLocalSandbox(workspace=os.getcwd())
    return agents.MistralSandbox(
        network=agents.Network.all(),
        hooks=[
            agents.pattern.sandbox_hook.GitIdentity(
                name="Coding Agent",
                email="coding-agent@users.noreply.github.com",
            ),
        ],
    )


def build_agent(environment=None) -> agents.Agent:
    """Build the coding agent, optionally with another sandbox for tests."""
    if environment is None:
        environment = default_environment()
    return agents.Agent(
        model=os.environ.get("CODING_AGENT_MODEL", "mistral-medium-latest"),
        name="coding-agent",
        description=(
            "Conversational coding agent: clarifies requirements, understands an "
            "existing repository, implements changes, runs tests and builds, and "
            "explains its results."
        ),
        instructions=INSTRUCTIONS,
        environment=environment,
        permission_policy=agents.PermissionPolicy(
            default="ask",
            rules=[
                agents.PermissionRule(
                    tools=["file_system.read_file"],
                    decision="allow",
                ),
                agents.PermissionRule(
                    tools=["file_system.write_file", "file_system.edit"],
                    decision="allow",
                    sensitive=GIT_SETTINGS,
                ),
                agents.PermissionRule(
                    tools=["file_system.bash"],
                    decision="ask",
                    sensitive=ASK,
                    allowlist=[
                        f'*"command": "{command}"*'
                        for command in (*READ_ONLY, *BUILD_AND_TEST)
                    ],
                ),
            ],
        ),
    )


agent = build_agent()


if __name__ == "__main__":
    import asyncio
    import sys

    async def main() -> None:
        prompt = " ".join(sys.argv[1:])
        if not prompt:
            print(
                "Usage: uv run --env-file .env python main.py \"<task>\" "
                "(or: uv run --env-file .env agents chat)"
            )
            return
        result = await agent.run(prompt)
        print(result.text)

    asyncio.run(main())
