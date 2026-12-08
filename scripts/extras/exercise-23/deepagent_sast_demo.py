"""
DeepAgent SAST Demo - Exercise 23 (Basic Version)

This is the basic DeepAgent demo without skills.
For the skills-enhanced version, see: deepagent_skills_demo.py
"""

from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from course_chat import create_chat_model
from dotenv import load_dotenv
import os
import git

load_dotenv()

# Git repo setup
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
repo_url = "https://github.com/redpointsec/vtm.git"
repo_path = os.path.join(SCRIPT_DIR, "repo")

if os.path.isdir(repo_path) and os.path.isdir(os.path.join(repo_path, ".git")):
    print("Directory already contains a git repository.")
else:
    try:
        repo = git.Repo.clone_from(repo_url, repo_path)
        print(f"Repository cloned into: {repo_path}")
    except Exception as e:
        print(f"An error occurred while cloning the repository: {e}")

# LLM setup
llm = create_chat_model(
    format=None,
    temperature=0.6,
)

# Backend for local filesystem access - points to the repo directory
filesystem_backend = FilesystemBackend(root_dir=repo_path, virtual_mode=False)

print(f"Repo path: {repo_path}")

# System prompt - no ReAct boilerplate needed
system_prompt = """You are an agent designed to analyze Python/Django code for vulnerabilities.
The source code is available in the current directory.

### Analysis Process
1. Initial Review:
   - Identify OWASP Top 10 issues
   - Identify Django security issues
   - Find logic flaws

2. Reflection Questions:
   Consider these questions carefully:
   - What are the OWASP Top 10 issues in the code?
   - What are the Django security issues in the code?
   - What are the logic flaws in the code?

3. Challenge Initial Assessment:
   - Is it really insecure
   - Am I certain
   - What would an attacker try first to bypass these controls?

### Output Format
Your final response must be in JSON format, containing the following fields:
- `is_insecure`: (bool) Whether the code is considered insecure.
- `reason`: (str) The reason the code is considered insecure or secure.
"""

# Create DeepAgent - no custom file tools needed, DeepAgent has built-ins!
# Built-in tools include: read_file, write_file, ls, glob, grep, etc.
agent = create_deep_agent(
    model=llm,
    tools=[],
    backend=filesystem_backend,
    system_prompt=system_prompt,
)


def analyze_code(input_task: str) -> str:
    """
    Analyze code using the DeepAgent with streaming output.
    """
    print("[Agent] Running (streaming)...")
    final_output = ""
    for event in agent.stream({"messages": [{"role": "user", "content": input_task}]}):
        for key, value in event.items():
            if "Middleware" in key:
                continue
            if isinstance(value, dict) and "messages" in value:
                for msg in value["messages"]:
                    if hasattr(msg, "tool_calls") and msg.tool_calls:
                        for tc in msg.tool_calls:
                            print(f"  -> {tc['name']}")
                    elif hasattr(msg, "content") and msg.content:
                        final_output = msg.content
    return final_output


if __name__ == "__main__":
    print("DeepAgent SAST Demo")
    print("=" * 50)

    analysis_task = "Analyze the Python/Django code for security vulnerabilities. Start by exploring the directory structure to understand the codebase."

    print("\nDeepAgent Analysis:")
    result = analyze_code(analysis_task)
    print("\n" + "=" * 50)
    print("RESULT:")
    print(result)
