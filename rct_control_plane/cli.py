#!/usr/bin/env python3
"""
RCT Control Plane CLI

Command-line interface for Control Plane operations.
Provides commands for intent compilation, graph building, policy evaluation,
state management, audit trails, and metrics access.

Usage:
    delentia compile "Refactor authentication module" --user-id user-123
    delentia build --dsl-file workflow.dsl --intent-id abc-123
    delentia evaluate --intent-id abc-123
    delentia status abc-123
    delentia list --limit 20
    delentia audit abc-123
    delentia metrics
    delentia reset --force

Output Formats:
    --output json   : JSON output
    --output table  : Table format (default)
    --output tree   : Tree view (for graphs)
"""

import os
import sys
import json
import time
import signal
import socket
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any, List, Callable, cast
from urllib.request import urlopen
from urllib.error import URLError
from enum import Enum

try:
    import click
except ImportError:
    print("Error: Click is required. Install with: pip install click", file=sys.stderr)
    sys.exit(1)

try:
    from rct_control_plane.rich_formatter import (
        get_console,
        render_intent_table,
        render_state_panel,
        render_audit_tree,
        render_metrics_panel,
        render_adapter_status,
        render_governance_violations,
        render_timeline,
        render_execution_log,
        render_replay_result,
        render_error,
        render_success,
        render_warning,
        print_splash,
        boot_sequence_animation,
        render_layout_dashboard,
        render_pipeline_flow,
        render_doctor_report,
    )
    from rct_control_plane._version import PACKAGE_VERSION, get_package_version
    _HAS_RICH = True
except ImportError:
    from rct_control_plane._version import PACKAGE_VERSION, get_package_version
    _HAS_RICH = False
    # Placeholders for monkeypatching compatibility
    get_console = None
    print_splash = None
    boot_sequence_animation = None
    render_layout_dashboard = None
    render_pipeline_flow = None
    render_doctor_report = None

from rct_control_plane.intent_compiler import IntentCompiler
from rct_control_plane.dsl_parser import DSLParser
from rct_control_plane.policy_language import PolicyEvaluator
from rct_control_plane.control_plane_state import ControlPlaneState, ControlPlanePhase
from rct_control_plane.observability import ControlPlaneObserver

# Preserve builtin list before it gets shadowed by the CLI 'list' command
_list = list


def _configure_encoding() -> None:
    """Configure stdout and stderr to use UTF-8 encoding.

    On Windows, the default encoding may be CP874 or similar which can cause
    UnicodeEncodeError when printing non-ASCII characters. This function
    safely reconfigures the streams to UTF-8, silently skipping streams
    that don't support the reconfigure() method.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except Exception:
            # Stream doesn't have reconfigure or is read-only (e.g., MagicMock, StringIO)
            pass



class OutputFormat(str, Enum):
    """Output format options."""
    JSON = "json"
    TABLE = "table"
    TREE = "tree"


class CLIContext:
    """
    CLI context holding shared components.
    
    This is created once and reused across commands.
    """
    
    def __init__(self):
        """Initialize CLI context with Control Plane components."""
        self.observer = ControlPlaneObserver()
        self.compiler = IntentCompiler(observer=self.observer)
        self.parser = DSLParser(observer=self.observer)
        self.evaluator = PolicyEvaluator(observer=self.observer)
        
        # In-memory storage (production would use database)
        self.states: Dict[str, ControlPlaneState] = {}
        self.intents: Dict[str, Dict[str, Any]] = {}
        self.graphs: Dict[str, Dict[str, Any]] = {}
    
    def save_state(self, state: ControlPlaneState) -> None:
        """Save state to storage."""
        self.states[state.state_id] = state
    
    def get_state(self, intent_id: str) -> Optional[ControlPlaneState]:
        """Get state by intent ID."""
        return self.states.get(intent_id)
    
    def save_intent(self, intent_id: str, intent_data: Dict[str, Any]) -> None:
        """Save intent to storage."""
        self.intents[intent_id] = intent_data
    
    def get_intent(self, intent_id: str) -> Optional[Dict[str, Any]]:
        """Get intent by ID."""
        return self.intents.get(intent_id)
    
    def save_graph(self, intent_id: str, graph_data: Dict[str, Any]) -> None:
        """Save graph to storage."""
        self.graphs[intent_id] = graph_data
    
    def get_graph(self, intent_id: str) -> Optional[Dict[str, Any]]:
        """Get graph by intent ID."""
        return self.graphs.get(intent_id)
    
    def reset_all(self) -> None:
        """Reset all state and metrics."""
        self.states.clear()
        self.intents.clear()
        self.graphs.clear()
        self.observer = ControlPlaneObserver()
        self.compiler.observer = self.observer
        self.parser.observer = self.observer
        self.evaluator.observer = self.observer


# Global CLI context
_cli_context: Optional[CLIContext] = None


def get_context() -> CLIContext:
    """Get or create CLI context."""
    global _cli_context
    if _cli_context is None:
        _cli_context = CLIContext()
    return _cli_context


# Output formatting functions

def print_json(data: Any, pretty: bool = True) -> None:
    """Print data as JSON."""
    if pretty:
        click.echo(json.dumps(data, indent=2, default=str))
    else:
        click.echo(json.dumps(data, default=str))


def print_table(headers: List[str], rows: List[List[str]]) -> None:
    """Print data as table."""
    if not rows:
        click.echo("No data to display")
        return
    
    # Calculate column widths
    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            col_widths[i] = max(col_widths[i], len(str(cell)))
    
    # Print header
    header_line = " | ".join(h.ljust(w) for h, w in zip(headers, col_widths, strict=True))
    click.echo(header_line)
    click.echo("-" * len(header_line))
    
    # Print rows
    for row in rows:
        # strict=False (not True like the header above): a data row's real
        # length isn't guaranteed to match col_widths the way the header
        # row is by construction - tolerating a short/long row here
        # preserves this table renderer's existing lenient behavior.
        row_line = " | ".join(str(cell).ljust(w) for cell, w in zip(row, col_widths, strict=False))
        click.echo(row_line)


def print_tree(node: Dict[str, Any], indent: int = 0) -> None:
    """Print data as tree."""
    prefix = "  " * indent
    
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, (dict, _list)):
                click.echo(f"{prefix}├─ {key}:")
                print_tree(value, indent + 1)
            else:
                click.echo(f"{prefix}├─ {key}: {value}")
    elif isinstance(node, _list):
        for i, item in enumerate(node):
            click.echo(f"{prefix}├─ [{i}]:")
            print_tree(item, indent + 1)
    else:
        click.echo(f"{prefix}└─ {node}")


def format_output(data: Any, format: OutputFormat) -> None:
    """Format and print output based on format type."""
    if format == OutputFormat.JSON:
        print_json(data)
    elif format == OutputFormat.TABLE and isinstance(data, dict):
        # Convert dict to table
        headers = ["Key", "Value"]
        rows = [[str(k), str(v)] for k, v in data.items()]
        print_table(headers, rows)
    elif format == OutputFormat.TREE:
        print_tree(data)
    else:
        # Fallback to JSON
        print_json(data)


# CLI Commands

# Round 101 (UX audit): `delentia --help` listed 63 commands in one alphabetical block, with round numbers in the descriptions and the oldest commands next to the ones a new person needs. The commands are now
# grouped by what a person is trying to do; nothing is renamed or removed (every command still works under its own name).
_HELP_SECTIONS = (
    ("Start here", ("setup", "launch", "serve", "desk", "demo", "agent", "chat", "approvals", "doctor")),
    ("Everyday", ("update", "model","memory", "profile", "skills", "cron", "task", "sessions", "checkpoints", "clarify", "law", "credentials", "context", "insights")),
    ("Safety and records", ("fdia", "pause", "resume", "limits", "audit-chain", "notary", "backup", "tokens", "pairing", "hooks", "sovereignty", "jury", "episodes", "state-log", "trace", "host-check", "host-metrics")),
    ("Connect and extend", ("mcp", "acp", "webhook", "inbound", "forge", "search-status", "jitna", "intent-contract")),
    ("Measure and research", ("experiments", "growth", "trajectories", "algorithms", "metrics")),
    ("Older commands (still work)", ("adapter", "audit", "build", "compile", "evaluate", "governance", "init", "list", "logs", "replay", "reset", "start", "status", "timeline", "workflow", "version")),
)


def _plain_help(command: click.Command) -> str:
    """The first sentence of a command's description, without the round number the developers tagged it with, never cut in the middle of a word."""
    import re as _re
    text = " ".join((command.help or command.short_help or "").split())
    text = _re.sub(r"\s*\((?:Round|Rounds) [^)]*\)", "", text)
    sentence = _re.split(r"(?<=\.)\s", text, maxsplit=1)[0]
    return sentence if len(sentence) <= 100 else sentence[:97].rsplit(" ", 1)[0].rstrip(",;:-") + "..."


class _SectionedGroup(click.Group):
    def format_commands(self, ctx: click.Context, formatter: click.HelpFormatter) -> None:
        shown = set()
        for title, names in _HELP_SECTIONS:
            rows = []
            for name in names:
                command = self.get_command(ctx, name)
                if command is None or command.hidden:
                    continue
                shown.add(name)
                rows.append((name, _plain_help(command)))
            if rows:
                with formatter.section(title):
                    formatter.write_dl(rows)
        rest = [(n, _plain_help(c)) for n in self.list_commands(ctx) if n not in shown for c in [self.get_command(ctx, n)] if c is not None and not c.hidden]
        if rest:
            with formatter.section("More"):
                formatter.write_dl(rest)


@click.group(cls=_SectionedGroup)
@click.version_option(version=PACKAGE_VERSION, prog_name="delentia")
def cli():
    """
    Delentia: a governed autonomous agent.

    New here?  `delentia setup` checks this machine and makes a first configuration,
    `delentia serve` starts the agent, `delentia desk` opens it in your browser.
    """
    # _configure_encoding() already existed, already had 3 passing unit tests
    # (TestConfigureEncoding in tests/test_cli_coverage_gaps.py), but was never
    # actually called from anywhere in the real program — found by running
    # `delentia compile` end-to-end on this machine (Windows, Thai-locale cp874
    # console codepage) and hitting `UnicodeEncodeError: 'charmap' codec can't
    # encode character '❌'` inside render_error(), which this function
    # exists specifically to prevent. Wiring it into the group callback (runs
    # before every subcommand, via both `delentia ...` and CliRunner-based tests)
    # makes the existing fix actually take effect instead of being dead code.
    _configure_encoding()
    try:                                       # keys the person chose to keep on this computer (secret_store); a name already set in the environment wins
        from rct_control_plane import secret_store
        secret_store.apply_to_environment()
    except Exception:                          # noqa: BLE001 - an unreadable store must never stop a command; the person is asked for the key again
        pass
    try:                                       # Round 120P DS6: the mail settings and sealed password saved in the Desk; a name set from outside wins
        from rct_control_plane import mail_settings
        mail_settings.apply_to_environment()
    except Exception:                          # noqa: BLE001 - unreadable settings must never stop a command
        pass


@cli.command()
@click.argument("natural_language")
@click.option("--user-id", default="cli-user", help="User ID")
@click.option("--user-tier", default="PRO", help="User tier (FREE/PRO/ENTERPRISE)")
@click.option("--organization-id", default=None, help="Organization ID")
@click.option("--output", "-o", type=click.Choice(["json", "table", "tree"]), default="json", help="Output format")
@click.option("--save", "-s", is_flag=True, help="Save intent to storage")
def compile(natural_language: str, user_id: str, user_tier: str, organization_id: Optional[str], output: str, save: bool):
    """
    Compile natural language intent.
    
    Example:
        delentia compile "Refactor authentication module" --user-id user-123
    """
    try:
        ctx = get_context()
        
        # Compile intent
        start_time = time.time()
        result = ctx.compiler.compile(
            natural_language=natural_language,
            user_id=user_id,
            user_tier=user_tier,
            organization_id=organization_id
        )
        compilation_time = (time.time() - start_time) * 1000
        
        # Extract intent data (CompilationResult is a dataclass, not dict)
        intent_obj = result.intent
        validation = result.validation

        # `compile()` legitimately returns intent=None when it cannot classify
        # the input into any known IntentType (e.g. it recognizes refactor/
        # build/deploy/etc. task language, not arbitrary free text) — that is
        # correct, honest behavior from the compiler itself. This command was
        # missing the corresponding check and crashed with an unhandled
        # `AttributeError: 'NoneType' object has no attribute 'id'` on any
        # such input instead of surfacing the real reason. Found by actually
        # running `delentia compile` against varied real intents, not by reading
        # the code or unit tests alone.
        if intent_obj is None:
            error_detail = "; ".join(result.errors) if result.errors else "Could not determine intent type"
            if _HAS_RICH:
                render_error(f"Compilation failed: {error_detail}")
            else:
                click.echo(click.style(f"Error: Compilation failed: {error_detail}", fg="red"), err=True)
            sys.exit(1)

        # Create state if save flag is set
        if save:
            intent_id_str = str(intent_obj.id)
            state = ControlPlaneState(
                state_id=intent_id_str,
                phase=ControlPlanePhase.INTENT_COMPILED
            )
            ctx.save_state(state)
            ctx.save_intent(intent_id_str, {
                "intent": intent_obj.to_dict(),
                "natural_language": natural_language,
                "user_id": user_id,
                "created_at": datetime.now(timezone.utc).isoformat()
            })
        
        # Format output
        output_data = {
            "intent_id": str(intent_obj.id),
            "intent_type": intent_obj.intent_type,
            "scope": str(intent_obj.scope),
            "priority": intent_obj.priority,
            "is_valid": validation.is_valid,
            "errors": validation.errors,
            "warnings": validation.warnings,
            "compilation_time_ms": f"{compilation_time:.2f}",
            "saved": save
        }
        
        if _HAS_RICH and output != "json":
            from rich.table import Table
            t = Table(title="Compiled Intent", border_style="cyan")
            for k in output_data:
                t.add_column(k, style="bold" if k == "intent_id" else None)
            t.add_row(*[str(v) for v in output_data.values()])
            get_console().print(t)
        else:
            format_output(output_data, OutputFormat(output))
        
        if not validation.is_valid:
            if _HAS_RICH:
                render_warning("Intent has validation errors")
            else:
                click.echo(click.style("\n⚠ Intent has validation errors", fg="yellow"), err=True)
            sys.exit(1)
        
    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.option("--dsl-text", help="DSL text directly")
@click.option("--dsl-file", type=click.Path(exists=True), help="Path to DSL file")
@click.option("--intent-id", required=True, help="Intent ID to associate with graph")
@click.option("--output", "-o", type=click.Choice(["json", "table", "tree"]), default="json", help="Output format")
@click.option("--save", "-s", is_flag=True, help="Save graph to storage")
def build(dsl_text: Optional[str], dsl_file: Optional[str], intent_id: str, output: str, save: bool):
    """
    Build execution graph from DSL.
    
    Example:
        delentia build --dsl-file workflow.dsl --intent-id abc-123 --save
    """
    try:
        ctx = get_context()
        
        # Get DSL input
        if dsl_file:
            dsl_input = Path(dsl_file).read_text()
        elif dsl_text:
            dsl_input = dsl_text
        else:
            click.echo(click.style("Error: Either --dsl-text or --dsl-file is required", fg="red"), err=True)
            sys.exit(1)
        
        # Parse DSL (returns ExecutionGraph directly)
        start_time = time.time()
        graph = ctx.parser.parse(dsl_input, intent_id)
        parse_time = (time.time() - start_time) * 1000
        
        # Update state if exists
        state = ctx.get_state(intent_id)
        if state and save:
            state.transition_to(ControlPlanePhase.GRAPH_BUILT)
            state.graph_snapshot = graph
            ctx.save_state(state)
        
        # Save graph
        if save:
            ctx.save_graph(intent_id, {
                "graph": graph.to_dict(),
                "dsl_text": dsl_input,
                "created_at": datetime.now(timezone.utc).isoformat()
            })
        
        # Format output
        output_data = {
            "graph_id": graph.graph_id,
            "intent_id": intent_id,
            "node_count": len(graph.nodes),
            "edge_count": len(graph.edges),
            "estimated_cost": float(graph.total_estimated_cost),
            "estimated_duration": graph.total_estimated_duration_seconds,
            "parse_time_ms": f"{parse_time:.2f}",
            "saved": save,
            "nodes": [
                {
                    "node_id": node.id,
                    "node_type": node.node_type.value if hasattr(node.node_type, 'value') else str(node.node_type),
                    "label": getattr(node, 'description', None)
                }
                for node in graph.nodes.values()
            ]
        }
        
        if _HAS_RICH and output != "json":
            from rich.table import Table
            t = Table(title="Execution Graph", border_style="cyan")
            for k in output_data:
                t.add_column(k)
            t.add_row(*[str(v) for v in output_data.values()])
            get_console().print(t)
        else:
            format_output(output_data, OutputFormat(output))
        
    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.option("--intent-id", required=True, help="Intent ID")
@click.option("--use-default-policies", is_flag=True, default=True, help="Use default policies")
@click.option("--output", "-o", type=click.Choice(["json", "table", "tree"]), default="json", help="Output format")
@click.option("--save", "-s", is_flag=True, help="Update state with evaluation result")
def evaluate(intent_id: str, use_default_policies: bool, output: str, save: bool):
    """
    Evaluate policies against intent and graph.
    
    Example:
        delentia evaluate --intent-id abc-123 --save
    """
    try:
        ctx = get_context()
        
        # Get intent and graph
        intent_data = ctx.get_intent(intent_id)
        graph_data = ctx.get_graph(intent_id)
        
        if not intent_data:
            click.echo(click.style(f"Error: Intent {intent_id} not found", fg="red"), err=True)
            sys.exit(1)
        
        # Reconstruct objects
        from rct_control_plane.intent_schema import IntentObject
        intent_obj = IntentObject(**intent_data["intent"])
        
        graph_obj = None
        if graph_data:
            if "dsl_text" in graph_data:
                # Re-parse DSL to reconstruct ExecutionGraph
                graph_obj = ctx.parser.parse(graph_data["dsl_text"], intent_id)
            # Otherwise evaluate without graph (policy check on intent only)
        
        # Load default policies if requested
        if use_default_policies:
            from rct_control_plane.default_policies import get_default_policies
            ctx.evaluator.clear_rules()
            for policy in get_default_policies():
                ctx.evaluator.add_rule(policy)
        
        # Evaluate policies
        start_time = time.time()
        decision = ctx.evaluator.evaluate_intent(
            intent=intent_obj,
            graph=graph_obj
        )
        eval_time = (time.time() - start_time) * 1000
        
        # Update state
        state = ctx.get_state(intent_id)
        if state and save:
            state.transition_to(ControlPlanePhase.POLICY_CHECKED)
            state.requires_approval = decision.requires_approval
            ctx.save_state(state)
        
        # Format output
        output_data = {
            "intent_id": intent_id,
            "decision": decision.decision.value if hasattr(decision.decision, 'value') else str(decision.decision),
            "decision_reason": decision.decision_reason,
            "is_approved": decision.is_approved(),
            "requires_approval": decision.requires_approval,
            "violations": decision.violations,
            "warnings": decision.warnings,
            "triggered_rules_count": len(decision.triggered_rules),
            "evaluation_time_ms": f"{eval_time:.2f}",
            "saved": save
        }
        
        format_output(output_data, OutputFormat(output))
        
        if not decision.is_approved():
            if _HAS_RICH:
                render_warning(f"Policy evaluation: {decision.decision}")
            else:
                click.echo(click.style(f"\n⚠ Policy evaluation: {decision.decision}", fg="yellow"), err=True)
            sys.exit(1)
        
    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.argument("intent_id", required=False, default=None)
@click.option("--output", "-o", type=click.Choice(["json", "table", "tree"]), default="table", help="Output format")
@click.option("--live", "live_status", is_flag=True, default=False, help="Render live status dashboard.")
@click.option("--interval", default=1.0, show_default=True, type=float, help="Refresh interval in seconds.")
@click.option("--refresh-count", default=0, show_default=True, type=int, help="Max refresh cycles (0 for infinite).")
@click.option("--host", default="127.0.0.1", show_default=True, help="Bind host for API checks.")
@click.option("--port", "-p", default=8000, show_default=True, type=int, help="Bind port for API checks.")
def status(
    intent_id: Optional[str],
    output: str,
    live_status: bool,
    interval: float,
    refresh_count: int,
    host: str,
    port: int,
):
    """
    Get current state of an intent, or show system overview when called without arguments.

    Example:
        delentia status abc-123
        delentia status
    """
    try:
        ctx = get_context()

        # No intent_id → show system overview
        if intent_id is None:
            recent_ids = _list(ctx.intents.keys())[-3:]
            overview = {
                "status": "healthy",
                "version": PACKAGE_VERSION,
                "recent_intents": len(ctx.intents),
                "states_tracked": len(ctx.states),
                "intents_sample": recent_ids,
            }
            if live_status:
                if not _HAS_RICH:
                    click.echo("Live dashboard requires Rich support.", err=True)
                    sys.exit(1)
                if output == "json":
                    click.echo("--live is only supported with table output.", err=True)
                    sys.exit(1)

                from rich.live import Live
                live_cycles = refresh_count if refresh_count > 0 else None
                try:
                    with Live(
                        console=get_console(),
                        refresh_per_second=max(1, int(1 / interval)) if interval > 0 else 4,
                    ) as live:
                        rendered_cycles = 0
                        while True:
                            runtime_state = _build_runtime_dashboard_state(host, port)
                            live.update(
                                render_layout_dashboard(
                                    services=runtime_state["services"],
                                    endpoint=runtime_state["endpoint"],
                                    version=str(runtime_state["version"]),
                                    overall_status=str(runtime_state["overall_status"]),
                                    source=str(runtime_state["source"]),
                                    uptime_seconds=cast(Optional[float], runtime_state["uptime_seconds"]),
                                    environment=cast(Optional[str], runtime_state["environment"]),
                                )
                            )
                            rendered_cycles += 1
                            if live_cycles is not None and rendered_cycles >= live_cycles:
                                break
                            time.sleep(max(interval, 0.05))
                except KeyboardInterrupt:
                    if _HAS_RICH:
                        render_warning("Live dashboard stopped by Ctrl-C")
                    else:
                        click.echo("Live dashboard stopped by Ctrl-C", err=True)
                    raise SystemExit(130) from None
                _print_next_steps(
                    [
                        "Run [bold cyan]delentia doctor[/] for dependency and port diagnostics",
                        f"Run [bold cyan]delentia start --host {host} --port {port}[/] to bring the API online",
                    ]
                )
                return

            if output == "json":
                print_json(overview)
            elif _HAS_RICH:
                render_state_panel(overview)
            else:
                click.echo(f"Status: {overview['status']}")
                click.echo(f"Version: {overview['version']}")
                click.echo(f"Recent intents: {overview['recent_intents']}")
            return

        state = ctx.get_state(intent_id)
        if not state:
            click.echo(click.style(f"Error: State for intent {intent_id} not found", fg="red"), err=True)
            sys.exit(1)

        # Format output
        output_data = {
            "state_id": state.state_id,
            "phase": state.phase.value,
            "version": state.version,
            "is_terminal": state.is_terminal(),
            "is_completed": state.is_completed(),
            "is_failed": state.is_failed(),
            "created_at": state.started_at.isoformat(),
            "updated_at": state.updated_at.isoformat(),
            "cost_incurred": float(state.actual_cost_usd),
            "cost_projected": float(state.estimated_cost_usd),
            "transitions_count": len(state.transitions),
            "requires_approval": getattr(state, 'requires_approval', False)
        }

        if _HAS_RICH and output != "json":
            render_state_panel(output_data)
        else:
            format_output(output_data, OutputFormat(output))

    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.option("--limit", default=10, type=int, help="Maximum number of intents to list")
@click.option("--offset", default=0, type=int, help="Offset for pagination")
@click.option("--output", "-o", type=click.Choice(["json", "table", "tree"]), default="table", help="Output format")
def list(limit: int, offset: int, output: str):
    """
    List all intents.
    
    Example:
        delentia list --limit 20
    """
    try:
        ctx = get_context()
        
        # Get all intents (avoid shadowing builtins.list)
        all_intents = [*ctx.intents.items()]
        
        # Apply pagination
        paginated = all_intents[offset:offset + limit]
        
        # Format output
        if output == "table" and _HAS_RICH:
            intents_for_render = []
            for intent_id, intent_data in paginated:
                state = ctx.get_state(intent_id)
                phase = state.phase.value if state else "UNKNOWN"
                intents_for_render.append({
                    "intent_id": intent_id,
                    "intent_type": intent_data["intent"]["intent_type"],
                    "scope": intent_data["intent"].get("scope", "N/A"),
                    "priority": intent_data["intent"]["priority"],
                    "is_valid": True,
                    "created_at": intent_data["created_at"][:19],
                })
            render_intent_table(intents_for_render)
            click.echo(f"\nTotal: {len(all_intents)} intents (showing {offset + 1}-{offset + len(paginated)})")
        elif output == "table":
            headers = ["Intent ID", "Type", "Priority", "Phase", "Created At"]
            rows = []
            for intent_id, intent_data in paginated:
                state = ctx.get_state(intent_id)
                phase = state.phase.value if state else "UNKNOWN"
                rows.append([
                    intent_id[:12] + "...",
                    intent_data["intent"]["intent_type"],
                    intent_data["intent"]["priority"],
                    phase,
                    intent_data["created_at"][:19]
                ])
            print_table(headers, rows)
            click.echo(f"\nTotal: {len(all_intents)} intents (showing {offset + 1}-{offset + len(paginated)})")
        else:
            output_data = {
                "intents": [
                    {
                        "intent_id": intent_id,
                        "intent_type": intent_data["intent"]["intent_type"],
                        "priority": intent_data["intent"]["priority"],
                        "phase": ctx.get_state(intent_id).phase.value if ctx.get_state(intent_id) else "UNKNOWN",
                        "created_at": intent_data["created_at"]
                    }
                    for intent_id, intent_data in paginated
                ],
                "total": len(all_intents),
                "offset": offset,
                "limit": limit
            }
            format_output(output_data, OutputFormat(output))
        
    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.argument("intent_id")
@click.option("--output", "-o", type=click.Choice(["json", "table", "tree"]), default="table", help="Output format")
def audit(intent_id: str, output: str):
    """
    Get audit trail for an intent.
    
    Example:
        delentia audit abc-123
    """
    try:
        ctx = get_context()
        
        # Get events from observer
        events = ctx.observer.get_intent_timeline(intent_id)
        
        if not events:
            click.echo(click.style(f"No audit trail found for intent {intent_id}", fg="yellow"), err=True)
            sys.exit(0)
        
        # Verify integrity
        is_valid = ctx.observer.verify_audit_integrity()
        
        # Format output
        if _HAS_RICH and output != "json":
            audit_data = {
                "intent_id": intent_id,
                "events": [
                    {
                        "event_id": event.event_id,
                        "event_type": event.event_type.value,
                        "timestamp": event.timestamp.isoformat(),
                        "data": event.data
                    }
                    for event in events
                ],
                "event_count": len(events),
                "integrity_verified": is_valid
            }
            render_audit_tree(audit_data)
        elif output == "table":
            headers = ["Timestamp", "Event Type", "Phase", "Status"]
            rows = [
                [
                    event.timestamp.isoformat()[:19],
                    event.event_type.value,
                    event.data.get("phase", "N/A"),
                    "✓" if event.data.get("success", True) else "✗"
                ]
                for event in events
            ]
            print_table(headers, rows)
            click.echo(f"\nTotal events: {len(events)}")
            click.echo(f"Chain integrity: {'✓ Valid' if is_valid else '✗ Invalid'}")
        else:
            output_data = {
                "intent_id": intent_id,
                "events": [
                    {
                        "event_id": event.event_id,
                        "event_type": event.event_type.value,
                        "timestamp": event.timestamp.isoformat(),
                        "data": event.data
                    }
                    for event in events
                ],
                "event_count": len(events),
                "integrity_verified": is_valid
            }
            format_output(output_data, OutputFormat(output))
        
    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.option("--output", "-o", type=click.Choice(["json", "table", "tree"]), default="json", help="Output format")
def metrics(output: str):
    """
    Get metrics summary.
    
    Example:
        delentia metrics
    """
    try:
        ctx = get_context()
        
        # Get all metrics
        metrics_data = ctx.observer.get_metrics_summary()
        
        # Format output
        if _HAS_RICH and output != "json":
            render_metrics_panel(metrics_data)
        elif output == "table":
            headers = ["Metric", "Value"]
            rows = []
            for category, values in metrics_data.items():
                rows.append([f"=== {category.upper()} ===", ""])
                if isinstance(values, dict):
                    for key, val in values.items():
                        rows.append([f"  {key}", str(val)])
                else:
                    rows.append([category, str(values)])
            print_table(headers, rows)
        else:
            format_output(metrics_data, OutputFormat(output))
        
    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.option("--force", "-f", is_flag=True, help="Force reset without confirmation")
def reset(force: bool):
    """
    Reset all state and metrics.
    
    WARNING: This will delete all intents, graphs, states, and metrics.
    
    Example:
        delentia reset --force
    """
    try:
        if not force:
            click.confirm("Are you sure you want to reset ALL state? This cannot be undone.", abort=True)
        
        ctx = get_context()
        
        # Count items before reset
        intent_count = len(ctx.intents)
        state_count = len(ctx.states)
        graph_count = len(ctx.graphs)
        
        # Reset
        ctx.reset_all()
        
        if _HAS_RICH:
            render_success(
                f"Reset complete: {intent_count} intents, {state_count} states, "
                f"{graph_count} graphs deleted. All metrics reset."
            )
        else:
            click.echo(click.style("✓ Reset complete", fg="green"))
            click.echo(f"  - Deleted {intent_count} intents")
            click.echo(f"  - Deleted {state_count} states")
            click.echo(f"  - Deleted {graph_count} graphs")
            click.echo("  - Reset all metrics")
        
    except click.Abort:
        click.echo("Reset cancelled")
        sys.exit(0)
    except Exception as e:
        click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


# ─── New CLI Commands (TUI-CLI Phase 4) ──────────────────────────────


@cli.group()
def adapter():
    """
    OS Adapter management commands.
    
    Examples:
        delentia adapter status
        delentia adapter list
    """
    pass


@adapter.command("status")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table", help="Output format")
def adapter_status(output: str):
    """Show health status of all registered OS Adapters."""
    try:
        from core.adapters import ADAPTER_REGISTRY
        
        adapters_info = []
        for name, adapter_cls in ADAPTER_REGISTRY.items():
            try:
                instance = adapter_cls.__new__(adapter_cls)
                caps = instance.capabilities() if hasattr(instance, 'capabilities') else None
                adapters_info.append({
                    "name": name,
                    "version": getattr(caps, 'adapter_version', 'unknown') if caps else 'unknown',
                    "security_level": getattr(caps, 'security_level', 'unknown') if caps else 'unknown',
                    "healthy": True,
                    "supported_actions": getattr(caps, 'supported_actions', []) if caps else [],
                    "avg_latency_ms": getattr(caps, 'avg_latency_ms', 0.0) if caps else 0.0,
                })
            except Exception:
                adapters_info.append({
                    "name": name,
                    "version": "unknown",
                    "security_level": "unknown",
                    "healthy": False,
                    "supported_actions": [],
                    "avg_latency_ms": 0.0,
                })
        
        if output == "json":
            print_json({"adapters": adapters_info, "total": len(adapters_info)})
        elif _HAS_RICH:
            render_adapter_status(adapters_info)
        else:
            headers = ["Adapter", "Version", "Security", "Healthy"]
            rows = [[a["name"], a["version"], a["security_level"], "Yes" if a["healthy"] else "No"] for a in adapters_info]
            print_table(headers, rows)
    except ImportError:
        msg = "Adapter registry not available. Ensure core.adapters is installed."
        if _HAS_RICH:
            render_warning(msg)
        else:
            click.echo(click.style(msg, fg="yellow"), err=True)
    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@adapter.command("list")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table", help="Output format")
