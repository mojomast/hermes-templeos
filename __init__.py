"""Hermes plugin entrypoint for TempleOS. Registers the skill and the templeos_* tools."""

from __future__ import annotations

from pathlib import Path
import sys

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


# Injected via ctx.register_system_prompt_section so the agent can find the
# four templeos_* tools when Hermes Tool Search defers them. Keep this short.
TEMPLEOS_SYSTEM_PROMPT_SECTION = (
    "TempleOS/TinkerOS is driven ONLY with templeos_vm, templeos_screen, "
    "templeos_input, and templeos_files (toolset templeos). Hermes Tool Search "
    "defers plugin tools — if those four are not in your visible tool list, "
    'call tool_search(["templeos"]) or skill_view("templeos:templeos-operator"), '
    "then use them. Never write a VNC client, dial plugin-data sockets, or run "
    "qemu/screendump yourself.\n\n"
    "HolyC one-liner at the T:/Home> prompt: templeos_vm op=status (start if "
    "needed), templeos_screen op=wait_idle then read_text, Esc if AutoComplete "
    "stole focus, templeos_input op=holyc with the source, then wait_idle and "
    "read_text. Report the printed text and the numeric result."
)


from hermes_sdk import (
    HookContext, Plugin, SetupContext, approval, input as input_events,
    model, session, stream, subagent, tool, turn,
)
from hermes_sdk.hooks import AddContext

from templeos import hermes_adapter as _sdk

plugin = Plugin()
_sdk.register_skills(plugin, _ROOT)


class _Settings:
    def get_config(self, key, default=None):
        return _sdk.services().settings.get(key, default)


_settings = _Settings()


def _setup(ctx: SetupContext):
    with _sdk.bind(ctx.services):
        try:
            from templeos import companion

            companion.load_prefs()
            companion.apply_config(_Settings())
        except Exception:
            pass
        try:
            from templeos.settings import apply_config

            apply_config(_Settings())
        except Exception:
            pass
        try:
            from templeos.api import install_tool_log_hooks

            install_tool_log_hooks()
        except Exception:
            pass


_sdk.activate(plugin, _setup)


class _Declarations:
    def register_tool(self, *, name, toolset, schema, handler, description=""):
        def dispatch(args, **kwargs):
            from templeos import tools

            current = tools.HANDLERS.get(name, handler)
            return current(args, **kwargs)

        # Forward the same context fields as the original handler.
        import inspect
        try:
            dispatch.__signature__ = inspect.signature(handler)
        except (TypeError, ValueError):
            pass
        _sdk.add_tool(plugin, name=name, toolset=toolset, schema=schema,
                      handler=dispatch, description=description)


from templeos.tools import register_tools

register_tools(_Declarations())
plugin.system_prompt_section("templeos-operator", TEMPLEOS_SYSTEM_PROMPT_SECTION)

_EVENTS = {
    "on_session_start": session.started,
    "on_session_end": turn.end,
    "pre_llm_call": turn.before_start,
    "post_llm_call": turn.reply_ready,
    "on_stream_start": stream.started,
    "on_stream_delta": stream.delta,
    "on_stream_end": stream.ended,
    "pre_tool_call": tool.observe_call,
    "post_tool_call": tool.finished,
    "api_request_error": model.request.failed,
    "pre_approval_request": approval.requested,
    "post_approval_response": approval.resolved,
    "on_human_input_request": input_events.requested,
    "on_human_input_resolved": input_events.resolved,
    "agent_loop_stopped": turn.interrupted,
    "subagent_start": subagent.started,
    "subagent_stop": subagent.stopped,
}

from templeos import companion as _companion

for _name, _callback in _companion._make_hooks().items():
    def _make(callback):
        def observe(ctx: HookContext, event):
            with _sdk.bind(ctx.services):
                if _companion.companion_enabled():
                    try:
                        callback(**_sdk.event_payload(event))
                    except Exception:
                        pass
        return observe

    plugin.on(_EVENTS[_name])(_make(_callback))


@plugin.on(turn.before_start)
def templeos_nudge(ctx: HookContext, event):
    with _sdk.bind(ctx.services):
        try:
            from templeos.nudge import pre_llm_call

            line = pre_llm_call(ctx=_settings, **_sdk.event_payload(event))
        except Exception:
            line = None
    return AddContext(line) if isinstance(line, str) and line else None
