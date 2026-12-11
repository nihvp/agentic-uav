# ADR-0019: The integration layer is a real MCP server (`mcp` SDK, FastMCP, stdio) whose back-ends are mocks labelled `[MOCK]`

- **Status:** Proposed (partially implemented). The server and two mock tools exist (2026-11-03). Nothing starts the server, no MCP client exists, and the reasoning layer cannot call its tools. The Phase 4 acceptance check has not been run.
- **Date:** 2026-11-03
- **Related:** ADR-0002 (ground rule: no canned success; mocks must say so), ADR-0003 (integration is one of the five layers), ADR-0005 (the `agent` image installs the `mcp` package), ADR-0015 (LLM providers would receive MCP tools as ordinary tool specs), ADR-0017 (the planned MCP client would merge into the one `ToolRegistry`), ADR-0020 (seeded SOPs name an "MCP Emergency Dispatch service"), ADR-0022 (the paper's email alert is planned as an MCP alert tool)
- **Evidence:** `8786d3f` (v0 registry), `c67057b` (archived v0, adds the Gazebo `set_pose` call), `e345770`; `src/agentic_uav/agentic_uav/integration/mcp_server.py`, `src/agentic_uav/setup.py` (`mcp_server` entry point), `src/agentic_uav_bringup/launch/agent.launch.py`, `docker/agent-requirements.txt` (`mcp>=1.2`), `src/agentic_uav/agentic_uav/reasoning/reasoning_node.py` (`_register_tools`), `README.md` (layer table), `docs/REBUILD_PLAN.md` (Architecture, Phase 4), `docs/PAPER_REPRODUCTION.md` (differences table, Pipeline step 5, Status)

## Context

Terms: MCP (Model Context Protocol) is an open protocol through which an LLM (large
language model) application finds and calls external tools. An MCP server lists tools
with JSON schemas, and an MCP client calls them. "stdio" means the client starts the
server as a child process and talks to it over standard input/output. FastMCP is the
high-level server API in the official `mcp` Python SDK (software development kit). ROS
is the Robot Operating System. UTM is Unmanned aircraft Traffic Management.

The five-layer design (ADR-0003) has an integration layer for non-flight external
services: weather, airspace clearance, alert dispatch. v0 (branch `archive/v0`) had
two files for it. `mcp_server_registry.py` was a Python class, not the MCP protocol.
`mcp_node.py` put it behind two ROS services (`ListMCPTools`, `ExecuteMCPTool`) guarded
by hard-coded tokens. Its handlers returned invented data as if real: a dispatch ticket
`CAD-UAV-9942`, "Rescue Squad 4", UTM clearance "GRANTED", a Copernicus imagery status.
In the archived snapshot (`c67057b`, not yet in `8786d3f`), `emergency_alert_dispatch`
also ran `gz service ... set_pose` to move the survivor model in Gazebo.
`docs/REBUILD_PLAN.md` deletes it as "`mcp_server_registry.py` (canned responses)". It
also sets the rule that anything not implemented "never returns canned success".

## Decision

- The integration layer is a real MCP server built with the `mcp` SDK:
  `FastMCP("agentic-uav-integration")` in `integration/mcp_server.py`. `main()` calls
  `mcp.run()` with no transport argument. The REBUILD_PLAN names stdio as the
  transport: the architecture diagram labels the MCP client link "(stdio)", and Phase 4
  asks for "a real MCP server (stdio)". The server is registered as the console script
  `mcp_server` and can be run with `python3 -m agentic_uav.integration.mcp_server`.
- Back-ends may be mocks, but each one says so twice. The tool description starts with
  `[MOCK]`, and the result contains `"mock": true`. The two tools are:
  - `weather_advisory(x, y)`: "[MOCK] ... Not real weather data." It returns fixed
    wind 4.0 m/s, gust 7.0 m/s, visibility 10 km.
  - `emergency_alert_dispatch(severity, description, x, y)`: "[MOCK] ... Nothing is
    actually sent." It echoes the severity and location with `accepted: true`.
- The planned connection (REBUILD_PLAN Phase 4): the reasoning layer connects as an
  MCP client and merges the MCP tools into its `ToolRegistry`. The LLM then sees one
  list of tools.

Current state in the code, precisely:

| Part | State |
|------|-------|
| MCP server with 2 mock tools | Implemented (`e345770`) |
| Airspace-clearance tool (named in Phase 4) | Not implemented |
| Started by `agent.launch.py` or a compose service | No. The launch file starts only the camera bridge and the action, perception, reasoning and learning nodes; `compose.yaml` has no MCP service |
| MCP client in `reasoning_node` | Not implemented. `_register_tools` has no MCP tools |
| Unit test for the server | None in `src/agentic_uav/test/` |
| `README.md` | "MCP server with **mock** tools, not yet wired in (Phase 4)" |

## Alternatives considered

- **v0: an MCP-named tool registry behind ROS services, with canned results and a
  Gazebo teleport.** Deleted in `e345770`. The REBUILD_PLAN gives the reason as
  "canned responses". Likely reason (inferred): its Gazebo `set_pose` call also broke
  the ground rule; the plan names survivor teleporting only for the deleted
  `ros_to_gz_relay.py`. The `ExecuteMCPTool`/`ListMCPTools` services are not in
  `agentic_uav_interfaces` any more.
- **v0 extra tools (`utm_airspace_clearance`, `satellite_imagery_query`).** Not carried
  over. Airspace clearance is still listed in the Phase 4 plan. The record does not
  state why the satellite tool was dropped.
- Not evaluated: MCP transports other than stdio, and calling external services
  directly from `reasoning_node` without MCP. The record shows neither being
  considered.

## Consequences

### Positive

- The protocol is real. Once a client is connected, any MCP tool (including real
  back-ends later) can be added without changing the reasoning code (inferred from the
  Phase 4 plan; no client exists yet). The REBUILD_PLAN acceptance check uses the `mcp`
  inspector.
- Mock results cannot be mistaken for real data, by the LLM or in mission traces.
- The v0 side effect (moving the survivor in Gazebo) is gone.

### Negative and risks

- The layer does nothing in a mission today. The LLM cannot raise an alert or ask for
  weather.
- The seeded SOP document `SOP-SAR-001` (ADR-0020) tells the agent to "Dispatch
  critical emergency alert via MCP Emergency Dispatch service". No such tool is
  reachable, so following that advice is impossible.
- The weather mock returns the same values for any position. The alert mock always
  answers `accepted: true`. Even once connected, they cannot inform a decision in a
  meaningful way.

### Follow-ups

- Phase 4 (REBUILD_PLAN): add an MCP client to `reasoning_node`, merge its tools into
  `ToolRegistry`, and add airspace clearance. **Accept:** the `mcp` inspector lists the
  tools, and the agent calls one during a mission.
- Paper reproduction (`docs/PAPER_REPRODUCTION.md`): replace the paper's email alert
  with an "MCP alert tool to a local mail sink" ("real message, nowhere external").
  Pipeline step 5, "Respond", is marked "(next)", and "Response demo" is unchecked. The
  plan after the 2026-11-30 supervisor meeting includes an "executed land-and-deploy
  plus email alert".
- `docs/PAPER_RESULTS.md` next step 3: the response step end to end, including an alert
  message.

## Verification

Not yet verified. The record has no run of the MCP inspector against this server, no
mission that called an MCP tool, and no unit test for `mcp_server.py`. The code shows
only that the module defines the two tools and the entry point.