def adapter_list(output: str):
    """List all registered adapters and their capabilities."""
    try:
        from core.adapters import ADAPTER_REGISTRY
        
        if output == "json":
            data = {"adapters": [{"name": n, "class": c.__name__} for n, c in ADAPTER_REGISTRY.items()]}
            print_json(data)
        elif _HAS_RICH:
            from rich.table import Table as RichTable
            t = RichTable(title="Registered Adapters", border_style="cyan")
            t.add_column("Name", style="bold cyan")
            t.add_column("Class")
            t.add_column("Module")
            for name, cls in ADAPTER_REGISTRY.items():
                t.add_row(name, cls.__name__, cls.__module__)
            get_console().print(t)
        else:
            headers = ["Name", "Class"]
            rows = [[n, c.__name__] for n, c in ADAPTER_REGISTRY.items()]
            print_table(headers, rows)
    except ImportError:
        msg = "Adapter registry not available."
        if _HAS_RICH:
            render_warning(msg)
        else:
            click.echo(click.style(msg, fg="yellow"), err=True)
    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.option("--last", "-n", default=10, type=int, help="Number of recent violations to show")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table", help="Output format")
def governance(last: int, output: str):
    """
    Show governance violations from the codex security layer.
    
    Example:
        delentia governance --last 20
    """
    try:
        from core.adapters.base_os_adapter import THE_9_CODEX_FORBIDDEN_PATTERNS
        
        # Collect violations from observer events
        ctx = get_context()
        violations = []
        
        for _event_id, event in list(ctx.observer._events.items())[-last * 5:]:
            data = event.data if hasattr(event, 'data') else {}
            if data.get("violation") or data.get("blocked"):
                violations.append({
                    "timestamp": event.timestamp.isoformat()[:19] if hasattr(event, 'timestamp') else "N/A",
                    "rule": data.get("rule", data.get("pattern", "unknown")),
                    "severity": data.get("severity", "HIGH"),
                    "description": data.get("message", data.get("reason", "Codex violation detected")),
                    "intent_id": data.get("intent_id", "N/A"),
                })
        
        # Also add simulated codex info if no real violations found
        if not violations:
            violations = []  # Empty — no violations is good
        
        violations = violations[-last:]
        
        if output == "json":
            print_json({
                "violations": violations,
                "total": len(violations),
                "codex_patterns_active": len(THE_9_CODEX_FORBIDDEN_PATTERNS),
            })
        elif _HAS_RICH:
            render_governance_violations(violations)
        else:
            if not violations:
                click.echo("No governance violations found.")
            else:
                headers = ["Time", "Rule", "Severity", "Description"]
                rows = [[v["timestamp"], v["rule"], v["severity"], v["description"][:50]] for v in violations]
                print_table(headers, rows)
    except ImportError:
        msg = "Governance module not available. Ensure core.adapters is installed."
        if _HAS_RICH:
            render_warning(msg)
        else:
            click.echo(click.style(msg, fg="yellow"), err=True)
    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.option("--agent", "-a", required=True, help="Agent ID to view timeline for")
@click.option("--from-tick", default=0, type=int, help="Start from tick number")
@click.option("--limit", "-n", default=20, type=int, help="Max deltas to show")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table", help="Output format")
def timeline(agent: str, from_tick: int, limit: int, output: str):
    """
    View agent memory delta timeline.
    
    Shows the temporal sequence of actions, outcomes, and resource
    changes for a given agent.
    
    Example:
        delentia timeline --agent agent-001 --from-tick 10 --limit 50
    """
    try:
        from core.kernel.memory_delta import MemoryDeltaEngine
        
        engine = MemoryDeltaEngine()
        
        # Query deltas for this agent
        all_deltas = engine.query_deltas(agent_id=agent)
        
        # Filter by tick range and limit
        filtered = [d for d in all_deltas if d.get("tick", 0) >= from_tick][:limit]
        
        if output == "json":
            print_json({"agent_id": agent, "deltas": filtered, "total": len(filtered)})
        elif _HAS_RICH:
            render_timeline(agent, filtered)
        else:
            if not filtered:
                click.echo(f"No deltas found for agent {agent}")
            else:
                headers = ["Tick", "Intent", "Action", "Outcome"]
                rows = [
                    [str(d.get("tick", "?")), d.get("intent_id", "N/A")[:12],
                     d.get("action", "N/A"), d.get("outcome", "N/A")]
                    for d in filtered
                ]
                print_table(headers, rows)
    except ImportError:
        msg = "MemoryDeltaEngine not available. Ensure core.kernel is installed."
        if _HAS_RICH:
            render_warning(msg)
        else:
            click.echo(click.style(msg, fg="yellow"), err=True)
    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


@cli.command()
@click.option("--hash", "-h", "packet_hash", required=True, help="SHA-256 hash of JITNAPacket to replay")
@click.option("--verify/--no-verify", default=True, help="Verify deterministic replay match")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table", help="Output format")
def replay(packet_hash: str, verify: bool, output: str):
    """
    Deterministic replay of a JITNA packet execution.
    
    Replays a recorded execution and verifies deterministic
    consistency with the original run.
    
    Example:
        delentia replay --hash abc123def456 --verify
    """
    try:
        from core.adapters.determinism_controller import DeterminismController
        
        controller = DeterminismController()
        
        # Attempt to look up and replay
        result = controller.replay(packet_hash=packet_hash)
        
        if result is None:
            msg = f"No recorded execution found for hash {packet_hash[:16]}..."
            if _HAS_RICH:
                render_warning(msg)
            else:
                click.echo(click.style(msg, fg="yellow"), err=True)
            sys.exit(1)
        
        original = result.get("original", {})
        replayed = result.get("replayed", {})
        match = result.get("match", False)
        
        if output == "json":
            print_json(result)
        elif _HAS_RICH:
            render_replay_result(original, replayed, match)
        else:
            click.echo(f"Replay result: {'MATCH' if match else 'MISMATCH'}")
            click.echo(f"Original hash: {original.get('hash', 'N/A')}")
            click.echo(f"Replayed hash: {replayed.get('hash', 'N/A')}")
    except ImportError:
        msg = "DeterminismController not available. Ensure core.adapters is installed."
        if _HAS_RICH:
            render_warning(msg)
        else:
            click.echo(click.style(msg, fg="yellow"), err=True)
    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)


def _package_version(distribution: str) -> Optional[str]:
    """Return an installed distribution version when available."""
    if distribution == "rct-platform":
        return get_package_version()
    try:
        import importlib.metadata as importlib_metadata

        return importlib_metadata.version(distribution)
    except importlib_metadata.PackageNotFoundError:
        return None


def _run_doctor_checks(*, development: bool = False) -> List[Dict[str, Any]]:
    """Check an installed CLI; source files/extra services are opt-in."""
    checks: List[Dict[str, Any]] = []

    checks.append(
        {
            "category": "environment",
            "name": "Python",
            "ok": sys.version_info >= (3, 10),
            "detail": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "hint": "Use Python 3.10 or newer.",
        }
    )

    for package_name, distribution in [
        ("click", "click"),
        ("rich", "rich"),
        ("fastapi", "fastapi"),
        ("uvicorn", "uvicorn"),
        ("pydantic", "pydantic"),
    ]:
        version = _package_version(distribution)
        checks.append(
            {
                "category": "environment",
                "name": package_name,
                "ok": version is not None,
                "detail": version or "not installed",
                "hint": f"Install with: pip install {distribution}",
            }
        )

    if not development:
        # A wheel install works from any directory and does not require the
        # repository or five development services to be running.
        return checks

    for file_name, hint in [
        (".env", "Run delentia init to generate the environment file."),
        (".env.example", "Commit or regenerate the template with delentia init --force."),
        ("pyproject.toml", "Run from the project root or restore pyproject.toml."),
    ]:
        path = Path(file_name)
        is_readable = path.exists() and path.is_file()
        checks.append(
            {
                "category": "project",
                "name": file_name,
                "ok": is_readable,
                "detail": "readable" if is_readable else "missing",
                "hint": hint,
            }
        )

    for port in range(8000, 8005):
        started = time.perf_counter()
        is_online = False
        latency_ms: Optional[float] = None
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                is_online = True
                latency_ms = (time.perf_counter() - started) * 1000
        except OSError:
            is_online = False

        detail = f"online ({latency_ms:.1f}ms)" if latency_ms is not None else "offline"
        checks.append(
            {
                "category": "connectivity",
                "name": f"127.0.0.1:{port}",
                "ok": is_online,
                "detail": detail,
                "hint": f"Run delentia start --port {port} if this service should be available.",
            }
        )

    return checks


def _collect_log_entries(ctx, adapter: Optional[str], tail: int) -> List[Dict[str, Any]]:
    log_entries = []
    events_list = list(ctx.observer._events.values()) if hasattr(ctx.observer, '_events') else []
    for event in events_list:
        data = event.data if hasattr(event, 'data') else {}
        adapter_name = data.get("adapter", data.get("adapter_name"))
        if adapter and adapter_name and adapter.lower() != adapter_name.lower():
            continue
        if adapter_name or data.get("action"):
            log_entries.append({
                "packet_id": data.get("packet_id", data.get("intent_id", "N/A"))[:16],
                "action": data.get("action", event.event_type.value if hasattr(event, 'event_type') else "N/A"),
                "status": data.get("status", "ok"),
                "sha256": data.get("sha256", data.get("hash", ""))[:16],
                "latency_ms": data.get("latency_ms", "N/A"),
                "timestamp": event.timestamp.isoformat()[:19] if hasattr(event, 'timestamp') else "N/A",
            })
    return log_entries[-tail:]


@cli.command(name="init")
@click.option("--force", is_flag=True, help="Overwrite existing .env file")
def init(force: bool):
    """Initialize environment — create .env from .env.example template.

    Example:
        delentia init
        delentia init --force   # Overwrite existing .env
    """
    env_path = Path(".env")
    example_path = Path(".env.example")

    # Search for .env.example relative to package root if not found locally
    if not example_path.exists():
        try:
            import rct_control_plane as _rcp

            pkg_root = Path(_rcp.__file__).parent.parent
            example_path = pkg_root / ".env.example"
        except Exception:
            pass

    if env_path.exists() and not force:
        if _HAS_RICH:
            render_warning(".env already exists. Use --force to overwrite.")
        else:
            click.echo(
                click.style(
                    "Warning: .env already exists. Use --force to overwrite.",
                    fg="yellow",
                )
            )
        return

    if not example_path.exists():
        # Built-in fallback template when example is missing
        env_content = (
            "# Built-in fallback template\n"
            "RCT_CORE_BRAIN_KEY=<your-openrouter-key>\n"
            "GOOGLE_API_KEY=<your-gemini-key>\n"
            "RCTDB_URL=postgresql://localhost:5432/rctdb_dev\n"
        )
        env_path.write_text(env_content, encoding="utf-8")
        click.echo("Created .env file using built-in fallback template")
        return

    import shutil

    shutil.copy(str(example_path), str(env_path))

    if _HAS_RICH:
        console = get_console()
        render_success(".env created from .env.example template")
        console.print()
        console.print("  [bold]Next steps:[/]")
        console.print(
            "  [dim]1.[/]  Open [bold cyan].env[/] and fill in your API keys:"
        )
        console.print("       [dim]RCT_CORE_BRAIN_KEY=<openrouter-key>[/]")
        console.print("       [dim]GOOGLE_API_KEY=<google-gemini-key>  (optional)[/]")
        console.print("       [dim]RCTDB_URL=postgresql://localhost:5432/rctdb_dev[/]")
        console.print()
        console.print(
            "  [dim]2.[/]  Run [bold cyan]delentia doctor[/] to verify the environment"
        )
        console.print("  [dim]3.[/]  Run [bold cyan]delentia start[/] to launch the system")
        console.print()
    else:
        click.echo(
            ".env created. Fill in your API keys, then run: delentia doctor, then delentia start"
        )


@cli.command(name="doctor")
@click.option(
    "--output",
    "output",
    type=click.Choice(["json", "table"]),
    default="table",
    help="Output format",
)
@click.option("--development", is_flag=True, help="Also check source-checkout files and development ports 8000-8004.")
def doctor_cmd(output: str, development: bool):
    """Check this installation without requiring a source checkout or server.

    Does not call a model or validate provider billing/capability. Use
    --development for the additional repository/service checks.
    """
    checks = _run_doctor_checks(development=development)
    issues = sum(1 for check in checks if not check["ok"])
    summary = {
        "issues": issues,
        "ok": issues == 0,
        "scope": "development" if development else "local_installation",
        "not_checked": ["model reachability or capability", "provider billing", "shared-host readiness"],
        "checks": checks,
    }

    if output == "json":
        print_json(summary)
        if issues:
            raise click.exceptions.Exit(1)
        return

    click.echo("Scope: development environment" if development else
               "Scope: local installation. Model connectivity, capability and billing are not checked.")
    if _HAS_RICH:
        render_doctor_report(checks, issues)
    else:
        print_table(
            ["Category", "Check", "Status", "Detail", "Hint"],
            [
                [
                    str(check["category"]),
                    str(check["name"]),
                    "OK" if check["ok"] else "FAIL",
                    str(check["detail"]),
                    str(check["hint"] if not check["ok"] else "—"),
                ]
                for check in checks
            ],
        )
        click.echo(
            f"Doctor summary: {'healthy' if issues == 0 else f'{issues} issue(s) found'}"
        )

    next_steps: List[str] = []
    if any(check["name"] == ".env" and not check["ok"] for check in checks):
        next_steps.append(
            "Run [bold cyan]delentia init[/] to create .env"
            if _HAS_RICH
            else "Run delentia init to create .env"
        )
    if any(check["category"] == "connectivity" and not check["ok"] for check in checks):
        next_steps.append(
            "Run [bold cyan]delentia start[/] to bring the local API online"
            if _HAS_RICH
            else "Run delentia start to bring the local API online"
        )
    if not next_steps:
        next_steps.append("Try `delentia demo init`, then `delentia demo run compare --scripted` without a model or API key.")
        next_steps.append("Use `delentia setup` to choose your own model when ready.")
    _print_next_steps(next_steps)
    if issues:
        raise click.exceptions.Exit(1)


@cli.command()
@click.option("--adapter", "-a", default=None, help="Filter logs by adapter name")
@click.option("--tail", "-n", default=25, type=int, help="Number of recent log entries")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table", help="Output format")
@click.option("--follow", "-f", "follow_logs", is_flag=True, default=False, help="Follow log stream in real time.")
@click.option("--interval", default=1.0, show_default=True, type=float, help="Refresh interval in seconds.")
@click.option("--refresh-count", default=0, show_default=True, type=int, help="Max refresh cycles (0 for infinite).")
def logs(
    adapter: Optional[str],
    tail: int,
    output: str,
    follow_logs: bool,
    interval: float,
    refresh_count: int,
):
    """
    View adapter execution logs.

    Example:
        delentia logs --adapter openclaw --tail 50
    """
    try:
        ctx = get_context()

        if follow_logs:
            if output == "json":
                click.echo("Follow mode is only supported with table output.", err=True)
                sys.exit(1)

            if not _HAS_RICH:
                click.echo("Follow mode requires Rich support.", err=True)
                sys.exit(1)

            from rich.live import Live
            live_cycles = refresh_count if refresh_count > 0 else None
            rendered_cycles = 0
            try:
                with Live(console=get_console(), refresh_per_second=max(1, int(1 / interval)) if interval > 0 else 4) as live:
                    while True:
                        current_logs = _collect_log_entries(ctx, adapter, tail)
                        live.update(render_execution_log(current_logs))
                        rendered_cycles += 1
                        if live_cycles is not None and rendered_cycles >= live_cycles:
                            break
                        time.sleep(max(interval, 0.05))
            except KeyboardInterrupt:
                pass
            return

        log_entries = _collect_log_entries(ctx, adapter, tail)

        if output == "json":
            print_json({"logs": log_entries, "total": len(log_entries), "filter_adapter": adapter})
        elif _HAS_RICH:
            render_execution_log(log_entries)
        else:
            if not log_entries:
                click.echo("No log entries found.")
            else:
                headers = ["Packet", "Action", "Status", "Latency", "Time"]
                rows = [
                    [entry["packet_id"], entry["action"], entry["status"],
                     str(entry["latency_ms"]), entry["timestamp"]]
                    for entry in log_entries
                ]
                print_table(headers, rows)
    except Exception as e:
        if _HAS_RICH:
            render_error(str(e))
        else:
            click.echo(click.style(f"Error: {str(e)}", fg="red"), err=True)
        sys.exit(1)



# ─── version command ──────────────────────────────────────────────────────────


@cli.command("version")
@click.option(
    "--output", "-o",
    type=click.Choice(["table", "json"]),
    default="table",
    help="Output format.",
)
def version_command(output: str) -> None:
    """Show Delentia OS version information."""
    import importlib.metadata as _meta

    try:
        pkg_ver = _meta.version("delentia-os")
    except _meta.PackageNotFoundError:
        from rct_control_plane._version import PACKAGE_VERSION
        pkg_ver = PACKAGE_VERSION

    try:
        python_ver = sys.version.split()[0]
    except Exception:
        python_ver = "unknown"

    data = {
        "version": pkg_ver,
        "package": "delentia-os",
        "name": "delentia-os",
        "description": "Governed, self-hosted AI agent runtime",
        "python": python_ver,
        "license": "Apache-2.0",
        "homepage": "https://delentia.com",
        "repository": "https://github.com/delentia-labs/delentia-os",
    }

    if output == "json":
        print_json(data)
    elif _HAS_RICH:
        from rich.table import Table
        table = Table(title="Delentia OS — Version Info")
        table.add_column("Field", style="cyan")
        table.add_column("Value", style="white")
        for k, v in data.items():
            table.add_row(k, v)
        get_console().print(table)
    else:
        click.echo(f"delentia-os  v{data['version']}")
        click.echo(f"Python        {data['python']}")
        click.echo(f"License       {data['license']}")
        click.echo(f"Homepage      {data['homepage']}")


# ─── serve command ────────────────────────────────────────────────────────────


@cli.group("mode")
def mode_group() -> None:
    """Guard (autonomy mode): flow = your normal rules, strict = every write or command asks, one at a time. A mode only tightens."""


@mode_group.command("show")
@click.option("--namespace", default="cli", show_default=True, help="Whose mode (a person's namespace).")
def mode_show(namespace: str) -> None:
    """Show the stored mode of NAMESPACE and where it came from."""
    from rct_control_plane import autonomy
    e = autonomy.entry(namespace)
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(e["at"])) if e.get("at") else "-"
    click.echo(f"{namespace}: {e['mode']} (set by {e.get('set_by') or '-'}, from {e.get('source') or '-'}, at {when}; store {autonomy.store_path()})")


@mode_group.command("set")
@click.argument("mode", type=click.Choice(["flow", "strict"]))
@click.option("--namespace", default="cli", show_default=True, help="Whose mode (a person's namespace).")
def mode_set(mode: str, namespace: str) -> None:
    """Store MODE for NAMESPACE (as the owner). The change is written to the audit chain."""
    from rct_control_plane import autonomy
    persistence = None
    try:
        from rct_control_plane.mcp_server import _kernel
        persistence = _kernel._persistence
    except Exception:                                                    # noqa: BLE001 - the mode is still stored; the row is missing and says so below
        pass
    try:
        row = autonomy.set_mode(namespace, mode, set_by="owner", source="cli", persistence=persistence)
    except autonomy.AutonomyError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"{namespace}: {row['from']} -> {row['to'] if 'to' in row else mode}" + ("" if persistence is not None else " (the audit chain could not be opened: no row written)"))


@cli.group("model")
def model_group():
    """
    Choose which LLM drives the agent (Round 48, bring-your-own-model).

    Provider/model resolve from: env DELENTIA_LLM_PROVIDER / DELENTIA_LLM_MODEL,
    then ~/.delentia/model.json (profile entry, then default), then built-ins.
    API keys are never stored in the config file. Set OPENROUTER_API_KEY in the environment, or keep a key
    on this computer with `delentia model key set` (or the Desk's model page); it is then loaded at start.

    Examples:
        delentia model show
        delentia model list --provider openrouter --search claude
        delentia model set anthropic/claude-sonnet-5 --provider openrouter
        delentia model set qwen2.5:7b --provider ollama --profile researcher
        delentia model key set OPENROUTER_API_KEY
    """
    pass


@model_group.group("key")
def model_key_group():
    """Keys kept on this computer, so you do not type them again after restarting (encrypted for your Windows account)."""


@model_key_group.command("set")
@click.argument("env_name")
def model_key_set(env_name: str) -> None:
    """Keep a key under ENV_NAME (for example OPENROUTER_API_KEY). The key is asked for here and never shown or put in a command line."""
    from rct_control_plane import secret_store
    value = click.prompt("Key (hidden, nothing is shown)", hide_input=True)
    try:
        secret_store.save(env_name, value.strip())
    except secret_store.SecretStoreError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Kept {env_name} on this computer ({secret_store.scheme()}). Forget it any time with: delentia model key forget {env_name}")


@model_key_group.command("forget")
@click.argument("env_name")
def model_key_forget(env_name: str) -> None:
    """Forget the saved copy of a key. A key set in the environment is not touched."""
    from rct_control_plane import secret_store
    try:
        had = secret_store.forget(env_name)
    except secret_store.SecretStoreError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo("Forgot the saved copy." if had else "There was no saved copy of that key.")


@model_key_group.command("status")
def model_key_status() -> None:
    """Which keys are kept on this computer, when, and the last four characters. Never the key."""
    import datetime
    from rct_control_plane import secret_store
    view = secret_store.status_view()
    if not view["enabled"]:
        click.echo("Keeping keys on this computer is switched off (DELENTIA_SECRET_STORE=off).")
        return
    if not view["saved"]:
        click.echo(f"No key is kept on this computer ({view['scheme']}).")
        return
    for entry in view["saved"]:
        when = datetime.datetime.fromtimestamp(entry["saved_at"]).strftime("%Y-%m-%d") if entry.get("saved_at") else "unknown date"
        click.echo(f"{entry['env']}  saved {when}  ends ...{entry['last4']}  ({view['scheme']})")


@model_group.command("show")
@click.option("--profile", default=None, help="Show the selection for this agent profile.")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table", help="Output format")
def model_show(profile: Optional[str], output: str) -> None:
    """Show the active provider/model and where each value came from."""
    from rct_control_plane.model_config import ModelConfigError, config_path, resolve_model_selection
    try:
        sel = resolve_model_selection(profile=profile)
    except ModelConfigError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    data = {**sel.to_dict(), "config_file": str(config_path()),
            "openrouter_key_set": __import__("rct_control_plane.credential_pool", fromlist=["available"]).available("openrouter", "OPENROUTER_API_KEY")}
    if output == "json":
        click.echo(json.dumps(data, indent=2))
        return
    click.echo(f"provider : {sel.provider}  ({sel.provider_source})")
    click.echo(f"model    : {sel.model}  ({sel.model_source})")
    click.echo(f"config   : {data['config_file']}")
    if sel.provider == "openrouter" and not data["openrouter_key_set"]:
        click.echo(click.style("warning  : OPENROUTER_API_KEY is not set - the agent will fall back to Ollama",
                               fg="yellow"))


@model_group.command("list")
@click.option("--provider", type=click.Choice(["openrouter", "ollama"]), default="openrouter", show_default=True)
@click.option("--search", default=None, help="Only models whose id contains this text.")
@click.option("--all", "show_all", is_flag=True, default=False,
              help="Include models without JSON-mode support (they cannot drive the agent loop).")
@click.option("--limit", default=50, show_default=True, type=int)
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table", help="Output format")
def model_list(provider: str, search: Optional[str], show_all: bool, limit: int, output: str) -> None:
    """List models the agent can use. OpenRouter's catalog needs no API key."""
    from rct_control_plane.model_config import filter_models, list_ollama_models, list_openrouter_models
    try:
        models = list_openrouter_models() if provider == "openrouter" else list_ollama_models()
    except Exception as exc:  # network/HTTP errors are reported, not raised
        click.echo(click.style(f"Error: could not list {provider} models: {exc}", fg="red"), err=True)
        sys.exit(1)
    shown = filter_models(models, agent_capable_only=not show_all, search=search)[: max(limit, 0)]
    if output == "json":
        click.echo(json.dumps([m.to_dict() for m in shown], indent=2))
        return
    if not shown:
        click.echo("No matching models.")
        return
    click.echo(f"{'model':<52} {'context':>9} {'$/Mtok in':>10} {'$/Mtok out':>11} tools")
    for m in shown:
        ctx = f"{m.context_length:,}" if m.context_length else "-"
        pin = f"{m.prompt_price_per_mtok:g}" if m.prompt_price_per_mtok is not None else "-"
        pout = f"{m.completion_price_per_mtok:g}" if m.completion_price_per_mtok is not None else "-"
        click.echo(f"{m.id:<52} {ctx:>9} {pin:>10} {pout:>11} {'yes' if m.supports_tools else 'no'}")
    click.echo(f"\n{len(shown)} shown. Selecting a model changes how capable the agent is, not how safe:"
               " FDIA gating and approvals are enforced in code.")


@model_group.command("set")
@click.argument("model_id")
@click.option("--provider", type=click.Choice(["openrouter", "ollama", "openai-compat"]), required=True)
@click.option("--profile", default=None, help="Set the model for one agent profile only.")
@click.option("--verify/--no-verify", default=True, show_default=True,
              help="Check the model exists in the provider's catalog before saving.")
@click.option("--base-url", default=None, help="openai-compat: the endpoint, e.g. http://localhost:8000/v1")
@click.option("--kind", type=click.Choice(["local", "in_region", "cross_border"]), default=None,
              help="openai-compat: where the endpoint processes data (local = this machine/network).")
@click.option("--region", default="", help="openai-compat, kind in_region: two-letter country code, e.g. TH")
@click.option("--operator", default="", help="openai-compat: who runs the endpoint (recorded in the audit trail).")
@click.option("--credential-env", default=None,
              help="openai-compat: NAME of the environment variable that holds the API key (never the key).")
def model_set(model_id: str, provider: str, profile: Optional[str], verify: bool, base_url: Optional[str],
              kind: Optional[str], region: str, operator: str, credential_env: Optional[str]) -> None:
    """Save the model the agent uses (writes ~/.delentia/model.json).

    Plug in your own AI (any OpenAI-compatible endpoint: a national provider, vLLM,
    llama.cpp, a gateway in your country) and say where it runs, so the data-residency
    policy can tell whether a prompt may go there:

        delentia model set typhoon-v2-70b-instruct --provider openai-compat \
            --base-url https://llm.example.th/v1 --kind in_region --region TH --credential-env TYPHOON_TOKEN
    """
    from rct_control_plane.model_config import (
        ModelConfigError, list_ollama_models, list_openrouter_models, save_model_selection,
    )
    if provider == "openai-compat":
        if not base_url or not kind:
            click.echo(click.style("Error: openai-compat needs --base-url and --kind", fg="red"), err=True)
            sys.exit(1)
        try:
            path = save_model_selection(provider, model_id, profile=profile, endpoint={
                "base_url": base_url, "kind": kind, "region": region, "operator": operator,
                "credential_env": credential_env or ""})
        except ModelConfigError as exc:
            click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
            sys.exit(1)
        click.echo(f"Saved {provider}:{model_id} at {base_url} ({kind}{' ' + region.upper() if region else ''}) to {path}")
        click.echo("The endpoint was not contacted. Set a sovereignty policy with `delentia sovereignty set` "
                   "so prompts are only sent where you allow.")
        return
    if verify:
        try:
            catalog = list_openrouter_models() if provider == "openrouter" else list_ollama_models()
        except Exception as exc:
            click.echo(click.style(f"Error: could not verify against the {provider} catalog ({exc}); "
                                   "retry, or pass --no-verify", fg="red"), err=True)
            sys.exit(1)
        match = next((m for m in catalog if m.id == model_id), None)
        if match is None:
            click.echo(click.style(f"Error: '{model_id}' is not in the {provider} catalog "
                                   f"(see `delentia model list --provider {provider}`)", fg="red"), err=True)
            sys.exit(1)
        if not match.supports_json_mode:
            click.echo(click.style(f"Error: '{model_id}' does not support JSON mode, which the agent loop "
                                   "needs to choose tools", fg="red"), err=True)
            sys.exit(1)
    try:
        path = save_model_selection(provider, model_id, profile=profile)
    except ModelConfigError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    scope = f"profile '{profile}'" if profile else "default"
    click.echo(f"Saved {provider}:{model_id} as the {scope} model in {path}")
    if os.getenv("DELENTIA_LLM_MODEL") or os.getenv("DELENTIA_LLM_PROVIDER"):
        click.echo(click.style("note: DELENTIA_LLM_PROVIDER/DELENTIA_LLM_MODEL env vars are set and take "
                               "precedence over this config", fg="yellow"))


@cli.command("setup")
@click.option("--home", default=None, help="Delentia home folder (default DELENTIA_HOME or ~/.delentia); setup files stay under it.")
@click.option("--provider", type=click.Choice(["ollama", "openrouter"]), default=None, help="Choose the provider instead of detecting one.")
@click.option("--model", default=None, help="Choose the model instead of detecting one.")
@click.option("--approver-key-here", is_flag=True, help="Create an approver key on THIS machine (a one-person trial only: the agent runs as the same user and could read it).")
@click.option("--yes", "assume_yes", is_flag=True, help="Apply the plan without asking.")
@click.option("--dry-run", is_flag=True, help="Show the plan and write nothing.")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def setup_command(home: Optional[str], provider: Optional[str], model: Optional[str], approver_key_here: bool, assume_yes: bool, dry_run: bool, as_json: bool) -> None:
    """
    The first ten minutes in one command: looks at this machine, proposes the steps (model, audit key, approver key, recall by meaning), asks once, does them.
    Idempotent. The approver key is NOT created unless you ask: it belongs on another device.

    Examples:
        delentia setup --dry-run
        delentia setup --yes --approver-key-here
    """
    from rct_control_plane import setup_wizard
    folder = setup_wizard.delentia_home(home)
    facts = setup_wizard.inspect_machine(folder)
    steps = setup_wizard.make_plan(facts, provider=provider, model=model, approver_here=approver_key_here)
    pending = [s for s in steps if s.action == "do"]
    if pending and not dry_run and not as_json and not assume_yes:
        click.echo(setup_wizard.render(facts, steps))
        if not click.confirm(f"\nDo the {len(pending)} step(s) marked [do]?", default=False):
            click.echo("Nothing was changed.")
            return
        assume_yes = True
    setup_wizard.apply_plan(steps, folder, dry_run=dry_run or not assume_yes)
    click.echo(setup_wizard.as_json(facts, steps) if as_json else setup_wizard.render(facts, steps))
    if any(s.result.startswith("FAILED") for s in steps):
        sys.exit(1)


@cli.command("acp")
def acp_command() -> None:
    """
    Run as an Agent Client Protocol agent over stdin/stdout, for editors that speak ACP (Zed, JetBrains, ...). The editor starts this itself.

    Every prompt is one governed episode (the FDIA gate, the owner's policy, the taint gate, the audit chain). An action that needs a human signature stops the
    episode and says so: an editor's "allow" button is not a signature. MCP servers the editor lists are ignored.
    """
    from rct_control_plane import acp_server
    sys.exit(acp_server.main())


@cli.group("profile")
def profile_group():
    """
    How you want to be answered (Round 72): language, answer length, format, time zone. Shown to every episode; yours to read, change and erase.

    Examples:
        delentia profile show
        delentia profile set language th
        delentia profile unset answer_length
    """
    pass


@profile_group.command("show")
@click.option("--namespace", default="desk", show_default=True)
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def profile_show(namespace: str, db: Optional[str]) -> None:
    from rct_control_plane import user_model
    facets = user_model.UserModel(_audit_db(db), namespace).facets()
    if not facets:
        click.echo("nothing in the profile yet (it fills from what you say about how to be answered, once you accept the suggestion: `delentia memory candidates`)")
    for name, f in facets.items():
        click.echo(f"{name:<14} {f['value']:<14} {f['sentence']}   ({f['memory_id']})")


@profile_group.command("set")
@click.argument("facet", type=click.Choice(["language", "answer_length", "format", "timezone"]))
@click.argument("value")
@click.option("--namespace", default="desk", show_default=True)
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def profile_set(facet: str, value: str, namespace: str, db: Optional[str]) -> None:
    """Set one entry directly. VALUE comes from a fixed list (th en ja zh ko fr de es / short detailed / bullets table / an IANA zone or UTC+7)."""
    from rct_control_plane import user_model
    try:
        done = user_model.UserModel(_audit_db(db), namespace).set(facet, value, by="cli")
    except ValueError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"{facet} = {value}" + ("" if done["changed"] else "  (already so)"))


