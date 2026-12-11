# ADR-0017: Run missions as a ReAct loop over one `ToolRegistry` whose tools wrap real ROS calls and return the real outcome

- **Status:** Accepted, amended 2026-11-15 (blocking flight waits, `scan`, settled scene, battery gates, saved traces, 40-step budget) and 2026-11-22 (missions are scored by final position, not the agent's success flag)
- **Date:** 2026-11-03
- **Related:** ADR-0002 (ground rule: no faked outcomes), ADR-0009 (the action layer owns PX4 control; tools only call it), ADR-0013 (the scene graph the tools report), ADR-0015 (the `LLMProvider` the loop calls), ADR-0016 (thinking policy), ADR-0018 (memory and history inside this loop), ADR-0019 (MCP tools are meant to join this registry), ADR-0021 (loop and registry are plain Python, tested with pytest)
- **Evidence:** `e345770`, `72bca1f`, `53fd452`, `dac9bcf`, `e5d4cd8`, `62022d9`; `src/agentic_uav/agentic_uav/reasoning/agent_loop.py`, `reasoning/tools.py`, `reasoning/reasoning_node.py`, `reasoning/flight_waits.py`, `reasoning/scan.py`, `reasoning/prompts.py`, `src/agentic_uav_interfaces/srv/RunMission.srv`, `src/agentic_uav_bringup/config/params.yaml`, `docs/REBUILD_PLAN.md` (Phase 3), `docs/RUN_GUIDE.md` section 6

## Context

The reasoning layer turns a goal in plain words ("Find the survivor and hover above
them.") into flight actions. In the v0 prototype (`archive/v0`) a 0.5 Hz timer ran one
ReAct (Reasoning and Acting: think, act, observe, repeat) cycle at a time. The model's
free text was parsed with regular expressions, and the command was published without
waiting. The observation fed back was "Dispatched {action} command to Action Layer
executor.", which says nothing about whether the vehicle got there. Each prompt held
only the goal, the current telemetry and scene, and that one last observation.

The rebuild plan (`docs/REBUILD_PLAN.md`) sets two rules. "Tools return real results.
The LLM calls a tool; the tool is a ROS action or service whose response (success,
failure, feedback) becomes the observation." And the tool registry is "the single source
of truth for tool schemas".

`FlightCommand` "returns as soon as the action layer accepts a command; the vehicle
takes seconds to minutes to finish it" (`flight_waits.py` docstring). In the 2026-11-03
skeleton, `takeoff`, `land` and `return_to_launch` returned that acceptance message as
their result, so the model was told "accepted", not what actually happened.

## Decision

1. **One registry.** `ToolRegistry` (`tools.py`) holds each tool's name, description, JSON
   Schema and handler. The provider gets `registry.specs()`, and every call goes through
   `registry.call`. Tools, all in `reasoning_node.py`:
   `get_telemetry`, `get_scene_graph`, `takeoff`, `navigate_to` (optional `yaw_deg`),
   `scan`, `hold`, `land`, `return_to_launch`, `query_memory`, plus `finish_mission`,
   which `AgentLoop` adds itself.
2. **Each tool wraps a real ROS 2 (Robot Operating System 2) interface:** the
   `/action/flight_command` service, the `/action/navigate_to` action,
   `/learning/rag_query`, or the latest `/perception/scene_graph` and `/action/telemetry`
   messages. No tool sends PX4 setpoints itself (ADR-0009).
3. **Tools block until the real outcome.** `takeoff` waits until `controller_state` is
   `HOLDING` within 0.6 m of the requested altitude, and fails on `IDLE` (did not arm)
   or `EXTERNAL` (PX4 left offboard mode). `land` and `return_to_launch` wait until the
   vehicle is disarmed. Telemetry from the first 1 s after the command is ignored
   (`STALE_S`, so an old `HOLDING` state cannot end the wait), and each wait is bounded
   by `nav_timeout_s: 180` (the `reasoning_node` parameter; `action_node` has its own
   `nav_timeout_s: 120.0` for `NavigateTo` goals, ADR-0009). `navigate_to` waits for
   the `NavigateTo` action result and returns `final_position`.
4. **Errors become observations.** An unknown tool (result lists the available tools),
   missing required arguments (result lists them), or any exception in a handler
   (result `"<Type>: <message>"`) returns `{"ok": false, "result": ...}` to the model
   instead of stopping the mission. An exception from the LLM call itself ends the
   mission with the trace so far.
5. **Loop control** (`agent_loop.py`). Each step makes one `complete` call. Several tool
   calls in one turn run in order. `finish_mission(success, summary)` ends the mission at
   once. A reply without tool calls gets a nudge ("Call a tool, or finish_mission if
   done."); the third such reply in a mission ends it as a failure. The budget is
   `max_steps: 40` LLM turns (`RunMission.max_steps` > 0 overrides it). One mission runs
   at a time (a lock).
6. **Safety gates in the tools.** Battery below 30 % refuses `takeoff`, below 20 % refuses
   navigation (when the battery level is known). `scan` needs the vehicle in the air and
   in `HOLDING` or `NAVIGATING`. Geofence checks stay in the action layer.
7. **`scan`** turns a full circle in place in `step_deg` steps (default 60, clamped to
   15-180). Each turn uses the same `NavigateTo` path. It returns every object perception
   reported at any heading, so one call replaces many turn and look calls.
8. **Settled scene.** After `takeoff`, `navigate_to` and at each scan heading, the tool
   waits `perception_settle_s` (2.5 s) and then reads the compacted scene graph, so the
   model sees what perception reports at the new pose. `takeoff` and `navigate_to`
   attach it as `scene`; `scan` merges the readings into `objects`.
9. **Saved traces.** Every mission writes `/data/missions/mission_YYYYmmdd_HHMMSS.json`
   (goal, success, summary, `stats`, full trace with thoughts, arguments and results). The
   `RunMission` response carries the trace as JSON too.
10. **Score missions by final position, not by `success`.** Mission outcome is judged by
    the vehicle's final position against the object's position in the world file (SDF,
    Simulation Description Format), not by the flag the model reports
    (`docs/REBUILD_PLAN.md`, 2026-11-22). This is a rule in the plan; no code scores
    missions yet (`experiment/score.py` scores the paper reproduction, not missions).

## Alternatives considered

- **v0 timer-driven, text-parsed ReAct with fire-and-forget commands.** Rejected: its
  observations reported dispatch, not outcome, and parse failures fell back to a default
  action (ADR-0002).
- **Non-blocking flight tools** (the 2026-11-03 skeleton: `takeoff`, `land` and
  `return_to_launch` returned "accepted"). Replaced by blocking waits in `72bca1f`.
- **Manual turning plus `get_scene_graph` per heading.** The `72bca1f` `params.yaml`
  comment says one look per step meant a 360° view "alone takes ~12 steps" at 12 s
  pacing on Gemini. Replaced by the `scan` tool.
- **`max_steps: 20`** (skeleton). Raised to 40 in `72bca1f` for that reason.
- **Trusting the agent's `success` flag.** The plan switched to scoring by final
  position after run 3 (reported success with the survivor placed 4.5 m off). Run 1 had
  shown the opposite error (ended 0.44 m above the survivor but reported failure).
- **Not evaluated:** an agent framework library instead of the in-house loop. The record
  does not discuss one.

## Consequences

### Positive

- The model reasons over what actually happened ("Holding at 5.0 m.", `final_position`,
  PX4 failsafe reasons in `last_event`), not over what was requested.
- Tool failures are visible to the model and in the trace, and the model can adapt.
- `scan` and the attached `scene` keep missions short. Run 3 needed 4 steps.
- Saved traces make every mission reviewable after the fact.

### Negative and risks

- A blocking tool holds the step for up to 180 s per wait, and `scan` makes one
  navigation wait per heading (6 at the default 60°). `hold` does not wait for an
  outcome.
- Battery gates pass when the battery level is unknown (`None`).
- The nudge limit counts every text-only reply in the mission, not consecutive ones.
- Pending tool calls after `finish_mission` in the same turn are dropped.
- The 2.5 s settle time is fixed and has not been tuned.
- The `success` flag is not reliable on its own (runs 1 and 3). Any score must use
  position.

### Follow-ups

- The ~10-mission series with success rate by final position vs (8, 4)
  (`docs/REBUILD_PLAN.md` "Next"). Not done yet.
- Merge MCP (Model Context Protocol) tools into the registry (Phase 4, ADR-0019). The
  MCP server is not wired into reasoning yet (README).
- Write an after-action summary to memory after each mission (Phase 5). Not
  implemented in `reasoning_node.py`.

## Verification

- Unit tests: `src/agentic_uav/test/test_agent_loop.py` (runs tools and finishes, tool
  errors become observations, missing arguments, step budget, LLM failure keeps the trace),
  `src/agentic_uav/test/test_flight_waits.py` (takeoff waits for `HOLDING` at altitude,
  ignores stale states, reports refused arming, failsafe and timeout; landing waits for
  disarm), `src/agentic_uav/test/test_scan.py`. These tests were not re-run while
  writing this ADR.
- SITL runs on the VM (`docs/REBUILD_PLAN.md`): run 1 flew to 0.44 m above the survivor;
  run 3 completed in 4 steps. Both outcomes were wrong in the `success` flag.
- Phase 3 acceptance (repeatable success over ~10 runs): not yet verified.

## History

- 2026-11-03 (`e345770`): `ToolRegistry`, `AgentLoop`, `finish_mission`, nudges,
  `max_steps: 20`; flight tools returned on acceptance.
- 2026-11-15 (`72bca1f`): `flight_waits.py`, `scan`, settled scene, `yaw_deg`, battery
  gates, trace files, LLM errors end the mission, `max_steps: 40`.
- 2026-11-16 (`53fd452`): `scan` keeps the `confirmed` flag; prompt says a target below
  the vehicle is out of view.
- 2026-11-22 (`62022d9`): score missions by final position vs the SDF.
