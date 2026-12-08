"""Compare direct prompting, DeepAgents prompting, and an Agent Skill."""

import argparse
import sys
from importlib.metadata import version
from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import StateBackend
from deepagents.backends.utils import create_file_data
from deepagents.middleware.filesystem import FilesystemMiddleware
from deepagents.middleware.skills import SkillsMiddleware
from langchain.agents.middleware import AgentMiddleware, ModelCallLimitMiddleware
from langchain.agents.middleware.types import ExtendedModelResponse
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage

EXERCISE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EXERCISE_DIR.parent / "exercise-00a"))

from baseline_eval import (
    build_messages,
    create_chat_model,
    chat_completion_reason,
    supports_chat_format,
    with_chat_format,
    main as run_evaluation,
)
from evaluation import ModelResponse
from skill_files import Skill, load_skill

TASK_PROMPT = EXERCISE_DIR.parent / "exercise-01" / "prompts" / "task-specific.txt"
SKILL_ROOT = EXERCISE_DIR / "skills"
SKILL_NAME = "security-code-review"
VIRTUAL_SKILL = f"/skills/{SKILL_NAME}/SKILL.md"
MODEL_CALL_LIMIT = 3
SKILL_INDEX = "Available skills in {skills_locations}:\n{skills_list}\n{skills_load_warnings}"


class SkillReadBoundary(AgentMiddleware):
    """Expose one read-only tool and record what the harness actually served."""

    def __init__(self, skill=None):
        self.skill = skill
        self.evidence = {}
        self.read_requested = False

    def wrap_model_call(self, request, handler):
        skills = request.state.get("skills_metadata", [])
        self.evidence["discovered_skills"] = [skill["name"] for skill in skills]
        if self.skill and self.skill.name not in self.evidence["discovered_skills"]:
            raise ValueError("The harness could not discover the requested benchmark skill")
        tools = [
            tool for tool in request.tools
            if not self.read_requested and getattr(tool, "name", None) == "read_file"
        ]
        model = request.model
        system = request.system_message
        if tools and supports_chat_format(model):
            model = with_chat_format(model, None)
            if self.skill and system is not None and not self.read_requested:
                system = SystemMessage(content=system.text.split("\n\nReturn only", 1)[0] +
                                       "\n\nYour next response must be a native read_file call for " + VIRTUAL_SKILL)
        result = handler(request.override(tools=tools, model=model, system_message=system))
        response = result.model_response if isinstance(result, ExtendedModelResponse) else result
        messages = [response] if isinstance(response, AIMessage) else response.result
        self.evidence["completed_turn_usage"].extend(
            message.usage_metadata for message in messages if isinstance(message, AIMessage)
        )
        return result

    def wrap_tool_call(self, request, handler):
        call = request.tool_call
        if self.read_requested or call["name"] != "read_file" or call["args"].get("file_path") != VIRTUAL_SKILL:
            return ToolMessage(
                content="The benchmark allows one read of its virtual skill file.",
                tool_call_id=call["id"],
                status="error",
            )
        self.read_requested = True
        result = handler(request)
        if (
            self.skill and isinstance(result, ToolMessage) and result.status == "success"
            and all(line in result.text for line in self.skill.body.splitlines() if line.strip())
        ):
            self.evidence["successful_skill_reads"] += 1
        return result


def agent_prompt(prompt: str, skill: Skill | None) -> str:
    if skill is None:
        return prompt.rstrip() + "\n\nThis run has no skill to read. Answer directly with the JSON object."
    prompt = prompt.replace("\r\n", "\n")
    instructions, separator, contract = prompt.partition("\n\nReturn only")
    if not separator:
        raise ValueError("Skill mode needs the Exercise 01 JSON output instructions")
    opening = instructions.split("\n\n", 1)[0]
    return (
        f"{opening}\n\nFirst call read_file once on the listed {skill.name} skill's SKILL.md. "
        "After the file is returned, apply its steps and give a brief classification."
        f"{separator}{contract}"
    )


def agent_response(messages: list) -> ModelResponse:
    usages = [message.usage_metadata or {} for message in messages if isinstance(message, AIMessage)]
    # A tool turn also consumes tokens. Only total fields reported on every model turn.
    usage = {
        key: sum(usage[key] for usage in usages)
        for key in ("input_tokens", "output_tokens", "total_tokens")
        if usages and all(type(usage.get(key)) is int for usage in usages)
    }
    if not messages or not isinstance(messages[-1], AIMessage) or messages[-1].tool_calls:
        return ModelResponse(text=None, token_usage=usage or None)
    reply = messages[-1]
    return ModelResponse(reply.text, token_usage=usage or None, stop_reason=chat_completion_reason(reply))