@profile_group.command("unset")
@click.argument("facet", type=click.Choice(["language", "answer_length", "format", "timezone"]))
@click.option("--namespace", default="desk", show_default=True)
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def profile_unset(facet: str, namespace: str, db: Optional[str]) -> None:
    from rct_control_plane import user_model
    click.echo("removed (kept on disk, no longer shown)" if user_model.UserModel(_audit_db(db), namespace).unset(facet, by="cli") else f"{facet} was not set")


@cli.group("law")
def law_group():
    """
    Law Pack (Round 89): answers about a statute that come ONLY from text you supply, with the sections named and the numbers checked.

    Not legal advice and not knowledge inside any model: the pack is the text you imported (check its edition), the model only reads the passages shown to it, and an answer that
    quotes a number the passages do not contain, or cites a section it was not shown, is labelled and never presented as from the statute. Examples:
        delentia law import thai-pdpa pdpa_en.txt --edition "unofficial translation 2019" --jurisdiction TH
        delentia law list
        delentia law ask thai-pdpa "ต้องแจ้งเหตุละเมิดข้อมูลภายในกี่ชั่วโมง"
    """
    pass


@law_group.command("import")
@click.argument("name")
@click.argument("text_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--edition", required=True, help="Which version of the law this text is (a date or a gazette reference): shown with every answer.")
@click.option("--jurisdiction", required=True, help="Country or region code, e.g. TH.")
@click.option("--source", default=None, help="Where the text came from (default: the file name).")
@click.option("--no-embed", is_flag=True, help="Skip the local embedding model: search by words only (weaker for questions asked in another language).")
@click.option("--allow-flagged", is_flag=True, help="Import even though the content screen flagged places in the text. Read them first (the error lists them); they are recorded in the pack.")
def law_import(name: str, text_file: str, edition: str, jurisdiction: str, source: Optional[str], no_embed: bool, allow_flagged: bool = False) -> None:
    """Import a statute's text (UTF-8; a heading must start a line: 'Section 12', 'Article 12' or 'มาตรา 12')."""
    from rct_control_plane import law_pack
    text = Path(text_file).read_text(encoding="utf-8")
    try:
        pack = law_pack.build_pack(name, text, edition=edition, jurisdiction=jurisdiction, source=source or Path(text_file).name, embed=not no_embed,
                                    allow_flagged=allow_flagged)
    except (ValueError, RuntimeError) as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    target = law_pack.save_pack(pack)
    click.echo(f"{pack.label()}: {len(pack.sections)} sections, {len(pack.chunks)} passages, {'embedded with ' + pack.embed_model if pack.vectors else 'words only'} -> {target}")
    if pack.reviewed_flags:
        click.echo(f"recorded: {len(pack.reviewed_flags)} place(s) the content screen flagged, imported on your say-so: {', '.join(f'{s}:{r}' for s, r in pack.reviewed_flags)}")


@law_group.command("compare")
@click.argument("pack_a")
@click.argument("pack_b")
@click.option("--threshold", default=0.98, show_default=True, type=float, help="A section whose similarity is below this is flagged.")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def law_compare(pack_a: str, pack_b: str, threshold: float, as_json: bool) -> None:
    """Compare two imports of the same statute (for example an unofficial transcription against the Royal Gazette's text): sections in only one, sections that differ, and above all numbers that differ.
    It compares text; it does not say which is right. Exit 1 when any section is flagged, missing from one side, or differs in a number."""
    from rct_control_plane import law_pack
    try:
        report = law_pack.compare_packs(law_pack.load_pack(pack_a), law_pack.load_pack(pack_b), threshold)
    except (FileNotFoundError, ValueError) as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    flagged = [d for d in report["differing"] if d["below_threshold"] or d["numbers_only_in_a"] or d["numbers_only_in_b"]]
    if as_json:
        click.echo(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        click.echo(f"A = {report['a']}  ({report['sections_a']} sections)\nB = {report['b']}  ({report['sections_b']} sections)")
        click.echo(f"identical after ignoring spacing, numerals and Unicode form: {report['identical']}")
        click.echo(f"only in A: {report['only_in_a'] or 'none'}\nonly in B: {report['only_in_b'] or 'none'}")
        for d in report["differing"]:
            mark = "!!" if (d["below_threshold"] or d["numbers_only_in_a"] or d["numbers_only_in_b"]) else "  "
            click.echo(f"{mark} section {d['section']}: similarity {d['similarity']}" + (f"; numbers only in A {d['numbers_only_in_a']}, only in B {d['numbers_only_in_b']}" if d["numbers_only_in_a"] or d["numbers_only_in_b"] else ""))
            if d["first_difference"]:
                click.echo(f"     A: ...{d['first_difference']['a']}...\n     B: ...{d['first_difference']['b']}...")
    sys.exit(1 if (flagged or report["only_in_a"] or report["only_in_b"]) else 0)


@law_group.command("archive")
@click.argument("name")
def law_archive(name: str) -> None:
    """Take a pack out of use without deleting it: the file moves to law_packs/_archive/ (the agent can no longer be shown it)."""
    from rct_control_plane import law_pack
    try:
        target = law_pack.archive_pack(name)
    except (FileNotFoundError, ValueError) as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"archived: {target}")


@law_group.command("verify")
@click.argument("name")
def law_verify(name: str) -> None:
    """Is the pack file still exactly what was imported? Exit 1 when it was changed or cannot be checked."""
    from rct_control_plane import law_pack
    result = law_pack.verify_pack(name)
    word = "OK" if result["verified"] else ("NOT CHECKED" if result["verified"] is None else "CHANGED")
    click.echo(f"{name}: {word} - {result['detail']}")
    raise SystemExit(0 if result["verified"] else 1)


@law_group.command("list")
def law_list() -> None:
    """The packs you have imported."""
    from rct_control_plane import law_pack
    packs = law_pack.list_packs()
    if not packs:
        click.echo("no packs yet (`delentia law import NAME FILE --edition ... --jurisdiction ...`)")
    for p in packs:
        click.echo(f"{p['name']:<24} {p.get('jurisdiction', '?'):<4} edition {p.get('edition', '?')}  {p.get('sections', '?')} sections  {'embedded' if p.get('embedded') else 'words only'}")


@law_group.command("ask")
@click.argument("name")
@click.argument("question")
@click.option("--arm", type=click.Choice(["A0", "A1"]), default="A0", show_default=True, help="A0 = the question's own embedding. A1 puts the section the question names first: measured WORSE on the validation questions (a question naming section 23 can be asking about the penalty in section 82).")
@click.option("--json", "as_json", is_flag=True, help="Print the whole result (sections shown, check verdict) as JSON.")
def law_ask(name: str, question: str, arm: str, as_json: bool) -> None:
    """Ask one question. The model sees only the retrieved passages; the answer is checked before it is called grounded."""
    import asyncio
    from rct_control_plane import law_pack
    from rct_control_plane.llm_provider import get_default_provider
    from rct_control_plane.residency import guard_provider
    try:
        pack = law_pack.load_pack(name)
    except (FileNotFoundError, ValueError) as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    provider = guard_provider(get_default_provider(), _audit_db(None), "law-pack")        # the sovereignty policy applies to this path too
    result = asyncio.run(law_pack.ask(pack, question, provider, arm=arm))
    if as_json:
        click.echo(json.dumps(result, ensure_ascii=False, indent=2))
        return
    click.echo(result["answer"])
    check = result["check"]
    label = "from the supplied text" if result["from_statute"] else f"NOT confirmed as from the text ({check['status']})"
    click.echo(click.style(f"\n[{label}] sections shown: {', '.join(result['sections_shown'])}; cited: {', '.join(check['cited_sections']) or 'none'}", fg="green" if result["from_statute"] else "yellow"))
    if check["unsupported_numbers"]:
        click.echo(click.style(f"numbers not found in the shown passages: {check['unsupported_numbers']}", fg="yellow"))
    click.echo(result["notice"])


@cli.group("credentials")
def credentials_group():
    """
    Several keys for one provider (Round 72): when one is rate limited, out of credit or revoked, the next takes the call.

    The pool holds the NAMES of environment variables, never the keys. Examples:
        delentia credentials set openrouter OPENROUTER_API_KEY OPENROUTER_API_KEY_BACKUP
        delentia credentials status
        delentia credentials clear openrouter
    """
    pass


@credentials_group.command("status")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table")
def credentials_status(output: str) -> None:
    """Which keys the pool knows, by label, and whether each is ready, cooling down, disabled or missing (never a value)."""
    from rct_control_plane import credential_pool
    state = credential_pool.status(include_error_text=True)
    if output == "json":
        click.echo(json.dumps(state, indent=2))
        return
    click.echo(f"pool file: {state['file']}")
    if state["error"]:
        click.echo(click.style(f"error: {state['error']}", fg="red"))
    if not state["providers"]:
        click.echo("no pool configured: each provider uses its single key (OPENROUTER_API_KEY, or the variable named by the endpoint)")
    for provider, spec in state["providers"].items():
        click.echo(f"{provider}  ({spec['strategy']})")
        for key in spec["keys"]:
            extra = f"  ready again in {key['cooldown_seconds']:.0f} s" if key["state"] == "cooling" else ""
            click.echo(f"  {key['label']:<34} {key['state']:<9} uses={key['uses']} last_status={key['last_status']}{extra}")
    click.echo("(the states are those of THIS process; a server has its own)")


@credentials_group.command("set")
@click.argument("provider", type=click.Choice(["openrouter", "openai-compat"]))
@click.argument("names", nargs=-1, required=True)
@click.option("--strategy", type=click.Choice(["fill_first", "round_robin", "least_used"]), default="fill_first", show_default=True)
def credentials_set(provider: str, names: tuple, strategy: str) -> None:
    """Use these environment variables, in this order, as the keys of PROVIDER. Names only; a pasted key is refused."""
    from rct_control_plane import credential_pool
    try:
        path = credential_pool.save_config(provider, [*names], strategy)
    except credential_pool.PoolConfigError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"saved {len(names)} key name(s) for {provider} in {path}")
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        click.echo(click.style("not set in this shell (they must be set where the server starts): " + ", ".join(missing), fg="yellow"))


@credentials_group.command("clear")
@click.argument("provider", type=click.Choice(["openrouter", "openai-compat"]))
def credentials_clear(provider: str) -> None:
    """Stop using a pool for PROVIDER (the entry is moved aside in the file as `<provider>.cleared`, not deleted)."""
    from rct_control_plane import credential_pool
    path = credential_pool.pool_path()
    if not path.exists():
        click.echo("no pool file")
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    if provider not in data:
        click.echo(f"no pool for {provider}")
        return
    data[f"{provider}.cleared"] = data.pop(provider)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    click.echo(f"{provider}: pool switched off (kept in the file under {provider}.cleared)")


@cli.group("clarify")
def clarify_group():
    """Questions the system put to a person and is waiting on (Round 92). An answer is a new version of the intent; it is not an approval."""


@clarify_group.command("list")
@click.option("--status", default="PENDING", show_default=True, type=click.Choice(["PENDING", "ANSWERED", "CANCELLED", "EXPIRED", "ALL"], case_sensitive=False))
@click.option("--namespace", default=None, help="Only this person's questions.")
@click.option("--db", default=None, help="Persistence DB (default: the one the agent writes).")
def clarify_list(status: str, namespace: Optional[str], db: Optional[str]) -> None:
    """List the questions that are waiting (or answered, cancelled, expired)."""
    from rct_control_plane.clarifications import ClarificationStore
    rows = ClarificationStore(_audit_db(db)).list(namespace=namespace, status=status)
    if not rows:
        click.echo(f"No {status.lower()} questions.")
        return
    for c in rows:
        click.echo(f"{c.clarification_id}  {c.status:<9} {c.namespace}  {c.kind}/{c.criterion}  v{c.intent_version}")
        click.echo(f"    question : {c.question[:160]}")
        if c.expected or c.observed:
            click.echo(f"    expected : {c.expected[:100]}   observed: {c.observed[:100]}")


@clarify_group.command("answer")
@click.argument("clarification_id")
@click.argument("answer_text")
@click.option("--as", "as_namespace", default=None, help="The person answering (default: the question's own person; this CLI is the owner's tool).")
@click.option("--db", default=None, help="Persistence DB (default: the one the agent writes).")
def clarify_answer(clarification_id: str, answer_text: str, as_namespace: Optional[str], db: Optional[str]) -> None:
    """Answer a waiting question. The reply becomes version N+1 of the intent; the original stays."""
    from rct_control_plane.clarifications import ClarificationError, ClarificationStore
    store = ClarificationStore(_audit_db(db))
    current = store.get(clarification_id)
    if current is None:
        raise click.ClickException("no such question")
    try:
        done = store.answer(clarification_id, as_namespace or "owner", answer_text, as_owner=as_namespace is None)
    except ClarificationError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"answered. intent version {done.new_intent_version}. The next episode gets this goal:\n\n{done.revised_goal()}")


@clarify_group.command("stats")
@click.option("--days", default=14.0, show_default=True, type=float, help="How far back to count.")
@click.option("--namespace", default=None, help="Only this person.")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
@click.option("--db", default=None, help="Persistence DB (default: the one the agent writes).")
def clarify_stats(days: float, namespace: Optional[str], as_json: bool, db: Optional[str]) -> None:
    """How often the system stopped to ask, and what the person did with each question (answered / kept as it was / cancelled / expired). Read-only."""
    from rct_control_plane import rct7_stats
    stats = rct7_stats.collect(_audit_db(db), days=days, namespace=namespace)
    if as_json:
        click.echo(json.dumps(stats, ensure_ascii=False, indent=2))
        return
    for line in rct7_stats.render(stats):
        click.echo(line)


@clarify_group.command("cancel")
@click.argument("clarification_id")
@click.option("--db", default=None, help="Persistence DB (default: the one the agent writes).")
def clarify_cancel(clarification_id: str, db: Optional[str]) -> None:
    """Withdraw a waiting question; nothing runs."""
    from rct_control_plane.clarifications import ClarificationError, ClarificationStore
    try:
        done = ClarificationStore(_audit_db(db)).cancel(clarification_id, "owner", as_owner=True)
    except ClarificationError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"{done.clarification_id} {done.status}")


@cli.group("approvals")
def approvals_group():
    """
    Human approval for paused agent actions (Round 48).

    The agent pauses repo writes and medium-risk commands. A trusted
    approver signs the exact action with an Ed25519 key kept outside the
    repository - ideally on another device, since the agent's shell sandbox
    runs as the same OS user and is not a jail (`sign` works offline).

    Examples:
        delentia approvals keygen --out ~/.delentia/keys/architect.pem --trust Architect
        delentia approvals list
        delentia approvals approve <id> --key ~/.delentia/keys/architect.pem
        delentia approvals sign <id> --digest <sha256> --key <pem>   (offline, for a remote host)
    """
    pass


def _approval_store(db: Optional[str]):
    from rct_control_plane.approvals import PendingActionStore
    from rct_control_plane.data_home import agentic_db_path
    from rct_control_plane.persistence import ControlPlanePersistence
    # Round 101: the database the server and the loops write pending actions to (agentic.db). The default used to be control_plane.db, so `delentia approvals list|approve|sign` on a host showed
    # "No pending actions" for an action that was waiting, unless --db was given.
    return PendingActionStore(ControlPlanePersistence(db_path=db or agentic_db_path()))


@cli.command("trace")
@click.option("--db", default=None, help="the agentic.db to read (default: this data home's)")
@click.option("--follow", is_flag=True, help="keep printing new rows as the agent writes them, until Ctrl+C")
@click.option("--reasoning", is_flag=True, help="also print the model's reasoning for each step")
@click.option("--lang", type=click.Choice(["en", "th"]), default="en", show_default=True)
def trace_command(db: Optional[str], follow: bool, reasoning: bool, lang: str) -> None:
    """What the governed loop did, one line per step, from the record it keeps: GUARD, the RCT-7 plan, FDIA D/I/F, every gate decision and its rule, each
    tool call, signatures and approvals, the end of each episode, and whether the audit chain verifies. Only reads; costs nothing (Round 116)."""
    from rct_control_plane import run_trace
    from rct_control_plane.data_home import agentic_db_path
    argv = [db or str(agentic_db_path()), "--lang", lang] + (["--follow"] if follow else []) + (["--reasoning"] if reasoning else [])
    raise SystemExit(run_trace.main(argv))


@cli.group("state-log")
def state_log_group() -> None:
    """The durable, verified history of a person's agent state, one version per episode (Round 106). Numbers and hashes only."""


def _state_log(namespace: str, db: Optional[str]):
    from rct_control_plane import agent_state_log
    from rct_control_plane.data_home import agentic_db_path
    from rct_control_plane.persistence import ControlPlanePersistence
    persistence = ControlPlanePersistence(db_path=db or agentic_db_path())
    log = agent_state_log.AgentStateLog.for_namespace(namespace, persistence)
    if log is None:
        raise click.ClickException("this database has no file, so there is no state log")
    return log, persistence


@state_log_group.command("list")
@click.option("--db", default=None, help="Persistence DB (default: the one the agent writes, agentic.db).")
def state_log_list(db: Optional[str]) -> None:
    """The state logs on this host (named by a hash, so the list does not say who is who)."""
    from rct_control_plane import agent_state_log
    from rct_control_plane.data_home import agentic_db_path
    from rct_control_plane.persistence import ControlPlanePersistence
    rows = agent_state_log.list_logs(ControlPlanePersistence(db_path=db or agentic_db_path()))
    if not rows:
        click.echo("No state logs yet (an episode writes one version).")
    for r in rows:
        click.echo(f"{r['name']}  {r.get('versions', '?')} version(s)  {r.get('bytes', 0)} bytes" + (f"  {r['error']}" if r.get("error") else ""))


@state_log_group.command("show")
@click.option("--namespace", required=True, help="The person's namespace.")
@click.option("--db", default=None)
def state_log_show(namespace: str, db: Optional[str]) -> None:
    """The latest state: episodes, how they stopped, tool calls, spend, growth, the memory and audit heads."""
    log, _p = _state_log(namespace, db)
    click.echo(json.dumps(log.show(), indent=2, ensure_ascii=False))


@state_log_group.command("at")
@click.argument("version", type=int)
@click.option("--namespace", required=True)
@click.option("--db", default=None)
def state_log_at(version: int, namespace: str, db: Optional[str]) -> None:
    """The state after episode number VERSION, rebuilt and checked."""
    log, _p = _state_log(namespace, db)
    try:
        click.echo(json.dumps(log.at(version), indent=2, ensure_ascii=False))
    except Exception as exc:                            # noqa: BLE001 - a damaged or missing version is reported, not hidden
        raise click.ClickException(f"{type(exc).__name__}: {exc}") from exc


@state_log_group.command("diff")
@click.argument("version_a", type=int)
@click.argument("version_b", type=int)
@click.option("--namespace", required=True)
@click.option("--db", default=None)
def state_log_diff(version_a: int, version_b: int, namespace: str, db: Optional[str]) -> None:
    """What changed between two episodes."""
    from rct_control_plane.algo_25_delta_block import DeltaEngine
    log, _p = _state_log(namespace, db)
    ops = DeltaEngine().structural_ops(log.at(version_a), log.at(version_b))
    click.echo(json.dumps(ops, indent=2, ensure_ascii=False))


@state_log_group.command("verify")
@click.option("--namespace", required=True)
@click.option("--db", default=None)
def state_log_verify(namespace: str, db: Optional[str]) -> None:
    """Replay every version, check every hash and every anchor written into the audit chain. Exit 1 when anything does not hold."""
    log, persistence = _state_log(namespace, db)
    report = log.verify(persistence)
    click.echo(json.dumps(report, indent=2, ensure_ascii=False))
    if not report.get("ok"):
        raise SystemExit(1)


@cli.group("episodes")
def episodes_group() -> None:
    """Episodes that were cut off (the process stopped) and can be continued (Round 84)."""


def _journal(db: Optional[str]):
    from rct_control_plane import episode_journal
    from rct_control_plane.data_home import agentic_db_path
    from rct_control_plane.persistence import ControlPlanePersistence
    return episode_journal.EpisodeJournal(ControlPlanePersistence(db_path=db or agentic_db_path()))     # the database the agent writes (agentic.db), not the kernel's older one


@episodes_group.command("list")
@click.option("--namespace", default=None, help="Only this person's episodes.")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
@click.option("--stale-after", type=float, default=None, help="Seconds of silence after which an episode whose process is still alive is also called interrupted (default 900).")
def episodes_list(namespace: Optional[str], db: Optional[str], stale_after: Optional[float]) -> None:
    """List interrupted episodes: what each had done and which step's outcome is unknown."""
    from rct_control_plane import episode_journal, partial_report
    side_effects = partial_report._side_effect_tools()
    rows = _journal(db).interrupted(namespace, episode_journal.STALE_AFTER_SECONDS if stale_after is None else stale_after)
    if not rows:
        click.echo("No interrupted episodes.")
        return
    for ep in rows:
        unknown = [s for s in ep.steps if s.state == "dangling" and s.tool in side_effects]
        click.echo(f"{ep.episode_id}  {ep.namespace}  {sum(1 for s in ep.steps if s.state == 'done')} step(s) done"
                   f"{'  UNKNOWN: ' + ', '.join(f'step {s.n} {s.tool}' for s in unknown) if unknown else ''}{'  (tainted)' if ep.taint else ''}{'' if ep.chain_ok else '  JOURNAL DOES NOT VERIFY'}")
        click.echo(f"    goal: {ep.goal[:120]}")


@episodes_group.command("show")
@click.argument("episode_id")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def episodes_show(episode_id: str, db: Optional[str]) -> None:
    """Show the journal of one episode, step by step."""
    ep = _journal(db).load(episode_id)
    if ep is None:
        raise click.ClickException("no such episode in the journal")
    click.echo(json.dumps({"episode_id": ep.episode_id, "namespace": ep.namespace, "goal": ep.goal, "ended": ep.ended, "stopped_reason": ep.stopped_reason, "resumed_by": ep.resumed_by,
                           "resumed_from": ep.resumed_from, "journal_ok": ep.chain_ok, "tainted": ep.taint,
                           "steps": [{"step": s.n, "tool": s.tool, "state": s.state, "args": s.args, "result_began": s.preview[:160]} for s in ep.steps]}, indent=2, default=str, ensure_ascii=False))


@episodes_group.command("resume")
@click.argument("episode_id")
@click.option("--allow-unknown", is_flag=True, help="Go on although a step that can change something has an unknown outcome. Look at the world first; the continuation is told it is uncertain.")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def episodes_resume(episode_id: str, allow_unknown: bool, db: Optional[str]) -> None:
    """Continue an interrupted episode as a new governed episode (nothing is replayed; steps that are done are not repeated)."""
    import asyncio

    from rct_control_plane.agent_factory import build_governed_loop
    from rct_control_plane.mcp_server import _kernel as shared_kernel
    from rct_control_plane.mcp_server import mcp as shared_mcp
    ep = _journal(db).load(episode_id)
    if ep is None:
        raise click.ClickException("no such episode in the journal")
    loop = build_governed_loop(shared_kernel, namespace=ep.namespace, mcp_server=shared_mcp)
    out = asyncio.run(loop.resume_interrupted(episode_id, allow_unknown=allow_unknown))
    if not out.get("resumed"):
        click.echo(f"Not resumed: {out.get('reason')}")
        for u in out.get("unknown") or []:
            click.echo(f"  unknown: step {u['step']} {u['tool']} {json.dumps(u.get('args'), default=str)[:120]}")
        raise SystemExit(1)
    click.echo(f"Resumed as a new episode: {out.get('stopped_reason')}")
    click.echo(out.get("final_answer") or "")


@approvals_group.command("keygen")
@click.option("--out", "out_path", required=True, help="Where to write the private key (outside the repo).")
@click.option("--trust", "trust_name", default=None,
              help="Also add the public key to ~/.delentia/approvers.json under this name.")
@click.option("--role", "role", default=None,
              help="The approver's role (e.g. Security_Admin), checked against `human_approver_role` in the FDIA policy.")
def approvals_keygen(out_path: str, trust_name: Optional[str], role: Optional[str]) -> None:
    """Create an approver key pair."""
    from rct_control_plane.approvals import ApprovalError, _approvers_file, generate_approver_key
    try:
        public_hex = generate_approver_key(out_path)
    except ApprovalError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"private key : {Path(out_path).expanduser()}  (keep it off the agent host if you can)")
    click.echo(f"public key  : {public_hex}")
    if trust_name:
        path = _approvers_file()
        entries = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        entries.append({"name": trust_name, "public_key_hex": public_hex, **({"role": role} if role else {})})
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
        click.echo(f"trusted as '{trust_name}' in {path}")
    else:
        click.echo("To trust it on the agent host, add it to DELENTIA_APPROVER_PUBKEYS or ~/.delentia/approvers.json")


@approvals_group.command("list")
@click.option("--status", default="PENDING", show_default=True,
              type=click.Choice(["PENDING", "APPROVED", "REJECTED", "EXECUTING", "EXECUTED", "OUTCOME_UNKNOWN", "NOT_EXECUTED", "ALL"],
                                case_sensitive=False))
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table", help="Output format")
def approvals_list(status: str, db: Optional[str], output: str) -> None:
    """List paused actions."""
    store = _approval_store(db)
    actions = store.list(status=None if status.upper() == "ALL" else status)
    if output == "json":
        click.echo(json.dumps([a.to_dict() for a in actions], indent=2, default=str))
        return
    if not actions:
        click.echo(f"No {status.lower()} actions.")
        return
    for a in actions:
        click.echo(f"{a.approval_id}  {a.status:<9} {a.namespace}  {a.tool_name} {json.dumps(a.tool_args)[:80]}")
        click.echo(f"    goal   : {a.goal[:100]}")
        click.echo(f"    digest : {a.action_sha256}")


@approvals_group.command("suggest")
@click.option("--min", "minimum", default=5, show_default=True, type=int, help="How many clean approvals of the same kind before it is mentioned.")
@click.option("--namespace", default=None, help="Only this person's approvals.")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table")
def approvals_suggest(minimum: int, namespace: Optional[str], db: Optional[str], output: str) -> None:
    """Kinds of action you approved many times without a problem, and the one change that would ask less often. It only suggests: nothing is changed."""
    from rct_control_plane import approval_suggestions, fdia_policy
    try:
        policy = fdia_policy.load_policy()
    except (OSError, ValueError):
        policy = None
    found = approval_suggestions.suggest(_approval_store(db), namespace=namespace, minimum=minimum,
                                         small_edit_autorun=bool(getattr(policy, "small_edit_autorun", False)))
    if output == "json":
        click.echo(json.dumps(found, indent=2, default=str))
        return
    if not found:
        click.echo(f"Nothing to suggest: no kind of action has {minimum} clean approvals and no rejection.")
        return
    for item in found:
        click.echo(f"{item['class']}: approved and run {item['approved_and_executed']} times, never rejected")
        click.echo("    " + (f"suggestion: set {item['proposal']['change']} = true. {item['proposal']['meaning']}" if item["proposal"] else (item["why_not"] or "already set")))
    click.echo("This is a suggestion only. A change that loosens the gate needs an approver signature (delentia fdia).")


@approvals_group.command("reconcile")
@click.option("--older-than", "older_than", type=float, default=None, help="Seconds an approved action may stay 'executing' before it is called unknown (default 900).")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def approvals_reconcile(older_than: Optional[float], db: Optional[str]) -> None:
    """Find approved actions that were claimed and never recorded a result (the process died). They become OUTCOME_UNKNOWN and are never run again by the system."""
    from rct_control_plane.approvals import OUTCOME_UNKNOWN_AFTER_SECONDS
    flagged = _approval_store(db).reconcile(older_than=OUTCOME_UNKNOWN_AFTER_SECONDS if older_than is None else older_than)
    if not flagged:
        click.echo("Nothing to reconcile: no approved action is waiting for a receipt that never came.")
        return
    for a in flagged:
        click.echo(f"{a.approval_id}  OUTCOME_UNKNOWN  {a.namespace}  {a.tool_name}")
    click.echo("Look at the world, then: delentia approvals resolve <id> --outcome done|not_done --note \"what you checked\"")


@approvals_group.command("resolve")
@click.argument("approval_id")
@click.option("--outcome", type=click.Choice(["done", "not_done"]), required=True, help="What really happened to the action.")
@click.option("--note", required=True, help="What you checked. Kept in the audit trail.")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def approvals_resolve(approval_id: str, outcome: str, note: str, db: Optional[str]) -> None:
    """Record what happened to an OUTCOME_UNKNOWN action. Writes the record only; nothing is run."""
    from rct_control_plane.approvals import ApprovalError
    try:
        resolved = _approval_store(db).resolve_unknown(approval_id, outcome, note, actor="owner-cli")
    except ApprovalError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"{resolved.approval_id}  {resolved.status}")


@approvals_group.command("sign")
@click.argument("approval_id")
@click.option("--digest", required=True, help="The action_sha256 shown by `list` or the API.")
@click.option("--key", "key_path", required=True, help="Approver private key (PEM).")
@click.option("--decision", type=click.Choice(["approve", "reject"]), default="approve", show_default=True)
def approvals_sign(approval_id: str, digest: str, key_path: str, decision: str) -> None:
    """Sign a decision offline; prints the JSON body for the decision API."""
    from rct_control_plane.approvals import sign_decision
    signed = sign_decision(key_path, approval_id, digest, "APPROVED" if decision == "approve" else "REJECTED")
    click.echo(json.dumps(signed, indent=2))


def _describe_action(action: Any) -> str:
    """What a person must read before signing. A plan is shown as its numbered steps (the first 200 characters of its JSON told nobody anything); a policy change says what it signs."""
    import re as _re
    lines = [f"  tool    : {action.tool_name}", f"  asked by: {action.namespace}", f"  goal    : {str(action.goal)[:300]}"]
    if action.tool_name == "delentia_plan":
        from rct_control_plane import plan_approval
        plan = (action.tool_args or {}).get("plan") or {}
        thai = bool(_re.search(r"[\u0e00-\u0e7f]", str(action.goal)))
        lines.append("  PLAN (one signature runs exactly these steps, in this order):")
        lines += ["    " + line for line in plan_approval.render(plan, "th" if thai else "en").splitlines()]
        lines.append(f"  plan digest: {str(plan.get('digest'))[:16]}...")
    elif action.tool_name == "fdia_policy_change":
        lines.append(f"  this signs the owner policy with digest {str((action.tool_args or {}).get('policy_sha256'))[:16]}... ({(action.tool_args or {}).get('rules')} rules). Read it in the Desk (FDIA / Policy) first.")
    elif action.tool_name == "passkey_enroll":
        args = action.tool_args or {}
        lines.append(f"  this lets a device named {args.get('name')!r} approve actions from now on (role: {args.get('role') or 'none'}; limits: {json.dumps(args.get('scope') or {}, ensure_ascii=False) or 'none'}).")
        lines.append("  Sign it ONLY if you just added that device yourself on your own machine. You can remove it again at any time.")
    else:
        lines.append(f"  arguments: {json.dumps(action.tool_args, ensure_ascii=False)[:600]}")
    lines.append(f"  why it waits: {str(action.reason or '')[:400]}")
    if action.required_signatures and action.required_signatures > 1:
        lines.append(f"  needs {action.required_signatures} signatures from distinct keys ({getattr(action, 'signatures_collected', 0)} so far)")
    if action.approver_roles:
        lines.append(f"  needs an approver with the role: {' or '.join(action.approver_roles)}")
    return "\n".join(lines)


