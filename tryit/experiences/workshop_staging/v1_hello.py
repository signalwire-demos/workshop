"""Version 1: Hello. A prompt, a voice, and nothing else."""

from signalwire import AgentBase

from experiences.common import ShowcaseAgentMixin
from experiences.workshop_steps._caller_identity import add_caller_identity_guard
from experiences.workshop_steps._postprompt_params import CAPTURE_PARAMS
from experiences.workshop_steps._stamp import WorkshopStampMixin


class HybridHelloAgent(WorkshopStampMixin, ShowcaseAgentMixin, AgentBase):
    def __init__(self, route="/"):
        super().__init__(name="hybrid-hello", route=route)

        # Speech recognition and the text-to-speech voice
        self.add_language(
            "English", "en-US", "elevenlabs.adam",
            speech_fillers=["Um", "Well"],
        )

        # Words the speech recognizer should expect to hear
        self.add_hints(["SignalWire", "Sigmond", "FreeSWITCH"])

        # Who the agent is, and how it talks
        self.prompt_add_section(
            "Role",
            "You are Sigmond, a friendly guide to SignalWire. "
            "You greet callers warmly and chat with them.",
        )
        self.prompt_add_section(
            "Style",
            "Use one or two short sentences, since this is a phone call. "
            "When you don't know something, say so.",
        )
        add_caller_identity_guard(self)

        # After each call, the AI writes a summary
        self.set_post_prompt(
            "Summarize this conversation in 2-3 sentences. "
            "Include what the caller wanted and how it went.",
        )
        self.set_params({**CAPTURE_PARAMS})
        self.showcase_setup()
