"""
Weather Tool + Jokes
--------------------
Give the agent its first parameterized tools: a server-side weather lookup
(define_tool against the keyless Open-Meteo API) and a joke tool.

New concepts:
  - define_tool(): name/description/parameters schema + a handler on YOUR server
  - parameters: tell the AI what to extract from conversation (the city)
  - FunctionResult: what the handler returns is what the AI speaks from
  - Contrast: DataMap is the serverless alternative (SignalWire calls the API
    itself) — this workshop runs the tool server-side so you can see it execute
"""

import requests
from signalwire import AgentBase, SwaigFunctionResult as FunctionResult

from experiences.common import ShowcaseAgentMixin

from ._stamp import WorkshopStampMixin


class WeatherJokeAgent(WorkshopStampMixin, ShowcaseAgentMixin, AgentBase):
    def __init__(self, route="/"):
        super().__init__(name="workshop-tool", route=route)

        self.add_language(
            "English", "en-US", "elevenlabs.adam",
            speech_fillers=["Um", "Well"],
            function_fillers=[
                "Let me check on that...",
                "One moment...",
            ],
        )

        self.prompt_add_section(
            "Role",
            "You are a friendly assistant named Sigmond. "
            "You help people with weather information and tell great jokes. "
            "Keep your responses short since this is a phone call.",
        )

        self.prompt_add_section(
            "Guidelines",
            body="Follow these guidelines:",
            bullets=[
                "When someone asks about weather, use the get_weather function",
                "When someone asks for a joke, use the tell_joke function",
                "Be warm, friendly, and conversational",
            ],
        )

        # Carrier caller-ID names are location data, not names ("ARIZONA") -
        # shared guard so Sigmond never addresses the caller by it.
        from ._caller_identity import add_caller_identity_guard
        add_caller_identity_guard(self)

        self._register_joke_function()
        self._register_weather()

        self.set_post_prompt(
            "Summarize this conversation in 2-3 sentences. "
            "Note what the caller asked about (weather, jokes, etc.) "
            "and how the interaction went.",
        )

        from ._postprompt_params import CAPTURE_PARAMS
        self.set_params({**CAPTURE_PARAMS})

        self.showcase_setup()

    # -- Dad jokes (runs on our server) ------------------------------------

    def _register_joke_function(self):
        self.define_tool(
            name="tell_joke",
            description=(
                "Tell the caller a funny dad joke. Use this whenever "
                "someone asks for a joke or humor."
            ),
            parameters={"type": "object", "properties": {}},
            handler=self.on_tell_joke,
            fillers={
                "en-US": ["Let me think of a good one..."],
            },
        )

    def on_tell_joke(self, args, raw_data):
        # WHY: removes the API Ninjas key dependency so attendees skip a prereq.
        try:
            resp = requests.get(
                "https://icanhazdadjoke.com/",
                headers={"Accept": "application/json", "User-Agent": "signalwire-agents-sdk-workshop"},
                timeout=5,
            )
            resp.raise_for_status()
            data = resp.json()
            joke = data.get("joke")
            if not joke:
                return FunctionResult("I couldn't find a joke this time. Try again!")
            return FunctionResult(f"Here's a dad joke: {joke}")
        except requests.RequestException:
            return FunctionResult("My joke service is taking a break. Try again in a moment!")

    # -- Weather (server-side SWAIG tool, runs on our server) ----------------

    def _register_weather(self):
        # Server-side define_tool, NOT a serverless DataMap: a real workshop call
        # proved SignalWire's DataMap engine left every ${...} empty for this
        # function. Fetching + formatting here is deterministic. See _weather.py.
        from ._weather import register_weather_tool
        register_weather_tool(self)
