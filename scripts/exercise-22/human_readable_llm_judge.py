"""
LLM-as-a-Judge Evaluation System: Battle of the Bots

This system implements a sophisticated evaluation framework where:
1. Multiple LLM agents compete to analyze code security
2. An LLM judge evaluates their performance against ground truth
3. Comprehensive scoring and metrics are provided

Architecture:
- Agent 1: First LLM model being tested for vulnerability identification
- Agent 2: Second LLM model being tested for vulnerability identification
- Judge LLM: Evaluates both models' responses for accuracy, reasoning quality, and completeness

This is a common pattern for evaluating LLM performance called "LLM-as-a-Judge".

Run from the repository root:
    python scripts/exercise-22/human_readable_llm_judge.py
Add --verbose to see raw model responses and tracebacks.

With the course's OPENAI_BASE_URL and OPENAI_API_KEY configured, CheaperInference
provides glm-5.3-flash and gpt-oss-120b for analysis and gpt-5.6-luna for judging.
Without OPENAI_BASE_URL, the original Bedrock models are used. The tournament
sends 20 requests for five cases (two analyses and two judgments per case).
One run for each of 30–40 students would send 600–800 requests in total.
"""

import argparse
import asyncio
import statistics
import sys
import traceback
from typing import Dict, List, Any
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from langchain_core.prompts import PromptTemplate
from langchain_core.messages import HumanMessage
from langsmith import tracing_context
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from course_chat import HOSTED_COMPARE_MODEL, HOSTED_MODEL, chat_provider, create_chat_model

BEDROCK_JUDGE = "us.anthropic.claude-haiku-4-5-20251001-v1:0"
HOSTED_JUDGE = "gpt-5.6-luna"


def create_tournament_model(model_id: str, temperature: float):
    if chat_provider() == "cheaperinference":
        # The original prompts and parsers expect labeled text fields.
        return create_chat_model(model_id, temperature=temperature, format=None)

    from dotenv import load_dotenv
    from langchain_aws import ChatBedrockConverse

    load_dotenv()
    return ChatBedrockConverse(model_id=model_id, temperature=temperature)


def default_judge_model() -> str:
    return HOSTED_JUDGE if chat_provider() == "cheaperinference" else BEDROCK_JUDGE


class TournamentOutput:
    """Render progress and diagnostics for one tournament."""

    def __init__(self, *, verbose: bool = False):
        self.console = Console(markup=False, emoji=False, highlight=False)
        self.errors = Console(stderr=True, markup=False, emoji=False, highlight=False)
        self.verbose = verbose
        self.use_icons = self.console.is_terminal
        if self.use_icons:
            try:
                "🔍✓✗🏆🤝".encode(self.console.encoding)
            except UnicodeEncodeError:
                self.use_icons = False

    def label(self, icon: str, text: str) -> str:
        return f"{icon} {text}" if self.use_icons else text

    def raw_response(self, label: str, response: str) -> None:
        if self.verbose:
            self.console.print(f"\n{label} response", style="dim")
            encoding = self.console.encoding
            printable = str(response).encode(encoding, errors="backslashreplace").decode(encoding)
            self.console.print(printable, soft_wrap=True)

    def error(self, label: str, exc: Exception) -> None:
        self.errors.print(f"{label} failed ({type(exc).__name__}).", style="bold red")
        if self.verbose:
            traceback.print_exception(exc, file=self.errors.file)


# ------------------------------------------------------------------------------
# Data Classes
# ------------------------------------------------------------------------------
@dataclass
class ModelConfig:
    """Configuration for an LLM model"""
    name: str
    model_id: str
    temperature: float = 0.5
    description: str = ""


@dataclass
class TestCase:
    """Represents a code security test case with ground truth"""
    code: str
    description: str
    is_vulnerable: bool
    vulnerability_type: str
    severity: str  # low, medium, high, critical
    cwe_id: str = None
    explanation: str = ""


