import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from pydantic import Field

EXERCISE_DIR = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(EXERCISE_DIR), str(EXERCISE_DIR.parent / "exercise-08")]

from fixture_mcp_client import call_fixture
from sast_scope import create_review_agent, local_source_backend
from source_reader import TOOL_NAME


class RecordingModel(FakeMessagesListChatModel):
    offered: list[str] = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        self.offered = [tool.name for tool in tools]
        return self


class MCPFixtureTest(unittest.TestCase):
    def test_stdio_discovery_and_permitted_read(self):
        names, result = asyncio.run(call_fixture({
            "artifact": "billing-routes", "start_line": 1, "end_line": 1,
        }))
        self.assertEqual(names, [TOOL_NAME])
        self.assertEqual(result.status, "ok")
        self.assertEqual((result.start_line, result.end_line), (1, 1))
        self.assertIn("require_invoice_owner", result.content)

    def test_stdio_scope_rejection_uses_same_contract(self):
        _, result = asyncio.run(call_fixture({"artifact": "../outside.py"}))
        self.assertEqual(result.status, "error")
        self.assertEqual(result.error_category, "outside_scope")
        self.assertIsNone(result.content)

    def test_stdio_rejects_arguments_outside_the_shared_schema(self):
        _, result = asyncio.run(call_fixture({"artifact": "billing-routes", "extra": True}))
        self.assertEqual(result.error_category, "invalid_arguments")

    def test_default_exercise_08_scope_has_no_fetch_shell_or_write_tools(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder) / "repo"
            repo.mkdir()
            (repo / "fixture.py").write_text("review_target = True\n", encoding="utf-8")
            skills = EXERCISE_DIR.parent / "exercise-08" / "skills"
            backend = local_source_backend(repo, skills)
            self.assertIsNone(backend.read("/fixture.py").error)
            self.assertIsNone(backend.read("/skills/broken-access-control/SKILL.md").error)
            self.assertEqual(backend.write("/new.py", "data").error, "permission_denied")
            self.assertEqual(backend.edit("/fixture.py", "True", "False").error, "permission_denied")
            self.assertEqual(asyncio.run(backend.adelete("/fixture.py")).error, "permission_denied")
            self.assertEqual(backend.upload_files([("/skills/new.md", b"data")])[0].error, "permission_denied")
            self.assertEqual((repo / "fixture.py").read_text(encoding="utf-8"), "review_target = True\n")
            with self.assertRaisesRegex(ValueError, "Path traversal"):
                backend.read("../unrelated.py")
            llm = RecordingModel(responses=[AIMessage(content="Fixture review.")])
            agent = create_review_agent(llm, "Review the fixture source.", backend)
            result = agent.invoke({"messages": [("human", "Review fixture.py.")]})
            self.assertEqual(result["messages"][-1].text, "Fixture review.")
            self.assertIn("read_file", llm.offered)
            self.assertLessEqual(set(llm.offered), {"ls", "read_file", "glob", "grep", "task"})


if __name__ == "__main__":
    unittest.main()