def make_agent_invoker(model_id, prompt, *, skill, evidence_log):
    scope = SkillReadBoundary(skill)
    agent = None

    def invoke(sample):
        nonlocal agent
        # Each attempt starts with fresh messages and an in-memory file table.
        # No host filesystem or application is available through the agent.
        scope.evidence = {
            "attempt": len(evidence_log) + 1, "discovered_skills": [],
            "successful_skill_reads": 0, "completed_turn_usage": [],
        }
        scope.read_requested = False
        evidence_log.append(scope.evidence)
        if agent is None:
            backend = StateBackend()
            middleware = [
                FilesystemMiddleware(
                    backend=backend, tools=["read_file"],
                    custom_tool_descriptions={"read_file": "Read the single virtual SKILL.md file."},
                ),
                scope,
                ModelCallLimitMiddleware(run_limit=MODEL_CALL_LIMIT, exit_behavior="error"),
            ]
            if skill:
                middleware.append(SkillsMiddleware(
                    backend=backend, sources=["/skills"], system_prompt=SKILL_INDEX,
                ))
            agent = create_deep_agent(
                model=create_chat_model(model_id),
                system_prompt=agent_prompt(prompt, skill),
                tools=[],
                backend=backend,
                skills=["/skills"] if skill else None,
                middleware=middleware,
            )
        result = agent.invoke({
            "messages": build_messages(prompt, sample)[1:],
            "files": {VIRTUAL_SKILL: create_file_data(skill.text)} if skill else {},
        })
        return agent_response(result.get("messages", []))

    return invoke


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Benchmark options passed to Exercise 00a include --runs, --model, and --output.",
        allow_abbrev=False,
    )
    parser.add_argument("mode", choices=("direct", "harness", "skill", "validate-skills"))
    parser.add_argument("--skill-dir", type=Path, help="Edited security-code-review directory for skill mode")
    args, benchmark_args = parser.parse_known_args(argv)
    if args.mode != "skill" and args.skill_dir is not None:
        parser.error("--skill-dir applies only to skill mode")
    if args.mode == "validate-skills":
        if benchmark_args:
            parser.error("validate-skills takes no benchmark options")
        try:
            for path in sorted(SKILL_ROOT.iterdir()):
                if path.is_dir():
                    print(f"Validated {load_skill(path).name}")
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        return 0
    if any(arg.partition("=")[0] == "--prompt" for arg in benchmark_args):
        parser.error("This benchmark uses the Exercise 01 task-specific prompt. Edit the skill in skill mode.")

    config = {"mode": args.mode}
    metadata = {"execution_configuration": config}
    if args.mode == "direct":
        return run_evaluation(benchmark_args, default_prompt=TASK_PROMPT, report_metadata=metadata)

    try:
        skill = load_skill(args.skill_dir or SKILL_ROOT / SKILL_NAME) if args.mode == "skill" else None
        if skill and skill.name != SKILL_NAME:
            raise ValueError(f"Benchmark skill directory must be named {SKILL_NAME}")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    config.update(
        deepagents_version=version("deepagents"),
        backend="ephemeral_state",
        allowed_tools=["read_file"],
        tool_visibility="initial turns until the first allowed path is requested",
        tool_turn_format="unconstrained",
        graph_model_turn_limit=MODEL_CALL_LIMIT,
    )
    if skill:
        config["skill"] = skill.text
        config["skill_index_template"] = SKILL_INDEX
    evidence = []
    metadata["skill_evidence"] = evidence

    def make_invoker(model_id, prompt):
        config["authored_system_prompt"] = agent_prompt(prompt, skill)
        return make_agent_invoker(
            model_id, prompt, skill=skill, evidence_log=evidence,
        )

    status = run_evaluation(
        benchmark_args, make_invoker=make_invoker, default_prompt=TASK_PROMPT, report_metadata=metadata,

    )
    if skill:
        discovered = sum(skill.name in item["discovered_skills"] for item in evidence)
        read = sum(item["successful_skill_reads"] > 0 for item in evidence)
        print(f"Skill discovery: {discovered}/{len(evidence)} attempts | Complete skill reads: {read}/{len(evidence)}")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