def _decide_locally(approval_id: str, key_path: str, decision: str, db: Optional[str]) -> None:
    from rct_control_plane.approvals import ApprovalError, sign_decision
    store = _approval_store(db)
    action = store.get(approval_id)
    if action is None:
        click.echo(click.style(f"Error: no pending action {approval_id!r}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"{decision.lower()}: {approval_id}")
    click.echo(_describe_action(action))
    try:
        signed = sign_decision(key_path, approval_id, action.action_sha256, decision)
        decided = store.decide(approval_id, decision, signed["public_key_hex"], signed["signature_hex"])
    except ApprovalError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"{approval_id} is now {decided.status}")
    if decided.status == "APPROVED" and action.tool_name == "passkey_enroll":
        click.echo("Now open the Desk -> Settings -> Approval devices and press Activate.")
    elif decided.status == "APPROVED":
        click.echo(f"Resume it with: POST /v1/agent/approvals/{approval_id}/resume")


@approvals_group.command("approve")
@click.argument("approval_id")
@click.option("--key", "key_path", required=True, help="Approver private key (PEM).")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def approvals_approve(approval_id: str, key_path: str, db: Optional[str]) -> None:
    """Sign and record approval of one paused action (local DB)."""
    _decide_locally(approval_id, key_path, "APPROVED", db)


def _host_database(host_dir: Optional[str]) -> Optional[str]:
    """The database of the host made by scripts/local_host.py (its folder holds host.json and home/), or None."""
    base = Path(host_dir).expanduser() if host_dir else Path(os.environ.get("USERPROFILE") or Path.home()) / "delentia-host"
    candidate = base / "home" / "agentic.db"
    return str(candidate) if (base / "host.json").exists() and candidate.exists() else None


@approvals_group.command("review")
@click.option("--key", "key_path", envvar="DELENTIA_APPROVER_KEY_FILE", required=True, help="Approver private key (PEM). May be set once in DELENTIA_APPROVER_KEY_FILE.")
@click.option("--host-dir", default=None, help="The folder made by scripts/local_host.py (default %USERPROFILE%/delentia-host). Its database is used, so DELENTIA_HOME need not be set.")
@click.option("--db", default=None, help="Persistence DB (overrides --host-dir).")
def approvals_review(key_path: str, host_dir: Optional[str], db: Optional[str]) -> None:
    """Go through everything that waits for you: read each one in plain words, then approve, reject or skip. Nothing to copy, no id to type. The signing is the same as `approve`."""
    from rct_control_plane.approvals import ApprovalError, sign_decision
    # An explicit --db wins; so does an explicit --host-dir; a DELENTIA_HOME set in the environment means "this home", never the host folder by guess; only with none of them is the default host folder looked for.
    chosen = db or (_host_database(host_dir) if (host_dir or not os.environ.get("DELENTIA_HOME")) else None)
    store = _approval_store(chosen)
    click.echo(f"database: {chosen or 'the default (DELENTIA_HOME)'}")
    waiting = sorted(store.list(status="PENDING", limit=100), key=lambda a: a.created_at)         # oldest first
    if not waiting:
        click.echo("Nothing is waiting for you.")
        return
    done = {"approved": 0, "rejected": 0, "skipped": 0}
    for number, action in enumerate(waiting, 1):
        click.echo("")
        click.echo(click.style(f"[{number}/{len(waiting)}] {action.approval_id}", bold=True))
        click.echo(_describe_action(action))
        answer = click.prompt("approve = a, reject = r, skip = s", type=click.Choice(["a", "r", "s"]), default="s", show_default=True)
        if answer == "s":
            done["skipped"] += 1
            continue
        decision = "APPROVED" if answer == "a" else "REJECTED"
        try:
            signed = sign_decision(key_path, action.approval_id, action.action_sha256, decision)
            decided = store.decide(action.approval_id, decision, signed["public_key_hex"], signed["signature_hex"])
        except ApprovalError as exc:
            click.echo(click.style(f"  not recorded: {exc}", fg="red"))
            continue
        done["approved" if decision == "APPROVED" else "rejected"] += 1
        click.echo(f"  recorded: {decided.status}" + ("  (now press Run the approved action in the Desk, Approvals page)" if decided.status == "APPROVED" else ""))
    click.echo("")
    click.echo(f"approved {done['approved']}, rejected {done['rejected']}, skipped {done['skipped']}")


@approvals_group.command("first-device-code")
@click.option("--host-dir", default=None, help="The folder made by scripts/local_host.py (default %USERPROFILE%/delentia-host). Its database is used, so DELENTIA_HOME need not be set.")
@click.option("--db", default=None, help="Persistence DB (overrides --host-dir).")
@click.option("--hold", is_flag=True, help="Keep the window open until Enter is pressed (the Desk opens this command in its own window so you can read the code).")
def approvals_first_device_code(host_dir: Optional[str], db: Optional[str], hold: bool) -> None:
    """Print a one-time code that lets the FIRST approval device (Windows Hello) be added from the Desk, with no key to create.

    Only works while nobody can approve yet. Valid 10 minutes, 5 tries, used once. Type it into Desk -> Settings -> Approval devices while adding your computer."""
    from rct_control_plane import first_device
    chosen = db or (_host_database(host_dir) if (host_dir or not os.environ.get("DELENTIA_HOME")) else None)
    store = _approval_store(chosen)
    try:
        issued = first_device.FirstDeviceStore(store._persistence).issue()
    except first_device.FirstDeviceError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    minutes = issued["ttl_seconds"] // 60
    click.echo("")
    click.echo(f"   Your one-time code:   {click.style(issued['display'], bold=True, fg='green')}")
    click.echo("")
    click.echo(f"   Valid for {minutes} minutes, 5 tries, one use. Only you see this: it is not stored anywhere in clear.")
    click.echo("   Next: open the Desk (`delentia desk`) -> Settings -> Approval devices -> type a name for this computer, type the code, press Add this device.")
    click.echo("   Windows Hello will ask for your face, fingerprint or PIN, and this computer becomes your first approver.")
    click.echo(f"   database: {chosen or 'the default (DELENTIA_HOME)'}")
    if hold:
        click.echo("")
        try:
            input("   Keep this window open while you type the code in the Delentia page. Press Enter here when you are done. ")
        except EOFError:
            pass


@approvals_group.command("reject")
@click.argument("approval_id")
@click.option("--key", "key_path", required=True, help="Approver private key (PEM).")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def approvals_reject(approval_id: str, key_path: str, db: Optional[str]) -> None:
    """Sign and record rejection of one paused action (local DB)."""
    _decide_locally(approval_id, key_path, "REJECTED", db)


@approvals_group.command("architect-token")
@click.option("--key", "key_path", required=True, help="Approver private key (PEM).")
@click.option("--key-id", required=True, help="The key_id listed in the Worker's FDIA_ARCHITECT_KEYS_JSON.")
@click.option("--action", "action_name", required=True, help="Exact action_name the caller will evaluate.")
@click.option("--payload", default="", help="Exact target_payload (or caller_context) the caller will send.")
@click.option("--ttl", default=900, show_default=True, type=int, help="Seconds until it expires (max 86400).")
def approvals_architect_token(key_path: str, key_id: str, action_name: str, payload: str, ttl: int) -> None:
    """Sign an Architect token for evaluate_fdia (delentia-mcp-ecosystem)."""
    from rct_control_plane.approvals import sign_architect_token
    click.echo(sign_architect_token(key_path, key_id, action_name, payload, ttl))


@approvals_group.command("architect-key-entry")
@click.option("--key", "key_path", required=True, help="Approver private key (PEM).")
@click.option("--key-id", required=True)
@click.option("--role", default="Chief_Architect", show_default=True)
def approvals_architect_key_entry(key_path: str, key_id: str, role: str) -> None:
    """Print the public-key entry for the Worker's FDIA_ARCHITECT_KEYS_JSON."""
    from rct_control_plane.approvals import architect_key_entry
    click.echo(json.dumps(architect_key_entry(key_path, key_id, role)))


@cli.group("experiments")
def experiments_group():
    """
    RCTDB experiments: every governed agent episode is recorded as a run
    (Round 48), grouped by goal, so repeated attempts can be compared.

    Examples:
        delentia experiments list
        delentia experiments compare governed-loop:<hash>
    """
    pass


@experiments_group.command("list")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
@click.option("--limit", default=20, show_default=True, type=int)
def experiments_list(db: Optional[str], limit: int) -> None:
    """Experiments with their run counts, most recent first."""
    persistence = _audit_db(db)
    with persistence._connect() as conn:
        rows = conn.execute(
            "SELECT e.id, e.name, COUNT(r.id), MAX(r.timestamp) FROM experiments e "
            "LEFT JOIN experiment_runs r ON r.experiment_id = e.id GROUP BY e.id "
            "ORDER BY MAX(r.timestamp) DESC LIMIT ?", (limit,),
        ).fetchall()
    if not rows:
        click.echo("No experiments recorded yet.")
        return
    for exp_id, name, runs, last in rows:
        click.echo(f"{exp_id}  runs={runs}  last={last}  {name[:70]}")


@experiments_group.command("compare")
@click.argument("experiment_id")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def experiments_compare(experiment_id: str, db: Optional[str]) -> None:
    """First run vs latest run for every numeric metric (JSON)."""
    persistence = _audit_db(db)
    runs = persistence.get_experiment_runs(experiment_id)
    click.echo(json.dumps({"experiment_id": experiment_id, "runs": len(runs),
                           "first_vs_last": persistence.compare_experiment_runs(experiment_id)}, indent=2))


@cli.group("sovereignty")
def sovereignty_group():
    """
    Data residency: which model endpoints a prompt may be sent to (Round 52).

    A policy turns enforcement on. Every model call the agent makes is then checked
    before it is sent: a call to an endpoint outside the allowed regions is blocked
    (the episode ends with stopped_reason residency_blocked and nothing leaves), and
    personal data in a permitted cross-border call is blocked or replaced.

    Examples:
        delentia sovereignty set --region TH
        delentia sovereignty set --region TH --allow-cross-border --pii redact --legal-basis "PDPA s.28 consent"
        delentia sovereignty show
        delentia sovereignty check "Call 081-234-5678 about invoice 42"
    """
    pass


@sovereignty_group.command("show")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table")
def sovereignty_show(output: str) -> None:
    """The active policy and where the selected model would send data."""
    from rct_control_plane import residency
    info = residency.describe()
    if output == "json":
        click.echo(json.dumps(info, indent=2, ensure_ascii=False))
        return
    policy = info["policy"]
    click.echo(f"model     {info['model']}  ->  {info['hosting']['operator']} ({info['hosting']['kind']}, {info['hosting']['region']})")
    if policy is None:
        click.echo(click.style("policy    NONE: " + info["warning"], fg="yellow"))
        return
    click.echo(f"policy    home={policy['home_region']} allowed={policy['allowed_regions']} cross-border="
               f"{'allowed' if policy['allow_cross_border'] else 'not allowed'} pii={policy['pii_policy']}")
    if policy["legal_basis"]:
        click.echo(f"basis     {policy['legal_basis']}")
    verdict = "ALLOWED" if info["would_be_allowed"] else "BLOCKED"
    click.echo(click.style(f"selected model would be {verdict}: {info['reason']}", fg="green" if info["would_be_allowed"] else "red"))


@sovereignty_group.command("set")
@click.option("--region", required=True, help="Home region, two-letter country code (e.g. TH).")
@click.option("--allow-region", "allow_regions", multiple=True, help="Another region calls may reach (repeatable).")
@click.option("--allow-cross-border/--no-cross-border", default=False, show_default=True,
              help="Allow calls to endpoints outside the allowed regions (e.g. OpenRouter).")
@click.option("--pii", "pii_policy", type=click.Choice(["block", "redact", "allow"]), default="block", show_default=True,
              help="What to do with personal data in a permitted cross-border call.")
@click.option("--legal-basis", default="", help="Recorded with every decision, e.g. 'PDPA s.28: consent + safeguards'.")
@click.option("--tenant", "tenant_id", default="default")
def sovereignty_set(region: str, allow_regions: tuple, allow_cross_border: bool, pii_policy: str, legal_basis: str,
                    tenant_id: str) -> None:
    """Write ~/.delentia/sovereignty.json (environment variables override it)."""
    from core.regional_adapter.sovereignty import SovereigntyPolicy, validate_region
    from rct_control_plane import residency
    try:
        policy = SovereigntyPolicy(
            home_region=validate_region(region), allowed_regions=[validate_region(region), *[validate_region(r) for r in allow_regions]],
            allow_cross_border=allow_cross_border, pii_policy=pii_policy, legal_basis=legal_basis, tenant_id=tenant_id)
    except ValueError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    path = residency.save_policy(policy)
    click.echo(f"Saved policy to {path}. Enforcement is on: " + ("cross-border calls are allowed" if allow_cross_border
                                                                  else "no call may leave the allowed regions"))


@sovereignty_group.command("check")
@click.argument("text")
def sovereignty_check(text: str) -> None:
    """Would this text be sent to the selected model under the active policy? (Nothing is sent.)"""
    from core.regional_adapter.sovereignty import evaluate_call, scan_text
    from rct_control_plane import residency
    from rct_control_plane.llm_provider import get_default_provider
    policy = residency.load_policy()
    found = scan_text(text)
    click.echo(f"personal data found: {found or 'none'}")
    if policy is None:
        click.echo(click.style("No policy is set: this text would be sent as it is.", fg="yellow"))
        return
    decision = evaluate_call(policy, residency.hosting_for_provider(get_default_provider()), text)
    click.echo(f"{decision.action.upper()}: {decision.reason}")


@cli.group("jitna")
def jitna_group():
    """
    .jitna files: JITNA packets and the 6-field language as a signed file (Round 52).

    A .jitna file can be sent over any network or carried on any medium; the receiver
    needs only the sender's public key to check it. Signed is not encrypted: anyone
    holding the file can read it.

    Examples:
        delentia jitna keygen --out ~/.delentia/keys/jitna.pem
        delentia jitna pack --language intent.txt --source planner --target worker --key ~/.delentia/keys/jitna.pem -o task.jitna
        delentia jitna verify task.jitna --trust <sender public key hex>
        delentia jitna unpack task.jitna
    """
    pass


@jitna_group.command("keygen")
@click.option("--out", "out_path", required=True, help="Where to write the signing key (outside the repo).")
def jitna_keygen(out_path: str) -> None:
    """Create an Ed25519 key for signing .jitna files; publish the public key."""
    from rct_control_plane import jitna_file
    try:
        public_hex = jitna_file.generate_key_file(out_path)
    except jitna_file.JitnaFileError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"private key : {Path(out_path).expanduser()}")
    click.echo(f"public key  : {public_hex}  (give this to receivers; they pass it as --trust)")


@jitna_group.command("pack")
@click.option("--language", "language_path", type=click.Path(exists=True, dir_okay=False), required=True,
              help="Text file with I:, D:, Δ:, A:, R:, M: lines (I is required).")
@click.option("--source", required=True, help="Sending agent id.")
@click.option("--target", required=True, help="Receiving agent id.")
@click.option("--key", "key_path", type=click.Path(exists=True, dir_okay=False), required=True, help="Signing key from `jitna keygen`.")
@click.option("--correlation-id", default=None)
@click.option("--priority", type=click.IntRange(1, 5), default=3, show_default=True)
@click.option("-o", "--out", "out_path", required=True, help="Output file; must end in .jitna")
def jitna_pack(language_path: str, source: str, target: str, key_path: str, correlation_id: Optional[str],
               priority: int, out_path: str) -> None:
    """Sign a JITNA-language intent and write it as a .jitna file."""
    from rct_control_plane import jitna_file
    try:
        language = jitna_file.parse_language(Path(language_path).read_text(encoding="utf-8"))
        key = jitna_file.load_key_file(key_path)
        envelope = jitna_file.pack_language(language, source, target, key, correlation_id=correlation_id, priority=priority)
        written = jitna_file.write_file(envelope, out_path)
    except jitna_file.JitnaFileError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"wrote {written} ({written.stat().st_size} bytes), signed by {envelope['sender']['fingerprint'][:16]}")


@jitna_group.command("verify")
@click.argument("path", type=click.Path(exists=True, dir_okay=False))
@click.option("--trust", "trusted", multiple=True, help="Public key hex (or fingerprint) you trust; repeatable.")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table")
def jitna_verify(path: str, trusted: tuple, output: str) -> None:
    """Check a .jitna file. Exit 0 only if it is valid AND every signer is trusted; exit 1 if invalid; exit 3 if valid but a signer is not one you trust."""
    from rct_control_plane import jitna_file
    try:
        report = jitna_file.verify(jitna_file.read_file(path), trusted)
    except jitna_file.JitnaFileError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    if output == "json":
        click.echo(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    else:
        click.echo(f"sender   {report.sender_fingerprint[:16]}   created {report.created}")
        for pk in report.packets:
            click.echo(f"  packet {pk.packet_id[:8]}  {pk.source} -> {pk.target}  {pk.message_type}  signature {'ok' if pk.signature_valid else 'BAD'}")
        for problem in report.problems:
            click.echo(click.style(f"  problem: {problem}", fg="red"))
        if report.valid and report.trusted:
            click.echo(click.style("VALID and TRUSTED", fg="green"))
        elif report.valid:
            click.echo(click.style("VALID but NOT TRUSTED: the signatures are intact, but you have not said you trust "
                                   f"{', '.join(k[:16] for k in report.untrusted_keys)} (use --trust)", fg="yellow"))
        else:
            click.echo(click.style("INVALID", fg="red"))
    if not report.valid:
        sys.exit(1)
    if not report.trusted:
        sys.exit(3)


@jitna_group.command("unpack")
@click.argument("path", type=click.Path(exists=True, dir_okay=False))
@click.option("--trust", "trusted", multiple=True, help="Public key hex (or fingerprint) you trust; repeatable.")
@click.option("--allow-untrusted", is_flag=True, help="Print the content even if no signer is trusted (the signatures must still be valid).")
def jitna_unpack(path: str, trusted: tuple, allow_untrusted: bool) -> None:
    """Print the JITNA language each packet carries, but only from a file that verifies."""
    from rct_control_plane import jitna_file
    try:
        envelope = jitna_file.read_file(path)
        report = jitna_file.verify(envelope, trusted)
    except jitna_file.JitnaFileError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    if not report.valid:
        click.echo(click.style("Refusing to unpack: " + "; ".join(report.problems), fg="red"), err=True)
        sys.exit(1)
    if not report.trusted and not allow_untrusted:
        click.echo(click.style("Refusing to unpack: no trusted signer (pass --trust <public key>, or --allow-untrusted to read it anyway)",
                               fg="yellow"), err=True)
        sys.exit(3)
    for packet_id, language in jitna_file.languages(envelope):
        click.echo(f"# packet {packet_id}")
        click.echo(jitna_file.format_language(language))


@cli.group("growth")
def growth_group():
    """
    MEE growth and the Intent Loop's "smarter, faster, cheaper with use" (Round 51).

    Examples:
        delentia growth show
        delentia growth evolution --namespace desk
    """
    pass


@growth_group.command("show")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def growth_show(db: Optional[str]) -> None:
    """G, resilience and episodes for every user/agent namespace."""
    persistence = _audit_db(db)
    with persistence._connect() as conn:
        rows = conn.execute("SELECT key, value FROM states WHERE namespace = 'mee_growth' ORDER BY updated_at DESC").fetchall()
    if not rows:
        click.echo("No growth recorded yet (run a governed episode first).")
        return
    for key, value in rows:
        data = json.loads(value)
        session = data.get("session", {})
        click.echo(f"{key}  G={session.get('g_current')}  R={session.get('resilience')}  "
                   f"episodes={data.get('episodes')}  verified={data.get('verified_episodes')}")


@growth_group.command("evolution")
@click.option("--namespace", default="desk", show_default=True)
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def growth_evolution(namespace: str, db: Optional[str]) -> None:
    """For each goal verified at least twice: first run vs latest (JSON)."""
    from rct_control_plane.intent_loop import evolution_report
    click.echo(json.dumps(evolution_report(_audit_db(db), namespace), indent=2, ensure_ascii=False))


@cli.group("memory")
def memory_group():
    """
    What the agent knows about you. This is D in F = D^I x A.

    Examples:
        delentia memory add "The staging database is stg-db-1"
        delentia memory list --namespace desk
    """
    pass


@memory_group.command("add")
@click.argument("content")
@click.option("--namespace", default="desk", show_default=True)
@click.option("--type", "memory_type", default="fact", show_default=True,
              type=click.Choice(["fact", "preference", "goal", "event", "skill", "conversation"]))
@click.option("--importance", default=0.7, show_default=True, type=float)
@click.option("--pin", is_flag=True, help="A standing rule: show it to every episode of this namespace, whatever the goal (at most 20 per namespace, 5 are shown).")
@click.option("--valid-from", default=None, help="The memory counts from this date or time on (ISO, e.g. 2026-11-01 or 2026-11-01T09:00:00+07:00; no zone = UTC).")
@click.option("--valid-to", default=None, help="The memory stops counting at this date or time (exclusive). It stays on disk and in the history; it is no longer shown to the model.")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_add(content: str, namespace: str, memory_type: str, importance: float, pin: bool, valid_from: Optional[str], valid_to: Optional[str], db: Optional[str]) -> None:
    """Store a fact. Do not store secrets: recalled text is placed in the model's prompt."""
    import asyncio
    from rct_control_plane.agent_memory import AgentMemory, MemoryType
    persistence = _audit_db(db)
    try:
        memory_id = asyncio.run(AgentMemory(namespace, persistence).store(content, MemoryType(memory_type), importance=importance, valid_from=valid_from, valid_to=valid_to))
    except ValueError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"stored {memory_id} in namespace {namespace}")
    from rct_control_plane import memory_replace
    for hint in [h for h in memory_replace.likely_replaced(persistence, namespace, content) if h["id"] != memory_id][:2]:
        click.echo(click.style(f"  this may replace {hint['id']} ({hint['score']}): {hint['content'][:90]}", fg="yellow"))
        click.echo(f"    if it does: delentia memory replace {hint['id']} \"<the new text>\" --namespace {namespace}   (the old one is kept, no longer recalled)")
    if pin:
        result = persistence.pin_memory(memory_id, namespace, True, by="cli")
        click.echo(("pinned: every episode of this namespace will be shown it" if result["ok"] else f"not pinned: {result['reason']}"))


@memory_group.command("replace")
@click.argument("old_id")
@click.argument("content")
@click.option("--namespace", default="desk", show_default=True)
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_replace_command(old_id: str, content: str, namespace: str, db: Optional[str]) -> None:
    """The new text is the current version of OLD_ID. The old memory is kept on disk and in the history but no longer recalled; a pinned rule stays pinned."""
    import asyncio
    from rct_control_plane import memory_replace
    from rct_control_plane.agent_memory import AgentMemory
    try:
        done = asyncio.run(memory_replace.replace(AgentMemory(namespace, _audit_db(db)), old_id, content, by="cli"))
    except memory_replace.ReplaceError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"{done['old_id']} replaced by {done['new_id']}" + ("; the pin moved to the new one" if done["pin_moved"] else ""))


@memory_group.command("list")
@click.option("--namespace", default="desk", show_default=True)
@click.option("--expired", "show_expired", is_flag=True, help="Also list memories outside their validity window (marked).")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_list(namespace: str, show_expired: bool, db: Optional[str]) -> None:
    from rct_control_plane import memory_validity
    for item in _audit_db(db).list_memories(namespace, include_expired=show_expired):
        window = memory_validity.describe(item)
        click.echo(f"{item['id']}  [{item['memory_type']}]{'  PINNED' if item.get('pinned_at') else ''}{'  (' + window + ')' if window else ''}  used={item['accessed_count']}  {item['content'][:100]}")


@memory_group.command("pin")
@click.argument("memory_id")
@click.option("--namespace", default="desk", show_default=True)
@click.option("--i-reviewed-it", "reviewed", is_flag=True, help="Needed only for a memory that was stored after text from outside was read.")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_pin(memory_id: str, namespace: str, reviewed: bool, db: Optional[str]) -> None:
    """Make a memory a standing rule: it is shown to every episode of this namespace, whatever the goal."""
    result = _audit_db(db).pin_memory(memory_id, namespace, True, by="cli", allow_tainted=reviewed)
    click.echo(result["reason"] if result["ok"] else click.style(f"Error: {result['reason']}", fg="red"), err=not result["ok"])
    if not result["ok"]:
        sys.exit(1)


@memory_group.command("unpin")
@click.argument("memory_id")
@click.option("--namespace", default="desk", show_default=True)
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_unpin(memory_id: str, namespace: str, db: Optional[str]) -> None:
    """Stop showing a memory to every episode (it stays a normal memory)."""
    result = _audit_db(db).pin_memory(memory_id, namespace, False, by="cli")
    click.echo(result["reason"] if result["ok"] else click.style(f"Error: {result['reason']}", fg="red"), err=not result["ok"])
    if not result["ok"]:
        sys.exit(1)


@memory_group.command("calibrate")
@click.option("--model", "model_name", default=None, help="Embedding model to measure (default: DELENTIA_MEMORY_EMBED_MODEL or nomic-embed-text).")
@click.option("--write", is_flag=True, help="Save the result so `relevance` (what D reads) is calibrated for this model.")
def memory_calibrate(model_name: Optional[str], write: bool) -> None:
    """Measure an embedding model's cosine scale on a neutral English and Thai sample, and say whether it reads Thai."""
    from rct_control_plane import memory_embeddings
    report = memory_embeddings.calibrate(model_name, write=write)
    if "error" in report:
        click.echo(click.style(f"Error: {report['error']}", fg="red"), err=True)
        sys.exit(1)
    click.echo(json.dumps(report, indent=2, ensure_ascii=False))
    if not write:
        click.echo("(not saved: add --write to calibrate relevance for this model)")


