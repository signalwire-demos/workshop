# experiences/workshop_steps/_stamp.py
"""Session stamping shared by all guided Sigmond versions.

Phone calls: the provisioned resource URL carries ?sid=<session_id>; stamp it
into global_data so SWAIG calls and the post-prompt carry it back.
Browser calls: the dial's userVariables carry showcase_session_id instead.

on_swml_request's return value is merged into the rendered SWML by the SDK;
step11_complete.py's original override returned {"global_data": {...}} to
merge workshop_session_id in exactly this shape -- that return contract is
preserved verbatim here.
"""
import json


class WorkshopStampMixin:
    def on_function_call(self, name, args, raw_data=None):
        """SDK dispatch point for every server-side SWAIG execution —
        define_tool handlers and skill-provided tools alike — so wrapping it
        here puts each call on the Live Wire bus for the Event Log without
        per-tool emit wiring."""
        result = super().on_function_call(name, args, raw_data)
        self._emit_function_event(name, args, raw_data, result)
        return result

    @staticmethod
    def _emit_function_event(name, args, raw_data, result):
        try:
            from workshop import live_events
            spoken = getattr(result, "response", None)
            if spoken is None and isinstance(result, dict):
                spoken = result.get("response")
            payload = {
                "function": name,
                "arguments": json.dumps(args or {}, ensure_ascii=False)[:120],
                "result": str(spoken or "")[:120],
            }
            live_events.BUS.emit(
                "swaig", f"function:{name}", payload,
                session_id=live_events.session_id_from_global_data(raw_data))
        except Exception:  # noqa: BLE001 -- observability must never break a call
            pass

    def on_swml_request(self, request_data=None, callback_path=None, request=None):
        sid = None
        if request is not None:
            try:
                sid = request.query_params.get("sid")
            except Exception:
                sid = None
        if not sid and request_data:
            sid = (self.extract_user_vars(request_data) or {}).get("showcase_session_id")
        self.record_call_start(self._with_sid_stamped(request_data, sid))
        if not sid:
            return None
        return self._stamp_session(str(sid))

    @staticmethod
    def _with_sid_stamped(request_data, sid):
        """record_call_start() (in experiences/common.py) derives Call.session_id
        from extract_user_vars(), which returns the FIRST non-empty candidate
        dict in priority order -- vars.userVariables (primary) before
        call.user_variables (secondary). A phone call's sid instead arrives on
        the provisioned URL's ?sid= query string. Stamping only the secondary
        slot is not enough: if vars.userVariables is already non-empty (e.g.
        it carries other keys but not showcase_session_id), extract_user_vars
        returns THAT dict and never looks at the secondary slot, so the sid
        would be silently dropped and the Call row would disagree with the
        SWML global_data.workshop_session_id. So stamp the resolved sid into
        the primary slot, with direct assignment (not setdefault) since the
        query-param sid is authoritative. Shallow-copies request_data/vars/
        userVariables at each level -- never mutates the caller's dicts, so
        the outgoing SWML/global_data (built from the original request_data
        elsewhere) is unaffected."""
        if not sid or not request_data:
            return request_data
        request_data = dict(request_data)
        vars_dict = dict(request_data.get("vars") or {})
        user_vars = dict(vars_dict.get("userVariables") or {})
        user_vars["showcase_session_id"] = str(sid)
        vars_dict["userVariables"] = user_vars
        request_data["vars"] = vars_dict
        return request_data

    def _stamp_session(self, sid):
        # Verbatim SDK invocation from the workshop's step11_complete.py
        # CompleteAgent.on_swml_request override.
        return {"global_data": {"workshop_session_id": sid}}