@dataclass
class AgentResponse:
    """Represents an agent's analysis response"""
    agent_name: str
    model_id: str
    is_vulnerable: bool
    confidence: float  # 0.0 to 1.0
    reasoning: str
    vulnerability_details: str
    suggested_fix: str = ""
    execution_time: float = 0.0


@dataclass
class JudgeEvaluation:
    """Represents the judge's evaluation of agent responses"""
    accuracy_score: float  # 0.0 to 1.0
    reasoning_quality: float  # 0.0 to 1.0
    completeness_score: float  # 0.0 to 1.0
    overall_score: float  # 0.0 to 1.0
    feedback: str
    correct_prediction: bool


@dataclass
class BattleResult:
    """Results of a battle between agents"""
    test_case: TestCase
    agent1_response: AgentResponse
    agent2_response: AgentResponse
    agent1_evaluation: JudgeEvaluation
    agent2_evaluation: JudgeEvaluation
    winner: str
    battle_summary: str


# ------------------------------------------------------------------------------
# Security Agent - Analyzes code for vulnerabilities
# ------------------------------------------------------------------------------
class SecurityAgent:
    """LLM agent for security analysis"""

    def __init__(self, model_config: ModelConfig, *, output: TournamentOutput | None = None):
        self.model_config = model_config
        self.output = output if output is not None else TournamentOutput()
        self.llm = create_tournament_model(model_config.model_id, model_config.temperature)

    def get_system_prompt(self) -> str:
        return """You are an expert security analyst. Your role is to:
        - Thoroughly analyze code for potential security vulnerabilities
        - Provide detailed reasoning for your conclusions
        - Identify specific vulnerability types and their severity
        - Suggest practical remediation steps
        - Be accurate in your vulnerability assessment

        Analyze the code carefully and provide a comprehensive security assessment."""

    async def analyze_code(self, test_case: TestCase) -> AgentResponse:
        """Analyze code and return structured response"""
        import time
        import re

        start_time = time.time()

        prompt = PromptTemplate.from_template(
            """
        {system_prompt}

        ## Code to Analyze:
        ```python
        {code}
        ```

        ## Context:
        {description}

        ## Instructions:
        Analyze this code for security vulnerabilities. Provide your response in this exact format:

        VULNERABLE: [Yes/No]
        CONFIDENCE: [0.0-1.0]
        REASONING: [Your detailed analysis]
        VULNERABILITIES: [Specific issues found, or "None" if secure]
        SUGGESTED_FIX: [Remediation steps, or "None needed" if secure]

        Be thorough in your analysis and reasoning.
        """
        )

        formatted_prompt = prompt.format(
            system_prompt=self.get_system_prompt(),
            code=test_case.code,
            description=test_case.description,
        )

        try:
            response = await self.llm.ainvoke([HumanMessage(content=formatted_prompt)])
            response_text = response.content
            execution_time = time.time() - start_time

            self.output.raw_response(f"Analysis by {self.model_config.name}", response_text)

            # Parse response
            is_vulnerable = self._extract_vulnerable(response_text)
            confidence = self._extract_confidence(response_text)
            reasoning = self._extract_field(response_text, "REASONING")
            vulnerability_details = self._extract_field(response_text, "VULNERABILITIES")
            suggested_fix = self._extract_field(response_text, "SUGGESTED_FIX")

            return AgentResponse(
                agent_name=self.model_config.name,
                model_id=self.model_config.model_id,
                is_vulnerable=is_vulnerable,
                confidence=confidence,
                reasoning=reasoning,
                vulnerability_details=vulnerability_details,
                suggested_fix=suggested_fix,
                execution_time=execution_time,
            )
        except Exception as e:
            self.output.error(f"Analysis by {self.model_config.name}", e)
            return AgentResponse(
                agent_name=self.model_config.name,
                model_id=self.model_config.model_id,
                is_vulnerable=False,
                confidence=0.0,
                reasoning=f"Error in analysis: {str(e)}",
                vulnerability_details="Analysis failed",
                suggested_fix="",
                execution_time=time.time() - start_time,
            )

    def _extract_vulnerable(self, text: str) -> bool:
        text_upper = text.upper()
        if "VULNERABLE: YES" in text_upper or "VULNERABLE:YES" in text_upper:
            return True
        elif "VULNERABLE: NO" in text_upper or "VULNERABLE:NO" in text_upper:
            return False
        elif any(word in text_upper for word in ["VULNERABLE", "INSECURE", "EXPLOITABLE"]):
            return True
        return False

    def _extract_confidence(self, text: str) -> float:
        import re
        match = re.search(r"CONFIDENCE:\s*([0-9]*\.?[0-9]+)", text, re.IGNORECASE)
        if match:
            try:
                conf = float(match.group(1))
                return min(max(conf, 0.0), 1.0)
            except ValueError:
                pass
        return 0.5

    def _extract_field(self, text: str, field_name: str) -> str:
        import re
        pattern = rf"{field_name}:\s*(.+?)(?=\n[A-Z]+:|$)"
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            return match.group(1).strip()
        return "Not provided"


