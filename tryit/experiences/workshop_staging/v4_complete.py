"""Version 4: Contexts. A topic state machine, and a hand-off that code governs."""

from signalwire import AgentBase, SwaigFunctionResult as FunctionResult

import config
from experiences.common import ShowcaseAgentMixin
from experiences.workshop_staging import knowledge
from experiences.workshop_staging.questions import record
from experiences.workshop_steps._caller_identity import CALLER_ID_GUIDELINE
from experiences.workshop_steps._postprompt_params import CAPTURE_PARAMS
from experiences.workshop_steps._stamp import WorkshopStampMixin
from experiences.workshop_steps._weather import register_weather_tool

# Facts live in code, so the agent says exactly these words.
FACTS = {
    "founder": "SignalWire was built by the creator of FreeSWITCH.",
    "agents": "SignalWire agents follow code, not prompts.",
}

# Each topic step exposes only its own tools. Code, not the prompt, decides.
TOPICS = {
    "weather": ["get_weather"],
    "facts": ["lookup_signalwire_fact"],
    "docs": ["search_signalwire_knowledge", "pass_to_signalwire_team"],
    "time": ["get_current_time", "get_current_date"],
    "math": ["calculate"],
}


class HybridCompleteAgent(WorkshopStampMixin, ShowcaseAgentMixin, AgentBase):
    VIDEO = False

    def __init__(self, route="/"):
        super().__init__(name="hybrid-complete", route=route)

        self.add_language(
            "English", "en-US", "elevenlabs.adam",
            speech_fillers=["Um", "Well"],
            function_fillers=["Let me check on that...", "One moment..."],
        )
        self.add_hints(["SignalWire", "Sigmond", "FreeSWITCH"])

        self._register_tools()
        self._configure_steps()

        self.set_post_prompt(
            "Summarize this conversation in 2-3 sentences. "
            "Note which topics came up and whether a question went to the team.",
        )
        self.set_params({**CAPTURE_PARAMS, **self._avatar_params()})
        self.showcase_setup()

    def _avatar_params(self):
        if not self.VIDEO:
            return {}
        return {
            "video_idle_file": "https://mcdn.signalwire.com/videos/2026_sigmond_idle_1080.mp4",
            "video_talking_file": "https://mcdn.signalwire.com/videos/2026_sigmond_talking_1080.mp4",
            "video_listening_file": "https://mcdn.signalwire.com/videos/2026_sigmond_idle_1080.mp4",
        }

    # -- Tools ----------------------------------------------------------------

    def _register_tools(self):
        register_weather_tool(self)
        self.define_tool(
            name="lookup_signalwire_fact",
            description="Use when asked who built SignalWire or how its AI agents work.",
            parameters={"topic": {"type": "string", "enum": list(FACTS),
                                  "description": "founder or agents"}},
            handler=self.lookup_signalwire_fact,
        )
        self.add_skill("datetime")
        self.add_skill("math")
        settings = config.Settings.from_env()
        self.add_skill("native_vector_search", knowledge.search_skill_params(settings))

        self.define_tool(
            name="pass_to_signalwire_team",
            description="Use when the attendee asks for a person or the SignalWire team, "
                        "or wants to leave a question, or when search_signalwire_knowledge "
                        "has no answer.",
            parameters={},
            handler=self.pass_to_signalwire_team,
        )
        self.define_tool(
            name="save_handoff",
            description="Save the question just taken for the SignalWire team.",
            parameters={},
            handler=self.save_handoff,
        )

    def lookup_signalwire_fact(self, args, raw_data):
        fact = FACTS.get(str((args or {}).get("topic", "")).lower())
        if not fact:
            return FunctionResult("No fact stored for that. Say you don't know.")
        return FunctionResult(fact)

    def pass_to_signalwire_team(self, args, raw_data):
        return (FunctionResult("Take their question for the team.")
                .update_global_data({"handoff": {}})
                .swml_change_step("take_question"))

    def save_handoff(self, args, raw_data):
        # The caller said these words, so code checks them before anything is stored.
        h = ((raw_data or {}).get("global_data") or {}).get("handoff") or {}
        question, contact = (str(h.get(k, "")).strip() for k in ("question", "contact"))
        digits = sum(c.isdigit() for c in contact)
        email_ok = "@" in contact and "." in contact.split("@", 1)[1]
        if not question:
            return (FunctionResult("Not saved: I still need their question. Offer one retry, "
                                   "otherwise go back to helping.").swml_change_step("docs"))
        if not (email_ok or digits >= 7):
            return (FunctionResult("Not saved: the contact didn't sound right. Offer one retry, "
                                   "otherwise go back to helping.").swml_change_step("docs"))
        if not record("escalated", question, raw_data, contact=contact, agent=self.get_name()):
            return (FunctionResult("Not saved: it couldn't be stored right now. Suggest they try "
                                   "again later, then go back to helping.").swml_change_step("docs"))
        return FunctionResult("Saved. Tell them the team will follow up.").swml_change_step("docs")

    # -- Steps ----------------------------------------------------------------

    def _configure_steps(self):
        ctx = self.define_contexts().add_context("default")
        ctx.add_section(
            "Role",
            "You are Sigmond, a friendly guide to SignalWire. Use one or two short "
            "sentences, since this is a call. When you don't know something, say so.",
        )
        ctx.add_section("Caller Identity", CALLER_ID_GUIDELINE)

        def next_steps(name):
            return [t for t in TOPICS if t != name] + ["wrap_up"]

        ctx.add_step("greeting") \
            .set_text("Welcome the caller and offer weather, facts about SignalWire, "
                      "questions about the docs, the time, or math.") \
            .set_functions([]).set_valid_steps(list(TOPICS) + ["wrap_up"])

        text = {
            "weather": "Give the weather for the city they name, using get_weather.",
            "facts": "Say who built SignalWire or how its agents work, using lookup_signalwire_fact.",
            "docs": "Answer SignalWire questions from search results. If there's no answer, "
                    "offer to pass the question to the SignalWire team.",
            "time": "Tell them the time or date with get_current_time or get_current_date.",
            "math": "Work out their arithmetic with calculate.",
        }
        for name, tools in TOPICS.items():
            fns = tools if "pass_to_signalwire_team" in tools else tools + ["pass_to_signalwire_team"]
            ctx.add_step(name).set_text(text[name]) \
                .set_functions(fns).set_valid_steps(next_steps(name))

        take = ctx.add_step("take_question") \
            .set_text("Take the attendee's question for the SignalWire team.") \
            .set_functions([]).set_valid_steps([])
        take.set_gather_info(output_key="handoff", completion_action="save_handoff",
                             prompt="You're taking a question for the SignalWire team to "
                                    "answer later.")
        take.add_gather_question(key="question", question="What should the team answer?",
                                 confirm=True)
        take.add_gather_question(key="contact",
                                 question="What email or phone number should they reply to?",
                                 confirm=True)

        ctx.add_step("save_handoff") \
            .set_text("Call save_handoff now. Don't say it's saved until it returns.") \
            .set_functions(["save_handoff"]).set_valid_steps([])

        ctx.add_step("wrap_up") \
            .set_text("Thank them, say goodbye, and end the call.") \
            .set_functions([]).set_valid_steps([])


class HybridCompleteVideoAgent(HybridCompleteAgent):
    """The in-browser video call: same agent, with Sigmond's avatar."""

    VIDEO = True