@memory_group.command("revoke")
@click.argument("memory_id")
@click.option("--namespace", default="desk", show_default=True)
@click.option("--reason", default="", help="why (kept in the audit trail)")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_revoke(memory_id: str, namespace: str, reason: str, db: Optional[str]) -> None:
    """Stop the agent using a memory. The row stays on disk for the audit (Zero-Delete); nothing recalls it again."""
    if not _audit_db(db).revoke_memory(memory_id, namespace, reason):
        click.echo(click.style(f"Error: no live memory {memory_id!r} in namespace {namespace!r}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"revoked {memory_id} in namespace {namespace} (kept on disk; no longer recalled)")


@memory_group.group("log")
def memory_log_group():
    """The memory event log (opt-in, DELENTIA_MEMORY_EVENTLOG=1): history, time travel, and the check against the audit chain."""


@memory_log_group.command("stats")
@click.option("--namespace", default="desk", show_default=True)
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_log_stats(namespace: str, db: Optional[str]) -> None:
    from rct_control_plane import memory_eventlog
    click.echo(json.dumps({"enabled": memory_eventlog.enabled(), **memory_eventlog.MemoryEventLog(_audit_db(db)).stats(namespace)}, indent=2, ensure_ascii=False))


@memory_log_group.command("verify")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_log_verify(db: Optional[str]) -> None:
    """Recompute every event and checkpoint hash, then check the heads that were written into the audit chain. Exit 1 on any problem."""
    from rct_control_plane import memory_eventlog
    log = memory_eventlog.MemoryEventLog(_audit_db(db))
    chain, anchors = log.verify(), log.verify_anchors()
    click.echo(json.dumps({"chain": chain, "anchors": anchors}, indent=2, ensure_ascii=False))
    if not (chain["ok"] and anchors["ok"]):
        sys.exit(1)


@memory_log_group.command("anchor")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_log_anchor(db: Optional[str]) -> None:
    """Write the current head of the memory log into the audit chain now."""
    from rct_control_plane import memory_eventlog
    click.echo(json.dumps(memory_eventlog.MemoryEventLog(_audit_db(db)).anchor(), indent=2))


@memory_log_group.command("at")
@click.option("--namespace", default="desk", show_default=True)
@click.option("--seq", type=int, default=None, help="the state after this event")
@click.option("--time", "at_time", default=None, help="the state at this moment (ISO 8601)")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_log_at(namespace: str, seq: Optional[int], at_time: Optional[str], db: Optional[str]) -> None:
    """What this person's memory held at an earlier moment."""
    from rct_control_plane import memory_eventlog
    log = memory_eventlog.MemoryEventLog(_audit_db(db))
    if at_time:
        seq = log.seq_at_time(namespace, at_time)
    for item in log.fold(namespace, seq).values():
        click.echo(f"{item['id']}  [{item.get('memory_type')}]  {str(item.get('content'))[:100]}")


@memory_log_group.command("history")
@click.option("--namespace", default="desk", show_default=True)
@click.option("--limit", default=30, show_default=True)
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_log_history(namespace: str, limit: int, db: Optional[str]) -> None:
    from rct_control_plane import memory_eventlog
    for e in memory_eventlog.MemoryEventLog(_audit_db(db)).history(namespace, limit):
        click.echo(f"{e['seq']:>6}  {e['at'][:19]}  {e['kind']:<7} {e['memory_id']}  {e['preview']}")


@memory_group.command("inventory")
@click.argument("namespace")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_inventory(namespace: str, db: Optional[str]) -> None:
    """What holds one person's text: sealed and plaintext events, table rows, and every other table with their namespace. Read-only."""
    from rct_control_plane import memory_erasure
    click.echo(json.dumps(memory_erasure.inventory(_audit_db(db), namespace), indent=2, ensure_ascii=False))


@memory_group.command("export")
@click.argument("namespace")
@click.option("--out", required=True, help="the file to write (it must not exist yet; nothing is overwritten)")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_export(namespace: str, out: str, db: Optional[str]) -> None:
    """Give one person everything this database holds under their namespace, as one JSON file (access and portability).
    For the person at the keyboard: it refuses to run from the agent's shell. The audit trail records the file's hash and counts, never its content."""
    from rct_control_plane import memory_rights
    try:
        report = memory_rights.write_export(_audit_db(db), namespace, out)
    except memory_rights.RightsError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(json.dumps(report, indent=2, ensure_ascii=False))


@memory_group.command("retention")
@click.option("--older-than-days", required=True, type=int, help="the retention period, in whole days (at least 1)")
@click.option("--namespace", default=None, help="one person only (required with --revoke)")
@click.option("--revoke", is_flag=True, help="stop recalling that person's live memories older than the period (soft: the rows stay; NOT erasure)")
@click.option("--include-pinned", is_flag=True, help="with --revoke: revoke pinned rules too")
@click.option("--confirm", default=None, help="with --revoke: type the namespace again")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_retention(older_than_days: int, namespace: Optional[str], revoke: bool, include_pinned: bool, confirm: Optional[str], db: Optional[str]) -> None:
    """What is older than a retention period you choose, per person (a report; nothing changes). With --revoke, soft-revoke one person's old memories.
    Revoking is not erasure: the text stays in the database until a signed `delentia memory erase`. Refuses to run from the agent's shell."""
    from rct_control_plane import memory_rights
    try:
        memory_rights.refuse_in_agent_shell()
        if revoke:
            if not namespace or confirm != namespace:
                raise memory_rights.RightsError("--revoke needs --namespace and --confirm repeating it exactly")
            report = memory_rights.retention_revoke(_audit_db(db), namespace, older_than_days, include_pinned=include_pinned)
        else:
            report = memory_rights.retention_report(_audit_db(db), older_than_days, namespace)
    except memory_rights.RightsError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(json.dumps(report, indent=2, ensure_ascii=False))


@memory_group.command("erase-request")
@click.argument("namespace")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_erase_request(namespace: str, db: Optional[str]) -> None:
    """Print what an approver must sign to erase this person: the person and the current head of the memory log. Sign it on the approver's own device with `memory erase-sign`."""
    from rct_control_plane import memory_erasure, memory_eventlog
    head = memory_eventlog.MemoryEventLog(_audit_db(db)).head()
    click.echo(json.dumps({"namespace": namespace, "head_hash": head["hash"], "head_seq": head["seq"], "message": memory_erasure.erase_message(namespace, head["hash"]).decode("utf-8"),
                           "inventory": memory_erasure.inventory(_audit_db(db), namespace), "warning": "erasure is irreversible; the head changes with every new memory, so sign and run `memory erase` promptly"}, indent=2, ensure_ascii=False))


@memory_group.command("erase-sign")
@click.argument("namespace")
@click.argument("head_hash")
@click.option("--approver-key", required=True, type=click.Path(exists=True), help="the approver's private key (PEM); this command needs no database")
def memory_erase_sign(namespace: str, head_hash: str, approver_key: str) -> None:
    from rct_control_plane import memory_erasure
    click.echo(json.dumps(memory_erasure.sign_erase(approver_key, namespace, head_hash), indent=2))


@memory_group.command("erase")
@click.argument("namespace")
@click.option("--reason", required=True, help="why (kept in the audit trail; do not put personal data here)")
@click.option("--public-key", required=True, help="the approver's public key (hex), on the trusted list")
@click.option("--signature", required=True, help="from `memory erase-sign`, over this person and the current head")
@click.option("--confirm", required=True, help="type the namespace again")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def memory_erase(namespace: str, reason: str, public_key: str, signature: str, confirm: str, db: Optional[str]) -> None:
    """Erase one person's memory by destroying their key. Irreversible. Needs a trusted approver's signature; prints what was NOT erased."""
    from rct_control_plane import memory_erasure
    if confirm != namespace:
        click.echo(click.style("Error: --confirm must repeat the namespace exactly", fg="red"), err=True)
        sys.exit(1)
    try:
        report = memory_erasure.erase_person(_audit_db(db), namespace, reason, public_key, signature)
    except memory_erasure.ErasureError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(json.dumps(report, indent=2, ensure_ascii=False))


@memory_group.command("candidates")
@click.option("--namespace", default=None, help="only this person's suggestions")
@click.option("--status", default="pending", show_default=True, type=click.Choice(["pending", "accepted", "dismissed", "expired"]))
@click.option("--db", default=None)
def memory_candidates(namespace: Optional[str], status: str, db: Optional[str]) -> None:
    """Things the runtime offered to remember (from a person's own words); nothing is kept until it is accepted."""
    from rct_control_plane.memory_nudge import MemoryCandidates
    for c in MemoryCandidates(_audit_db(db)).list(namespace, status):
        click.echo(f"{c['id']}  {c['namespace']:<22} [{c['kind']}]  {c['text']}")


def _candidate_action(action: str, candidate_id: str, namespace: Optional[str], db: Optional[str]) -> None:
    from rct_control_plane.memory_nudge import MemoryCandidates
    try:
        done = getattr(MemoryCandidates(_audit_db(db)), action)(candidate_id, namespace)
    except ValueError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(("remembered: " + done["text"]) if action == "accept" else f"{candidate_id}: dismissed")


@memory_group.command("accept")
@click.argument("candidate_id")
@click.option("--namespace", default=None)
@click.option("--db", default=None)
def memory_accept(candidate_id: str, namespace: Optional[str], db: Optional[str]) -> None:
    """Keep a suggestion as a memory."""
    _candidate_action("accept", candidate_id, namespace, db)


@memory_group.command("dismiss")
@click.argument("candidate_id")
@click.option("--namespace", default=None)
@click.option("--db", default=None)
def memory_dismiss(candidate_id: str, namespace: Optional[str], db: Optional[str]) -> None:
    """Throw a suggestion away."""
    _candidate_action("dismiss", candidate_id, namespace, db)


@cli.command("algorithms")
def algorithms_command() -> None:
    """The 41 algorithms as pipeline stages, and what each one needs."""
    from rct_control_plane import algorithm_pipeline as ap
    click.echo(f"{len(ap.AlgorithmPipeline.algorithm_ids())} algorithms, "
               f"pipeline {'ON' if os.environ.get('DELENTIA_ALGORITHM_PIPELINE') in ('1', 'true', 'yes') else 'off'} in this shell")
    for stage in ap.STAGES:
        for a in (x for x in ap.ADAPTERS if x.stage == stage):
            needs = ",".join(n for n, on in (("model", a.llm), ("network", a.network), ("files", a.writes)) if on) or "-"
            click.echo(f"{stage:10} {a.algo_id:8} {a.name:40} needs={needs}")


@cli.group("audit-chain")
def audit_chain_group():
    """
    Tamper-evident audit trail (Round 48, tier A1).

    Every audit_trail row is hash-chained; with DELENTIA_AUDIT_SIGNING_KEY set
    each link is also Ed25519-signed. `verify` recomputes the whole chain.
    (`delentia audit <intent_id>` is the older per-intent audit viewer.)

    Examples:
        delentia audit-chain verify
        delentia audit-chain verify --pubkey <hex>
        delentia audit-chain head          (value to publish outside the host)
        delentia audit-chain keygen --out ~/.delentia/keys/audit-signer.pem
        delentia audit-chain anchor --url <witness> --key-id <id>         (tier A3)
        delentia audit-chain check-anchors --url <witness> --key-id <id>
    """
    pass


def _audit_db(db: Optional[str]):
    """The kernel's persistence by default. Before Round 55 this opened control_plane.db while the agent writes its audit trail, memory,
    growth ledger and approvals to agentic.db, so `delentia audit-chain verify` reported an empty chain as OK and `delentia memory add`
    stored facts the agent never recalled (found by verifying a real container's audit trail)."""
    from rct_control_plane.data_home import agentic_db_path
    from rct_control_plane.persistence import ControlPlanePersistence
    return ControlPlanePersistence(db_path=db or agentic_db_path())


@audit_chain_group.command("verify")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
@click.option("--pubkey", default=None, help="Expected signer public key hex (or DELENTIA_AUDIT_PUBKEY).")
@click.option("--output", "-o", type=click.Choice(["json", "table"]), default="table", help="Output format")
def audit_chain_verify(db: Optional[str], pubkey: Optional[str], output: str) -> None:
    """Recompute every link; exit 1 on the first break."""
    from rct_control_plane import audit_chain
    persistence = _audit_db(db)
    with persistence._connect() as conn:
        report = audit_chain.verify_audit_chain(conn, public_key_hex=pubkey)
    if output == "json":
        click.echo(json.dumps(report.to_dict(), indent=2))
    else:
        status = click.style("OK", fg="green") if report.ok else click.style("BROKEN", fg="red")
        click.echo(f"chain      : {status}")
        click.echo(f"rows       : {report.chained_rows} chained, {report.signed_rows} signed, "
                   f"{report.legacy_unchained_rows} legacy (written before the chain existed)")
        click.echo(f"head       : seq={report.head_seq} hash={report.head_hash}")
        if not report.ok:
            click.echo(f"first break: seq={report.first_bad_seq} - {report.reason}")
    if not report.ok:
        sys.exit(1)


@audit_chain_group.command("head")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def audit_chain_head(db: Optional[str]) -> None:
    """Print the latest chain position and hash (JSON)."""
    from rct_control_plane import audit_chain
    persistence = _audit_db(db)
    with persistence._connect() as conn:
        click.echo(json.dumps(audit_chain.chain_head(conn)))


@audit_chain_group.command("keygen")
@click.option("--out", "out_path", required=True, help="Where to write the signing key (outside the repo).")
def audit_chain_keygen(out_path: str) -> None:
    """Create the audit signing key; then set DELENTIA_AUDIT_SIGNING_KEY to its path."""
    from rct_control_plane import audit_chain
    try:
        public_hex = audit_chain.generate_signing_key(out_path)
    except ValueError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"private key : {Path(out_path).expanduser()}")
    click.echo(f"public key  : {public_hex}  (publish this; verifiers pass it as --pubkey)")
    click.echo(f"then set {audit_chain.SIGNING_KEY_ENV}={Path(out_path).expanduser()} for the API process")


@audit_chain_group.command("anchor")
@click.option("--url", required=True, help="Witness base URL (the fdia Worker), e.g. https://delentia-fdia-mcp.<account>.workers.dev")
@click.option("--key-id", required=True, help="Key id the witness knows the public key under (AUDIT_ANCHOR_KEYS_JSON).")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def audit_chain_anchor(url: str, key_id: str, db: Optional[str]) -> None:
    """Sign the current chain head and publish it to the outside witness (tier A3)."""
    import httpx
    from rct_control_plane import audit_chain
    persistence = _audit_db(db)
    try:
        with persistence._connect() as conn:
            body = audit_chain.sign_anchor(conn, key_id)
    except ValueError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    resp = httpx.post(f"{url.rstrip('/')}/v1/audit/anchor", json=body, timeout=20.0)
    click.echo(json.dumps({"status": resp.status_code, **resp.json()}))
    if resp.status_code not in (200, 201):
        sys.exit(1)


def _print_witness_entry(key_id: str, public_hex: str) -> None:
    entry = {"key_id": key_id, "public_key_hex": public_hex}
    click.echo("Add this object to the witness's AUDIT_ANCHOR_KEYS_JSON (the fdia Worker's variable; it is a JSON array of such objects):")
    click.echo(json.dumps(entry))
    click.echo("A new key must be registered BEFORE its first anchor, or the witness refuses it. Registering is a deploy of the Worker: "
               "do it yourself (npx wrangler deploy from delentia-mcp/ecosystem/packages/fdia) after editing the variable.")


@audit_chain_group.command("witness-entry")
@click.option("--key-id", required=True, help="The id the runtime will anchor under (DELENTIA_AUDIT_ANCHOR_KEY_ID).")
@click.option("--pubkey", default=None, help="Public key hex; default: derived from DELENTIA_AUDIT_SIGNING_KEY.")
def audit_chain_witness_entry(key_id: str, pubkey: Optional[str]) -> None:
    """Print the JSON entry that registers this host's audit signing key at the witness (tier A3)."""
    from rct_control_plane import audit_chain
    public_hex = (pubkey or "").strip().lower()
    if not public_hex:
        key = audit_chain.load_signing_key()
        if key is None:
            click.echo(click.style(f"Error: pass --pubkey or set {audit_chain.SIGNING_KEY_ENV}", fg="red"), err=True)
            sys.exit(1)
        public_hex = audit_chain._public_hex(key)
    _print_witness_entry(key_id, public_hex)


@audit_chain_group.command("anchor-all")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def audit_chain_anchor_all(db: Optional[str]) -> None:
    """Sign the chain head once and publish it to EVERY configured witness (DELENTIA_AUDIT_WITNESSES). Exit 1 if none received it."""
    from rct_control_plane import audit_witness
    persistence = _audit_db(db)
    try:
        with persistence._connect() as conn:
            results = audit_witness.anchor_all(conn)
    except (audit_witness.WitnessError, ValueError) as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    if not results:
        click.echo(click.style("Error: no witness is configured (DELENTIA_AUDIT_WITNESSES)", fg="red"), err=True)
        sys.exit(1)
    for r in results:
        click.echo(f"{'ok  ' if r['ok'] else 'FAIL'} {r['witness']}: {r['detail']}")
    if not any(r["ok"] for r in results):
        sys.exit(1)


@audit_chain_group.command("witness-status")
@click.option("--db", default=None)
def audit_chain_witness_status(db: Optional[str]) -> None:
    """How well is the log protected RIGHT NOW: which witnesses hold a recent head, and how many rows are newer than the newest anchor."""
    from rct_control_plane import audit_witness
    with _audit_db(db)._connect() as conn:
        report = audit_witness.status(conn)
    click.echo(json.dumps(report, indent=2))


@audit_chain_group.command("check-witnesses")
@click.option("--db", default=None)
def audit_chain_check_witnesses(db: Optional[str]) -> None:
    """Ask EVERY witness what it holds and compare it with this chain; exit 1 on any mismatch, forged anchor or unreachable witness."""
    from rct_control_plane import audit_witness
    try:
        with _audit_db(db)._connect() as conn:
            report = audit_witness.check_witnesses(conn)
    except (audit_witness.WitnessError, ValueError) as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(json.dumps(report, indent=2))
    if not report or not all(r["ok"] for r in report):
        sys.exit(1)


@audit_chain_group.command("export-proof")
@click.option("--db", default=None)
@click.option("--from-seq", default=1, type=int, show_default=True)
@click.option("--to-seq", default=None, type=int)
@click.option("--hashes-only", is_flag=True, help="Leave out the recorded content (links and signatures only): for sharing without exposing what happened.")
@click.option("--out", required=True, help="Where to write the bundle (JSON).")
def audit_chain_export_proof(db: Optional[str], from_seq: int, to_seq: Optional[int], hashes_only: bool, out: str) -> None:
    """Write a bundle a third party can verify with scripts/verify_audit_bundle.py: no database, no Delentia code."""
    from rct_control_plane import audit_witness
    persistence = _audit_db(db)
    try:
        with persistence._connect() as conn:
            held: list = []
            try:
                for spec in audit_witness.specs_from_env():
                    try:
                        held.append({"name": spec.name, "type": spec.type, **audit_witness.make(spec).fetch()})
                    except audit_witness.WitnessError:
                        continue
            except (audit_witness.WitnessError, ValueError):
                held = []
            bundle = audit_witness.export_proof(conn, from_seq, to_seq, include_content=not hashes_only, witnesses=held)
    except ValueError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    Path(out).write_text(json.dumps(bundle, indent=1, ensure_ascii=False), encoding="utf-8")
    click.echo(f"wrote {out}: rows {bundle['from_seq']}..{bundle['to_seq']}, {len(bundle['witnesses'])} witness(es) consulted. "
               "Verify elsewhere with: python scripts/verify_audit_bundle.py <file> --pubkey <the key you published>")


@audit_chain_group.command("check-anchors")
@click.option("--url", required=True, help="Witness base URL.")
@click.option("--key-id", required=True, help="Key id to check.")
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def audit_chain_check_anchors(url: str, key_id: str, db: Optional[str]) -> None:
    """Check every head anchored at the witness against this chain; exit 1 on any mismatch."""
    import httpx
    from rct_control_plane import audit_chain
    resp = httpx.get(f"{url.rstrip('/')}/v1/audit/anchor/{key_id}", params={"limit": 1000}, timeout=20.0)
    if resp.status_code != 200:
        click.echo(json.dumps({"ok": False, "status": resp.status_code, **resp.json()}))
        sys.exit(1)
    persistence = _audit_db(db)
    with persistence._connect() as conn:
        report = audit_chain.check_anchors(conn, resp.json())
    click.echo(json.dumps(report))
    if not report["ok"]:
        sys.exit(1)


@cli.group("notary")
def notary_group():
    """
    Audit notary: a separate process that holds the signing key (Round 50, tier A2).

    Run it as a different OS user from the agent (or on another machine) so
    the agent can append records but never read the key or rewrite the log.
    The agent's API process finds it through DELENTIA_NOTARY_URL (and
    DELENTIA_NOTARY_TOKEN); every tool call is then recorded before it runs,
    and refused if the notary cannot record it.

    Examples:
        delentia notary keygen --out ~/.delentia-notary/notary.pem
        DELENTIA_NOTARY_KEY=... delentia notary serve --port 8765
        delentia notary verify --pubkey <hex>
        delentia notary head
        delentia notary anchor --url <witness> --key-id delentia-notary-1   (tier A3)
    """
    pass


_DEFAULT_NOTARY_DB = "~/.delentia-notary/notary.db"


def _notary_key(key_path: Optional[str]):
    from rct_control_plane import notary
    path = key_path or os.getenv(notary.NOTARY_KEY_ENV)
    if not path:
        click.echo(click.style(f"Error: pass --key or set {notary.NOTARY_KEY_ENV}", fg="red"), err=True)
        sys.exit(1)
    try:
        return notary.load_key(path)
    except (ValueError, OSError) as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)


@notary_group.command("keygen")
@click.option("--out", "out_path", required=True, help="Where to write the notary key (outside the repo).")
def notary_keygen(out_path: str) -> None:
    """Create the notary's Ed25519 key."""
    from rct_control_plane import notary
    try:
        public_hex = notary.generate_key(out_path)
    except ValueError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"private key : {Path(out_path).expanduser()}  (restrict it to the notary's OS user; on Windows use icacls)")
    click.echo(f"public key  : {public_hex}  (publish this; verifiers pass it as --pubkey)")


@notary_group.command("serve")
@click.option("--db", default=_DEFAULT_NOTARY_DB, show_default=True, help="The notary's own log.")
@click.option("--key", "key_path", default=None, help="Notary key (or DELENTIA_NOTARY_KEY).")
@click.option("--key-id", default="delentia-notary-1", show_default=True, help="Key id written into receipts.")
@click.option("--port", default=8765, show_default=True, type=int, help="Loopback port.")
@click.option("--anchor-url", default=None, envvar="DELENTIA_NOTARY_ANCHOR_URL", help="Witness base URL: anchor the log head on a schedule (tier A3). Or DELENTIA_NOTARY_ANCHOR_URL.")
@click.option("--anchor-key-id", default=None, envvar="DELENTIA_NOTARY_ANCHOR_KEY_ID", help="Key id the witness knows this notary's public key under. Or DELENTIA_NOTARY_ANCHOR_KEY_ID.")
@click.option("--anchor-every", default=3600.0, show_default=True, type=float, envvar="DELENTIA_NOTARY_ANCHOR_EVERY_S", help="Seconds between anchors.")
@click.option("--timestamp-url", default=None, envvar="DELENTIA_NOTARY_TIMESTAMP_URL", help="An RFC 3161 time-stamping authority (for example http://timestamp.digicert.com): the same signed head is time-stamped on the same schedule.")
@click.option("--timestamp-dir", default=None, envvar="DELENTIA_NOTARY_TIMESTAMP_DIR", help="Where the time-stamp tokens are kept (a folder only the notary's OS user can write).")
@click.option("--timestamp-ca", default="", envvar="DELENTIA_NOTARY_TIMESTAMP_CA", help="CA bundle a token must chain to (default: certifi's).")
def notary_serve(db: str, key_path: Optional[str], key_id: str, port: int, anchor_url: Optional[str] = None,
                 anchor_key_id: Optional[str] = None, anchor_every: float = 3600.0, timestamp_url: Optional[str] = None,
                 timestamp_dir: Optional[str] = None, timestamp_ca: str = "") -> None:
    """Serve POST /append and GET /head on 127.0.0.1 (token: DELENTIA_NOTARY_TOKEN)."""
    from rct_control_plane import notary
    if bool(timestamp_url) != bool(timestamp_dir):
        click.echo(click.style("Error: --timestamp-url and --timestamp-dir go together", fg="red"), err=True)
        sys.exit(1)
    key = _notary_key(key_path)
    store = notary.NotaryStore(db, key, key_id)
    server = notary.make_server(store, port=port, token=notary.token_from_env())
    click.echo(f"notary      : http://127.0.0.1:{port}  key_id={key_id}  pubkey={notary.public_hex(key)}")
    click.echo(f"log         : {store.db_path}")
    click.echo(f"agent side  : set {notary.NOTARY_URL_ENV}=http://127.0.0.1:{port} "
               f"(and {notary.NOTARY_TOKEN_ENV} if set here)")
    stop_anchoring = None
    if anchor_url or timestamp_url:
        if not anchor_key_id:
            click.echo(click.style("Error: --anchor-url needs --anchor-key-id" if anchor_url else "Error: --timestamp-url needs --anchor-key-id", fg="red"), err=True)
            sys.exit(1)
        if anchor_url:
            click.echo(f"anchoring   : every {anchor_every:.0f}s to {anchor_url} as {anchor_key_id}")
        if timestamp_url:
            click.echo(f"time-stamps : every {anchor_every:.0f}s from {timestamp_url} into {timestamp_dir}")
        stop_anchoring = notary.start_anchor_loop(
            store.db_path, anchor_key_id, key, anchor_url, anchor_every,
            on_result=lambda r: click.echo(f"anchor      : {json.dumps(r)}"),
            timestamp_url=timestamp_url, timestamp_dir=timestamp_dir, timestamp_ca=timestamp_ca,
        )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if stop_anchoring is not None:
            stop_anchoring.set()
        server.server_close()


@notary_group.command("witness-entry")
@click.option("--key-id", required=True, help="The id the notary will anchor under (--anchor-key-id).")
@click.option("--key", "key_path", default=None, help="Notary key (or DELENTIA_NOTARY_KEY).")
@click.option("--pubkey", default=None, help="Public key hex instead of reading the key (run it where the key is not).")
def notary_witness_entry(key_id: str, key_path: Optional[str], pubkey: Optional[str]) -> None:
    """Print the JSON entry that registers the notary's public key at the witness (tier A3 for the notary log)."""
    from rct_control_plane import notary
    public_hex = (pubkey or "").strip().lower() or notary.public_hex(_notary_key(key_path))
    _print_witness_entry(key_id, public_hex)


@notary_group.command("verify")
@click.option("--db", default=_DEFAULT_NOTARY_DB, show_default=True, help="The notary's log.")
@click.option("--pubkey", required=True, help="The notary's public key hex.")
def notary_verify(db: str, pubkey: str) -> None:
    """Recompute every entry and signature; exit 1 on the first break."""
    from rct_control_plane import notary
    report = notary.verify_log(db, pubkey)
    click.echo(json.dumps(report.to_dict(), indent=2))
    if not report.ok:
        sys.exit(1)


@notary_group.command("head")
@click.option("--db", default=_DEFAULT_NOTARY_DB, show_default=True, help="The notary's log.")
def notary_head(db: str) -> None:
    """Print the latest entry position and hash (JSON)."""
    import sqlite3
    with sqlite3.connect(str(Path(db).expanduser())) as conn:
        row = conn.execute("SELECT seq, hash FROM notary_log ORDER BY seq DESC LIMIT 1").fetchone()
    click.echo(json.dumps({"seq": row[0], "row_hash": row[1]} if row else None))


@notary_group.command("anchor")
@click.option("--url", required=True, help="Witness base URL (the fdia Worker).")
@click.option("--key-id", required=True, help="Key id the witness knows the notary's public key under.")
@click.option("--db", default=_DEFAULT_NOTARY_DB, show_default=True, help="The notary's log.")
@click.option("--key", "key_path", default=None, help="Notary key (or DELENTIA_NOTARY_KEY).")
def notary_anchor(url: str, key_id: str, db: str, key_path: Optional[str]) -> None:
    """Sign the notary log's head and publish it to the outside witness (tier A3)."""
    import httpx
    from rct_control_plane import notary
    try:
        body = notary.sign_anchor(db, key_id, _notary_key(key_path))
    except ValueError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    resp = httpx.post(f"{url.rstrip('/')}/v1/audit/anchor", json=body, timeout=20.0)
    click.echo(json.dumps({"status": resp.status_code, **resp.json()}))
    if resp.status_code not in (200, 201):
        sys.exit(1)


@notary_group.command("timestamp")
@click.option("--url", required=True, help="An RFC 3161 time-stamping authority, e.g. http://timestamp.digicert.com")
@click.option("--dir", "tokens_dir", required=True, help="Where the token is kept.")
@click.option("--key-id", required=True, help="Key id written into the anchor body.")
@click.option("--db", default=_DEFAULT_NOTARY_DB, show_default=True, help="The notary's log.")
@click.option("--key", "key_path", default=None, help="Notary key (or DELENTIA_NOTARY_KEY).")
@click.option("--ca", default="", help="CA bundle (default: certifi's).")
def notary_timestamp(url: str, tokens_dir: str, key_id: str, db: str, key_path: Optional[str], ca: str) -> None:
    """Sign the notary log's head and have a public time-stamping authority (RFC 3161) time-stamp it."""
    from rct_control_plane import notary
    result = notary.timestamp_once(db, key_id, _notary_key(key_path), url, tokens_dir, None, ca)
    click.echo(json.dumps(result))
    if not result.get("timestamped"):
        sys.exit(1)


@notary_group.command("check-timestamps")
@click.option("--dir", "tokens_dir", required=True, help="Where the tokens are kept.")
@click.option("--key-id", required=True, help="Key id the tokens were made under.")
@click.option("--db", default=_DEFAULT_NOTARY_DB, show_default=True, help="The notary's log.")
@click.option("--ca", default="", help="CA bundle (default: certifi's).")
def notary_check_timestamps(tokens_dir: str, key_id: str, db: str, ca: str) -> None:
    """Check every stored time-stamp token against the notary log (and its signature with openssl, when installed); exit 1 on any problem."""
    from rct_control_plane import notary
    from rct_control_plane.audit_witness import WitnessSpec
    from rct_control_plane.audit_witness_tsa import TimestampWitness
    held = TimestampWitness(WitnessSpec(type="rfc3161", name="notary-tsa", key_id=key_id, url="http://unused.invalid", path=tokens_dir, ca_file=ca)).fetch()
    report = notary.check_anchors(db, held)
    report["problems"] = [*report["problems"], *[str(c.get("reason")) for c in held.get("conflicts", [])]]
    report["ok"] = not report["problems"]
    report["tokens"] = len(held.get("anchors", []))
    report["unchecked_signatures"] = int(held.get("unchecked_signatures", 0))
    click.echo(json.dumps(report))
    if not report["ok"]:
        sys.exit(1)


@notary_group.command("check-anchors")
@click.option("--url", required=True, help="Witness base URL.")
@click.option("--key-id", required=True, help="Key id to check.")
@click.option("--db", default=_DEFAULT_NOTARY_DB, show_default=True, help="The notary's log.")
def notary_check_anchors(url: str, key_id: str, db: str) -> None:
    """Check every head anchored at the witness against the notary log; exit 1 on any mismatch."""
    import httpx
    from rct_control_plane import notary
    resp = httpx.get(f"{url.rstrip('/')}/v1/audit/anchor/{key_id}", params={"limit": 1000}, timeout=20.0)
    if resp.status_code != 200:
        click.echo(json.dumps({"ok": False, "status": resp.status_code, **resp.json()}))
        sys.exit(1)
    report = notary.check_anchors(db, resp.json())
    click.echo(json.dumps(report))
    if not report["ok"]:
        sys.exit(1)


@cli.command("update")
@click.option("--apply", "apply_update", is_flag=True, default=False, help="Download the newest version, verify its SHA-256 and install it (asks first; close the agent before).")
@click.option("--yes", is_flag=True, default=False, help="Do not ask for confirmation with --apply.")
@click.option("--turn-off", is_flag=True, default=False, help="Stop checking for new versions (also: DELENTIA_UPDATE_CHECK=off).")
@click.option("--turn-on", is_flag=True, default=False, help="Check for new versions again.")
@click.option("--find-links", default=None, help="A folder of wheel files to install from instead of the internet (offline updates).")
def update_command(apply_update: bool, yes: bool, turn_off: bool, turn_on: bool, find_links: Optional[str]) -> None:
    """Is there a newer Delentia? With --apply, install it.

    The check asks the public package index (pypi.org) at most once a day and sends nothing about you; see the guide for what the server can see."""
    from rct_control_plane import update_check
    if turn_off or turn_on:
        update_check.set_enabled(turn_on and not turn_off)
        click.echo("Checking for new versions is now " + ("on." if update_check.enabled() else "off."))
        return
    state = update_check.check(force=True)
    if state["status"] == "disabled":
        click.echo("Checking for new versions is off (`delentia update --turn-on` to enable).")
        return
    if state["status"] == "unknown":
        click.echo(f"You have {state['current']}. The newest version could not be determined right now ({state.get('error') or 'no answer'}).")
        return
    if state["status"] == "current":
        if state.get("ahead") and state.get("latest"):
            click.echo(f"You have {state['current']}. The newest released version is {state['latest']['version']}, so this is a build that has not been released yet (a test or pre-release build). Nothing to update.")
        else:
            click.echo(f"You have {state['current']}, the newest version.")
        return
    latest = state["latest"]
    click.echo(f"A newer version is available: {latest['version']} (you have {state['current']}).")
    click.echo(f"What changed: {state['releases_url']}")
    if not apply_update:
        click.echo("Close the agent (and the Desk), then run:  delentia update --apply")
        return
    if not yes and not click.confirm(f"Install {latest['version']} now? The file is checked against the SHA-256 the index published first", default=False):
        click.echo("Nothing was changed.")
        return
    try:
        done = update_check.apply(state, find_links=find_links)
    except update_check.UpdateError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"Installed {done['installed']} (was {done['previous']}). {done['note']}")


@cli.command("launch")
@click.option("--api-port", default=8000, show_default=True, type=int)
@click.option("--desk-port", default=3010, show_default=True, type=int)
@click.option("--no-browser", is_flag=True, default=False, help="Do not open the browser.")
@click.option("--stop", "stop_it", is_flag=True, default=False, help="Stop what `delentia launch` started.")
def launch_command(api_port: int, desk_port: int, no_browser: bool, stop_it: bool) -> None:
    """One double click: start the agent and the Desk in the background and open the Desk in your browser.

    `delentia launch --stop` ends what this started (and only that). Logs: the `logs` folder of your Delentia home."""
    from rct_control_plane import launcher, update_check
    if stop_it:
        launcher.stop(click.echo)
        return
    try:
        result = launcher.launch(api_port, desk_port, say=click.echo)
    except RuntimeError as exc:
        if not launcher.has_console():                          # started by a double click (pythonw): there is no window to print in, so say it in one
            launcher.message_box("Delentia could not start", str(exc))
        else:
            click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"The Desk is at {result['url']}")
    line = update_check.banner_line(update_check.cached_state())                # the Desk page does the real (once a day) check; starting never waits for the internet
    if line:
        click.echo(line)
    if not no_browser:
        launcher.open_window(result["url"])


@cli.command("desk")
@click.option("--gateway", default=None, help="Where `delentia serve` is listening (default: the agent `delentia launch` started, else http://127.0.0.1:8000).")
@click.option("--token-file", type=click.Path(dir_okay=False), default=None, help="A file holding the API token (default: the DELENTIA_API_TOKEN environment variable, or none on a loopback host).")
@click.option("--port", default=3010, show_default=True, type=int, help="Where the Desk pages are served (127.0.0.1 only).")
@click.option("--no-browser", is_flag=True, default=False, help="Do not open the browser.")
@click.option("--wait-seconds", default=20.0, show_default=True, type=float, help="How long to wait for the agent to answer (it may have only just started).")
def desk_command(gateway: Optional[str], token_file: Optional[str], port: int, no_browser: bool, wait_seconds: float) -> None:
    """Open the Desk (the web pages) against a running `delentia serve`, with no token to paste.

    It serves the built pages on this machine only, hands the address and the token to the page without putting the token in the address, and opens your browser at http://localhost:PORT
    (a passkey, such as Windows Hello, needs the name localhost, not 127.0.0.1)."""
    import time
    import urllib.request
    import webbrowser
    from rct_control_plane import desk_assets, desk_launcher, launcher as _launcher
    gateway = gateway or _launcher.default_gateway()
    root = desk_assets.find_desk_root()
    if root is None:
        click.echo(click.style(desk_assets.missing_message(), fg="red"), err=True)
        sys.exit(4)
    healthy = False
    deadline = time.monotonic() + max(0.0, wait_seconds)
    while True:
        try:
            with urllib.request.urlopen(gateway.rstrip("/") + "/health", timeout=3) as response:    # noqa: S310 - the owner's own host
                healthy = json.loads(response.read()).get("status") == "healthy"
        except Exception:                                       # noqa: BLE001
            healthy = False
        if healthy or time.monotonic() >= deadline:
            break
        time.sleep(1.0)                                         # a server that has only just started answers a moment late
    if not healthy:
        click.echo(click.style(f"Nothing answers at {gateway}. Start the agent first, in another window:  delentia serve", fg="red"), err=True)
        sys.exit(3)

    def read_token() -> str:
        if token_file:
            return Path(token_file).read_text(encoding="utf-8").strip() if Path(token_file).is_file() else ""
        return (os.getenv("DELENTIA_API_TOKEN") or "").strip()

    try:
        server = desk_launcher.make_server(root, port, gateway.rstrip("/"), read_token)
    except OSError as exc:
        click.echo(click.style(f"Port {port} is busy ({exc}). Close the other Desk window or use --port {port + 1}.", fg="red"), err=True)
        sys.exit(6)
    thread, url = desk_launcher.serve_in_background(server)
    url = url.replace("//127.0.0.1:", "//localhost:", 1)
    click.echo(f"The Desk is at {url}")
    from rct_control_plane import update_check
    notice = update_check.banner_line(update_check.cached_state())              # from the last check: never waits for the internet
    if notice:
        click.echo(notice)
    if not no_browser:
        webbrowser.open(url)
    click.echo("Leave this window open while you use the Desk. Press Ctrl+C to close the Desk page; the agent keeps running.")
    try:
        while thread.is_alive():
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()


@cli.command("serve")
@click.option("--host", default="127.0.0.1", show_default=True, help="Bind host.")
@click.option("--port", "-p", default=8000, show_default=True, type=int, help="Bind port.")
@click.option("--reload", is_flag=True, default=False, help="Enable auto-reload (dev mode).")
@click.option("--workers", default=1, show_default=True, type=int, help="Number of worker processes.")
@click.option("--allow-no-auth", is_flag=True, default=False,
              help="Bind a non-loopback host without DELENTIA_API_TOKEN (not recommended).")