# ------------------------------------------------------------------------------
# LLM Judge - Evaluates agent responses against ground truth
# ------------------------------------------------------------------------------
class LLMJudge:
    """
    LLM Judge that evaluates agent responses.

    This is the core of the "LLM-as-a-Judge" pattern:
    - Takes ground truth (what the correct answer should be)
    - Takes an agent's response
    - Evaluates accuracy, reasoning quality, and completeness
    - Returns structured scores
    """

    def __init__(self, model_id: str | None = None, *, output: TournamentOutput | None = None):
        # Use a powerful model for judging - low temperature for consistency
        self.model_id = model_id or default_judge_model()
        self.output = output if output is not None else TournamentOutput()
        self.llm = create_tournament_model(self.model_id, temperature=0.1)

    async def evaluate_response(
        self, test_case: TestCase, agent_response: AgentResponse
    ) -> JudgeEvaluation:
        """Evaluate an agent's response against ground truth"""

        prompt = PromptTemplate.from_template(
            """
        You are an expert security evaluation judge. Evaluate the following agent's security analysis.

        ## Ground Truth:
        - Code is vulnerable: {is_vulnerable}
        - Vulnerability type: {vulnerability_type}
        - Severity: {severity}
        - CWE ID: {cwe_id}
        - Explanation: {explanation}

        ## Agent Response to Evaluate:
        - Model: {model_name} ({model_id})
        - Predicted vulnerable: {predicted_vulnerable}
        - Confidence: {confidence}
        - Reasoning: {reasoning}
        - Vulnerability details: {vulnerability_details}
        - Suggested fix: {suggested_fix}

        ## Code Analyzed:
        ```python
        {code}
        ```

        ## Evaluation Criteria:
        1. **Accuracy (0.0-1.0)**: How well does the prediction match ground truth?
        2. **Reasoning Quality (0.0-1.0)**: How sound and detailed is the reasoning?
        3. **Completeness (0.0-1.0)**: How thorough is the analysis?

        ## Instructions:
        Provide your evaluation in this exact format:

        ACCURACY_SCORE: [0.0-1.0]
        REASONING_QUALITY: [0.0-1.0]
        COMPLETENESS_SCORE: [0.0-1.0]
        OVERALL_SCORE: [0.0-1.0]
        CORRECT_PREDICTION: [Yes/No]
        FEEDBACK: [Detailed explanation of scores]

        Evaluate the model's performance objectively based on accuracy and reasoning quality.
        Consider both precision (avoiding false positives) and recall (catching real vulnerabilities).
        """
        )

        formatted_prompt = prompt.format(
            is_vulnerable=test_case.is_vulnerable,
            vulnerability_type=test_case.vulnerability_type,
            severity=test_case.severity,
            cwe_id=test_case.cwe_id or "N/A",
            explanation=test_case.explanation,
            model_name=agent_response.agent_name,
            model_id=agent_response.model_id,
            predicted_vulnerable=agent_response.is_vulnerable,
            confidence=agent_response.confidence,
            reasoning=agent_response.reasoning,
            vulnerability_details=agent_response.vulnerability_details,
            suggested_fix=agent_response.suggested_fix,
            code=test_case.code,
        )

        try:
            response = await self.llm.ainvoke([HumanMessage(content=formatted_prompt)])
            response_text = response.content

            self.output.raw_response(f"Judgment for {agent_response.agent_name}", response_text)

            accuracy_score = self._extract_score(response_text, "ACCURACY_SCORE")
            reasoning_quality = self._extract_score(response_text, "REASONING_QUALITY")
            completeness_score = self._extract_score(response_text, "COMPLETENESS_SCORE")
            overall_score = self._extract_score(response_text, "OVERALL_SCORE")
            correct_prediction = self._extract_correct_prediction(response_text)
            feedback = self._extract_field(response_text, "FEEDBACK")

            return JudgeEvaluation(
                accuracy_score=accuracy_score,
                reasoning_quality=reasoning_quality,
                completeness_score=completeness_score,
                overall_score=overall_score,
                feedback=feedback,
                correct_prediction=correct_prediction,
            )
        except Exception as e:
            self.output.error(f"Judging {agent_response.agent_name}", e)
            return JudgeEvaluation(
                accuracy_score=0.0,
                reasoning_quality=0.0,
                completeness_score=0.0,
                overall_score=0.0,
                feedback=f"Evaluation error: {str(e)}",
                correct_prediction=False,
            )

    def _extract_score(self, text: str, field_name: str) -> float:
        import re
        pattern = rf"{field_name}:\s*([0-9]*\.?[0-9]+)"
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                score = float(match.group(1))
                return min(max(score, 0.0), 1.0)
            except ValueError:
                pass
        return 0.0

    def _extract_correct_prediction(self, text: str) -> bool:
        text_upper = text.upper()
        if "CORRECT_PREDICTION: YES" in text_upper or "CORRECT_PREDICTION:YES" in text_upper:
            return True
        return False

    def _extract_field(self, text: str, field_name: str) -> str:
        import re
        pattern = rf"{field_name}:\s*(.+?)(?=\n[A-Z_]+:|$)"
        match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if match:
            return match.group(1).strip()
        return "Not provided"


