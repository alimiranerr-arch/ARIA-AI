"""High-level Agent Mode bridge from an injected planner to the safe executor.

The planner receives the registered tool allowlist and bounded call guidance. External approvals
must be supplied separately by trusted application code; they are never inferred
from the goal, provider response, or plan text.
"""
from __future__ import annotations

from dataclasses import dataclass

from aria.agent_approval import AgentApprovalManager
from aria.agent_audio import AudioTranscriber
from aria.agent_control import AgentControl
from aria.agent_executor import AgentExecutor, PlanExecutionReport
from aria.agent_kernel import AgentKernel, TaskContext
from aria.agent_planner import TaskPlan
from aria.agent_planner_interface import PlannerProvider, request_plan
from aria.agent_video_pipeline import BlenderVideoPipeline


@dataclass(frozen=True)
class AgentRunResult:
    plan: TaskPlan
    report: PlanExecutionReport


@dataclass(frozen=True)
class VoiceAgentRunResult:
    transcript: str
    transcription: dict
    awaiting_confirmation: bool
    agent_result: AgentRunResult | None = None


class AgentRunner:
    """Connect planner, registry allowlist, and executor without granting rights."""

    def __init__(
        self,
        kernel: AgentKernel,
        planner: PlannerProvider,
        *,
        control: AgentControl | None = None,
        video_pipeline: BlenderVideoPipeline | None = None,
        speech_transcriber: AudioTranscriber | None = None,
    ) -> None:
        if not isinstance(kernel, AgentKernel):
            raise TypeError("kernel must be an AgentKernel")
        if not callable(getattr(planner, "create_plan", None)):
            raise TypeError("planner must implement create_plan(request)")
        if control is not None and not isinstance(control, AgentControl):
            raise TypeError("control must be an AgentControl")
        if video_pipeline is not None and not isinstance(video_pipeline, BlenderVideoPipeline):
            raise TypeError("video_pipeline must be a BlenderVideoPipeline")
        if speech_transcriber is not None and not isinstance(speech_transcriber, AudioTranscriber):
            raise TypeError("speech_transcriber must be an AudioTranscriber")
        self.kernel = kernel
        self.planner = planner
        self.control = control
        self.video_pipeline = video_pipeline
        self.speech_transcriber = speech_transcriber
        # Register before the executor/planner runs so the planner's trusted
        # allowlist includes video.analyze_file from its first request.
        if self.video_pipeline is not None:
            self.video_pipeline.register(self.kernel.tools)
        if self.speech_transcriber is not None:
            self.speech_transcriber.register(self.kernel.tools)
        self.executor = AgentExecutor(kernel, control=control)

    def run_voice_input(
        self,
        audio_path: str,
        context: TaskContext,
        *,
        confirm_transcript: bool = False,
        constraints: tuple[str, ...] = (),
        max_steps: int = 20,
    ) -> VoiceAgentRunResult:
        """Transcribe a local WAV, expose text for confirmation, then optionally run Agent Mode.

        Game or app frontends can call this after saving microphone audio as a
        workspace-relative mono PCM WAV. The recognized text is never executed
        as an Agent goal until the UI/user confirms the transcript.
        """
        if self.speech_transcriber is None:
            raise RuntimeError("Agent Mode speech recognition is not configured")
        if type(confirm_transcript) is not bool:
            raise TypeError("confirm_transcript must be a bool")
        transcription = self.speech_transcriber.transcribe(audio_path)
        transcript = transcription.get("transcript")
        if not isinstance(transcript, str) or not transcript.strip():
            raise ValueError("Speech recognition returned no usable transcript")
        if not confirm_transcript:
            return VoiceAgentRunResult(
                transcript=transcript,
                transcription=transcription,
                awaiting_confirmation=True,
            )
        result = self.run(
            transcript.strip(),
            context,
            constraints=constraints,
            max_steps=max_steps,
        )
        return VoiceAgentRunResult(
            transcript=transcript,
            transcription=transcription,
            awaiting_confirmation=False,
            agent_result=result,
        )

    def run(
        self,
        goal: str,
        context: TaskContext,
        *,
        constraints: tuple[str, ...] = (),
        max_steps: int = 20,
        approval_manager: AgentApprovalManager | None = None,
        approval_tokens: dict[str, str] | None = None,
        authenticated_user_id: str | None = None,
    ) -> AgentRunResult:
        if not isinstance(context, TaskContext):
            raise TypeError("context must be a TaskContext")
        # Tool names come from the trusted registry, never from planner output.
        available_tools = tuple(item[0] for item in self.kernel.tools.describe())
        plan = request_plan(
            self.planner,
            goal,
            available_tools,
            constraints=constraints,
            max_steps=max_steps,
            tool_catalog=self.kernel.tools.describe_for_planner(),
        )
        report = self.executor.execute(
            plan,
            context,
            approval_manager=approval_manager,
            approval_tokens=approval_tokens,
            authenticated_user_id=authenticated_user_id,
        )
        return AgentRunResult(plan=plan, report=report)
