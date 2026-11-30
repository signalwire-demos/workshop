# TryIt workshop agents

These are the agent files that the AI Agent Workshop runs at https://tryit.signalwire.com. The "View Python source" buttons on the workshop page link here.

The files are a read-only copy. The app itself lives in a private repository, and this folder is refreshed from it when the workshop steps change.

## The steps

Main workshop (`/`):

| Step | File | What it adds |
|---|---|---|
| Hello | `experiences/workshop_steps/step04_hello.py` | A prompt, a voice and a post prompt |
| Weather | `experiences/workshop_steps/step08_weather.py` | A server-side SWAIG tool (Open-Meteo, no key needed) |
| Skills | `experiences/workshop_steps/step10_skills.py` | Built-in `datetime` and `math` skills |
| Complete | `experiences/workshop_steps/step11_complete.py` | Contexts and steps, plus phone, video and outbound variants |

Hybrid workshop (`/staging`):

| Version | File |
|---|---|
| 1. Hello | `experiences/workshop_staging/v1_hello.py` |
| 2. Tools | `experiences/workshop_staging/v2_tools.py` |
| 3. Knowledge | `experiences/workshop_staging/v3_knowledge.py` |
| 4. Complete | `experiences/workshop_staging/v4_complete.py` |

Shared helpers the steps import: `_stamp.py`, `_weather.py`, `_caller_identity.py`, `_postprompt_params.py`.

## Reading, not running

The steps import code that stays in the private app: `experiences.common.ShowcaseAgentMixin` (call limits, brand rules, page events), `workshop.live_events`, `config`, and the staging `knowledge` and `questions` modules. So these files do not run on their own.

To build and run an agent yourself, start with `examples/01-ai-agent` in this repo, which runs standalone.

## SignalWire docs

- Agents SDK: https://signalwire.com/docs/server-sdks/guides/agent-base
- SWAIG functions: https://signalwire.com/docs/server-sdks/guides/swaig
- SWML `ai` verb: https://signalwire.com/docs/swml/reference/ai