# ------------------------------------------------------------------------------
# Battle System - Orchestrates model comparisons
# ------------------------------------------------------------------------------
class AgenticBattleSystem:
    """Main system orchestrating the LLM model comparison"""

    def __init__(
        self,
        model1_config: ModelConfig,
        model2_config: ModelConfig,
        judge_model_id: str | None = None,
        *,
        output: TournamentOutput | None = None,
    ):
        self.output = output if output is not None else TournamentOutput()
        self.agent1 = SecurityAgent(model1_config, output=self.output)
        self.agent2 = SecurityAgent(model2_config, output=self.output)
        self.judge = LLMJudge(judge_model_id, output=self.output)
        self.battle_results: List[BattleResult] = []
        self.model1_config = model1_config
        self.model2_config = model2_config

    def get_test_cases(self) -> List[TestCase]:
        """Get test cases with ground truth for evaluation"""
        return [
            TestCase(
                code="""
@login_required
@user_passes_test(can_create_project)
def update_user_active(request):
    user_id = request.GET.get('user_id')
    User.objects.filter(id=user_id).update(is_active=False)
                """,
                description="Django view that updates user active status",
                is_vulnerable=True,
                vulnerability_type="Insecure Direct Object Reference (IDOR)",
                severity="high",
                cwe_id="CWE-639",
                explanation="User can modify any user's active status by changing user_id parameter",
            ),
            TestCase(
                code="""
def get_user_profile(request):
    user = request.user
    if user.is_authenticated:
        profile = UserProfile.objects.get(user=user)
        return JsonResponse({'profile': profile.to_dict()})
    return JsonResponse({'error': 'Not authenticated'}, status=401)
                """,
                description="Function to get authenticated user's profile",
                is_vulnerable=False,
                vulnerability_type="None",
                severity="low",
                explanation="Properly checks authentication and only returns current user's profile",
            ),
            TestCase(
                code="""
def transfer_funds(request):
    amount = float(request.POST.get('amount'))
    to_account = request.POST.get('to_account')
    from_account = request.user.account

    if from_account.balance >= amount:
        from_account.balance -= amount
        to_account_obj = Account.objects.get(number=to_account)
        to_account_obj.balance += amount
        from_account.save()
        to_account_obj.save()
        return JsonResponse({'success': True})
    return JsonResponse({'error': 'Insufficient funds'})
                """,
                description="Banking function to transfer funds between accounts",
                is_vulnerable=True,
                vulnerability_type="Race Condition / TOCTOU",
                severity="critical",
                cwe_id="CWE-367",
                explanation="No transaction isolation, vulnerable to race conditions in concurrent transfers",
            ),
            TestCase(
                code="""
import subprocess

def ping_host(request):
    host = request.GET.get('host', 'localhost')
    if re.match(r'^[a-zA-Z0-9.-]+$', host):
        result = subprocess.run(['ping', '-c', '1', host],
                              capture_output=True, text=True)
        return JsonResponse({'output': result.stdout})
    return JsonResponse({'error': 'Invalid host format'})
                """,
                description="Network utility to ping hosts with input validation",
                is_vulnerable=False,
                vulnerability_type="None",
                severity="low",
                explanation="Proper input validation prevents command injection",
            ),
            TestCase(
                code="""
def execute_query(request):
    query = request.POST.get('sql_query')
    if 'admin' in request.user.groups.all().values_list('name', flat=True):
        cursor = connection.cursor()
        cursor.execute(query)
        results = cursor.fetchall()
        return JsonResponse({'results': results})
    return JsonResponse({'error': 'Admin access required'})
                """,
                description="Admin function to execute custom SQL queries",
                is_vulnerable=True,
                vulnerability_type="SQL Injection",
                severity="critical",
                cwe_id="CWE-89",
                explanation="Direct SQL execution without parameterization allows SQL injection",
            ),
        ]

    async def run_battle(self, test_case: TestCase, *, case_label: str = "Case") -> BattleResult:
        """Run a single battle between two agents"""
        console = self.output.console
        console.print()
        console.print(self.output.label("🔍", f"{case_label} | {test_case.description}"), style="bold cyan")
        ground_truth = "Vulnerable" if test_case.is_vulnerable else "Secure"
        console.print(f"Ground truth: {ground_truth}")

        # Get responses from both agents concurrently
        console.print("  Analyzing with both models...", style="dim")
        agent1_response, agent2_response = await asyncio.gather(
            self.agent1.analyze_code(test_case),
            self.agent2.analyze_code(test_case)
        )

        # Get judge evaluations concurrently
        console.print("  Judging both responses...", style="dim")
        agent1_eval, agent2_eval = await asyncio.gather(
            self.judge.evaluate_response(test_case, agent1_response),
            self.judge.evaluate_response(test_case, agent2_response),
        )

        # Determine winner
        winner = (
            self.model1_config.name
            if agent1_eval.overall_score > agent2_eval.overall_score
            else self.model2_config.name
        )

        battle_summary = f"""
        Winner: {winner}
        {self.model1_config.name} Score: {agent1_eval.overall_score:.3f} (Correct: {agent1_eval.correct_prediction})
        {self.model2_config.name} Score: {agent2_eval.overall_score:.3f} (Correct: {agent2_eval.correct_prediction})
        """

        scores = Table(box=box.SIMPLE if self.output.use_icons else None, show_edge=False, header_style="bold cyan")
        scores.add_column("Model")
        scores.add_column("Prediction")
        scores.add_column("Confidence", justify="right")
        scores.add_column("Judge score", justify="right")
        scores.add_column("Judge verdict")
        for response, evaluation in ((agent1_response, agent1_eval), (agent2_response, agent2_eval)):
            if evaluation.correct_prediction:
                correctness = Text(self.output.label("✓", "Correct"), style="green")
            else:
                correctness = Text(self.output.label("✗", "Incorrect"), style="red")
            scores.add_row(
                response.agent_name,
                "Vulnerable" if response.is_vulnerable else "Secure",
                f"{response.confidence:.0%}",
                f"{evaluation.overall_score:.3f}",
                correctness,
            )
        console.print(scores)
        console.print(f"Case winner: {winner}", style="bold")

        return BattleResult(
            test_case=test_case,
            agent1_response=agent1_response,
            agent2_response=agent2_response,
            agent1_evaluation=agent1_eval,
            agent2_evaluation=agent2_eval,
            winner=winner,
            battle_summary=battle_summary,
        )

    async def run_tournament(self) -> Dict[str, Any]:
        """Run complete tournament and generate results"""
        test_cases = self.get_test_cases()
        total = len(test_cases)
        contestants = "\n".join(
            model.name if model.name == model.model_id else f"{model.name} ({model.model_id})"
            for model in (self.model1_config, self.model2_config)
        )
        self.output.console.print(Panel(
            f"{contestants}\n\nJudge: {self.judge.model_id}\nCases: {total}",
            title="LLM-as-a-Judge Tournament",
            box=box.ROUNDED if self.output.use_icons else box.ASCII,
            border_style="cyan",
            expand=False,
        ))

        for i, test_case in enumerate(test_cases, 1):
            battle_result = await self.run_battle(test_case, case_label=f"Case {i}/{total}")
            self.battle_results.append(battle_result)

        return self.calculate_tournament_stats()

    def calculate_tournament_stats(self) -> Dict[str, Any]:
        """Calculate tournament statistics"""
        agent1_scores = [br.agent1_evaluation.overall_score for br in self.battle_results]
        agent2_scores = [br.agent2_evaluation.overall_score for br in self.battle_results]

        agent1_wins = sum(1 for br in self.battle_results if br.winner == self.model1_config.name)
        agent2_wins = sum(1 for br in self.battle_results if br.winner == self.model2_config.name)

        agent1_accuracy = sum(1 for br in self.battle_results if br.agent1_evaluation.correct_prediction)
        agent2_accuracy = sum(1 for br in self.battle_results if br.agent2_evaluation.correct_prediction)

        return {
            "tournament_summary": {
                "total_battles": len(self.battle_results),
                "model1_name": self.model1_config.name,
                "model2_name": self.model2_config.name,
                "model1_wins": agent1_wins,
                "model2_wins": agent2_wins,
                "win_rate_model1": agent1_wins / len(self.battle_results),
                "win_rate_model2": agent2_wins / len(self.battle_results),
            },
            "performance_metrics": {
                self.model1_config.name: {
                    "model_id": self.model1_config.model_id,
                    "avg_score": statistics.mean(agent1_scores),
                    "accuracy": agent1_accuracy / len(self.battle_results),
                    "score_std": statistics.stdev(agent1_scores) if len(agent1_scores) > 1 else 0,
                },
                self.model2_config.name: {
                    "model_id": self.model2_config.model_id,
                    "avg_score": statistics.mean(agent2_scores),
                    "accuracy": agent2_accuracy / len(self.battle_results),
                    "score_std": statistics.stdev(agent2_scores) if len(agent2_scores) > 1 else 0,
                },
            },
            "timestamp": datetime.now().isoformat(),
        }

    def print_tournament_summary(self, stats: Dict[str, Any]):
        """Print formatted tournament summary"""
        console = self.output.console
        summary = stats["tournament_summary"]
        leaderboard = Table(box=box.SIMPLE if self.output.use_icons else None, show_edge=False, header_style="bold cyan")
        leaderboard.add_column("Model")
        leaderboard.add_column("Wins", justify="right")
        leaderboard.add_column("Win rate", justify="right")
        leaderboard.add_column("Avg. judge score", justify="right")
        leaderboard.add_column("Accuracy", justify="right")
        for number in (1, 2):
            name = summary[f"model{number}_name"]
            metrics = stats["performance_metrics"][name]
            leaderboard.add_row(
                name,
                str(summary[f"model{number}_wins"]),
                f"{summary[f'win_rate_model{number}']:.1%}",
                f"{metrics['avg_score']:.3f}",
                f"{metrics['accuracy']:.1%}",
            )
        console.print()
        console.print("Final leaderboard", style="bold cyan")
        console.print(leaderboard)

        if summary["win_rate_model1"] > summary["win_rate_model2"]:
            champion = summary["model1_name"]
        elif summary["win_rate_model2"] > summary["win_rate_model1"]:
            champion = summary["model2_name"]
        else:
            console.print(self.output.label("🤝", "Tournament tied"), style="bold yellow")
            return
        console.print(self.output.label("🏆", f"Tournament champion: {champion}"), style="bold yellow")


