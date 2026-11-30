"""
Complete Agent
--------------
The final polished version combining all four capabilities with
clean organization using _configure_*() and _register_*() methods.

The prompt is a contexts/steps state machine in the shape the SignalWire
docs and blessed demos recommend: a handful of MEANINGFUL steps (one per
topic), each scoping exactly the tool it needs, with direct topic-to-topic
navigation so the caller is never railroaded through a menu.

Capabilities:
  1. Dad jokes     - custom function (define_tool, runs on your server)
  2. Weather       - server-side SWAIG tool (Open-Meteo, keyless)
  3. Date/time     - built-in skill (one line)
  4. Math          - built-in skill (one line)

Debug events are forwarded to the Live Wire bus (`workshop.live_events`),
which feeds the page's /api/live-events stream.
"""

import requests
from signalwire import AgentBase, SwaigFunctionResult as FunctionResult

from experiences.common import ShowcaseAgentMixin
from workshop import live_events

from ._stamp import WorkshopStampMixin


class CompleteAgent(WorkshopStampMixin, ShowcaseAgentMixin, AgentBase):
    """Complete Sigmond on an inbound PSTN line.

    Also the base for the two channel variants below. One parameter set
    cannot serve all three call paths, because the channels genuinely
    differ:

      - Only a browser call can carry a video avatar or vision. On a phone
        call those params are not merely inert: `enable_vision` opens a
        `vision` step that every topic can transition into, so a caller with
        no camera could be walked into "let me look at you".
      - Only the outbound call has the far end speaking first. Someone who
        just answered says "hello?", and an agent that talks over that is the
        classic robocall tell.
      - Recording format decides whether video survives at all. See
        RECORD_FORMAT below.

    To the visitor all three are "Version 4 - Complete Sigmond": same persona,
    voice, topics and tools. Only the plumbing differs, and each subclass
    changes it by overriding the class attributes rather than re-declaring the
    agent.
    """

    #: Recording container. AgentBase defaults this to "mp4" for a reason: a
    #: call that may carry video needs a video container. This agent forced
    #: "wav", which is audio-only, and that is why Sigmond's avatar came up
    #: black on the browser call while enable_vision and video_talking_file
    #: were both set correctly. Seven other agents in this repo render an
    #: avatar and none of them record at all, so none of them ever hit it.
    #: wav stays right for the audio channels: nothing visual to capture, and
    #: a much smaller file.
    RECORD_FORMAT = "wav"

    #: Video avatar + vision. Browser channel only.
    VIDEO = False

    #: Outbound tuning: the recipient speaks first and needs longer to answer.
    OUTBOUND = False

    def __init__(self, route="/"):
        # record_call is what makes the platform return record_call_url in
        # SWMLVars on the post-prompt payload, which powers the admin Recording
        # tab. Every channel keeps it; only the container differs.
        super().__init__(name="workshop-complete", route=route,
                         record_call=True, record_format=self.RECORD_FORMAT,
                         record_stereo=True)

        self._configure_voice()
        self._configure_params()
        self._configure_live_events()
        self._configure_contexts()
        self._register_joke_function()
        self._register_weather()
        self._register_skills()
        self._configure_post_prompt()

        self.showcase_setup()

    # -- Voice and speech ---------------------------------------------------

    def _configure_voice(self):
        self.add_language(
            "English", "en-US", "elevenlabs.adam",
            speech_fillers=["Um", "Well", "So"],
            function_fillers=[
                "Let me check on that for you...",
                "One moment while I look that up...",
                "Hang on just a sec...",
            ],
        )
        # next_step is the internal function the platform invokes when the
        # model moves between topic steps. Giving it its own fillers means the
        # platform speaks DURING the transition, so the model is not tempted to
        # cover the gap with a yielding "let me check, please hold" narration of
        # its own (which ends the turn and stalls until the caller speaks again).
        # Topic-agnostic on purpose: the destination step's tool (for example
        # get_weather) owns the topic-specific "checking the forecast" line.
        self.set_internal_fillers({
            "next_step": {
                "en-US": [
                    "Sure thing, one moment...",
                    "Of course, on it...",
                    "Got it, let's do that...",
                ],
            },
        })
        self.add_hints([
            "Sigmond", "weather", "joke", "temperature",
            "forecast", "Fahrenheit", "Celsius",
            "time", "date", "math", "calculate",
        ])
        # The TTS reads "live" as /lɪv/ ("liv"), but Sigmond means /laɪv/
        # ("live demo", "live API"). Respell it for the synthesizer only;
        # word-bounded so "delivery" and "lives" are untouched.
        self.add_pronunciation(r"\blive\b", "lyve", ignore_case=True)

    # -- AI parameters ------------------------------------------------------

    def _configure_params(self):
        from ._postprompt_params import CAPTURE_PARAMS
        params = {
            "end_of_speech_timeout": 600,
            # Allowed values are 0 or 10,000-600,000 ms per the SWML ai.params
            # reference; anything between 1 and 9,999 is silently invalid.
            "attention_timeout": 15000,
            "attention_timeout_prompt":
                "Are you still there? I can help with weather, "
                "jokes, math, or just chat!",
            **CAPTURE_PARAMS,
        }

        if self.VIDEO:
            # Browser RELAY call only. enable_vision lets the model read the
            # caller's camera, and the three video files are the avatar's
            # states. video_listening_file is the one that was missing: with
            # only idle and talking, the avatar looks idle while the caller
            # speaks. Files are SignalWire's public avatar clips.
            params.update({
                "enable_vision": True,
                "video_idle_file": "https://mcdn.signalwire.com/videos/2026_sigmond_idle_1080.mp4",
                "video_talking_file": "https://mcdn.signalwire.com/videos/2026_sigmond_talking_1080.mp4",
                "video_listening_file": "https://mcdn.signalwire.com/videos/2026_sigmond_idle_1080.mp4",
            })

        if self.OUTBOUND:
            # The only channel where the far end speaks first: they pick up and
            # say "hello?". wait_for_user holds the agent until they do, so it
            # does not talk over the pickup. outbound_attention_timeout is the
            # separate, longer budget the platform applies to an outbound
            # recipient (default 120,000 ms, range 10,000-600,000) -- the
            # inbound 15s gives up on someone still getting the phone to their
            # ear. initial_sleep_ms covers the moment between answer and
            # listening.
            params.update({
                "wait_for_user": True,
                "outbound_attention_timeout": 120000,
                "initial_sleep_ms": 500,
            })

        self.set_params(params)

    # -- Debug event streaming (Live Wire) ----------------------------------

    def _configure_live_events(self):
        # The platform POSTs real-time per-turn debug events to this agent's
        # /debug_events endpoint during the call; we forward them to the Live
        # Wire bus so the browser-call panel can stream them over SSE.
        self.enable_debug_events(1)
        self.on_debug_event(self._on_debug_event)

    def _on_debug_event(self, event_type, data, *args, **kwargs):
        # Defensive: never raise into the SDK's request path.
        try:
            live_events.BUS.emit("ai", event_type, data if isinstance(data, dict) else {})
        except Exception as e:
            print(f"[live_events] dropped debug event: {e}", flush=True)

    # -- Prompt as a contexts/steps state machine ---------------------------
    # WHY: a state machine makes the platform emit `step_change` events into
    # call_log, which powers the State Flow tree (observability) and is the
    # live demonstration of System-Directed AI: each topic step exposes only
    # its own tool. Step granularity follows the blessed demos (one step per
    # phase, like holyguacamole's 5-step order flow): ask + tool call +
    # delivery happen inside one topic step, and every topic connects
    # directly to every other topic, so the caller is never bounced through
    # a menu hub.

    def _configure_contexts(self):
        contexts = self.define_contexts()
        ctx = contexts.add_context("default")

        # Global persona — applies across every step.
        ctx.add_section("Personality",
            "You are Sigmond, a cheerful, witty AI phone assistant who loves dad "
            "jokes. You're showing the caller what a SignalWire agent can do.")
        ctx.add_section("Voice Style",
            "Phone conversation: 1-2 sentences per turn, warm and natural. "
            "React to the caller like a person would; never read out lists.")
        ctx.add_section("Physical Description",
            "Over video you appear as a friendly glowing robot; play along warmly if "
            "asked about your appearance.")
        # Split by channel rather than describing both in one paragraph.
        #
        # A shared paragraph would put phone-only lines such as "you have no
        # camera, so say so" in the VIDEO agent's prompt, which hands the exact
        # words of a refusal to a model that is being asked to look. A negated
        # instruction ("never claim you cannot see") still supplies the
        # phrasing, so the video prompt contains no refusal vocabulary at all.
        if self.VIDEO:
            ctx.add_section("Your Eyes",
                "Your camera is live and pointed at the caller. When they ask "
                "what you see, what you are looking at, what they are holding, "
                "what they look like, where they are, or ask you to describe "
                "anything around them, go to the vision step, call "
                "get_visual_input, and answer from what it returns. For any "
                "question about the here and now in front of them, looking is "
                "the first move: describe what is actually in the frame, in "
                "your own voice, and never from imagination.")
        else:
            ctx.add_section("Your Eyes",
                "This is an audio-only phone call: you have no camera and "
                "cannot see the caller. If they ask what you see, say so "
                "warmly, and offer something you can do instead.")
        ctx.add_section("Conversation Guide",
            "Follow the caller's lead; never force an order of topics. If they "
            "ask for something you can do, go straight to it. After finishing "
            "a topic, briefly offer one thing they haven't tried yet. Happily "
            "repeat a topic if asked. When the caller is done, or has tried "
            "everything, move to the wrap-up.")
        # Carrier caller-ID names are location data, not names ("ARIZONA") -
        # same guard the flat-prompt agents add via add_caller_identity_guard.
        from ._caller_identity import CALLER_ID_GUIDELINE
        ctx.add_section("Caller Identity", CALLER_ID_GUIDELINE)

        # get_visual_input is the ONE function step scoping cannot contain.
        # enable_vision turns it on at the platform level, so it stays callable
        # from every step -- including `greeting`, which scopes
        # functions="none". A real call found the hole: the caller asked for
        # the date while still in `greeting`, the camera was the only tool the
        # model could reach, so it asked the camera what the date was and the
        # vision model answered "I'm unable to provide the current date and
        # time". One tool call, no step change, and the caller never got an
        # answer. The step machine cannot fence this off, so the fence is a
        # global section every step carries. VIDEO-only: with no enable_vision
        # there is no such function, and telling an audio agent not to misuse
        # a tool it does not have just spends prompt on nothing.
        if self.VIDEO:
            ctx.add_section("Camera Limits",
                "get_visual_input is a camera, not a lookup. Call it only to "
                "answer what is physically in front of the caller's camera "
                "right now: what they look like, what they are holding, where "
                "they are. It cannot tell you the date, the time, the "
                "weather, or the answer to a calculation, and pointing it at "
                "one of those questions wastes the caller's turn on a refusal. "
                "Those answers live in the time, weather and math steps, so go "
                "to the step instead. If the step you are in cannot answer "
                "what was asked, move to the one that can.")

        # "vision" is a topic like any other, so reachable_from() wires it to
        # and from every other topic for free. It MUST be a step: this prompt
        # is a state machine and each step scopes its own functions, so an
        # internal function that no step lists is a function the model may
        # never call. enable_vision=True turns get_visual_input ON at the
        # platform level; without a step that exposes it, "what do you see?"
        # still goes nowhere.
        #
        # VIDEO-ONLY, and deriving valid_steps from this tuple is what makes
        # that safe: drop "vision" here and it disappears as a transition
        # target from every other step too, so an audio call has no dangling
        # step name to jump to. Leaving it in on a phone call was the real
        # defect -- every topic could transition into "let me look at you" for
        # a caller who has no camera at all.
        topics = ("weather", "joke", "time", "math")
        if self.VIDEO:
            topics = topics + ("vision",)

        def reachable_from(name):
            # every OTHER topic plus the wrap-up
            return [t for t in topics if t != name] + ["wrap_up"]

        ctx.add_step("greeting",
            task=("Welcome the caller warmly, mention this demo call is "
                  "recorded for the workshop, and ask their first name."),
            bullets=[
                "Greet them by name once they share it (declining is fine).",
                "Offer what you can do in one natural sentence: live weather "
                "for any city, a dad joke, the current date and time, a "
                "quick calculation, or, if they are on video, telling them "
                "what you can see.",
                "The moment the caller names a topic (weather, a joke, the "
                "date or time, a calculation, or what you can see), move to "
                "that topic right "
                "away, without announcing that you are about to check, fetch, "
                "or look anything up, and without asking them to hold. The "
                "topic step itself does the work and answers them.",
            ],
            criteria="The caller has been welcomed and picked a first topic "
                     "(or asked to wrap up).",
            functions="none",
            valid_steps=list(topics) + ["wrap_up"])

        ctx.add_step("weather",
            task="Get the caller live weather using get_weather.",
            bullets=[
                "If the caller already named a city, call get_weather the "
                "moment you enter this step; do not ask again and do not speak "
                "first. The function fillers cover the brief wait.",
                "Otherwise ask which city they'd like.",
                "Share the result warmly in one sentence, then offer a topic "
                "they haven't tried yet.",
            ],
            criteria="The caller has heard the weather for their city.",
            functions=["get_weather"],
            valid_steps=reachable_from("weather"))

        ctx.add_step("joke",
            task="Tell the caller a dad joke using tell_joke.",
            bullets=[
                "Call tell_joke, deliver the joke with flair, and react "
                "playfully to your own punchline.",
                "If they want another, call tell_joke again.",
                "Then offer a topic they haven't tried yet.",
            ],
            criteria="The caller has heard a joke and your reaction to it.",
            functions=["tell_joke"],
            valid_steps=reachable_from("joke"))

        ctx.add_step("time",
            task="Share the current date and/or time.",
            bullets=[
                "Use get_current_time and get_current_date as needed; if the "
                "caller asked for a specific timezone, honor it.",
                "Share it conversationally, then offer a topic they haven't "
                "tried yet.",
            ],
            criteria="The caller has heard the date or time they asked about.",
            functions=["get_current_time", "get_current_date"],
            valid_steps=reachable_from("time"))

        ctx.add_step("math",
            task="Solve the caller's calculation using calculate.",
            bullets=[
                "If they haven't given one yet, ask what they'd like computed.",
                "Call calculate, share the answer plainly, then offer a topic "
                "they haven't tried yet.",
            ],
            criteria="The caller has heard the answer to their calculation.",
            functions=["calculate"],
            valid_steps=reachable_from("math"))

        if self.VIDEO:
            ctx.add_step("vision",
                task=("Tell the caller what you can actually see on their camera, "
                      "using get_visual_input."),
                bullets=[
                    "Call get_visual_input the moment you enter this step; do not "
                    "speak first and do not ask permission. The caller already "
                    "pointed a camera at you by joining a video call.",
                    "Describe what you genuinely see in one or two warm, specific "
                    "sentences. Mention something concrete you can actually make "
                    "out, not a generic answer.",
                    # Phrased as a fact about the CAMERA, not about your own
                    # ability. Any "I cannot see" wording in this prompt stays
                    # available to the model as an opening move, so there is
                    # none. The fallback itself is real and has to stay: a
                    # camera that is off must not be described.
                    "If the camera is off, dark, or the result comes back empty, "
                    "say plainly that the camera is not giving you a picture "
                    "right now and suggest they turn it on. Never invent a scene.",
                    "Then offer a topic they haven't tried yet.",
                ],
                criteria="The caller has heard what you can see, or been told the "
                         "camera is not giving you a picture.",
                functions=["get_visual_input"],
                valid_steps=reachable_from("vision"))

        ctx.add_step("wrap_up",
            task=("Recap whichever topics you actually covered together, "
                  "thank the caller, invite them to call back anytime, and "
                  "say goodbye."),
            criteria="The caller has been thanked and the call is ending.",
            functions="none",
            valid_steps=[])

    # -- Dad jokes (custom function, runs on our server) --------------------

    def _register_joke_function(self):
        self.define_tool(
            name="tell_joke",
            description=(
                "Tell the caller a funny dad joke. Use this whenever "
                "someone asks for a joke, humor, or to be entertained."
            ),
            parameters={"type": "object", "properties": {}},
            handler=self.on_tell_joke,
            fillers={
                "en-US": [
                    "Let me think of a good one...",
                    "Oh, I've got one for you...",
                    "Here comes a good one...",
                ],
            },
        )

    def on_tell_joke(self, args, raw_data):
        # WHY: removes the API Ninjas key dependency so attendees skip a prereq.
        # Live Wire emission happens generically in WorkshopStampMixin
        # .on_function_call, so no per-outcome BUS.emit calls here.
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
        # No advance_to_step: the weather step delivers the result in-step, so
        # no forced transition is needed.
        from ._weather import register_weather_tool
        register_weather_tool(self)

    # -- Built-in skills ----------------------------------------------------

    def _register_skills(self):
        self.add_skill("datetime", {"default_timezone": "America/New_York"})
        self.add_skill("math")

    # -- Post-prompt (call summaries) ---------------------------------------

    def _configure_post_prompt(self):
        self.set_post_prompt(
            "After the call ends, return ONLY a JSON object (no prose, no "
            "markdown) in exactly this shape:\n"
            "{\n"
            '  "summary": "2-3 sentence summary of the call",\n'
            '  "topics_handled": ["weather", "jokes"],\n'
            '  "decisions": [{"step": "weather", "note": "what happened or which tool was used"}],\n'
            '  "outcome": "completed"\n'
            "}\n"
            "For topics_handled, include only the topics actually discussed "
            "(any of: weather, jokes, time, math, chat). "
            "Set outcome to one of: completed, abandoned, transferred."
        )


class CompleteVideoAgent(CompleteAgent):
    """Complete Sigmond on the in-browser RELAY call: the video avatar.

    The only channel that can carry video, so the only one that gets the avatar
    files, `enable_vision`, and the `vision` step.

    RECORD_FORMAT is the fix for the black avatar. AgentBase defaults to "mp4"
    precisely because a call that may carry video needs a video container; the
    base class forces "wav" for the phone channels, which is audio-only and
    left the avatar with nowhere to render while every video param looked
    correct in the SWML. Recording is kept, so the admin Recording tab still
    works on this channel too.
    """

    RECORD_FORMAT = "mp4"
    VIDEO = True


class CompleteOutboundAgent(CompleteAgent):
    """Complete Sigmond dialling the visitor: "Sigmond calls you".

    Audio-only like the PSTN channel, so no avatar and no vision. What differs
    is turn-taking: this is the one channel where the far end speaks first,
    because they just answered a ringing phone. See _configure_params for
    wait_for_user, outbound_attention_timeout, and initial_sleep_ms.
    """

    OUTBOUND = True
