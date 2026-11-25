"""
Hello Agent
-----------
The simplest possible agent - just enough to prove everything works.
Call your number and have a basic conversation with Sigmond.

Concepts:
  - AgentBase: the foundation class for every agent
  - add_language(): speech recognition + TTS voice
  - prompt_add_section(): personality and instructions
  - set_post_prompt(): save call data for debugging (post-prompts flow to
    /webhooks/postprompt in the showcase, wired by ShowcaseAgentMixin)
"""

from signalwire import AgentBase

from experiences.common import ShowcaseAgentMixin

from ._stamp import WorkshopStampMixin


class HelloAgent(WorkshopStampMixin, ShowcaseAgentMixin, AgentBase):
    def __init__(self, route="/"):
        super().__init__(name="workshop-hello", route=route)

        # The voice every showcase demo uses, so the agent you build here
        # sounds like the ones next to it. Provider-prefixed:
        # "elevenlabs" is the TTS vendor, "adam" the voice id.
        self.add_language(
            "English", "en-US", "elevenlabs.adam",
            speech_fillers=["Um", "Well"],
        )

        # The AI's personality and instructions
        self.prompt_add_section(
            "Role",
            "You are a friendly assistant named Sigmond. "
            "You greet callers warmly, ask how their day is going, "
            "and have a brief pleasant conversation. "
            "Keep your responses short since this is a phone call.",
        )

        # Carrier caller-ID names are location data, not names (an unlisted
        # Arizona cell arrives as "ARIZONA") - shared guard so Sigmond never
        # addresses the caller by it.
        from ._caller_identity import add_caller_identity_guard
        add_caller_identity_guard(self)

        # After each call, the AI generates a summary
        self.set_post_prompt(
            "Summarize this conversation in 2-3 sentences. "
            "Include what the caller wanted and how the conversation went.",
        )

        from ._postprompt_params import CAPTURE_PARAMS
        self.set_params({**CAPTURE_PARAMS})

        self.showcase_setup()
