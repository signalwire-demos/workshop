"""Version 3: Skills. Built-in skills for time and math, plus Sigmond's knowledge search."""

from signalwire import AgentBase, SwaigFunctionResult as FunctionResult

import config
from experiences.common import ShowcaseAgentMixin
from experiences.workshop_steps._caller_identity import add_caller_identity_guard
from experiences.workshop_steps._postprompt_params import CAPTURE_PARAMS
from experiences.workshop_steps._stamp import WorkshopStampMixin
from experiences.workshop_staging import knowledge
from experiences.workshop_steps._weather import register_weather_tool

# Facts live in code, so the agent says exactly these words.
FACTS = {
    "founder": "SignalWire was built by the creator of FreeSWITCH.",
    "agents": "SignalWire agents follow code, not prompts.",
}


class HybridKnowledgeAgent(WorkshopStampMixin, ShowcaseAgentMixin, AgentBase):
    def __init__(self, route="/"):
        super().__init__(name="hybrid-knowledge", route=route)

        self.add_language(
            "English", "en-US", "elevenlabs.adam",
            speech_fillers=["Um", "Well"],
            function_fillers=["Let me check on that...", "One moment..."],
        )
        self.add_hints(["SignalWire", "Sigmond", "FreeSWITCH"])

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
        self.prompt_add_section(
            "Tools",
            bullets=[
                "For weather, use get_weather.",
                "For who built SignalWire or how its agents work, "
                "use lookup_signalwire_fact and say what it returns.",
                "For the time or date, use get_current_time or get_current_date.",
                "For arithmetic, use calculate.",
                "Search SignalWire's knowledge before answering a SignalWire question.",
            ],
        )
        add_caller_identity_guard(self)

        # Weather: a tool that calls an outside service
        register_weather_tool(self)

        # Facts: a tool that reads from the FACTS dictionary above
        self.define_tool(
            name="lookup_signalwire_fact",
            description="Use when asked who built SignalWire or how its AI agents work.",
            parameters={"topic": {"type": "string", "enum": list(FACTS),
                                  "description": "founder or agents"}},
            handler=self.lookup_signalwire_fact,
        )

        # Built-in skills: ready-made tools, one line each
        self.add_skill("datetime")
        self.add_skill("math")

        # Sigmond's knowledge, one line: the same search server Sigmond uses.
        settings = config.Settings.from_env()
        self.add_skill("native_vector_search", knowledge.search_skill_params(settings))

        self.set_post_prompt(
            "Summarize this conversation in 2-3 sentences. "
            "Note which tools the caller used and how it went.",
        )
        self.set_params({**CAPTURE_PARAMS})
        self.showcase_setup()

    def lookup_signalwire_fact(self, args, raw_data):
        fact = FACTS.get(str((args or {}).get("topic", "")).lower())
        if not fact:
            return FunctionResult("No fact stored for that. Say you don't know.")
        return FunctionResult(fact)