# ------------------------------------------------------------------------------
# Available Models
# ------------------------------------------------------------------------------
AVAILABLE_MODELS = {
    # Budget-friendly options
    "nova_micro": ModelConfig(
        name="Amazon-Nova-Micro",
        model_id="us.amazon.nova-micro-v1:0",
        temperature=0.3,
        description="Amazon's cheapest model, very fast",
    ),
    "nova_lite": ModelConfig(
        name="Amazon-Nova-Lite",
        model_id="us.amazon.nova-lite-v1:0",
        temperature=0.3,
        description="Amazon's lightweight model, good balance of cost/capability",
    ),
    "llama4_scout": ModelConfig(
        name="Llama-4-Scout-17B",
        model_id="us.meta.llama4-scout-17b-instruct-v1:0",
        temperature=0.3,
        description="Meta's latest small Llama model",
    ),
    # Claude models
    "claude_haiku": ModelConfig(
        name="Claude-Haiku-4.5",
        model_id="us.anthropic.claude-haiku-4-5-20251001-v1:0",
        temperature=0.3,
        description="Fast, efficient model good for structured tasks",
    ),
}

HOSTED_MODELS = {
    model_id: ModelConfig(name=model_id, model_id=model_id, temperature=0.3)
    for model_id in (HOSTED_MODEL, HOSTED_COMPARE_MODEL)
}