def serve_command(host: str, port: int, reload: bool, workers: int, allow_no_auth: bool = False) -> None:
    """Start the Delentia OS API server (requires uvicorn)."""
    from rct_control_plane.api_auth import TOKEN_ENV, bind_is_loopback
    from rct_control_plane.api_tokens import per_user_mode
    if not bind_is_loopback(host) and not os.getenv(TOKEN_ENV) and not per_user_mode() and not allow_no_auth:
        click.echo(click.style(
            f"Error: refusing to serve the agent API on {host} without {TOKEN_ENV}. "
            f"Set {TOKEN_ENV} to a long random value (clients send it as 'Authorization: Bearer ...'), "
            "or bind 127.0.0.1.", fg="red"), err=True)
        sys.exit(1)
    try:
        import uvicorn  # type: ignore
    except ImportError:
        msg = (
            "uvicorn is not installed. "
            "Install it with: pip install uvicorn[standard]"
        )
        if _HAS_RICH:
            render_error(msg)
        else:
            click.echo(click.style(f"Error: {msg}", fg="red"), err=True)
        sys.exit(1)

    if reload:
        click.echo(
            click.style("Dev mode: auto-reload enabled. Workers forced to 1.", fg="yellow")
        )
        workers = 1

    click.echo(f"Starting Delentia OS API on {host}:{port} (workers={workers})")
    click.echo(f"  Listening  →  http://{host}:{port}")
    click.echo(f"  Swagger: http://{host}:{port}/docs")
    click.echo(f"  Health: http://{host}:{port}/health")
    click.echo("  Daemon: reminder polling + gateways active (GET /v1/daemon/status)")
    from rct_control_plane import raw_mcp_guard
    click.echo("  " + raw_mcp_guard.status_line())
    from rct_control_plane import update_check
    update_notice = update_check.banner_line(update_check.cached_state())      # last known answer; the Desk refreshes it, this line never waits for the internet
    if update_notice:
        click.echo("  " + update_notice)
    click.echo("  Intent Loop: 41-algorithm pipeline and warm recall on (DELENTIA_ALGORITHM_PIPELINE=0 / DELENTIA_WARM_RECALL=0 to turn off)")

    # Round 36: real uvicorn serving is the only path that enables the
    # background AutonomousScheduler daemon (see api.py's _lifespan) -
    # deliberately not on by default, since FastAPI's TestClient also
    # triggers lifespan events and this codebase's test suite has many
    # tests that spin one up just to hit an unrelated endpoint. Note:
    # with workers>1, each worker process gets its own daemon instance
    # polling the same shared reminders table - fine for this engagement's
    # real single-worker dev/local deployment; multi-worker coordination
    # (avoiding duplicate fires across workers) is a real, honestly
    # undeferred limitation, not solved this round.
    os.environ["DELENTIA_DAEMON_ENABLED"] = "1"

    # Round 51: a served runtime is the real system, so it runs the full
    # Intent Loop: the 41-algorithm pipeline around every episode and warm
    # recall of verified answers. Tests and one-off CLI runs keep both off
    # (set either variable to 0 to turn it off here too).
    os.environ.setdefault("DELENTIA_ALGORITHM_PIPELINE", "1")
    os.environ.setdefault("DELENTIA_WARM_RECALL", "1")
    os.environ.setdefault("DELENTIA_CONTEXT_FILES", "1")      # Round 57: AGENTS.md / SOUL.md standing instructions (screened, size-limited, hashed into the audit row)
    os.environ.setdefault("DELENTIA_WARM_START", "1")          # Round 112C: warm the first-question path in the background (off with 0)
    os.environ.setdefault("DELENTIA_STARTER_SKILLS", "1")      # Round 55: the bundled starter playbooks (idempotent)
    os.environ.setdefault("DELENTIA_MEMORY_NUDGE", "1")        # Round 61: offer to remember what a person says about themselves (they answer yes or no)
    os.environ.setdefault("DELENTIA_MEMORY_EMBED", "auto")     # Round 72: recall by meaning when the local Ollama has an embedding model (bge-m3 first, then nomic-embed-text); with none, words only. Nothing leaves the machine.
    os.environ.setdefault("DELENTIA_EPISODES_PER_HOUR_PER_USER", "60")    # Round 60: a host that talks to the world gets a flood limit per person unless the owner sets another (0 or a bigger number)
    from rct_control_plane.api_ratelimit import DEFAULT_SERVE_LIMIT, RATE_ENV
    os.environ.setdefault(RATE_ENV, DEFAULT_SERVE_LIMIT)      # Round 53: a served API is rate limited unless the operator says otherwise

    uvicorn.run(
        "rct_control_plane.api:app",
        host=host,
        port=port,
        reload=reload,
        workers=workers,
    )


# ─── chat command ─────────────────────────────────────────────────────────


@cli.command("chat")
def chat_command() -> None:
    """Launch the real, interactive Delentia Terminal UI (Round 36)."""
    try:
        from rct_control_plane.tui.chat_app import run_chat
    except ImportError:
        msg = "textual is not installed. Install it with: pip install textual"
        if _HAS_RICH:
            render_error(msg)
        else:
            click.echo(click.style(f"Error: {msg}", fg="red"), err=True)
        sys.exit(1)
    run_chat()


def _print_next_steps(steps: List[str]) -> None:
    """Render concise follow-up guidance after successful CLI workflows."""
    if not steps:
        return

    if _HAS_RICH:
        console = get_console()
        console.print()
        console.print("  [bold]Next steps:[/]")
        for index, step in enumerate(steps, start=1):
            console.print(f"  [dim]{index}.[/]  {step}")
        console.print()
    else:
        click.echo()
        click.echo("Next steps:")
        for index, step in enumerate(steps, start=1):
            click.echo(f"  {index}. {step}")
        click.echo()


def _build_service_snapshot(default_port: int = 8000) -> List[Dict[str, Any]]:
    """Probe the local service surface for dashboard rendering."""
    services = [
        ("gateway-api", default_port),
        ("intent-loop", 8001),
        ("analysearch-intent", 8002),
        ("vector-search", 8003),
        ("crystallizer", 8004),
        ("delta-engine", "—"),
    ]

    snapshot: List[Dict[str, Any]] = []
    for name, port in services:
        is_online = False
        if isinstance(port, int):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.15):
                    is_online = True
            except OSError:
                is_online = False
        snapshot.append({"name": name, "port": port, "online": is_online})
    return snapshot


def _fetch_runtime_health(host: str, port: int) -> Optional[Dict[str, Any]]:
    """Fetch detailed health from a running Control Plane server when available."""
    url = f"http://{host}:{port}/health/detailed"
    try:
        with urlopen(url, timeout=0.4) as response:
            if response.status != 200:
                return None
            return cast(Dict[str, Any], json.loads(response.read().decode("utf-8")))
    except (OSError, TimeoutError, ValueError, URLError):
        return None


def _normalize_runtime_overall_status(
    raw_status: Optional[str],
    services: List[Dict[str, Any]],
    source: str,
) -> str:
    """Map raw runtime signals into truthful CLI-facing status buckets."""
    normalized = str(raw_status or "").strip().lower()

    if source == "health-endpoint":
        if normalized in {"healthy", "running", "active", "serving"}:
            return "serving"
        if normalized == "degraded":
            return "degraded"
        if normalized in {"offline", "unhealthy", "failed", "error"}:
            return "offline"

    if any(bool(service.get("online", False)) for service in services):
        return "health-unknown"
    return "offline"


def _build_runtime_dashboard_state(host: str, port: int) -> Dict[str, Any]:
    """Build dashboard state from live health data with a port-probe fallback."""
    endpoint = f"http://{host}:{port}"
    health = _fetch_runtime_health(host, port)

    if health is not None:
        port_map = {
            "intent_compiler": port,
            "dsl_parser": 8001,
            "policy_evaluator": 8002,
            "observer": 8003,
            "finance_layer": 8004,
            "feature_flags": "—",
        }
        services = []
        for service in health.get("services", []):
            service_name = str(service.get("name", "—"))
            service_status = str(service.get("status", "unknown"))
            services.append(
                {
                    "name": service_name,
                    "port": port_map.get(service_name, "—"),
                    "online": service_status in {"healthy", "degraded"},
                    "status": (
                        "serving"
                        if service_status == "healthy"
                        else "degraded"
                        if service_status == "degraded"
                        else "offline"
                    ),
                }
            )
        return {
            "services": services,
            "endpoint": endpoint,
            "overall_status": _normalize_runtime_overall_status(
                raw_status=str(health.get("status", "unknown")),
                services=services,
                source="health-endpoint",
            ),
            "source": "health-endpoint",
            "uptime_seconds": float(health.get("uptime_seconds", 0.0)),
            "environment": str(health.get("environment", "development")),
            "version": str(health.get("version", PACKAGE_VERSION)),
        }

    services = _build_service_snapshot(default_port=port)
    return {
        "services": services,
        "endpoint": endpoint,
        "overall_status": _normalize_runtime_overall_status(
            raw_status=None,
            services=services,
            source="port-probe",
        ),
        "source": "port-probe",
        "uptime_seconds": None,
        "environment": None,
        "version": PACKAGE_VERSION,
    }


def _build_launch_preview_state(
    host: str,
    port: int,
    ui_test: bool,
    version: str,
) -> Dict[str, Any]:
    """Build a truthful pre-launch preview state for `delentia start` surfaces."""
    preview_status = "preview" if ui_test else "starting"
    services = [
        {"name": "gateway-api", "port": port, "online": False, "status": preview_status},
        {"name": "intent-loop", "port": 8001, "online": False, "status": preview_status},
        {"name": "analysearch-intent", "port": 8002, "online": False, "status": preview_status},
        {"name": "vector-search", "port": 8003, "online": False, "status": preview_status},
        {"name": "crystallizer", "port": 8004, "online": False, "status": preview_status},
        {"name": "delta-engine", "port": "—", "online": False, "status": preview_status},
    ]
    return {
        "services": services,
        "endpoint": f"http://{host}:{port}",
        "overall_status": "ui-test" if ui_test else "launching",
        "source": "ui-preview" if ui_test else "boot-preview",
        "uptime_seconds": None,
        "environment": "preview",
        "version": version,
    }


def _render_runtime_dashboard_snapshot(host: str, port: int) -> None:
    """Render a post-bind runtime dashboard snapshot after the server starts."""
    if not _HAS_RICH:
        return

    runtime_state = _build_runtime_dashboard_state(host, port)
    get_console().print(
        render_layout_dashboard(
            services=cast(List[Dict[str, Any]], runtime_state["services"]),
            endpoint=str(runtime_state["endpoint"]),
            version=str(runtime_state["version"]),
            overall_status=str(runtime_state["overall_status"]),
            source=str(runtime_state["source"]),
            uptime_seconds=cast(Optional[float], runtime_state["uptime_seconds"]),
            environment=cast(Optional[str], runtime_state["environment"]),
        )
    )


def _schedule_startup_refresh(
    on_started: Callable[[], None],
    delay_seconds: float = 0.2,
) -> None:
    """Run a startup callback off the event loop once the server has bound."""

    def _worker() -> None:
        time.sleep(delay_seconds)
        on_started()

    threading.Thread(
        target=_worker,
        name="rct-startup-refresh",
        daemon=True,
    ).start()


def _run_uvicorn_server(
    uvicorn_module: Any,
    host: str,
    port: int,
    verbose: bool,
    on_started: Optional[Callable[[], None]] = None,
) -> None:
    """Run uvicorn with an optional callback once startup reaches a bound socket."""

    config = uvicorn_module.Config(
        "rct_control_plane.api:app",
        host=host,
        port=port,
        reload=False,
        log_level="debug" if verbose else "info",
        workers=1,
    )

    class _StartupRefreshServer(uvicorn_module.Server):
        def __init__(self, config: Any, startup_callback: Optional[Callable[[], None]]) -> None:
            super().__init__(config)
            self._startup_callback = startup_callback

        async def startup(self, sockets: Optional[List[socket.socket]] = None) -> None:
            await super().startup(sockets=sockets)
            if (
                self._startup_callback is not None
                and not self.should_exit
                and getattr(self, "started", False)
            ):
                _schedule_startup_refresh(self._startup_callback)

    _StartupRefreshServer(config, on_started).run()


@cli.command(name="start")
@click.option(
    "--verbose", "-v", is_flag=True, help="Show raw JITNA packet logs (debug mode)"
)
@click.option(
    "--ui-test",
    "ui_test",
    is_flag=True,
    help="Mock mode — renders UI without starting API server",
)
@click.option(
    "--port", "-p", default=8000, show_default=True, type=int, help="Port to bind on"
)
@click.option("--host", default="127.0.0.1", show_default=True, help="Host to bind on")
@click.option(
    "--no-animation",
    "no_animation",
    is_flag=True,
    help="Disable CLI letter reveal animation",
)
def start(verbose: bool, ui_test: bool, port: int, host: str, no_animation: bool):
    """Launch RCT OS — Constitutional AI Operating System.

    Renders splash screen, boot sequence, and HexaCore dashboard,
    then starts the Control Plane API server.

    Example:
        delentia start                  # Full launch
        delentia start --ui-test        # Test UI without starting server
        delentia start --verbose        # Debug mode (raw logs)
        delentia start --port 8080      # Custom port
    """
    try:
        ver = get_package_version()
    except Exception:
        ver = PACKAGE_VERSION

    if _HAS_RICH:
        preview_state = _build_launch_preview_state(host=host, port=port, ui_test=ui_test, version=ver)
        print_splash(version=ver, endpoint=f"http://{host}:{port}", mock=ui_test, no_animation=no_animation)
        boot_sequence_animation(mock=ui_test, overall_status=str(preview_state["overall_status"]), no_animation=no_animation)
        get_console().print(
            render_layout_dashboard(
                services=cast(List[Dict[str, Any]], preview_state["services"]),
                endpoint=str(preview_state["endpoint"]),
                version=str(preview_state["version"]),
                overall_status=str(preview_state["overall_status"]),
                source=str(preview_state["source"]),
                uptime_seconds=cast(Optional[float], preview_state["uptime_seconds"]),
                environment=cast(Optional[str], preview_state["environment"]),
            )
        )
        if verbose:
            render_pipeline_flow(current_stage="Output")
    else:
        click.echo(click.style(f"RCT OS v{ver} — Launching...", fg="cyan", bold=True))

    if ui_test:
        if _HAS_RICH:
            render_success("UI test complete — all components rendered successfully")
        else:
            click.echo("UI test complete.")
        _print_next_steps(
            [
                "Run [bold cyan]delentia doctor[/] to verify the local environment"
                if _HAS_RICH
                else "Run delentia doctor to verify the local environment",
                f"Run [bold cyan]delentia start --port {port}[/] for a real launch"
                if _HAS_RICH
                else f"Run delentia start --port {port} for a real launch",
            ]
        )
        return

    # Start the actual API server
    try:
        import uvicorn as _uvicorn
    except ImportError:
        if _HAS_RICH:
            render_error("uvicorn is not installed. Run: pip install uvicorn[standard]")
        else:
            click.echo(
                click.style("Error: uvicorn is not installed.", fg="red"), err=True
            )
        sys.exit(1)

    if _HAS_RICH:
        console = get_console()
        console.print(
            f"  [bright_green]Listening[/]  →  [bold]http://{host}:{port}[/]"
            f"  [dim]|  Swagger: http://{host}:{port}/docs[/]"
        )
        console.print()
    else:
        click.echo(click.style(f"  Listening  →  http://{host}:{port}", fg="green"))

    original_sigint = signal.getsignal(signal.SIGINT)

    def _handle_sigint(signum: int, frame: Optional[object]) -> None:
        del signum, frame
        if _HAS_RICH:
            render_warning("RCT OS shutting down on Ctrl-C")
        else:
            click.echo("RCT OS shutting down on Ctrl-C", err=True)
        raise SystemExit(130)

    signal.signal(signal.SIGINT, _handle_sigint)
    try:
        _run_uvicorn_server(
            _uvicorn,
            host=host,
            port=port,
            verbose=verbose,
            on_started=(
                (lambda: _render_runtime_dashboard_snapshot(host, port))
                if _HAS_RICH
                else None
            ),
        )
    except KeyboardInterrupt:
        if _HAS_RICH:
            render_warning("RCT OS interrupted during shutdown")
        else:
            click.echo("RCT OS interrupted during shutdown", err=True)
        raise SystemExit(130) from None
    finally:
        signal.signal(signal.SIGINT, cast(signal.Handlers, original_sigint))


@cli.group()
def workflow():
    """DAG-workflow-YAML commands (Round 44 item I.1) - run a workflow
    defined in a .yaml file through the real ALGO-20 WorkflowEngine
    (real networkx DAG scheduling), without touching the heavier
    41-algorithm kernel (no torch/FAISS import cost for this command)."""


@workflow.command("run")
@click.argument("yaml_path", type=click.Path(exists=True))
@click.option("--poll-interval", default=0.2, show_default=True, help="Seconds between execution-status polls.")
def workflow_run(yaml_path: str, poll_interval: float) -> None:
    """Run the DAG workflow defined in YAML_PATH."""
    import asyncio

    from rct_control_plane.algo_19_fusion import FusionEngine
    from rct_control_plane.algo_20_workflow_orchestrator import (
        ExecutionMode, IntegrationManager, WorkflowEngine, WorkflowStatus,
    )
    from rct_control_plane.workflow_yaml_loader import WorkflowYamlError, load_workflow_yaml

    try:
        name, tasks, mode = load_workflow_yaml(yaml_path)
    except WorkflowYamlError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        raise SystemExit(1) from exc

    async def _run() -> bool:
        # Real WorkflowEngine + real FusionEngine, built directly rather
        # than through AlgorithmKernel41 - the kernel's own capability
        # registry wires WorkflowEngine the same way (hrm_scheduler=None,
        # real FusionEngine), but importing the full kernel here would
        # pull in torch/FAISS/diffusion/Whisper for algorithms this
        # command never touches, turning a YAML-workflow run into a
        # 20+ second cold start for no reason.
        engine = WorkflowEngine(integration_manager=IntegrationManager(fusion_engine=FusionEngine()))
        workflow_def = await engine.create_workflow(name=name, description=name, tasks=tasks)
        execution = await engine.start_execution(workflow_def.id, mode=ExecutionMode(mode))

        terminal = (WorkflowStatus.COMPLETED, WorkflowStatus.FAILED, WorkflowStatus.CANCELLED)
        while execution.status not in terminal:
            await asyncio.sleep(poll_interval)

        click.echo(f"Workflow '{name}' ({execution.execution_id}): {execution.status.value}")
        for task_id, task_exec in execution.task_executions.items():
            output = task_exec.output or {}
            suffix = " [simulated]" if output.get("simulated") else ""
            line = f"  - {task_id}: {task_exec.status.value}{suffix}"
            if task_exec.error:
                line += f"  error={task_exec.error}"
            click.echo(line)

        return execution.status == WorkflowStatus.COMPLETED

    succeeded = asyncio.run(_run())
    if not succeeded:
        raise SystemExit(1)


@cli.command("agent")
@click.argument("goal")
@click.option("--max-iterations", default=5, show_default=True, help="Episode iteration cap.")
@click.option("--max-seconds", default=120.0, show_default=True, help="Episode wall-clock budget in seconds.")
@click.option("--namespace", default=None, help="Persistence/JITNA namespace (defaults to a fresh id per run).")
@click.option("--criteria-file", type=click.Path(exists=True, dir_okay=False), default=None, help="JSON acceptance criteria; show the plan before execution.")
@click.option("--planning-context-file", type=click.Path(exists=True, dir_okay=False), default=None, help="Declared context or bounded semantic_plan request JSON; requires criteria.")
@click.option("--derive-plan", is_flag=True, help="Derive bounded prerequisites from criteria without a model; requires criteria.")
@click.option("--mode", "--autonomy", "autonomy_mode", type=click.Choice(["flow", "strict"]), default=None,
              help="Guard for this run only: strict asks for every write or command; flow is your normal rules. It can only tighten a stored mode.")
def agent_command(goal: str, max_iterations: int, max_seconds: float, namespace: Optional[str], criteria_file: Optional[str] = None,
                  planning_context_file: Optional[str] = None, derive_plan: bool = False, autonomy_mode: Optional[str] = None) -> None:
    """Run GOAL through the real, governed autonomous agent loop (Round 44
    Phase J.3) - FDIA gate, JITNA signing, RCT-7 decomposition, Delta
    persistence, and Skill Library retrieval/extraction all wired in
    (GovernedAutonomousLoop, items J.1/J.2/I.2). Reuses the same real
    kernel and MCP tool registry mcp_server.py's own delentia_autonomous_loop/
    delentia_delegate tools already share (agent_profile.py's
    delegate_to_profile established this exact reuse pattern first) -
    not a second, independent kernel instance."""
    import asyncio
    import uuid

    from rct_control_plane.agent_factory import build_governed_loop
    from rct_control_plane.mcp_server import _kernel, mcp

    ns = namespace or f"cli-agent-{uuid.uuid4().hex[:8]}"
    if autonomy_mode:
        from rct_control_plane import autonomy
        os.environ[autonomy.RUN_ENV] = autonomy_mode
        effective = autonomy.stricter(autonomy.current(ns), autonomy_mode)
        click.echo(f"guard: {effective}" + ("" if effective == autonomy_mode else f" (a stored strict mode for {ns} wins over --mode {autonomy_mode})"))

    async def _run() -> dict:
        if derive_plan and planning_context_file:
            raise click.ClickException("--derive-plan and --planning-context-file are mutually exclusive")
        loop = build_governed_loop(_kernel, ns, max_iterations=max_iterations, max_seconds=max_seconds,
                                   persistence=_kernel._persistence, mcp_server=mcp)       # the one place a governed loop is built
        if criteria_file:
            import json
            from pathlib import Path
            criteria = json.loads(Path(criteria_file).read_text(encoding="utf-8"))
            def show_plan(contract):
                click.echo("Plan before execution:\n" + json.dumps(contract, ensure_ascii=False, indent=2))
            context = json.loads(Path(planning_context_file).read_text(encoding="utf-8")) if planning_context_file else None
            if derive_plan:
                context = {"derive_from_criteria": True}
            return await loop.run(goal, acceptance_criteria=criteria, on_plan=show_plan, planning_context=context)
        if planning_context_file or derive_plan:
            raise click.ClickException("planning options require --criteria-file")
        return await loop.run(goal)

    from rct_control_plane.intent_contract import IntentContractError
    try:
        result = asyncio.run(_run())
    except (IntentContractError, ValueError, OSError) as exc:
        raise click.ClickException(str(exc)) from exc

    click.echo(f"namespace: {ns}")
    click.echo(f"stopped_reason: {result['stopped_reason']}")
    click.echo(f"iterations: {result['iterations']}")
    for step in result["steps"]:
        if step.get("tool_name"):
            suffix = ""
            tool_result = step.get("tool_result") or {}
            if isinstance(tool_result, dict) and tool_result.get("fdia_blocked"):
                suffix = "  [FDIA BLOCKED]"
            click.echo(f"  - {step['tool_name']}({step['tool_args']}) -> {tool_result}{suffix}")
    if result.get("final_answer"):
        click.echo(f"\nfinal_answer:\n{result['final_answer']}")
    if result.get("intent_contract"):
        import json
        click.echo(json.dumps(result["intent_contract"], ensure_ascii=False, indent=2))
    if result.get("clarification_question"):
        click.echo(result["clarification_question"])

    if result["stopped_reason"] in {"fdia_blocked", "waiting_for_clarification", "waiting_for_input"}:
        raise SystemExit(1)


@cli.group("intent-contract")
def intent_contract_group():
    """Inspect or continue an explicit acceptance contract in its namespace."""


@intent_contract_group.command("show")
@click.argument("contract_id")
@click.option("--namespace", required=True)
def intent_contract_show(contract_id: str, namespace: str) -> None:
    import json
    from rct_control_plane.intent_contract import IntentContractError, IntentContractStore
    from rct_control_plane.mcp_server import _kernel
    try:
        click.echo(json.dumps(IntentContractStore(_kernel._persistence, namespace).get(contract_id), ensure_ascii=False, indent=2))
    except IntentContractError as exc:
        raise click.ClickException(str(exc)) from exc


@intent_contract_group.command("continue")
@click.argument("contract_id")
@click.option("--namespace", required=True)
@click.option("--version", type=int, required=True)
@click.option("--response", default="", help="Required when waiting for clarification.")
@click.option("--revised-goal", default=None)
@click.option("--answers-file", type=click.Path(exists=True, dir_okay=False), default=None, help="JSON mapping of critical unknown ids to user answers.")
def intent_contract_continue(contract_id: str, namespace: str, version: int, response: str, revised_goal: Optional[str], answers_file: Optional[str] = None) -> None:
    import asyncio
    import json
    from rct_control_plane.agent_factory import build_governed_loop
    from rct_control_plane.intent_contract import IntentContractError
    from rct_control_plane.mcp_server import _kernel, mcp
    async def run():
        from pathlib import Path
        answers = json.loads(Path(answers_file).read_text(encoding="utf-8")) if answers_file else None
        loop = build_governed_loop(_kernel, namespace, persistence=_kernel._persistence, mcp_server=mcp)
        return await loop.continue_intent(contract_id, version, response, revised_goal, on_plan=lambda c: click.echo(
            "Plan before execution:\n" + json.dumps(c["plan"], ensure_ascii=False, indent=2)), answers=answers)
    try:
        result = asyncio.run(run())
    except (IntentContractError, ValueError, OSError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if result.get("stopped_reason") in {"waiting_for_clarification", "waiting_for_input"}:
        raise SystemExit(1)


@intent_contract_group.command("export")
@click.argument("contract_id")
@click.option("--namespace", required=True)
def intent_contract_export(contract_id: str, namespace: str) -> None:
    """Export personal contract text as JSON to stdout; keep it private."""
    from rct_control_plane.intent_contract import IntentContractError, IntentContractStore
    from rct_control_plane.mcp_server import _kernel
    try:
        click.echo(json.dumps(IntentContractStore(_kernel._persistence, namespace).export(contract_id), ensure_ascii=False, indent=2))
    except IntentContractError as exc:
        raise click.ClickException(str(exc)) from exc


@cli.group("jury")
def jury_group():
    """
    SignedAI jury: several different models vote on a proposal (Round 53).

    Each tier role is given its own endpoint in a JSON file (keys are never in the file: credential_env names a
    variable). Replies that cannot be parsed, timeouts and sovereignty blocks are abstentions; a jury whose
    answering members are one model is not a consensus.

    Examples:
        delentia jury run --config jury.json --tier tier_4 --question "Is this migration safe?" --proposal-file plan.md
        delentia jury verify verdict.json --pubkey <hex>
    """
    pass


@jury_group.command("run")
@click.option("--config", "config_path", required=True, type=click.Path(exists=True, dir_okay=False), help="Jury file (roles -> endpoint).")
@click.option("--tier", default="tier_4", show_default=True, type=click.Choice(["tier_s", "tier_4", "tier_6", "tier_7_regional", "tier_8"]))
@click.option("--question", required=True)
@click.option("--proposal", default=None, help="The text to judge (or --proposal-file).")
@click.option("--proposal-file", type=click.Path(exists=True, dir_okay=False), default=None)
@click.option("--sign-key", type=click.Path(exists=True, dir_okay=False), default=None, help="Ed25519 PEM to sign the verdict with.")
@click.option("--timeout", default=60.0, show_default=True, type=float)
@click.option("--allow-shared-model", is_flag=True, help="Count a jury whose members are one model (recorded in the verdict).")
@click.option("--out", type=click.Path(dir_okay=False), default=None, help="Write the verdict JSON here.")
def jury_run(config_path: str, tier: str, question: str, proposal: Optional[str], proposal_file: Optional[str],
             sign_key: Optional[str], timeout: float, allow_shared_model: bool, out: Optional[str]) -> None:
    """Ask the tier's signers and print the verdict."""
    import asyncio
    from rct_control_plane import signedai_jury
    if (proposal is None) == (proposal_file is None):
        click.echo(click.style("Error: give exactly one of --proposal and --proposal-file", fg="red"), err=True)
        sys.exit(1)
    text = proposal if proposal is not None else Path(proposal_file or "").read_text(encoding="utf-8")
    key = None
    try:
        if sign_key:
            from cryptography.hazmat.primitives import serialization
            key = serialization.load_pem_private_key(Path(sign_key).read_bytes(), password=None)
        config = signedai_jury.load_config(Path(config_path))
        verdict = asyncio.run(signedai_jury.run_jury(config, tier, question, text, signing_key=key, timeout_s=timeout,
                                                     allow_shared_model=allow_shared_model))
    except (ValueError, OSError) as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    data = verdict.to_dict()
    if out:
        Path(out).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    click.echo(json.dumps(data, indent=2, ensure_ascii=False))
    if not verdict.consensus_reached:
        sys.exit(2)


@jury_group.command("verify")
@click.argument("verdict_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--pubkey", default=None, help="The public key (hex) the verdict must be signed by.")
def jury_verify(verdict_file: str, pubkey: Optional[str]) -> None:
    """Re-check a verdict file: digest, vote counts, tier rules and signature."""
    from signedai.runner import verify_verdict
    try:
        result = verify_verdict(json.loads(Path(verdict_file).read_text(encoding="utf-8")), pubkey)
    except (ValueError, OSError) as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(json.dumps(result, indent=2))
    if not result["ok"]:
        sys.exit(1)


@cli.group("fdia")
def fdia_group():
    """
    The owner's policy for A in F = D^I x A (Round 54).

    A is the accountable human. The policy writes that responsibility down: which actions are allowed, which need a
    signature (from which role, how many), which paths are off limits, which roles may ask, and when a SignedAI jury
    must agree first. No policy file = the built-in behaviour. With one, every tool call is judged.

    Examples:
        delentia fdia template balanced --out ~/.delentia/fdia_policy.json
        delentia fdia show
        delentia fdia test delentia_write_repo_file --args '{"relative_path": ".env"}' --approved
    """
    pass


def _fdia_tool_names() -> list:
    import asyncio
    from rct_control_plane.mcp_server import mcp
    return [t.name for t in asyncio.run(mcp.list_tools())]


@fdia_group.command("show")
@click.option("--file", "file_path", type=click.Path(dir_okay=False), default=None, help="Policy file (default: DELENTIA_FDIA_POLICY or ~/.delentia/fdia_policy.json).")
def fdia_show(file_path: Optional[str]) -> None:
    """Print the active policy, or say that there is none."""
    from rct_control_plane import fdia_policy
    target = Path(file_path) if file_path else fdia_policy.policy_path()
    try:
        policy = fdia_policy.load_policy(target)
    except ValueError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    if policy is None:
        fallback = None if file_path else fdia_policy.default_policy()
        if fallback is not None:                                  # Round 69: no file of your own = the default starter judges tool calls on top of the built-in floor
            click.echo(f"No policy at {target}: the default starter '{fdia_policy.default_template_name()}' is judging tool calls (digest {fallback.digest()[:16]}), on top of the built-in floor. "
                       f"Write your own file to replace it, or set {fdia_policy.DEFAULT_ENV}=none for the built-in floor alone. `delentia fdia template {fdia_policy.default_template_name()}` prints it.")
            return
        click.echo(f"No policy at {target}: built-in behaviour (12 risky tools gated, repo writes always need a signature).")
        return
    click.echo(f"{target}  digest {policy.digest()[:16]}")
    click.echo(json.dumps(policy.to_dict(), indent=2, ensure_ascii=False))


@fdia_group.command("history")
@click.option("--file", "file_path", type=click.Path(dir_okay=False), default=None, help="Policy file (default: the active one).")
@click.option("--json", "as_json", is_flag=True, help="Machine-readable output.")
def fdia_history(file_path: Optional[str], as_json: bool) -> None:
    """Every saved version of the policy, oldest first, and whether the history is intact and matches the file in use (T12)."""
    from rct_control_plane import fdia_policy_history as fh
    target = Path(file_path) if file_path else None
    rows, check = fh.history(target), fh.verify(target)
    if as_json:
        click.echo(json.dumps({"versions": rows, "check": check}, indent=2, ensure_ascii=False))
        return
    if not rows:
        click.echo("No versions recorded yet (a version is recorded each time the policy is saved through Delentia).")
    for r in rows:
        when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["at"]))
        click.echo(f"  #{r['seq']:<3} {when}  {r['digest'][:16]}  {r.get('label', ''):<28} by {r.get('actor') or '-'}  {r.get('reason') or ''}")
    state = "intact" if check["ok"] else f"BROKEN at version {check['broken_at']}: {check.get('why')}"
    sync = {True: "the file in use is the newest recorded version", False: "the file in use is NOT the newest recorded version (edited outside Delentia?)", None: "no file to compare"}[check["in_sync"]]
    click.echo(f"History {state}; {sync}.")
    if not check["ok"] or check["in_sync"] is False:
        sys.exit(1)


@fdia_group.command("diff")
@click.argument("seq_a", type=int)
@click.argument("seq_b", type=int)
def fdia_diff(seq_a: int, seq_b: int) -> None:
    """What changed between two recorded versions, and which of the changes make the gate easier to pass."""
    from rct_control_plane import fdia_policy_history as fh
    a, b = fh.proposal_from(seq_a), fh.proposal_from(seq_b)
    if a is None or b is None:
        click.echo(click.style("Error: one of those versions is not in the history (see `delentia fdia history`).", fg="red"), err=True)
        sys.exit(1)
    d = fh.diff(a, b)
    click.echo(json.dumps(d, indent=2, ensure_ascii=False))
    for line in fh.loosened(a, b):
        click.echo(click.style(f"  looser: {line}", fg="yellow"))


