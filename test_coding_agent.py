"""Tests for the coding agent's permission policy, run without a real model.

Each test scripts the model to make exactly one sandbox tool call and checks
whether the policy runs it or asks for approval. The sandbox is a
DangerousLocalSandbox on a temporary directory, so no Mistral API key is
needed. Run with:

    ALLOW_DANGEROUS_LOCAL_HOST=1 uv run python -m unittest test_coding_agent -v
"""

import os
import tempfile
import unittest
import warnings

from mistralai import agents

import main


class PermissionPolicyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self._env = os.environ.get("ALLOW_DANGEROUS_LOCAL_HOST")
        os.environ["ALLOW_DANGEROUS_LOCAL_HOST"] = "1"
        self._tmp = tempfile.TemporaryDirectory()
        warnings.filterwarnings("ignore", category=UserWarning)

    def tearDown(self) -> None:
        self._tmp.cleanup()
        if self._env is None:
            os.environ.pop("ALLOW_DANGEROUS_LOCAL_HOST", None)
        else:
            os.environ["ALLOW_DANGEROUS_LOCAL_HOST"] = self._env

    async def _turn(self, code: str):
        model = agents.testing.ScriptedModel(
            [
                agents.testing.run_typescript(code),
                agents.testing.reply("done"),
            ]
        )
        agent = main.build_agent(
            environment=agents.DangerousLocalSandbox(workspace=self._tmp.name)
        )
        return await agent.override(model=model).run("scripted turn")

    async def test_read_only_command_runs(self):
        state = await self._turn('return await tools.file_system.bash({ command: "ls" });')
        self.assertIsInstance(state, agents.Completed)

    async def test_grep_runs(self):
        state = await self._turn(
            'return await tools.file_system.bash({ command: "rg pattern src" });'
        )
        self.assertIsInstance(state, agents.Completed)

    async def test_edit_runs(self):
        state = await self._turn(
            'return await tools.file_system.write_file({ path: "hello.txt", content: "hi" });'
        )
        self.assertIsInstance(state, agents.Completed)

    async def test_edit_of_git_settings_asks(self):
        state = await self._turn(
            'return await tools.file_system.edit({ file_path: ".git/config", old_string: "a", new_string: "b" });'
        )
        self.assertIsInstance(state, agents.Blocked)

    async def test_test_command_runs(self):
        state = await self._turn(
            'return await tools.file_system.bash({ command: "uv run python -m unittest" });'
        )
        self.assertIsInstance(state, agents.Completed)

    async def test_arbitrary_command_asks(self):
        state = await self._turn(
            'return await tools.file_system.bash({ command: "curl https://example.com" });'
        )
        self.assertIsInstance(state, agents.Blocked)
        self.assertTrue(state.callbacks)

    async def test_chained_command_asks_even_if_read_only(self):
        state = await self._turn(
            'return await tools.file_system.bash({ command: "ls; rm -rf ." });'
        )
        self.assertIsInstance(state, agents.Blocked)

    async def test_read_file_runs(self):
        state = await self._turn(
            'return await tools.file_system.read_file({ path: "main.py" });'
        )
        self.assertIsInstance(state, agents.Completed)


if __name__ == "__main__":
    unittest.main()