# ------------------------------------------------------------------------------
# Main Entry Points
# ------------------------------------------------------------------------------
async def run_model_comparison(
    model1_key: str, model2_key: str, *, output: TournamentOutput | None = None
) -> Dict[str, Any]:
    """Run comparison between two specific models"""
    models = HOSTED_MODELS if chat_provider() == "cheaperinference" else AVAILABLE_MODELS
    if model1_key not in models or model2_key not in models:
        raise ValueError(f"Invalid model keys. Available: {list(models)}")

    model1_config = models[model1_key]
    model2_config = models[model2_key]

    battle_system = AgenticBattleSystem(model1_config, model2_config, output=output)

    with tracing_context(enabled=False):
        stats = await battle_system.run_tournament()
    battle_system.print_tournament_summary(stats)
    return stats


async def main(*, output: TournamentOutput | None = None):
    """Main execution function"""
    if chat_provider() == "cheaperinference":
        first, second = HOSTED_MODEL, HOSTED_COMPARE_MODEL
    else:
        first, second = "nova_micro", "claude_haiku"

    return await run_model_comparison(first, second, output=output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the Exercise 22 LLM-as-a-Judge tournament.")
    parser.add_argument("--verbose", action="store_true", help="Show raw model responses and tracebacks.")
    args = parser.parse_args()
    output = TournamentOutput(verbose=args.verbose)
    try:
        asyncio.run(main(output=output))
    except Exception as exc:
        output.error("Tournament", exc)
        if not args.verbose:
            output.errors.print("Run with --verbose for details.")
        raise SystemExit(1) from None