@fdia_group.command("explain")
@click.argument("digest")
def fdia_explain(digest: str) -> None:
    """Show the policy that made a decision: give the digest (or its first characters) from an audit row."""
    from rct_control_plane import fdia_policy_history as fh
    full = next((r["digest"] for r in fh.history() if r["digest"].startswith(digest)), digest)
    found = fh.policy_for_digest(full)
    if found is None:
        click.echo("No recorded version has that digest (an audit row older than the history, or the policy was edited outside Delentia).")
        sys.exit(1)
    click.echo(f"version #{found['seq']} ({found['label']}), saved by {found['actor'] or '-'}: {found['reason'] or ''}")
    click.echo(json.dumps(found["policy"], indent=2, ensure_ascii=False))


@fdia_group.command("validate")
@click.argument("policy_file", type=click.Path(exists=True, dir_okay=False))
def fdia_validate(policy_file: str) -> None:
    """Check a policy file and list every problem."""
    from rct_control_plane import fdia_policy
    try:
        data = json.loads(Path(policy_file).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    policy, errors = fdia_policy.validate_policy(data)
    if policy is None:
        for error in errors:
            click.echo(click.style(f"  - {error}", fg="red"))
        sys.exit(1)
    click.echo(f"valid: {len(policy.rules)} rule(s), digest {policy.digest()[:16]}")


@fdia_group.command("template")
@click.argument("name", type=click.Choice(["balanced", "strict", "careful", "argaware", "planfirst"]))
@click.option("--out", "out_path", type=click.Path(dir_okay=False), default=None, help="Write the starter here instead of printing it.")
def fdia_template(name: str, out_path: Optional[str]) -> None:
    """A starter policy that classifies every real tool."""
    from rct_control_plane import fdia_policy
    data = fdia_policy.template(name, _fdia_tool_names())
    text = json.dumps(data, indent=2, ensure_ascii=False)
    if out_path:
        target = Path(out_path).expanduser()
        if target.exists():
            click.echo(click.style(f"Error: {target} already exists; refusing to overwrite a policy", fg="red"), err=True)
            sys.exit(1)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text + "\n", encoding="utf-8")
        click.echo(f"wrote {target}")
    else:
        click.echo(text)


@fdia_group.command("from-text")
@click.argument("sentence")
@click.option("--out", "out_path", type=click.Path(dir_okay=False), default=None, help="Write the proposed policy here (never overwrites; it is NOT activated).")
@click.option("--json", "as_json", is_flag=True, help="Print the whole proposal as JSON.")
def fdia_from_text(sentence: str, out_path: Optional[str], as_json: bool) -> None:
    """Read your sentence and show the policy it means, or ask what is unclear. Nothing is changed: saving a policy is a separate, signed step."""
    from rct_control_plane import policy_from_text
    proposal = policy_from_text.propose(sentence)
    if as_json:
        click.echo(json.dumps(proposal.to_dict(), indent=2, ensure_ascii=False))
    else:
        click.echo(f"status: {proposal.status}")
        for rule in proposal.rules:
            click.echo(f"  {rule['stance'].upper():<6} {rule['group']:<9} -> {', '.join(rule['tools'])}")
        for question in proposal.questions:
            click.echo(click.style(f"  ? {question}", fg="yellow"))
        for note in proposal.notes:
            click.echo(f"  note: {note}")
    if out_path and proposal.rules:
        target = Path(out_path).expanduser()
        if target.exists():
            click.echo(click.style(f"Error: {target} already exists; refusing to overwrite", fg="red"), err=True)
            sys.exit(1)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(policy_from_text.to_policy(proposal), indent=2, ensure_ascii=False) + chr(10), encoding="utf-8")
        click.echo(f"wrote {target} (a proposal: activate it with the signed policy path)")
    if proposal.status == "refuse":
        sys.exit(2)


@fdia_group.command("test")
@click.argument("tool_name")
@click.option("--args", "args_json", default="{}", help="Tool arguments as JSON.")
@click.option("--as", "principal", default="", help="The identity (namespace) the call comes from.")
@click.option("--approved", is_flag=True, help="Evaluate as if the required signatures were already given.")
@click.option("--D", "data_quality", type=float, default=1.0, show_default=True)
@click.option("--I", "intent", type=float, default=1.0, show_default=True)
def fdia_test(tool_name: str, args_json: str, principal: str, approved: bool, data_quality: float, intent: float) -> None:
    """What would the policy do with this call, and what is F?"""
    from rct_control_plane import fdia_policy
    from rct_control_plane.governed_autonomous_loop import FDIA_GATE_THRESHOLD, fdia_score
    try:
        args = json.loads(args_json)
        # Round 120: judge with the policy the governed loop really uses (the owner's file, else the default starter). load_policy() alone
        # made this command say "the built-in gate applies" while the default starter 'argaware' was deciding every call.
        policy, source = fdia_policy.effective_policy()
    except ValueError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    if policy is None:
        click.echo("No policy file and no default starter (DELENTIA_FDIA_POLICY_DEFAULT=none): only the built-in gate applies (see `delentia fdia show`).")
        return
    result = fdia_policy.evaluate(policy, tool_name, args, principal=principal, approved=approved)
    threshold = max(FDIA_GATE_THRESHOLD, policy.custom_safety_threshold)
    f_value = fdia_score(data_quality, intent, 1.0 if result.needs_signature else result.A)
    click.echo(json.dumps({**result.to_dict(), "F": f_value, "threshold": threshold, "policy_source": source,
                           **({"default_template": fdia_policy.default_template_name()} if source == "default" else {}),
                           "outcome": "blocked" if result.A <= 0 and not result.needs_signature
                           else "waits for signature" if result.needs_signature
                           else "allowed" if f_value >= threshold else "blocked (F below threshold)"}, indent=2))


@cli.group("forge")
def forge_group():
    """
    Tool Forge (Round 54): the system proposes a new pure-function tool when the same kind of goal keeps failing, a human
    signs the exact code, and only then can the agent use it.

    Examples:
        delentia forge gaps
        delentia forge propose slugify "turn a title into a url slug" --test-file slugify_test.py
        delentia forge show fp-1a2b3c4d5e
        delentia forge request fp-1a2b3c4d5e          # then: delentia approvals approve <id> --key ...
        delentia forge activate <approval_id>
        delentia forge run slugify --args '{"title": "Hello World"}'
    """
    pass


def _forge():
    from rct_control_plane.mcp_server import _kernel
    from rct_control_plane.tool_forge import ToolForge
    return ToolForge(_kernel._persistence), _kernel._persistence


@forge_group.command("gaps")
@click.option("--min-count", default=2, show_default=True, type=int, help="How many times the goal must have gone unmet.")
def forge_gaps(min_count: int) -> None:
    """Goals the agent finished without satisfying, seen more than once."""
    from rct_control_plane.tool_forge import find_gaps
    _, persistence = _forge()
    gaps = find_gaps(persistence, min_count=min_count)
    if not gaps:
        click.echo("No repeated unmet goals.")
        return
    for gap in gaps:
        click.echo(f"{gap['gap_id']}  x{gap['count']}  {gap['users']} user(s)  {', '.join(gap['keywords'])}")
        for goal in gap["goals"]:
            click.echo(f"    - {goal[:110]}")


@forge_group.command("propose")
@click.argument("name")
@click.argument("spec")
@click.option("--test-file", type=click.Path(exists=True, dir_okay=False), required=True, help="Python file of assert statements that call the function.")
@click.option("--code-file", type=click.Path(exists=True, dir_okay=False), default=None, help="Supply the code yourself instead of asking the model.")
def forge_propose(name: str, spec: str, test_file: str, code_file: Optional[str]) -> None:
    """Write (or take) a tool, check it, run its smoke test in a separate process, and keep the result."""
    import asyncio
    from rct_control_plane.tool_forge import ForgeError
    forge, _ = _forge()
    try:
        proposal = asyncio.run(forge.propose(name, spec, Path(test_file).read_text(encoding="utf-8"),
                                             code=Path(code_file).read_text(encoding="utf-8") if code_file else None))
    except ForgeError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(json.dumps(proposal.to_dict(with_code=False), indent=2, default=str))
    if proposal.status != "VERIFIED":
        sys.exit(2)


@forge_group.command("list")
def forge_list() -> None:
    """Proposals and active tools."""
    forge, _ = _forge()
    for p in forge.list_proposals():
        click.echo(f"{p.id}  {p.status:<28} {p.name:<24} {p.spec[:60]}")
    click.echo("-- active tools --")
    for t in forge.list_tools(include_disabled=True):
        click.echo(f"{t['name']:<24} {'active' if t['active'] else 'off':<7} calls={t['calls']}  {t['spec'][:60]}")


@forge_group.command("show")
@click.argument("proposal_id")
def forge_show(proposal_id: str) -> None:
    """The code, the test and the checks, as the signer will see them."""
    forge, _ = _forge()
    proposal = forge.get(proposal_id)
    if proposal is None:
        click.echo(click.style("no such proposal", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"{proposal.id}  {proposal.status}  sha256 {proposal.code_sha256}\n\n--- code ---\n{proposal.code}\n\n--- smoke test ---\n{proposal.smoke_test}")
    click.echo("\n--- checks ---\n" + json.dumps(proposal.verification, indent=2))


@forge_group.command("request")
@click.argument("proposal_id")
def forge_request(proposal_id: str) -> None:
    """Ask for the human signature that activates a VERIFIED proposal."""
    from rct_control_plane.tool_forge import ForgeError
    forge, _ = _forge()
    try:
        record = forge.request_activation(proposal_id)
    except ForgeError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"approval {record.approval_id}  digest {record.action_sha256}\nsign it with: delentia approvals approve {record.approval_id} --key <your key>")


@forge_group.command("activate")
@click.argument("approval_id")
def forge_activate(approval_id: str) -> None:
    """Install the tool once its approval is signed (every signature is re-verified)."""
    from rct_control_plane.approvals import ApprovalError
    forge, _ = _forge()
    try:
        click.echo(json.dumps(forge.activate(approval_id), indent=2))
    except ApprovalError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)


@forge_group.command("run")
@click.argument("name")
@click.option("--args", "args_json", default="{}")
def forge_run(name: str, args_json: str) -> None:
    """Run an active forged tool."""
    forge, _ = _forge()
    try:
        outcome = forge.run(name, json.loads(args_json))
    except ValueError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(json.dumps(outcome, indent=2, ensure_ascii=False))
    if not outcome.get("ok"):
        sys.exit(1)


@forge_group.command("off")
@click.argument("name")
def forge_off(name: str) -> None:
    """Turn a tool off (kept on record)."""
    forge, _ = _forge()
    click.echo("turned off" if forge.deactivate(name) else "no such active tool")


@cli.command("context")
def context_cmd() -> None:
    """Show which standing-instruction files (AGENTS.md, SOUL.md) the agent would read now, which were kept out, and why."""
    from rct_control_plane import context_files, data_home
    from rct_control_plane.mcp_server import REPO_ROOT
    info = context_files.describe(REPO_ROOT, data_home.data_home())
    click.echo(f"enabled : {info['enabled']} (set DELENTIA_CONTEXT_FILES=1; `delentia serve` does)")
    click.echo(f"repo    : {info['repo_root']}\nhome    : {info['home']}")
    for item in info["used"]:
        click.echo(f"read    : {item['name']}  {item['chars']} chars  sha256 {item['sha256'][:16]}" + ("  (cut to the limit)" if item["truncated"] else ""))
    for item in info["refused"]:
        click.echo(click.style(f"REFUSED: {item['name']}  the injection screen found {', '.join(item['findings'])}", fg="red"))
    if not info["used"] and not info["refused"]:
        click.echo("no AGENTS.md, .delentia.md or SOUL.md found")


@cli.group("sessions")
def sessions_group():
    """Past episodes (Round 57). `delentia sessions search "backup job"` finds what you asked the agent and what it answered, Thai or English."""
    pass


@sessions_group.command("search")
@click.argument("query", required=False, default="")
@click.option("--namespace", default=None, help="Whose history (default: the Desk user).")
@click.option("--limit", default=5, show_default=True, type=int)
def sessions_search_cmd(query: str, namespace: Optional[str], limit: int) -> None:
    """Search one person's past episodes: the goal and the final answer of each."""
    from rct_control_plane.data_home import agentic_db_path
    from rct_control_plane.persistence import ControlPlanePersistence
    from rct_control_plane.session_search import SessionLog
    owner = namespace or os.environ.get("DELENTIA_DESK_NAMESPACE", "desk")
    hits = SessionLog(ControlPlanePersistence(db_path=agentic_db_path())).search(owner, query, limit=limit)
    if not hits:
        click.echo("Nothing found.")
    for h in hits:
        click.echo(f"#{h['id']} {time.strftime('%Y-%m-%d %H:%M', time.localtime(h['at']))} [{h['stopped_reason']}] {h['goal'][:120]}")
        if h["answer"]:
            click.echo(f"      -> {h['answer'][:200]}")


@cli.group("checkpoints")
def checkpoints_group():
    """
    Files the agent wrote, and the way back (Round 57). Before delentia_write_repo_file / delentia_patch_repo_file changes a file its previous content is stored;
    a rollback restores it only if the file still holds what the agent wrote (a later edit by a person is never overwritten without --force).

    Examples:
        delentia checkpoints list
        delentia checkpoints diff 12
        delentia checkpoints rollback 12
        delentia checkpoints status
    """
    pass


def _checkpoint_store():
    from rct_control_plane.checkpoints import CheckpointStore
    from rct_control_plane.data_home import agentic_db_path
    from rct_control_plane.persistence import ControlPlanePersistence
    return CheckpointStore(ControlPlanePersistence(db_path=agentic_db_path()))


@checkpoints_group.command("list")
@click.option("--limit", default=30, show_default=True, type=int)
def checkpoints_list_cmd(limit: int) -> None:
    """Newest first."""
    rows = _checkpoint_store().list(limit=limit)
    if not rows:
        click.echo("No checkpoints.")
    for r in rows:
        state = "rolled back" if r["rolled_back_at"] else ("UNPROTECTED" if not r["protected"] else "ok")
        click.echo(f"#{r['id']:<5} {time.strftime('%Y-%m-%d %H:%M', time.localtime(r['created_at']))}  {r['tool'].replace('delentia_', ''):<18} "
                   f"{'new file' if not r['existed_before'] else 'changed '}  {r['rel_path']}  [{state}]")


@checkpoints_group.command("diff")
@click.argument("checkpoint_id", type=int)
def checkpoints_diff_cmd(checkpoint_id: int) -> None:
    """What the write changed (the earlier content against the file now)."""
    from rct_control_plane.checkpoints import CheckpointError
    try:
        click.echo(_checkpoint_store().diff(checkpoint_id) or "(no difference)")
    except CheckpointError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)


@checkpoints_group.command("rollback")
@click.argument("checkpoint_id", type=int)
@click.option("--force", is_flag=True, help="Restore even if the file was changed after the agent wrote it (the current content is kept as a checkpoint).")
def checkpoints_rollback_cmd(checkpoint_id: int, force: bool) -> None:
    """Put the earlier content back."""
    from rct_control_plane.checkpoints import CheckpointError
    try:
        out = _checkpoint_store().rollback(checkpoint_id, force=force)
    except CheckpointError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"{out['path']}: {out['result']} (undo with: delentia checkpoints rollback {out['undo_checkpoint']})" if out["undo_checkpoint"] else f"{out['path']}: {out['result']}")


@checkpoints_group.command("status")
def checkpoints_status_cmd() -> None:
    """How many checkpoints exist and how much space they use."""
    click.echo(json.dumps(_checkpoint_store().status(), indent=2))


@cli.group("cron")
def cron_group():
    """
    Persistent recurring jobs (Round 57): a goal the agent runs on a schedule, unattended, as a normal governed episode, with the result kept in the job
    and optionally delivered to a chat. Written the way a person says it, in English or Thai, or as a cron line.

    Examples:
        delentia cron parse "every weekday at 8:30"
        delentia cron add "Summarise the overnight audit log" --schedule "every weekday at 8:30" --deliver telegram:123456789
        delentia cron add "ตรวจสอบ backup" --schedule "ทุกวันจันทร์ 9 โมงเช้า"
        delentia cron list
        delentia cron pause job_ab12cd34ef  |  resume  |  rm  |  run
    The daemon (`delentia serve`) starts due jobs; `delentia cron run-due` does the same once, by hand.
    """
    pass


def _cron_service():
    from rct_control_plane.cron_jobs import CronService
    from rct_control_plane.data_home import agentic_db_path
    from rct_control_plane.persistence import ControlPlanePersistence
    return CronService(ControlPlanePersistence(db_path=agentic_db_path()))


def _cron_owner(namespace: Optional[str]) -> str:
    return namespace or os.environ.get("DELENTIA_DESK_NAMESPACE", "desk")


@cron_group.command("parse")
@click.argument("text")
def cron_parse(text: str) -> None:
    """Show what a schedule means and its next five runs, without saving anything."""
    import time as _time
    from datetime import datetime
    from rct_control_plane import nl_schedule
    now = _time.time()
    try:
        schedule = nl_schedule.parse(text, now=now)
        runs = nl_schedule.upcoming(schedule, now, 5)
        zone = nl_schedule._tz(schedule.tz)
    except nl_schedule.ScheduleError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"meaning : {nl_schedule.describe(schedule)}")
    for t in runs:
        click.echo("  next  : " + datetime.fromtimestamp(t, zone).strftime("%a %Y-%m-%d %H:%M %Z"))


@cron_group.command("add")
@click.argument("goal")
@click.option("--schedule", "schedule_text", required=True, help='e.g. "every weekday at 8:30", "ทุกวัน 09:00", "in 20 minutes", "*/15 8-18 * * mon-fri".')
@click.option("--name", default="", help="A short label.")
@click.option("--deliver", default=None, help="channel:recipient, e.g. telegram:123456789 (the recipient must be on that channel's allowlist).")
@click.option("--max-runs", default=0, type=int, help="Stop after this many runs (a one-off is 1).")
@click.option("--namespace", default=None, help="Whose job it is (default: the Desk user).")
def cron_add(goal: str, schedule_text: str, name: str, deliver: Optional[str], max_runs: int, namespace: Optional[str]) -> None:
    """Create a job. You are the human here, so no signature is asked; the agent's own tool for this does ask."""
    from rct_control_plane.cron_jobs import CronError
    target = None
    if deliver:
        channel, _, to = deliver.partition(":")
        target = {"channel": channel, "to": to}
    try:
        job = _cron_service().create(_cron_owner(namespace), goal, schedule_text, name=name, deliver=target, created_by="cli", max_runs=max_runs or None)
    except CronError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"created {job['id']}: {job['schedule_meaning']}")
    click.echo("  first run: " + time.strftime("%Y-%m-%d %H:%M", time.localtime(job["next_run_at"])))


@cron_group.command("list")
@click.option("--namespace", default=None)
@click.option("--all", "show_all", is_flag=True, help="Every person's jobs and deleted ones.")
def cron_list(namespace: Optional[str], show_all: bool) -> None:
    """List jobs."""
    service = _cron_service()
    jobs = service.list(None if show_all else _cron_owner(namespace), include_deleted=show_all)
    if not jobs:
        click.echo("No jobs.")
    for j in jobs:
        state = "deleted" if j["deleted"] else ("on" if j["enabled"] else "off")
        nxt = time.strftime("%Y-%m-%d %H:%M", time.localtime(j["next_run_at"])) if j["next_run_at"] else "-"
        click.echo(f"{j['id']}  {state:<7} {j['namespace']:<12} next {nxt}  {j['schedule_meaning']}  | {j['name']}  (runs {j['run_count']}, last {j['last_status'] or '-'})")


def _cron_act(action: str, job_id: str, namespace: Optional[str]) -> None:
    import asyncio
    from rct_control_plane.cron_jobs import CronError
    service = _cron_service()
    owner = _cron_owner(namespace)
    try:
        if action == "rm":
            service.delete(job_id, actor="cli", namespace=owner)
            click.echo("deleted (kept on record; it will not run again)")
        elif action in ("pause", "resume"):
            job = service.set_enabled(job_id, action == "resume", actor="cli", namespace=owner)
            click.echo(f"{action}d; next run " + (time.strftime("%Y-%m-%d %H:%M", time.localtime(job["next_run_at"])) if job["next_run_at"] else "-"))
        elif action == "run":
            from rct_control_plane import cron_jobs
            from rct_control_plane.mcp_server import _kernel
            job = service._owned(job_id, owner)
            ran = asyncio.run(service.run_job(_kernel, job, cron_jobs.deliver_via_gateways))
            click.echo(f"{ran['last_status']}: {ran['last_result']}")
    except CronError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)


for _name, _help in (("pause", "Switch a job off (it keeps its history)."), ("resume", "Switch a job back on."),
                     ("rm", "Delete a job (soft: the record stays)."), ("run", "Run a job now, once, and show the result.")):
    def _make(action: str, help_text: str) -> None:
        @cron_group.command(action, help=help_text)
        @click.argument("job_id")
        @click.option("--namespace", default=None)
        def _command(job_id: str, namespace: Optional[str]) -> None:
            _cron_act(action, job_id, namespace)
    _make(_name, _help)


@cron_group.command("run-due")
def cron_run_due() -> None:
    """Run every job that is due, once, and wait for them (what the daemon does every 15 seconds)."""
    import asyncio
    from rct_control_plane import cron_jobs
    from rct_control_plane.mcp_server import _kernel
    ran = asyncio.run(_cron_service().run_due(_kernel, cron_jobs.deliver_via_gateways))
    click.echo(f"{len(ran)} job(s) ran")
    for j in ran:
        click.echo(f"  {j['id']} {j['last_status']}: {(j['last_result'] or '')[:200]}")


@cli.command("pause")
@click.option("--reason", default="", help="why (shown to the owner and in the audit trail)")
@click.option("--db", default=None)
def pause_command(reason: str, db: Optional[str]) -> None:
    """Stop the agent: from now on no episode starts and no tool runs, from any entry point (chat, cron, subagents, API). Free; lifting it is signed."""
    from rct_control_plane import envelope
    state = envelope.pause(reason, by="cli", persistence=_audit_db(db))
    click.echo(f"paused ({envelope.pause_path()}). Lift it with: delentia resume")
    if state["reason"]:
        click.echo(f"reason: {state['reason']}")


@cli.command("resume")
@click.option("--approval", default=None, help="the signed approval id (needed when any approver key is configured)")
@click.option("--db", default=None)
def resume_command(approval: Optional[str], db: Optional[str]) -> None:
    """Lift a pause. With an approver key configured this needs a signature: without --approval it prints the action to sign."""
    from rct_control_plane import envelope
    persistence = _audit_db(db)
    try:
        was = envelope.resume(by="cli", persistence=persistence, approval_id=approval)
    except envelope.ResumeRefused as exc:
        if approval is None and envelope.status(persistence)["resume_needs_signature"]:
            pending = envelope.request_resume(persistence, requested_by="cli")
            click.echo(f"resuming needs a signature. Approval id: {pending['approval_id']}")
            click.echo(pending["how"])
            sys.exit(2)
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo("resumed" if was else "it was not paused")


@cli.command("limits")
@click.option("--db", default=None)
def limits_command(db: Optional[str]) -> None:
    """Show whether the agent is paused, the spending/flood limits (environment variables) and how much of them the last 24 hours used."""
    from rct_control_plane import envelope
    report = envelope.status(_audit_db(db))
    state = report["paused"]
    click.echo("PAUSED by %s: %s" % (state["by"], state["reason"] or "(no reason given)") if state else "running (not paused)")
    for name, value in report["limits"].items():
        click.echo(f"  {name}: {value if value is not None else 'no limit'}")
    click.echo(f"last 24 h: {report['last_24h']}")
    click.echo(f"last hour: {report['last_hour']}")
    if not report["any_limit_set"]:
        click.echo("no spending or flood limit is set: see DELENTIA_DAILY_BUDGET_USD, DELENTIA_DAILY_MAX_TOKENS, DELENTIA_USER_DAILY_BUDGET_USD, DELENTIA_EPISODES_PER_HOUR_PER_USER")
    click.echo("resuming needs a signature" if report["resume_needs_signature"] else "resuming needs no signature (no approver key is configured)")


@cli.group("backup")
def backup_group():
    """Back up and restore the runtime's own state (databases, owner configuration). Private keys stay out unless you ask."""


@backup_group.command("create")
@click.option("--out", required=True, help="the zip to write (never overwritten)")
@click.option("--include-keys", is_flag=True, help="also include private keys and token files (the backup is then as sensitive as the keys)")
def backup_create(out: str, include_keys: bool) -> None:
    from rct_control_plane import backup
    try:
        done = backup.create_backup(out, include_keys=include_keys)
    except backup.BackupError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"wrote {done['path']}: {done['files']} file(s), {done['bytes']} bytes")
    if done["keys_note"]:
        click.echo(done["keys_note"])


@backup_group.command("verify")
@click.argument("path")
def backup_verify(path: str) -> None:
    from rct_control_plane import backup
    try:
        done = backup.verify_backup(path)
    except backup.BackupError as exc:
        click.echo(click.style(f"NOT VALID: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"valid: {done['files']} file(s); keys included: {done['includes_keys']}")


@backup_group.command("erasure-check")
@click.argument("paths", nargs=-1, required=True)
@click.option("--db", default=None, help="Persistence DB (default: the kernel's).")
def backup_erasure_check(paths: tuple, db: Optional[str]) -> None:
    """Which of these backups (files, or folders of *.zip) still hold the words of a person who was erased afterwards. Exit code 1 if any does. Nothing is deleted."""
    from rct_control_plane import backup
    result = backup.erasure_check([*paths], _audit_db(db))      # not list(): the legacy `list` command shadows the builtin in this module
    click.echo(f"{result['erasures_recorded']} erasure(s) recorded; {result['backups_checked']} backup(s) checked")
    for r in result["report"]:
        label = {"ok": "ok", "holds_erased_people": "HOLDS ERASED PEOPLE", "not_a_valid_backup": "NOT A VALID BACKUP"}[r["status"]]
        click.echo(f"  [{label}] {r['backup']}" + (f"  namespaces: {', '.join(r['namespaces'])}" if r.get("namespaces") else "") + (f"  {r['detail']}" if r.get("detail") else ""))
        if r.get("advice"):
            click.echo(f"      -> {r['advice']}")
    sys.exit(1 if result["backups_holding_erased_people"] else 0)


@backup_group.command("restore")
@click.argument("path")
@click.option("--to", required=True, help="a folder; files go under <to>/home (the data home) and <to>/user (~/.delentia)")
@click.option("--force", is_flag=True, help="move files that already exist aside (never deleted) instead of refusing")
def backup_restore(path: str, to: str, force: bool) -> None:
    from rct_control_plane import backup
    try:
        done = backup.restore_backup(path, to, force=force)
    except backup.BackupError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"restored {done['restored']} file(s) into {done['to']} ({done['moved_aside']} existing file(s) moved aside)")


@cli.command("host-metrics")
@click.option("--format", "fmt", type=click.Choice(["json", "prometheus"]), default="json", show_default=True)
def host_metrics_cmd(fmt: str) -> None:
    """The host as an operator watches it: process, system, work in flight, spend, witness lag. A figure that cannot be read here is null and named."""
    from rct_control_plane import host_metrics
    from rct_control_plane.data_home import agentic_db_path
    from rct_control_plane.persistence import ControlPlanePersistence
    found = host_metrics.collect(ControlPlanePersistence(db_path=agentic_db_path()))      # Round 101: where the spend ledger and the audit rows are, not the older control-plane file
    click.echo(host_metrics.to_prometheus(found) if fmt == "prometheus" else json.dumps(found, indent=2, default=str))


@cli.command("insights")
@click.option("--days", default=7, show_default=True, type=int)
@click.option("--db", default=None)
def insights_command(days: int, db: Optional[str]) -> None:
    """What the agent has been doing: episodes, tokens and money per day, why episodes stopped, signatures asked."""
    from rct_control_plane import insights
    click.echo(insights.render(insights.report(_audit_db(db), days)))


@cli.group("task")
def task_group():
    """Tasks that outlive one episode: a goal in steps, each step a governed episode (the daemon advances them; `advance` does it by hand)."""


def _task_board(db: Optional[str]):
    from rct_control_plane.task_board_runtime import get_board
    return get_board(_audit_db(db))


@task_group.command("create")
@click.argument("goal")
@click.option("--step", "steps", multiple=True, help="a step (repeat for several); without any, the RCT-7 plan of the goal is used")
@click.option("--namespace", default="owner", show_default=True)
@click.option("--review", is_flag=True, help="make a DRAFT: show the plan and run nothing until `delentia task start`")
@click.option("--db", default=None)
def task_create(goal: str, steps: tuple, namespace: str, review: bool, db: Optional[str]) -> None:
    from rct_control_plane.task_board import TaskError
    try:
        task = _task_board(db).create(namespace, goal, _list(steps) or None, review=review)
    except TaskError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    if review:
        click.echo(f"draft {task['id']} - the plan, nothing has run:")
        for s_ in task["steps"]:
            click.echo(f"  {s_['n']}. {s_['text']}")
        click.echo(f"change it: delentia task plan {task['id']} --step ... ; run it: delentia task start {task['id']}")
    else:
        click.echo(f"created {task['id']} with {len(task['steps'])} step(s); the daemon runs it, or: delentia task advance {task['id']}")


def _task_call(fn_name: str, task_id: str, db: Optional[str], **kwargs: Any) -> Dict[str, Any]:
    from rct_control_plane.task_board import TaskError
    try:
        return getattr(_task_board(db), fn_name)(task_id, **kwargs)
    except TaskError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)


@task_group.command("plan")
@click.argument("task_id")
@click.option("--step", "steps", multiple=True, required=True, help="the new steps, in order (repeat); they replace every step that has not run yet")
@click.option("--db", default=None)
def task_plan(task_id: str, steps: tuple, db: Optional[str]) -> None:
    """Rewrite the steps that have not run yet (a draft: all of them)."""
    task = _task_call("edit_plan", task_id, db, steps=_list(steps))
    click.echo(f"{task['id']}: {task['status']}, {sum(1 for s_ in task['steps'] if s_['status'] == 'pending')} step(s) still to run")


@task_group.command("start")
@click.argument("task_id")
@click.option("--db", default=None)
def task_start(task_id: str, db: Optional[str]) -> None:
    """Let a draft run."""
    task = _task_call("start", task_id, db)
    click.echo(f"{task['id']}: {task['status']} - the daemon will run it, or: delentia task advance {task['id']}")


@task_group.command("replan")
@click.argument("task_id")
@click.option("--step", "steps", multiple=True, help="the steps for the new draft (default: the steps that did not finish)")
@click.option("--db", default=None)
def task_replan(task_id: str, steps: tuple, db: Optional[str]) -> None:
    """After a failed or cancelled task: a new DRAFT that carries over what was done. Nothing runs until you start it."""
    task = _task_call("replan", task_id, db, steps=_list(steps) or None)
    click.echo(f"draft {task['id']} - {task['note']}")
    for s_ in task["steps"]:
        click.echo(f"  {s_['n']}. [{s_['status']}] {s_['text'][:80]}")


@task_group.command("list")
@click.option("--namespace", default=None)
@click.option("--db", default=None)
def task_list(namespace: Optional[str], db: Optional[str]) -> None:
    for t in _task_board(db).list(namespace):
        done = sum(1 for s in t["steps"] if s["status"] == "done")
        click.echo(f"{t['id']}  {t['status']:<17} {done}/{len(t['steps'])}  {t['namespace']}  {t['goal'][:60]}")


@task_group.command("show")
@click.argument("task_id")
@click.option("--db", default=None)
def task_show(task_id: str, db: Optional[str]) -> None:
    task = _task_board(db).get(task_id)
    if task is None:
        click.echo(click.style("Error: no such task", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"{task['id']}  {task['status']}  {'TAINTED by ' + str(task['taint_source']) if task['tainted'] else 'clean'}  {task.get('note') or ''}")
    click.echo(f"goal: {task['goal']}")
    for s in task["steps"]:
        click.echo(f"  {s['n']}. [{s['status']}] {s['text'][:70]}" + (f" -> {s['summary']}" if s.get("summary") else "") + (f"  (approval {s['approval_id']})" if s.get("approval_id") else ""))


@task_group.command("advance")
@click.argument("task_id")
@click.option("--all", "all_steps", is_flag=True, help="keep going until the task is done, failed or waiting for someone")
@click.option("--db", default=None)
def task_advance(task_id: str, all_steps: bool, db: Optional[str]) -> None:
    import asyncio
    board = _task_board(db)
    task = asyncio.run(board.run_to_completion(task_id) if all_steps else board.advance(task_id))
    click.echo(f"{task['id']}: {task['status']} {task.get('note') or ''}")


@task_group.command("cancel")
@click.argument("task_id")
@click.option("--db", default=None)
def task_cancel(task_id: str, db: Optional[str]) -> None:
    from rct_control_plane.task_board import TaskError
    try:
        task = _task_board(db).cancel(task_id)
    except TaskError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"{task['id']}: {task['status']}")


@cli.group("hooks")
def hooks_group():
    """Hooks: your own signed code that can make the agent STRICTER (refuse or demand a signature before a tool, hide parts of a tool's result) and never looser.

    \b
        delentia hooks propose no_secrets_in_args my_hook.py "refuse commands that name a key file"
        delentia hooks request no_secrets_in_args      # then: delentia approvals approve <id> --key ...
        delentia hooks activate <approval_id>
        delentia hooks list | disable <name>
    """


def _hook_registry(db: Optional[str]):
    from rct_control_plane.hooks import HookRegistry
    return HookRegistry(_audit_db(db))


@hooks_group.command("propose")
@click.argument("name")
@click.argument("code_file", type=click.Path(exists=True, dir_okay=False))
@click.argument("description", default="")
@click.option("--db", default=None)
def hooks_propose(name: str, code_file: str, description: str, db: Optional[str]) -> None:
    """Check a hook file (static rules + a probe in another process) and store it as PROPOSED. Nothing runs until it is signed."""
    from rct_control_plane.hooks import HookError
    try:
        result = _hook_registry(db).propose(name, Path(code_file).read_text(encoding="utf-8"), description)
    except HookError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"{result['name']}: {result['status']}  points: {', '.join(result['points']) or '-'}  sha256 {result['code_sha256'][:16]}")
    for problem in result["verification"].get("problems", []):
        click.echo(click.style(f"  - {problem}", fg="red"))
    if result["status"] != "PROPOSED":
        sys.exit(1)
    click.echo(f"next: delentia hooks request {name}")


@hooks_group.command("request")
@click.argument("name")
@click.option("--db", default=None)
def hooks_request(name: str, db: Optional[str]) -> None:
    """Ask for the human signature over this exact code."""
    from rct_control_plane.hooks import HookError
    try:
        record = _hook_registry(db).request_activation(name)
    except HookError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"approval {record.approval_id}  digest {record.action_sha256}\nsign it with: delentia approvals approve {record.approval_id} --key <your key>")


@hooks_group.command("activate")
@click.argument("approval_id")
@click.option("--db", default=None)
def hooks_activate(approval_id: str, db: Optional[str]) -> None:
    """Switch the hook on once its approval is signed (every signature is re-verified and the code is re-hashed)."""
    from rct_control_plane.approvals import ApprovalError
    try:
        click.echo(json.dumps(_hook_registry(db).activate(approval_id), indent=2))
    except ApprovalError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)


@hooks_group.command("list")
@click.option("--db", default=None)
def hooks_list(db: Optional[str]) -> None:
    for h in _hook_registry(db).list():
        click.echo(f"{h['name']:<28} {h['status']:<18} {', '.join(h['points']) or '-':<42} {h['description'][:50]}")


@hooks_group.command("disable")
@click.argument("name")
@click.option("--db", default=None)
def hooks_disable(name: str, db: Optional[str]) -> None:
    """Turn a hook off (no signature needed: it only removes a tightening you chose). The code and the record stay."""
    click.echo("disabled" if _hook_registry(db).disable(name) else "no active hook with that name")


@cli.group("trajectories")
def trajectories_group():
    """What episodes actually did (steps, redacted), for evaluating or training a model. OFF unless DELENTIA_RECORD_TRAJECTORIES=1; stays on this machine."""


@trajectories_group.command("stats")
def trajectories_stats() -> None:
    from rct_control_plane import trajectories
    report = trajectories.stats()
    click.echo(f"recording is {'ON' if trajectories.enabled() else 'off'} in this shell; {report['episodes']} episode(s) on disk ({report['verified']} verified, {report['tainted']} tainted)")
    for tool, n in list(report["tools"].items())[:15]:
        click.echo(f"  {n:5}  {tool}")


@trajectories_group.command("export")
@click.argument("out_path")
@click.option("--verified-only", is_flag=True)
@click.option("--exclude-tainted", is_flag=True, help="leave out episodes that read text from outside (recommended before training)")
def trajectories_export(out_path: str, verified_only: bool, exclude_tainted: bool) -> None:
    """Write the recorded episodes as JSON Lines (will not overwrite a file)."""
    from rct_control_plane import trajectories
    try:
        done = trajectories.export(out_path, verified_only=verified_only, exclude_tainted=exclude_tainted)
    except FileExistsError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"wrote {done['written']} episode(s) to {done['path']} ({done['skipped']} left out)")


@cli.group("webhook")
def webhook_group():
    """Signed webhooks that start the agent (routes live in <data home>/webhooks.json; secrets only in environment variables)."""


@webhook_group.command("list")
def webhook_list() -> None:
    """The routes being served, whether each one's secret is set, and what is wrong with the ones that are not served."""
    from rct_control_plane import webhook_triggers as wt
    routes, problems = wt.load_routes()
    click.echo(f"config: {wt.config_path()}")
    for r in routes.values():
        state = "open" if wt.secret_of(r) else f"CLOSED (set {r.secret_env}, at least {wt.MIN_SECRET} characters)"
        target = f" -> {r.deliver['channel']}:{r.deliver['to']}" if r.deliver else ""
        click.echo(f"  POST /v1/webhooks/{r.name}  [{r.verify}, {r.mode}, {state}]  events: {', '.join(r.events) or 'any'}{target}")
    for problem in problems:
        click.echo(click.style(f"  NOT SERVED: {problem}", fg="yellow"))
    if not routes and not problems:
        click.echo("  no routes")


@webhook_group.command("sign")
@click.argument("route")
@click.option("--body", default="{}", help="the exact request body to sign")
def webhook_sign(route: str, body: str) -> None:
    """Print the headers a sender must add for this body (to try a route with curl). Uses the route's secret from the environment."""
    import time as _time
    from rct_control_plane import webhook_triggers as wt
    routes, _ = wt.load_routes()
    chosen = routes.get(route)
    secret = wt.secret_of(chosen) if chosen else None
    if chosen is None or secret is None or chosen.verify != "generic-v2":
        click.echo(click.style("Error: no such generic-v2 route with a usable secret", fg="red"), err=True)
        sys.exit(1)
    stamp = int(_time.time())
    click.echo(f"X-Webhook-Timestamp: {stamp}")
    click.echo(f"X-Webhook-Signature-V2: {wt.sign_generic_v2(secret, body.encode('utf-8'), stamp)}")


@cli.group("pairing")
def pairing_group():
    """DM pairing: people the agent does not know yet ask for a code; you let them in by SIGNING it (delentia approvals approve <code>)."""


@pairing_group.command("list")
@click.option("--db", default=None)
def pairing_list(db: Optional[str]) -> None:
    """Requests waiting for your signature and the people who are let in."""
    from rct_control_plane import pairing
    view = pairing.state(_audit_db(db))
    click.echo(f"pairing is {'ON' if view['enabled'] else 'OFF (set DELENTIA_PAIRING=1)'}")
    click.echo(f"waiting ({len(view['pending'])}):")
    for p in view["pending"]:
        click.echo(f"  code {p['code']}  {p['channel']}  sender {p['sender_id']}   -> delentia approvals approve {p['code']} --key <key>")
    live = [g for g in view["grants"] if not g["revoked_at"]]
    click.echo(f"let in ({len(live)}):")
    for g in live:
        click.echo(f"  {g['channel']}  sender {g['sender_id']}   (approval {g['approval_id']})")


@pairing_group.command("revoke")
@click.argument("channel")
@click.argument("sender_id")
@click.option("--db", default=None)
def pairing_revoke(channel: str, sender_id: str, db: Optional[str]) -> None:
    """Take a person's access away again (audited). Closing a door needs no signature."""
    from rct_control_plane import pairing
    if pairing.revoke(channel, sender_id, actor="cli", persistence=_audit_db(db)):
        click.echo(f"revoked {channel} {sender_id}")
    else:
        click.echo(click.style(f"{channel} {sender_id} was not let in by pairing (an allowlist entry in the environment is removed there)", fg="yellow"), err=True)
        sys.exit(1)


@cli.group("tokens")
def tokens_group():
    """
    One API token per person (Round 54). The server takes a person's identity (namespace, memory, role in the FDIA policy)
    from the token, never from a field in the request.

    Examples:
        delentia tokens create alice
        delentia tokens list
        delentia tokens revoke alice
    """
    pass


def _audit_identity(action: str, name: str) -> None:
    """Who was given or lost access is part of the audit trail (the name and the action; never the token or its hash)."""
    try:
        _audit_db(None).append_audit(entity_type="identity", entity_id=name, action=action, actor="cli", changes={"name": name})
    except Exception as exc:        # noqa: BLE001 - the token change itself already happened
        click.echo(click.style(f"warning: could not write the audit row ({type(exc).__name__})", fg="yellow"), err=True)


@tokens_group.command("create")
@click.argument("name")
@click.option("--owner", is_flag=True, help="an owner may use the Desk, the audit trail, policies and the MCP gateway; a person may only talk to the agent and manage their own things")
def tokens_create(name: str, owner: bool) -> None:
    """Add a person and print their token. It is shown once; only its SHA-256 is stored."""
    from rct_control_plane import api_tokens
    try:
        token = api_tokens.create(name, owner=owner)
    except api_tokens.TokenFileError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    _audit_identity("token_created", name)
    if owner:
        _audit_identity("owner_granted", name)
    click.echo(f"token for {name} (copy it now; it cannot be shown again):\n{token}\n"
               f"send it as 'Authorization: Bearer <token>'. File: {api_tokens.tokens_path()}")


@tokens_group.command("list")
def tokens_list() -> None:
    """Names and state; never a token."""
    from rct_control_plane import api_tokens
    try:
        entries = api_tokens.load_entries()
    except api_tokens.TokenFileError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    if not entries:
        click.echo("No per-person tokens: the single DELENTIA_API_TOKEN (or loopback only) applies.")
    for user in entries:
        click.echo(f"{user['name']:<24} {'REVOKED' if user.get('disabled') else 'active':<8} {'owner' if user.get('owner') else 'person':<7} {time.strftime('%Y-%m-%d', time.localtime(user.get('created_at', 0)))}")


@tokens_group.command("owner")
@click.argument("name")
@click.option("--off", is_flag=True, help="take the owner mark away again")
def tokens_owner(name: str, off: bool) -> None:
    """Make an existing person an owner (the Desk, audit, policies, MCP gateway) - or, with --off, an ordinary person. Host-side: it edits the tokens file."""
    from rct_control_plane import api_tokens
    try:
        changed = api_tokens.set_owner(name, not off)
        if changed:
            _audit_identity("owner_revoked" if off else "owner_granted", name)
        click.echo(("ok" if changed else "nothing to change (no such person, or already so)"))
    except api_tokens.TokenFileError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)


@tokens_group.command("revoke")
@click.argument("name")
def tokens_revoke(name: str) -> None:
    """Disable a person's token (the entry stays on record)."""
    from rct_control_plane import api_tokens
    try:
        changed = api_tokens.revoke(name)
        if changed:
            _audit_identity("token_revoked", name)
        click.echo("revoked" if changed else "no active token with that name")
    except api_tokens.TokenFileError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)


@cli.group("skills")
def skills_group():
    """
    Skills the agent can be reminded of (Round 55: the bundled starter library).

    Examples:
        delentia skills starter check      # are all bundled playbooks valid against the live tool registry?
        delentia skills starter install    # add them to the skill library (idempotent)
        delentia skills list
    """
    pass


@skills_group.command("import")
@click.argument("source")
@click.option("--yes", is_flag=True, help="I have read the instructions (skip the question).")
def skills_import_cmd(source: str, yes: bool) -> None:
    """Import a SKILL.md from a file or an https address. You are shown the instructions and asked; refused if the injection screen finds anything; the agent cannot do this itself."""
    from pathlib import Path as _Path
    from rct_control_plane import skill_format
    from rct_control_plane.skill_library import SkillLibrary
    try:
        if source.lower().startswith(("http://", "https://")):
            text = skill_format.fetch(source)
        else:
            text = _Path(source).read_text(encoding="utf-8")
        parsed = skill_format.parse(text)
        from rct_control_plane.mcp_server import mcp
        import asyncio as _asyncio
        known = [t.name for t in _asyncio.run(mcp.list_tools())]
        unknown = skill_format.check_tools(parsed, known)
        click.echo(f"--- {parsed.name} {parsed.version}: {parsed.description}\n{parsed.body}\n---")
        if not yes and not click.confirm("The model will read the text above as guidance. Have you read it and do you trust it?"):
            click.echo("not imported")
            sys.exit(1)
        outcome = skill_format.install(SkillLibrary(), parsed, source, reviewed=True)
    except (skill_format.SkillFormatError, OSError) as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"{outcome['status']}: {outcome['skill_id']} ({parsed.name})")
    if unknown:
        click.echo(f"note: it mentions tools this runtime does not have: {', '.join(unknown)}")


@skills_group.command("export")
@click.argument("skill_id")
@click.option("--out", default=None, help="Write the SKILL.md here instead of printing it.")
def skills_export_cmd(skill_id: str, out: Optional[str]) -> None:
    """Write one of this runtime's skills (learned, bundled or imported) as a SKILL.md."""
    from pathlib import Path as _Path
    from rct_control_plane import skill_format
    from rct_control_plane.skill_library import SkillLibrary
    record = SkillLibrary().get_skill(skill_id)
    if record is None:
        click.echo(click.style(f"Error: no skill {skill_id!r} (see `delentia skills list`)", fg="red"), err=True)
        sys.exit(1)
    text = skill_format.export(record)
    if out:
        _Path(out).write_text(text, encoding="utf-8")
        click.echo(f"wrote {out}")
    else:
        click.echo(text)


@skills_group.group("starter")
def skills_starter_group():
    """The playbooks that ship with the runtime (written by people, not learned)."""
    pass


@skills_starter_group.command("check")
def skills_starter_check() -> None:
    """Validate the bundle: every tool exists, no playbook carries an instruction, approvals are stated."""
    import asyncio
    from rct_control_plane import starter_skills
    from rct_control_plane.mcp_server import mcp
    names = [t.name for t in asyncio.run(mcp.list_tools())]
    problems = starter_skills.validate(known_tools=names)
    click.echo(f"{len(starter_skills.STARTER_SKILLS)} bundled playbooks, {len(names)} tools in the registry")
    for problem in problems:
        click.echo(click.style(f"  problem: {problem}", fg="red"))
    if problems:
        sys.exit(1)
    click.echo(click.style("  all valid", fg="green"))


@skills_starter_group.command("install")
def skills_starter_install() -> None:
    """Add the bundled playbooks to the skill library. Safe to run again."""
    from rct_control_plane import starter_skills
    from rct_control_plane.skill_library import SkillLibrary
    counts = starter_skills.install_starter_skills(SkillLibrary())
    click.echo(f"added {counts['added']}, updated {counts['updated']}, unchanged {counts['unchanged']} (of {counts['total']})")


@skills_group.command("list")
@click.option("--limit", default=50, show_default=True)
def skills_list(limit: int) -> None:
    """The skills now offered to the agent, bundled ones marked."""
    from rct_control_plane.skill_library import SkillLibrary
    for skill in SkillLibrary().list_active(limit):
        kind = "bundled" if skill.bundled else "learned"
        click.echo(f"  [{kind:7}] reliability {skill.reliability:.2f}  uses {skill.uses:3}  {skill.problem_statement[:80]}")


@skills_group.command("curate")
@click.option("--apply", "apply_changes", is_flag=True, help="archive the skills with evidence against them (weak, refusal, duplicate); without it nothing changes")
@click.option("--include-stale", is_flag=True, help="with --apply, also archive skills that were never reused in 90 days")
@click.option("--skills-db", default=None, help="the skill library file (default: the data home's)")
@click.option("--db", default=None, help="the persistence DB for the audit rows")
def skills_curate(apply_changes: bool, include_stale: bool, skills_db: Optional[str], db: Optional[str]) -> None:
    """Review the learned skills: which are weak, refusals in disguise, duplicates or stale. Archives, never deletes; starter and imported skills are never touched."""
    from rct_control_plane import skill_curator
    from rct_control_plane.skill_library import SkillLibrary
    library = SkillLibrary(db_path=skills_db)
    if not apply_changes:
        report = skill_curator.review(library)
        click.echo(f"{report['skills_reviewed']} learned skill(s) reviewed ({report['protected']} starter/imported left alone); {len(report['proposals'])} proposal(s): {report['counts'] or 'none'}")
        for p in report["proposals"]:
            click.echo(f"  [{p['kind']:9}] {p['id']}  {p['problem'][:60]}  - {p['reason']}")
        if report["proposals"]:
            click.echo("archive them with: delentia skills curate --apply")
        return
    kinds = skill_curator.EVIDENCE_KINDS + (("stale",) if include_stale else ())
    outcome = skill_curator.apply(library, _audit_db(db), kinds)
    click.echo(f"archived {len(outcome['archived'])} skill(s); {len(outcome['left_as_proposals'])} left as proposals")
    for p in outcome["archived"]:
        click.echo(f"  archived [{p['kind']}] {p['id']}  {p['problem'][:60]}")


@skills_group.command("unarchive")
@click.argument("skill_id")
@click.option("--skills-db", default=None)
def skills_unarchive(skill_id: str, skills_db: Optional[str]) -> None:
    """Offer an archived skill again."""
    from rct_control_plane.skill_library import SkillLibrary
    click.echo("offered again" if SkillLibrary(db_path=skills_db).unarchive(skill_id) else "no archived skill with that id")


@cli.group("demo")
def demo_group():
    """
    A first run you can do, check and repeat yourself (Round 63): sample quotes, a Thai goal, real tools, a result file.

    Examples:
        delentia demo init
        delentia demo run compare
        delentia demo run edit           # stops and waits for a signed approval
        delentia demo approve <id>
        delentia demo status
    """
    pass


_DEMO_ROOT_OPTION = click.option("--dir", "root", default=None, type=click.Path(file_okay=False), help="Demo folder (default: ~/delentia-demo).")


def _demo_root(root: Optional[str]) -> "Path":
    from pathlib import Path as _Path
    from rct_control_plane import demo as demo_module
    return _Path(root).expanduser() if root else demo_module.DEFAULT_ROOT


@demo_group.command("init")
@_DEMO_ROOT_OPTION
@click.option("--lang", type=click.Choice(["th", "en"]), default=None,
              help="Language of the sample quotes and of every report (th | en). Default: th, or DELENTIA_DEMO_LANG. A folder keeps the language it was made with.")
def demo_init(root: Optional[str], lang: Optional[str]) -> None:
    """Make the demo folder: three synthetic quotes, a demo approver key, an audit key. Never overwrites."""
    from rct_control_plane import demo as demo_module
    wanted = lang or os.environ.get("DELENTIA_DEMO_LANG", "th").strip().lower()
    out = demo_module.init(_demo_root(root), wanted if wanted in ("th", "en") else "th")
    if out.get("lang") == "en":
        click.echo(f"Demo folder: {out['root']}")
        click.echo("Created: " + (", ".join(out["created"]) or "nothing (everything was already there)"))
        click.echo("Next: delentia demo run compare --scripted   (no model needed)   or   delentia model show, then   delentia demo run compare")
        return
    click.echo(f"เดโมอยู่ที่ {out['root']}")
    click.echo("สร้างใหม่: " + (", ".join(out["created"]) or "ไม่มี (มีครบอยู่แล้ว)"))
    click.echo("ต่อไป: delentia demo run compare --scripted  (ไม่ต้องมีโมเดล)  หรือ  delentia model show  แล้ว  delentia demo run compare")


@demo_group.command("reset")
@_DEMO_ROOT_OPTION
def demo_reset(root: Optional[str]) -> None:
    """Put the sample quotes back as `demo init` wrote them (a copy of any changed file is kept in results/; nothing is deleted)."""
    from rct_control_plane import demo as demo_module
    from rct_control_plane import demo_lang
    out = demo_module.reset(_demo_root(root))
    en = demo_lang.lang_of(_demo_root(root)) == "en"
    if not out["restored"]:
        click.echo("The sample files are still as they were at init: nothing to do" if en else "ไฟล์ตัวอย่างยังเหมือนตอน init ไม่ต้องทำอะไร")
        return
    click.echo(("Sample files restored: " if en else "คืนไฟล์ตัวอย่างแล้ว: ") + ", ".join(out["restored"]))
    click.echo(f"A copy of the changed files is kept at {out['backup']}" if en else f"สำเนาไฟล์ที่ถูกแก้เก็บไว้ที่ {out['backup']}")


@demo_group.command("run")
@click.argument("goal")
@_DEMO_ROOT_OPTION
@click.option("--max-iterations", default=8, show_default=True)
@click.option("--max-seconds", default=300.0, show_default=True)
@click.option("--scripted", is_flag=True, help="No model needed: a fixed program stands in for the model (compare | budget | edit). Tools, gate, signatures and audit are real.")
@click.option("--mode", "--autonomy", "autonomy_mode", type=click.Choice(["flow", "strict"]), default=None, help="Guard for this run only (tighten only).")
def demo_run(goal: str, root: Optional[str], max_iterations: int, max_seconds: float, scripted: bool, autonomy_mode: Optional[str] = None) -> None:
    """Run GOAL: compare | edit | remember | ask | budget | injection, or any sentence of your own."""
    import asyncio
    if autonomy_mode:
        from rct_control_plane import autonomy
        os.environ[autonomy.RUN_ENV] = autonomy_mode
    from rct_control_plane import demo as demo_module
    from rct_control_plane import demo_lang
    from rct_control_plane.model_config import ModelConfigError
    en = demo_lang.lang_of(_demo_root(root)) == "en"
    try:
        out = asyncio.run(demo_module.run_goal(_demo_root(root), goal, max_iterations=max_iterations, max_seconds=max_seconds, scripted=scripted))
    except ModelConfigError as exc:
        if en:
            click.echo(f"The model is not set up completely: {exc}")
            click.echo("Try the demo without a model:  delentia demo run compare --scripted")
        else:
            click.echo(f"ยังตั้งโมเดลไม่ครบ: {exc}")
            click.echo("ลองดูเดโมโดยไม่ต้องมีโมเดล:  delentia demo run compare --scripted")
        raise SystemExit(2) from None
    click.echo(out["report"])
    click.echo(("Result file: " if en else "ไฟล์ผล: ") + out["report_path"])
    approval = out["result"].get("approval_id")
    if approval:
        click.echo((f"Waiting for approval, id {approval}  ->  delentia demo approve {approval}" if en else f"รออนุมัติ รหัส {approval}  →  delentia demo approve {approval}") + (" --scripted" if scripted else ""))
    if str(out["result"].get("stopped_reason")) in ("llm_error", "model_not_running") and not scripted:
        click.echo("No model that works yet? Try the demo without a model:  delentia demo run compare --scripted" if en else "ยังไม่มีโมเดลที่ใช้ได้? ลองดูเดโมโดยไม่ต้องมีโมเดล:  delentia demo run compare --scripted")
    if out["checks"] is not None and not all(c["ok"] for c in out["checks"]):
        raise SystemExit(1)


@demo_group.command("approve")
@click.argument("approval_id")
@_DEMO_ROOT_OPTION
@click.option("--max-iterations", default=8, show_default=True)
@click.option("--max-seconds", default=300.0, show_default=True)
@click.option("--scripted", is_flag=True, help="Use together with `demo run edit --scripted`.")
def demo_approve(approval_id: str, root: Optional[str], max_iterations: int, max_seconds: float, scripted: bool) -> None:
    """Sign a waiting action with the DEMO key (kept on this machine, demo only) and let the agent continue."""
    import asyncio
    from rct_control_plane import demo as demo_module
    from rct_control_plane import demo_lang
    out = asyncio.run(demo_module.approve(_demo_root(root), approval_id, max_iterations=max_iterations, max_seconds=max_seconds, scripted=scripted))
    click.echo(out["report"])
    click.echo(("Result file: " if demo_lang.lang_of(_demo_root(root)) == "en" else "ไฟล์ผล: ") + out["report_path"])


@demo_group.command("reject")
@click.argument("approval_id")
@_DEMO_ROOT_OPTION
def demo_reject(approval_id: str, root: Optional[str]) -> None:
    """Refuse a waiting action with the DEMO key. Nothing runs, and that approval can never be used afterwards."""
    import asyncio
    from rct_control_plane import demo as demo_module
    from rct_control_plane import demo_lang
    out = asyncio.run(demo_module.reject(_demo_root(root), approval_id))
    click.echo(out["report"])
    click.echo(("Result file: " if demo_lang.lang_of(_demo_root(root)) == "en" else "ไฟล์ผล: ") + out["report_path"])


@demo_group.command("export-trace")
@_DEMO_ROOT_OPTION
@click.option("--last", default=3, show_default=True, help="How many of the newest result files to include.")
@click.option("--out", "out_path", default=None, type=click.Path(dir_okay=False), help="Write to this file instead of the screen.")
def demo_export_trace(root: Optional[str], last: int, out_path: Optional[str]) -> None:
    """The newest runs as ONE document with keys, e-mail addresses, IP addresses and your home folder removed - for a video description, an issue or a report. Read it before you publish."""
    from rct_control_plane import demo as demo_module
    out = demo_module.export_trace(_demo_root(root), last=last)
    if out_path:
        Path(out_path).write_text(out["text"], encoding="utf-8")
        click.echo(f"เขียนแล้ว: {out_path} ({len(out['files'])} ไฟล์, แทนที่ {out['replacements']} จุด) — อ่านก่อนเผยแพร่")
    else:
        click.echo(out["text"])


@demo_group.command("status")
@_DEMO_ROOT_OPTION
def demo_status(root: Optional[str]) -> None:
    """Folders, waiting approvals, memories and whether the audit chain verifies."""
    from rct_control_plane import demo as demo_module
    info = demo_module.status(_demo_root(root))
    click.echo(json.dumps(info, indent=2, ensure_ascii=False))


@cli.group("mcp")
def mcp_group():
    """
    Tools from other MCP servers (Round 55). The agent uses them only through the same gate as its own tools.

    Examples:
        delentia mcp list
        delentia mcp inspect notes        # what the server offers, what was dropped, and the digest to pin
    """
    pass


@mcp_group.command("list")
def mcp_list() -> None:
    """The configured servers and how each of their tools is treated."""
    from rct_control_plane import external_mcp
    try:
        servers = external_mcp.load_servers()
    except external_mcp.ExternalMCPError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"configuration: {external_mcp.config_path()}")
    if not servers:
        click.echo("  no servers configured")
    for name, spec in servers.items():
        kind = f"local process ({spec.command})" if spec.command else f"remote ({spec.url})"
        click.echo(f"  {name}: {kind}, {'on' if spec.enabled else 'OFF'}, pinned: {'yes' if spec.tools_sha256 else 'no'}, "
                   f"read-only tools declared: {', '.join(sorted(spec.read_only_tools)) or 'none (every call waits for a signature)'}")


@mcp_group.command("inspect")
@click.argument("name")
def mcp_inspect(name: str) -> None:
    """Start the server, list its tools and print the digest for `tools_sha256`. Review the descriptions before pinning."""
    from rct_control_plane import external_mcp
    try:
        report = external_mcp.inspect_server(name)
    except external_mcp.ExternalMCPError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    for tool in report["tools"]:
        mark = "read-only (declared)" if tool["name"] in report["read_only_declared"] else "waits for a signature"
        click.echo(f"  {tool['name']}  [{mark}]")
        click.echo(f"      {tool['description'][:160]}")
    for problem in report["problems"]:
        click.echo(click.style(f"  problem: {problem}", fg="yellow"))
    click.echo(f"digest: {report['digest'] or '(no tools)'}")
    if report["pinned"]:
        click.echo("the configured pin " + ("matches" if report["pin_matches"] else click.style("DOES NOT MATCH", fg="red")))


@cli.command("host-check")
@click.option("--local", "local", is_flag=True, help="this machine is not a public host: a missing API token is a warning, not a failure")
@click.option("--probe", is_flag=True, help="also make one GET to the notary's /health")
@click.option("--json", "as_json", is_flag=True, help="machine-readable output")
@click.option("--strict", is_flag=True, help="exit 1 on warnings too")
def host_check(local: bool, probe: bool, as_json: bool, strict: bool) -> None:
    """
    Is this machine ready to be a host? Reads the configuration the way the server would and lists what is wrong and how to fix it.
    Changes nothing, sends nothing (except one GET with --probe). Run it BEFORE renting a host.

    Examples:
        delentia host-check --local
        delentia host-check --json
    """
    from rct_control_plane import host_check as hc
    checks = hc.run_checks(public=not local, probe=probe)
    click.echo(hc.as_json(checks) if as_json else hc.render(checks))
    summary = hc.summarise(checks)
    if summary["counts"][hc.FAIL] or (strict and summary["counts"][hc.WARN]):
        sys.exit(1)


@cli.command("search-status")
def search_status() -> None:
    """Is web search configured, and with which provider? (Nothing is sent.)"""
    from rct_control_plane import web_search
    try:
        config = web_search.load_config()
    except web_search.SearchConfigError as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    if config is None:
        click.echo("web search is not configured (set DELENTIA_SEARCH_PROVIDER to searxng or brave)")
        return
    key_note = ""
    if config["credential_env"]:
        key_note = f", key variable {config['credential_env']} is {'set' if os.environ.get(config['credential_env']) else 'NOT set'}"
    click.echo(f"provider {config['provider']} at {config['base_url']}{key_note}, region {config['region'] or 'not declared'}")



def main():
    """Main entry point for CLI."""
    cli()


if __name__ == "__main__":
    main()


@cli.group("inbound")
def inbound_group():
    """Outside callers that sign every request with their own key (Round 120, Bidirectional FDIA Shield B3; callers live in <data home>/inbound_callers.json, public keys only)."""


@inbound_group.command("list")
def inbound_list() -> None:
    """The registered callers, their roles, and whether the owner policy gives each one any rule (A for that caller)."""
    from rct_control_plane import inbound_callers as ic
    callers, problems = ic.load_callers()
    click.echo(f"config: {ic.config_path()}")
    for c in callers.values():
        ok, why = ic.caller_permitted(c)
        state = "open" if ok else f"CLOSED: {why}"
        click.echo(f"  POST /v1/inbound/{c.name}  role={c.role}  key={c.public_key_hex[:16]}...  [{state}]")
    for problem in problems:
        click.echo(click.style(f"  NOT ACCEPTED: {problem}", fg="yellow"))
    if not callers and not problems:
        click.echo("  no callers")


@inbound_group.command("keygen")
@click.argument("name")
@click.option("--out-dir", type=click.Path(file_okay=False), required=True, help="where to write the CALLER's private key (give it to the caller, keep it outside this machine's agent folders)")
@click.option("--role", default="partner", show_default=True, help="the role the owner policy will name for this caller")
def inbound_keygen(name: str, out_dir: str, role: str) -> None:
    """Make a key pair for a new caller and print the entry to add to inbound_callers.json (it holds only the public key)."""
    from pathlib import Path as _Path
    from rct_control_plane import inbound_callers as ic
    if os.environ.get("DELENTIA_AGENT_SHELL"):
        click.echo(click.style("Error: the agent's shell may not create caller keys", fg="red"), err=True)
        sys.exit(1)
    try:
        entry = ic.keygen(name, _Path(out_dir))
    except (ValueError, FileExistsError) as exc:
        click.echo(click.style(f"Error: {exc}", fg="red"), err=True)
        sys.exit(1)
    click.echo(f"private key for the caller: {entry['private_key_file']}")
    click.echo("add this to inbound_callers.json under \"callers\":")
    click.echo(json.dumps({"name": entry["name"], "public_key_hex": entry["public_key_hex"], "role": role}, indent=2))
    click.echo(f"and in the owner policy: roles.principals[\"inbound-{name}\"] = \"{role}\", plus allowed_roles [\"{role}\"] on each rule this caller may use.")
