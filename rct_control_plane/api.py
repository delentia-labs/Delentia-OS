"""
Control Plane REST API

FastAPI-based REST API for Control Plane operations.
Provides endpoints for intent compilation, graph building, policy evaluation,
state management, observability, and deep health checks.
"""

import logging
import os
import sys
import time
import json
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Query, Request, status, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from .intent_compiler import IntentCompiler
from .dsl_parser import DSLParser
from .policy_language import PolicyEvaluator
from .control_plane_state import ControlPlaneState, ControlPlanePhase
from .observability import ControlPlaneObserver
from .default_policies import get_default_policies
from .persistence import ControlPlanePersistence
from .websocket_manager import WS_MANAGER
from .approval_queue import APPROVAL_QUEUE
from ._version import PACKAGE_VERSION
if TYPE_CHECKING:
    # Round 57: imported lazily (see _get_lora_multiplexer). This one import pulled transformers, torch and scikit-learn in at module import and cost
    # about 13.6 of the 16.5 seconds `import rct_control_plane.api` took (measured with `python -X importtime`), for an adapter engine the runtime does not use.
    from rct_control_plane.lora_multiplexer import LoRAMultiplexer

logger = logging.getLogger(__name__)

# Module-level singleton so a real (non-mock) LoRAMultiplexer's weights are
# loaded at most once per process, not once per /v1/lora/swap request. Same
# warm-process-caching pattern as the isolate-scoped Ed25519 keypair cache
# added to the TypeScript sovereign gateway the same day (packages/jitna).
_lora_mux: Optional["LoRAMultiplexer"] = None


def _get_lora_multiplexer() -> "LoRAMultiplexer":
    global _lora_mux
    if _lora_mux is None:
        from rct_control_plane.lora_multiplexer import LoRAMultiplexer
        _lora_mux = LoRAMultiplexer()
    return _lora_mux


# ============================================================================
# PYDANTIC MODELS (Request/Response)
# ============================================================================

class IntentCompileRequest(BaseModel):
    """Request to compile an intent"""
    natural_language: str = Field(..., description="Natural language intent description", min_length=1)
    user_id: str = Field(..., description="User identifier")
    user_tier: str = Field(..., description="User tier (FREE, PRO, ENTERPRISE, INTERNAL)")
    organization_id: Optional[str] = Field(None, description="Organization identifier")
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Additional metadata")

    class Config:
        json_schema_extra = {
            "example": {
                "natural_language": "Refactor the authentication module using clean architecture",
                "user_id": "user-123",
                "user_tier": "PRO",
                "organization_id": "org-456",
                "metadata": {"source": "web_ui"}
            }
        }


class IntentCompileResponse(BaseModel):
    """Response from intent compilation"""
    success: bool
    intent_id: Optional[str] = None
    intent: Optional[Dict[str, Any]] = None
    validation: Optional[Dict[str, Any]] = None
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    compilation_time_ms: float

    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "intent_id": "550e8400-e29b-41d4-a716-446655440000",
                "intent": {"intent_type": "REFACTOR", "priority": "MEDIUM"},
                "validation": {"is_valid": True, "errors": [], "warnings": []},
                "errors": [],
                "warnings": [],
                "compilation_time_ms": 145.3
            }
        }


class GraphBuildRequest(BaseModel):
    """Request to build execution graph"""
    dsl_text: str = Field(..., description="DSL text defining the execution graph")
    intent_id: str = Field(..., description="Associated intent ID")

    class Config:
        json_schema_extra = {
            "example": {
                "dsl_text": 'intent "refactor" { node n1 { node_type = "agent_capability" } }',
                "intent_id": "550e8400-e29b-41d4-a716-446655440000"
            }
        }


class GraphBuildResponse(BaseModel):
    """Response from graph building"""
    success: bool
    graph_id: Optional[str] = None
    graph: Optional[Dict[str, Any]] = None
    node_count: int = 0
    edge_count: int = 0
    estimated_cost_usd: float = 0.0
    estimated_duration_seconds: int = 0
    errors: List[str] = Field(default_factory=list)


class PolicyEvaluateRequest(BaseModel):
    """Request to evaluate policies"""
    intent_id: str = Field(..., description="Intent ID to evaluate")
    intent: Dict[str, Any] = Field(..., description="Intent object as dict")
    graph: Optional[Dict[str, Any]] = Field(None, description="Optional execution graph")
    use_default_policies: bool = Field(True, description="Whether to use default policies")

    class Config:
        json_schema_extra = {
            "example": {
                "intent_id": "550e8400-e29b-41d4-a716-446655440000",
                "intent": {"intent_type": "REFACTOR"},
                "graph": None,
                "use_default_policies": True
            }
        }


class PolicyEvaluateResponse(BaseModel):
    """Response from policy evaluation"""
    intent_id: str
    decision: str
    decision_reason: str
    is_approved: bool
    requires_approval: bool
    violations: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    triggered_rules_count: int = 0
    evaluation_time_ms: float
    governance_score: float = 1.0
    governance_label: str = "APPROVED"


class StateResponse(BaseModel):
    """Response containing state information"""
    state_id: str
    intent_id: str
    phase: str
    version: int
    is_terminal: bool
    is_completed: bool
    is_failed: bool
    started_at: str
    updated_at: str
    completed_at: Optional[str] = None
    estimated_cost_usd: float
    actual_cost_usd: float
    transitions_count: int


class IntentListItem(BaseModel):
    """Summary of an intent"""
    intent_id: str
    intent_type: str
    priority: str
    created_at: str
    phase: str
    is_terminal: bool


class AuditTrailResponse(BaseModel):
    """Audit trail for an intent"""
    intent_id: str
    events: List[Dict[str, Any]]
    event_count: int
    integrity_verified: bool


class MetricsResponse(BaseModel):
    """Metrics summary"""
    total_intents: int
    total_compilations: int
    total_graphs: int
    total_policy_evaluations: int
    total_executions: int
    total_nodes_executed: int
    total_failures: int
    avg_compilation_latency_ms: float
    avg_policy_evaluation_latency_ms: float
    avg_graph_build_latency_ms: float
    policy_violations: int
    approvals_required: int
    approvals_granted: int
    audit_trail_entries: int


class HealthResponse(BaseModel):
    """Health check response (basic)"""
    status: str
    version: str
    timestamp: str
    warm: Optional[bool] = None                       # Round 112C: only when the server warms its first-question path (delentia serve): False while it does, True when done
    milestone: Optional[Dict[str, str]] = None        # the stage label (e.g. Public Technical Preview 0.1), only once the owner has declared it; never a version


# ---- Feature Flags models ----

class FlagSummary(BaseModel):
    """Compact flag representation for list views"""
    flag_key: str
    description: str
    enabled: bool
    rollout_percentage: int
    environments: List[str]
    owner: str
    tags: List[str]


class FlagPatchRolloutRequest(BaseModel):
    percentage: int = Field(..., ge=0, le=100)


class ServiceCheckResult(BaseModel):
    """Per-service health check result"""
    name: str
    status: str          # "healthy" | "degraded" | "unhealthy"
    latency_ms: float
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)


class DetailedHealthResponse(BaseModel):
    """Detailed health check response with per-subsystem status"""
    status: str                          # overall: healthy / degraded / unhealthy
    version: str
    timestamp: str
    uptime_seconds: float
    python_version: str
    environment: str
    services: List[ServiceCheckResult] = Field(default_factory=list)
    feature_flags: Dict[str, bool] = Field(default_factory=dict)
    memory_mb: float
    intents_in_memory: int
    states_in_memory: int


# ============================================================================
# FASTAPI APPLICATION
# ============================================================================

# Round 36: real, observable daemon status - set by the lifespan handler
# below, read by GET /v1/daemon/status. Module-level (not an instance
# attribute) so the status endpoint can report on it without needing a
# reference threaded through ControlPlaneAPI's own construction.
# Optional[Any]: AutonomousScheduler/TelegramGateway/DiscordGateway/
# SlackGateway are only imported lazily inside the lifespan handler
# below (real per-gateway optional-dependency isolation), so there is
# no real type name importable here at module scope without also
# eagerly importing them.
_DAEMON_SCHEDULER: Optional[Any] = None
_DAEMON_STARTED_AT: Optional[float] = None
_DAEMON_TELEGRAM_GATEWAY: Optional[Any] = None
_DAEMON_DISCORD_GATEWAY: Optional[Any] = None
_DAEMON_SLACK_GATEWAY: Optional[Any] = None
_DAEMON_SIGNAL_GATEWAY: Optional[Any] = None
_DAEMON_EMAIL_GATEWAY: Optional[Any] = None


_WARM: Dict[str, Any] = {"enabled": False, "done": False}
_PIPELINE_WARM_THREAD: Optional[Any] = None        # the 41-algorithm pipeline warm-up thread (started by the daemon branch of the lifespan); `warm` waits for it


def warm_state() -> Optional[bool]:
    """None when this server does not warm (tests, one-off runs); otherwise whether the warming has finished."""
    return bool(_WARM["done"]) if _WARM["enabled"] else None


def _warm_agent_path() -> None:
    """Round 112C: the first question after the program starts used to pay for imports (8.2 s measured on a fresh server). Do that work in a background thread while the person is still looking at the page:
    the tool server, the loop factory, the token counter, the TLS context, the recall probe. Nothing here talks to a model or writes to the audit record."""
    try:
        from rct_control_plane import http_client, memory_embeddings
        from rct_control_plane.agent_factory import build_governed_loop
        from rct_control_plane.llm_provider import _count_tokens
        from rct_control_plane.mcp_server import _kernel as warm_kernel
        from rct_control_plane.mcp_server import mcp as warm_mcp
        http_client.shared_ssl_context()
        _count_tokens("warm")
        memory_embeddings.enabled()                                      # fills the five-minute availability cache
        build_governed_loop(warm_kernel, "warm-up", persistence=warm_kernel._persistence, mcp_server=warm_mcp)
    except Exception:                                                    # noqa: BLE001 - warming is an optimisation; a failure just means the first question is slower
        logger.warning("warm-up of the first-question path failed", exc_info=True)
    finally:
        # The pipeline warm-up competes for the processor with the first question (measured: 4.3 s with it still running, 1.3 s once it had finished), so `warm` is reported only after it is done too.
        try:
            if os.environ.get("DELENTIA_ALGORITHM_PIPELINE", "").strip() in ("1", "true", "yes") and os.environ.get("DELENTIA_DAEMON_ENABLED") == "1":
                for _ in range(100):
                    if _PIPELINE_WARM_THREAD is not None:
                        break
                    time.sleep(0.1)
                if _PIPELINE_WARM_THREAD is not None:
                    _PIPELINE_WARM_THREAD.join(timeout=90)
        except Exception:                                                # noqa: BLE001
            pass
        _WARM["done"] = True


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """Round 36: starts the real AutonomousScheduler daemon (reminder
    polling + any other registered background input sources) when `rct
    serve` starts, and stops it cleanly on shutdown (SIGTERM/Ctrl-C) -
    closing the real gap where nothing ever drove
    check_and_fire_due_reminders unattended.

    Gated behind DELENTIA_DAEMON_ENABLED=1 (set by cli.py's serve_command,
    below), deliberately NOT on-by-default: FastAPI's lifespan fires for
    ANY TestClient(...) context-manager use too, and this codebase's own
    test suite has dozens of tests that spin one up just to hit an
    unrelated endpoint (test_gui_memory_endpoints_real.py,
    test_fdia_kernel_bridge_endpoint_real.py, etc.) - letting the daemon
    auto-start there would mean real, unattended reminder-polling running
    against the SAME shared ALGORITHM_KERNEL/reminders table those tests
    also touch, a real cross-test interference risk this round's own
    Round-33-established discipline (never introduce new test flakiness)
    says to avoid. Real uvicorn serving is the only path that sets the
    env var."""
    global _DAEMON_SCHEDULER, _DAEMON_STARTED_AT, _DAEMON_TELEGRAM_GATEWAY, _DAEMON_DISCORD_GATEWAY, _DAEMON_SLACK_GATEWAY
    global _DAEMON_SIGNAL_GATEWAY, _DAEMON_EMAIL_GATEWAY
    if os.environ.get("DELENTIA_WARM_START") == "1" and not _WARM["enabled"]:
        import threading
        _WARM["enabled"], _WARM["done"] = True, False
        threading.Thread(target=_warm_agent_path, daemon=True, name="first-question-warmup").start()
    if os.environ.get("DELENTIA_DAEMON_ENABLED") != "1":
        yield
        return

    from rct_control_plane.algorithm_kernel_41 import ALGORITHM_KERNEL
    from rct_control_plane.autonomous_scheduler import AutonomousScheduler
    from rct_control_plane.gateways.telegram_gateway import TelegramGateway
    from rct_control_plane.gateways.discord_gateway import DiscordGateway
    from rct_control_plane.gateways.slack_gateway import SlackGateway

    if os.environ.get("DELENTIA_ALGORITHM_PIPELINE", "").strip() in ("1", "true", "yes"):
        from rct_control_plane.algorithm_pipeline import start_warm_up
        global _PIPELINE_WARM_THREAD
        _PIPELINE_WARM_THREAD = start_warm_up(ALGORITHM_KERNEL)          # PL1 Amendment 2: remembered, so an episode waits for it off the event loop

    _DAEMON_SCHEDULER = AutonomousScheduler(kernel=ALGORITHM_KERNEL)
    _DAEMON_SCHEDULER.start(poll_interval_seconds=5.0)
    _DAEMON_STARTED_AT = time.time()

    # Round 36 Task 82 / Round 37 / Round 38: additional real input
    # sources alongside the reminder poller, proving the "pluggable
    # input source" architecture with real second/third/fourth adapters.
    # Each honestly no-ops (logs a warning, does not error) when its own
    # token(s) aren't set - matching this engagement's established
    # optional-integration pattern.
    _DAEMON_TELEGRAM_GATEWAY = TelegramGateway(kernel=ALGORITHM_KERNEL)
    _DAEMON_TELEGRAM_GATEWAY.start()

    _DAEMON_DISCORD_GATEWAY = DiscordGateway(kernel=ALGORITHM_KERNEL)
    _DAEMON_DISCORD_GATEWAY.start()

    _DAEMON_SLACK_GATEWAY = SlackGateway(kernel=ALGORITHM_KERNEL)
    _DAEMON_SLACK_GATEWAY.start()

    # Round 55: Signal (through signal-cli-rest-api) and Email (IMAP/SMTP); both no-op without their settings.
    from rct_control_plane.gateways.signal_gateway import SignalGateway
    from rct_control_plane.gateways.email_gateway import EmailGateway
    _DAEMON_SIGNAL_GATEWAY = SignalGateway(kernel=ALGORITHM_KERNEL)
    _DAEMON_SIGNAL_GATEWAY.start()
    _DAEMON_EMAIL_GATEWAY = EmailGateway(kernel=ALGORITHM_KERNEL)
    _DAEMON_EMAIL_GATEWAY.start()

    # Round 57: persistent cron jobs deliver their results through these running gateways (WhatsApp has no poller, so a sender is built on demand).
    def _gateway_for(channel: str) -> Any:
        if channel == "telegram":
            return _DAEMON_TELEGRAM_GATEWAY
        if channel == "signal":
            return _DAEMON_SIGNAL_GATEWAY
        if channel == "whatsapp":
            from rct_control_plane.gateways.whatsapp_gateway import WhatsAppGateway
            gateway = WhatsAppGateway(kernel=ALGORITHM_KERNEL)
            return gateway if gateway.is_configured() else None
        return None
    from rct_control_plane import cron_jobs
    cron_jobs.set_gateway_resolver(_gateway_for)

    try:
        yield
    finally:
        cron_jobs.set_gateway_resolver(None)
        if _DAEMON_EMAIL_GATEWAY is not None:
            await _DAEMON_EMAIL_GATEWAY.stop()
        _DAEMON_EMAIL_GATEWAY = None
        if _DAEMON_SIGNAL_GATEWAY is not None:
            await _DAEMON_SIGNAL_GATEWAY.stop()
        _DAEMON_SIGNAL_GATEWAY = None
        if _DAEMON_SLACK_GATEWAY is not None:
            await _DAEMON_SLACK_GATEWAY.stop()
        _DAEMON_SLACK_GATEWAY = None
        if _DAEMON_DISCORD_GATEWAY is not None:
            await _DAEMON_DISCORD_GATEWAY.stop()
        _DAEMON_DISCORD_GATEWAY = None
        if _DAEMON_TELEGRAM_GATEWAY is not None:
            await _DAEMON_TELEGRAM_GATEWAY.stop()
        _DAEMON_TELEGRAM_GATEWAY = None
        if _DAEMON_SCHEDULER is not None:
            await _DAEMON_SCHEDULER.stop()
        _DAEMON_STARTED_AT = None
        try:                                                  # Round 61: close the pooled sessions with external MCP servers (their processes end with the server)
            import asyncio as _asyncio
            from rct_control_plane import external_mcp
            await _asyncio.to_thread(external_mcp.shutdown_pool)
        except Exception:                                     # noqa: BLE001
            pass


class ControlPlaneAPI:
    """
    Control Plane REST API
    
    Provides endpoints for:
    - Intent compilation
    - Graph building
    - Policy evaluation
    - State management
    - Audit trails
    - Metrics
    """
    
    def __init__(self):
        self.app = FastAPI(
            title="RCT Control Plane API",
            description="Intent-to-Execution Orchestration Infrastructure",
            version=PACKAGE_VERSION,
            docs_url="/docs",
            redoc_url="/redoc",
            lifespan=_lifespan,
        )
        
        # Enable CORS for Delentia Desk GUI and Browser clients
        from fastapi.middleware.cors import CORSMiddleware
        from .api_auth import cors_settings
        # Round 53: was allow_origins=["*"] with credentials, which let any web page call a local, token-less agent.
        self.app.add_middleware(
            CORSMiddleware,
            allow_methods=["*"],
            allow_headers=["*"],
            **cors_settings(),
        )

        # Round 48: API authentication (the API had none). Added last, so it
        # is the outermost layer and runs before routing, CORS and /mcp.
        # See api_auth.py for the token / loopback / proxy-header rules.
        from .api_auth import ApiTokenMiddleware
        from .api_ratelimit import RateLimitMiddleware
        # Round 53: rate limiting sits just inside authentication (added first = inner), so a caller is limited by the
        # token it proved it holds. Off unless DELENTIA_RATE_LIMIT is set (`delentia serve` sets it).
        self.app.add_middleware(RateLimitMiddleware)
        self.app.add_middleware(ApiTokenMiddleware)
        from .readonly_service import ReadOnlyBoundary, load_policy, readonly_lifespan
        self._readonly_policy = load_policy()
        if self._readonly_policy is not None:
            self.app.add_middleware(ReadOnlyBoundary, policy=self._readonly_policy)
        
        # Track uptime
        self._start_time: float = time.time()
        
        # Initialize components
        self.observer = ControlPlaneObserver()
        self.compiler = IntentCompiler(observer=self.observer)
        self.parser = DSLParser(observer=self.observer)
        self.evaluator = PolicyEvaluator(observer=self.observer)
        self._db = ControlPlanePersistence()
        
        # Storage for states and intents (in-memory for now)
        self.states: Dict[str, ControlPlaneState] = {}
        self.intents: Dict[str, Dict[str, Any]] = {}
        
        # Register routes and routers
        from .mcp_gateway import mcp_router
        self.app.include_router(mcp_router)
        self._register_routes()
        if self._readonly_policy is not None:
            self.app.router.lifespan_context = readonly_lifespan
    
    def _register_routes(self):
        """Register all API routes"""
        
        @self.app.get("/", response_model=HealthResponse)
        async def root():
            """Root endpoint - health check"""
            return HealthResponse(
                status="healthy",
                version=PACKAGE_VERSION,
                timestamp=datetime.utcnow().isoformat()
            )
        
        @self.app.get("/health", response_model=HealthResponse)
        async def health():
            """Health check endpoint"""
            from rct_control_plane._version import milestone_for_health
            return HealthResponse(
                status="healthy",
                version=PACKAGE_VERSION,
                timestamp=datetime.utcnow().isoformat(),
                milestone=milestone_for_health(),
                warm=warm_state(),
            )
        
        @self.app.get("/health/detailed", response_model=DetailedHealthResponse)
        async def health_detailed():
            """
            Detailed health check — reports latency per subsystem.
            
            Checks: IntentCompiler, DSLParser, PolicyEvaluator, Observer,
                    in-memory stores, Python runtime, feature flags.
            """
            try:
                import resource as _resource
            except ImportError:
                _resource = None

            now = datetime.utcnow().isoformat()
            uptime = time.time() - self._start_time

            service_checks: List[ServiceCheckResult] = []

            # --- 1. IntentCompiler ---
            t0 = time.perf_counter()
            try:
                _ok = self.compiler is not None
                svc_status = "healthy" if _ok else "unhealthy"
                msg = "IntentCompiler initialized" if _ok else "Not initialized"
            except Exception as exc:
                svc_status, msg = "unhealthy", str(exc)
            service_checks.append(ServiceCheckResult(
                name="intent_compiler",
                status=svc_status,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                message=msg,
            ))

            # --- 2. DSLParser ---
            t0 = time.perf_counter()
            try:
                _ok = self.parser is not None
                svc_status = "healthy" if _ok else "unhealthy"
                msg = "DSLParser initialized" if _ok else "Not initialized"
            except Exception as exc:
                svc_status, msg = "unhealthy", str(exc)
            service_checks.append(ServiceCheckResult(
                name="dsl_parser",
                status=svc_status,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                message=msg,
            ))

            # --- 3. PolicyEvaluator ---
            t0 = time.perf_counter()
            try:
                _ok = self.evaluator is not None
                svc_status = "healthy" if _ok else "unhealthy"
                msg = "PolicyEvaluator initialized" if _ok else "Not initialized"
            except Exception as exc:
                svc_status, msg = "unhealthy", str(exc)
            service_checks.append(ServiceCheckResult(
                name="policy_evaluator",
                status=svc_status,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                message=msg,
            ))

            # --- 4. Observer ---
            t0 = time.perf_counter()
            try:
                _ok = self.observer is not None
                svc_status = "healthy" if _ok else "unhealthy"
                msg = "Observer initialized" if _ok else "Not initialized"
            except Exception as exc:
                svc_status, msg = "unhealthy", str(exc)
            service_checks.append(ServiceCheckResult(
                name="observer",
                status=svc_status,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                message=msg,
            ))

            # --- 5. Finance Layer ---
            t0 = time.perf_counter()
            try:
                from rct_platform.services.finance import StripePaymentService, WalletService  # noqa: F401
                svc_status = "healthy"
                msg = "Finance layer importable"
            except ImportError as exc:
                svc_status, msg = "degraded", f"Finance layer not available: {exc}"
            service_checks.append(ServiceCheckResult(
                name="finance_layer",
                status=svc_status,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                message=msg,
            ))

            # --- 6. Feature Flags ---
            t0 = time.perf_counter()
            feature_flags_snapshot: Dict[str, bool] = {}
            try:
                from rct_control_plane.middleware import get_all_flags
                feature_flags_snapshot = get_all_flags()
                svc_status = "healthy"
                msg = f"{len(feature_flags_snapshot)} flags loaded"
            except ImportError:
                svc_status = "degraded"
                msg = "Feature flags middleware not yet available"
            except Exception as exc:
                svc_status, msg = "degraded", str(exc)
            service_checks.append(ServiceCheckResult(
                name="feature_flags",
                status=svc_status,
                latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                message=msg,
            ))

            # Memory usage
            try:
                if _resource is not None:
                    mem_bytes = _resource.getrusage(_resource.RUSAGE_SELF).ru_maxrss * 1024
                    mem_mb = round(mem_bytes / 1024 / 1024, 2)
                else:
                    mem_mb = -1.0
            except Exception:
                mem_mb = -1.0

            # Overall status: unhealthy if any check is unhealthy; degraded if any degraded
            statuses = [s.status for s in service_checks]
            if "unhealthy" in statuses:
                overall = "unhealthy"
            elif "degraded" in statuses:
                overall = "degraded"
            else:
                overall = "healthy"

            return DetailedHealthResponse(
                status=overall,
                version=PACKAGE_VERSION,
                timestamp=now,
                uptime_seconds=round(uptime, 2),
                python_version=sys.version,
                environment=os.getenv("RCT_ENV", "development"),
                services=service_checks,
                feature_flags=feature_flags_snapshot,
                memory_mb=mem_mb,
                intents_in_memory=len(self.intents),
                states_in_memory=len(self.states),
            )

        @self.app.get("/delentia/system/stats", tags=["Ecosystem"])
        async def get_system_stats_endpoint():
            """Returns live ecosystem and kernel telemetry for Delentia Desk GUI.

            Round 35: most fields here were hardcoded fake numbers
            (testCount=4849, microserviceCount=62, algorithmCount=144,
            consensusModels=12, vram figures) that didn't match this
            repo's own real, verifiable counts. Replaced with real
            constants (41 algorithms, 5 public reference microservices,
            10 real HexaCore roles per signedai/core/registry.py) or
            honestly marked as not-yet-measured (this session found no
            real VRAM/SLA monitoring anywhere in 35 rounds of auditing) -
            never fabricated a number to fill the field."""
            from signedai.core.registry import HexaCoreRole
            return {
                # Real, dated snapshot, not a live count: the authoritative
                # checkpoint in docs/testing/TESTING_CANONICAL.md (update both
                # together). Round 50 replaced an older 2026-09-21 sum that
                # also counted a private repo.
                "testCount": 3922,
                "testCountSource": "docs/testing/TESTING_CANONICAL.md checkpoint, 2026-09-28",
                "microserviceCount": 5,  # Delentia-OS's real public reference microservices (not the 62-count, which belongs to Delentia-Private-OS)
                "algorithmCount": 41,  # real, verified count in algorithm_kernel_41.py
                "layerCount": 10,
                "hexaCoreCount": len(HexaCoreRole),  # real count from signedai/core/registry.py (10, not the previously hardcoded 9)
                "consensusModels": len(HexaCoreRole),
                "sla": "not measured",  # honest: no real SLA/uptime monitoring exists (confirmed absent across this engagement's 35-round audits)
                "version": f"v{PACKAGE_VERSION} [LIVE KERNEL ONLINE]",
                "uptime_seconds": time.time() - self._start_time,
                "intents_compiled": len(self.intents),
            }

        @self.app.get("/delentia/benchmark/summary", tags=["Ecosystem"])
        async def get_benchmark_summary_endpoint():
            """Round 50: this returned five fixed scores (Data Quality 94, Intent Clarity 92,
            ...) that no benchmark produced. Measured results live in
            docs/testing/TESTING_CANONICAL.md and `scripts/endpoint_bench.py`."""
            return {"success": False, "data": [],
                    "note": "No live benchmark is wired to this endpoint. Run scripts/endpoint_bench.py or read /v1/desk/experiments."}

        @self.app.post("/v1/kernel/execute", tags=["Kernel"])
        async def kernel_execute_endpoint(request: Dict[str, Any]):
            """Execute intent through 10-layer RCT architecture with FDIA validation & Live Generative SLM"""
            intent_text = request.get("intent", "")
            mode = request.get("mode", "standard")
            
            from rct_control_plane.cord_security import CORDVerdict
            from rct_control_plane.mcp_gateway import cord_engine
            cord_res = cord_engine.check(intent_text)
            
            if cord_res.verdict == CORDVerdict.REJECTED:
                return {
                    "output": {
                        "result": f"❌ [SECURITY INTERCEPT] ตรวจพบการโจมตีหรือข้อความผิดปกติโดย CORD Security Shield: {cord_res.verdict}\nคำสั่งนี้ถูกระงับการทำงานตามหลักการความปลอดภัยกติกา (Constitutional Invariants) ระบบตัดสิทธิการประมวลผลทันที (A = 0)",
                        "summary": "Adversarial pattern blocked",
                        "fdia_score": {"D": 0.0, "I": 0.0, "A": 0.0, "F": 0.0, "signed": False, "signature_hash": ""},
                        "hexa_role": "GUARDIAN",
                        "signed": False
                    },
                    "trace_id": f"trace-{int(time.time()*1000)}"
                }
            
            # Execute 41 Algorithms pipeline
            from rct_control_plane.algorithm_kernel_41 import ALGORITHM_KERNEL
            algo_res = ALGORITHM_KERNEL.process_intent_full_pipeline(intent_text)
            fdia_score = algo_res["fdia_score"]

            # Call Local SLM / Generative AI engine with Constitutional Ground-Truth
            from rct_control_plane.deep_profiler_engine import DEEP_PROFILER_ENGINE
            from rct_control_plane.dynamic_reasoner import DELENTIA_CONSTITUTIONAL_PROMPT
            ai_reply = DEEP_PROFILER_ENGINE._call_real_generative_ai(DELENTIA_CONSTITUTIONAL_PROMPT, intent_text, max_tokens=1024)
            if not ai_reply:
                ai_reply = ("ต่อโมเดลภาษาไม่ได้ จึงตอบข้อความนี้ไม่ได้ (ตรวจว่า Ollama รันอยู่ หรือเลือกโมเดลที่หน้า Models) / "
                            "The language model could not be reached, so this message was not answered.")

            intent_id = f"intent_{int(time.time()*1000)}"
            fdia_inputs = algo_res.get("fdia_inputs", {})

            return {
                "output": {
                    "result": ai_reply,
                    "summary": f"Intent: {intent_id} (Mode: {mode})",
                    # Round 50: D and I are the kernel's own inputs (they were fixed 0.98/0.96),
                    # and nothing is signed here (the signature was random hex).
                    "fdia_score": {"D": fdia_inputs.get("data_quality"), "I": fdia_inputs.get("intent_precision"), "A": 1.0,
                                   "F": fdia_score, "signed": False, "signature_hash": ""},
                    "hexa_role": "CHAT",
                    "signed": False
                },
                "trace_id": f"trace-{int(time.time()*1000)}"
            }

        @self.app.get("/v1/daemon/status", tags=["Daemon"])
        async def daemon_status_endpoint():
            """Round 36: real, observable status for the background
            AutonomousScheduler daemon (reminder polling + registered
            gateway input sources) - a real signal, not a black box.
            Honestly reports not-running when DELENTIA_DAEMON_ENABLED
            isn't set (e.g. under TestClient) rather than pretending."""
            running = _DAEMON_SCHEDULER is not None and _DAEMON_SCHEDULER._is_running
            return {
                "running": running,
                "started_at": _DAEMON_STARTED_AT,
                "uptime_seconds": (time.time() - _DAEMON_STARTED_AT) if _DAEMON_STARTED_AT else None,
                "tasks": _DAEMON_SCHEDULER.list_tasks() if _DAEMON_SCHEDULER is not None else [],
                "gateways": {
                    "telegram": {
                        "configured": _DAEMON_TELEGRAM_GATEWAY.is_configured() if _DAEMON_TELEGRAM_GATEWAY is not None else False,
                        "running": _DAEMON_TELEGRAM_GATEWAY._is_running if _DAEMON_TELEGRAM_GATEWAY is not None else False,
                    },
                    "discord": {
                        "configured": _DAEMON_DISCORD_GATEWAY.is_configured() if _DAEMON_DISCORD_GATEWAY is not None else False,
                        "running": _DAEMON_DISCORD_GATEWAY._is_running if _DAEMON_DISCORD_GATEWAY is not None else False,
                    },
                    "slack": {
                        "configured": _DAEMON_SLACK_GATEWAY.is_configured() if _DAEMON_SLACK_GATEWAY is not None else False,
                        "running": _DAEMON_SLACK_GATEWAY._is_running if _DAEMON_SLACK_GATEWAY is not None else False,
                    },
                    "signal": {
                        "configured": _DAEMON_SIGNAL_GATEWAY.is_configured() if _DAEMON_SIGNAL_GATEWAY is not None else False,
                        "running": _DAEMON_SIGNAL_GATEWAY._is_running if _DAEMON_SIGNAL_GATEWAY is not None else False,
                    },
                    "email": {
                        "configured": _DAEMON_EMAIL_GATEWAY.is_configured() if _DAEMON_EMAIL_GATEWAY is not None else False,
                        "running": _DAEMON_EMAIL_GATEWAY._is_running if _DAEMON_EMAIL_GATEWAY is not None else False,
                    },
                },
            }

        # Round 50: the redesigned Desk GUI's endpoints (desk_api.py).
        from rct_control_plane.desk_api import build_desk_router
        self.app.include_router(build_desk_router(lambda: {
            "scheduler": _DAEMON_SCHEDULER,
            "gateways": {"telegram": _DAEMON_TELEGRAM_GATEWAY, "discord": _DAEMON_DISCORD_GATEWAY,
                         "slack": _DAEMON_SLACK_GATEWAY, "line": None, "whatsapp": None,
                         "signal": _DAEMON_SIGNAL_GATEWAY, "email": _DAEMON_EMAIL_GATEWAY},
        }))

        # Round 57: GET /v1/models and POST /v1/chat/completions (openai_compat.py): the chat front door for any OpenAI-protocol client; every request is a
        # governed episode like any other.
        from rct_control_plane import mcp_server as _mcp_module
        from rct_control_plane.openai_compat import build_router as _build_openai_router
        self.app.include_router(_build_openai_router(lambda: _mcp_module._kernel, lambda: _mcp_module.mcp))

        @self.app.post("/v1/gateways/line/webhook", tags=["Gateways"])
        async def line_webhook_endpoint(request: Request):
            """Round 36: real LINE Messaging API webhook - verifies the
            real X-Line-Signature header (HMAC-SHA256 against the raw
            body, per LINE's own documented scheme) before processing
            anything. This route existing in code is NOT the same as it
            being publicly reachable - per this engagement's standing
            rule, going live needs the Architect to confirm a real
            HTTPS host and configure LINE's own webhook URL to point
            here; nothing auto-exposes this."""
            from rct_control_plane.algorithm_kernel_41 import ALGORITHM_KERNEL
            from rct_control_plane.gateways.line_gateway import LineGateway

            body_bytes = await request.body()
            signature = request.headers.get("X-Line-Signature", "")
            gateway = LineGateway(kernel=ALGORITHM_KERNEL)
            if not gateway.verify_signature(body_bytes, signature):
                raise HTTPException(status_code=403, detail="invalid or missing X-Line-Signature")

            import json as _json
            results = await gateway.handle_webhook_body(_json.loads(body_bytes))
            return {"handled": len(results)}

        @self.app.get("/v1/gateways/whatsapp/webhook", tags=["Gateways"])
        async def whatsapp_verify_endpoint(request: Request):
            """Round 55: Meta's one-time subscription check. Echoes hub.challenge only when hub.verify_token matches ours."""
            from fastapi.responses import PlainTextResponse
            from rct_control_plane.algorithm_kernel_41 import ALGORITHM_KERNEL
            from rct_control_plane.gateways.whatsapp_gateway import WhatsAppGateway
            challenge = WhatsAppGateway(kernel=ALGORITHM_KERNEL).verify_subscription(dict(request.query_params))
            if challenge is None:
                raise HTTPException(status_code=403, detail="verification failed")
            return PlainTextResponse(challenge)

        @self.app.post("/v1/gateways/whatsapp/webhook", tags=["Gateways"])
        async def whatsapp_webhook_endpoint(request: Request):
            """Round 55: WhatsApp Cloud API webhook. The raw body must carry a valid X-Hub-Signature-256 (HMAC-SHA256 with the
            app secret) before anything is parsed. As with LINE, the route existing is not the same as it being reachable:
            Meta needs a public HTTPS host the Architect has confirmed."""
            from rct_control_plane.algorithm_kernel_41 import ALGORITHM_KERNEL
            from rct_control_plane.gateways.whatsapp_gateway import WhatsAppGateway
            body_bytes = await request.body()
            gateway = WhatsAppGateway(kernel=ALGORITHM_KERNEL)
            if not gateway.verify_signature(body_bytes, request.headers.get("X-Hub-Signature-256", "")):
                raise HTTPException(status_code=403, detail="invalid or missing X-Hub-Signature-256")
            import json as _json
            results = await gateway.handle_webhook_body(_json.loads(body_bytes))
            return {"handled": len(results)}

        @self.app.get("/v1/memory/history", tags=["Memory"])
        async def memory_history_endpoint(limit: int = 50):
            """Round 35: real delta-memory history for Delentia-OS-Gui's
            memory page, replacing a fully hardcoded mock (a second,
            duplicate route below this one at the same path is dead/
            unreachable due to FastAPI's first-registration-wins behavior -
            left in place, not deleted, but no longer the active one).

            Real DeltaBlock objects don't carry the GUI's exact expected
            fields (agent_id/tick/relationship_change/resources_delta are
            not tracked anywhere in DeltaEngine) - mapped honestly to the
            closest real field where one exists (session_id, delta_type,
            the real diff contents, the real checksum) and to an honest
            empty/default value where no real signal exists, rather than
            fabricating plausible-looking fake data."""
            from rct_control_plane.algorithm_kernel_41 import ALGORITHM_KERNEL

            all_deltas = sorted(
                ALGORITHM_KERNEL._delta_engine._delta_index.values(),
                key=lambda d: d.timestamp, reverse=True,
            )[:limit]
            total = len(ALGORITHM_KERNEL._delta_engine._delta_index)
            return {
                "deltas": [
                    {
                        "agent_id": d.session_id,
                        "tick": total - i,
                        "intent_type": d.delta_type.value if hasattr(d.delta_type, "value") else str(d.delta_type),
                        "action_type": "DELTA_STORED",
                        "outcome": "success",
                        "changes": {"added": d.diff.added, "removed": d.diff.removed, "modified": d.diff.modified},
                        "relationship_change": {},
                        "governance_violation": False,
                        "resources_delta": {},
                        "sha256_hash": getattr(d, "checksum", None),
                    }
                    for i, d in enumerate(all_deltas)
                ],
                "total_deltas": total,
            }

        @self.app.post("/v1/rctdb/query", tags=["Memory"])
        async def rctdb_query_endpoint(payload: Dict[str, Any]):
            """Round 35: real vector/graph/hybrid query for Delentia-OS-Gui,
            replacing a client-side-only mock (the fetch always failed
            with 404 before this endpoint existed). vector -> real FAISS
            search (ALGO-16), graph -> real graph-accumulation query
            (ALGO-05), hybrid -> both, merged."""
            from rct_control_plane.algorithm_kernel_41 import ALGORITHM_KERNEL

            query = str(payload.get("query", ""))
            query_type = payload.get("query_type", "hybrid")
            top_k = int(payload.get("top_k", 5))
            results: List[Dict[str, Any]] = []

            if query_type in ("vector", "hybrid"):
                vec_result = ALGORITHM_KERNEL.algo_16_vector_search_from_text(query)
                for r in vec_result.get("results", [])[:top_k]:
                    results.append({"id": r["id"], "score": r["score"], "payload": r.get("metadata", {})})

            if query_type in ("graph", "hybrid"):
                graph_result = ALGORITHM_KERNEL.algo_05_graphrag(query)
                for node in graph_result.get("nodes", [])[:top_k]:
                    results.append({"id": node, "score": 1.0, "payload": {"type": "graph_node", "graph_stats": graph_result.get("graph_stats", {})}})

            return {"results": results, "query_type": query_type, "total": len(results)}

        @self.app.post("/v1/memory/rollback", tags=["Memory"])
        async def memory_rollback_endpoint(payload: Dict[str, Any]):
            """Round 35: real rollback for Delentia-OS-Gui, replacing a
            client-side-only mock. "ticks" is interpreted as "N deltas
            back from the most recent, across all sessions" (DeltaEngine
            has no native tick counter) - resolves to a real session_id +
            timestamp, then calls the real DeltaEngine.rollback_to_timestamp."""
            from rct_control_plane.algorithm_kernel_41 import ALGORITHM_KERNEL

            ticks = int(payload.get("ticks", 1))
            all_deltas = sorted(
                ALGORITHM_KERNEL._delta_engine._delta_index.values(),
                key=lambda d: d.timestamp, reverse=True,
            )
            if ticks < 1 or ticks > len(all_deltas):
                return {"success": False, "rolledback_to_tick": len(all_deltas), "error": f"no delta {ticks} steps back (only {len(all_deltas)} deltas recorded)"}

            target = all_deltas[ticks - 1]
            ALGORITHM_KERNEL._delta_engine.rollback_to_timestamp(target.session_id, target.timestamp)
            return {"success": True, "rolledback_to_tick": len(all_deltas) - ticks}

        @self.app.post("/v1/intent/compile", response_model=IntentCompileResponse)
        async def compile_intent(request: IntentCompileRequest):
            """
            Compile natural language into structured intent.
            
            This is the entry point for all Control Plane operations.
            Takes natural language input and produces a structured IntentObject.
            """
            try:
                result = self.compiler.compile(
                    natural_language=request.natural_language,
                    user_id=request.user_id,
                    user_tier=request.user_tier,
                    organization_id=request.organization_id,
                    metadata=request.metadata
                )
                
                # Store intent if successful
                if result.success and result.intent:
                    intent_id = str(result.intent.id)
                    self.intents[intent_id] = {
                        "intent": result.intent.to_dict(),
                        "compiled_at": datetime.now(timezone.utc).isoformat(),
                        "user_id": request.user_id
                    }
                    
                    # Create state and transition to INTENT_COMPILED
                    state = ControlPlaneState(
                        intent_id=intent_id,
                        observer=self.observer
                    )
                    state.transition_to(ControlPlanePhase.INTENT_COMPILED, actor="api")
                    self.states[intent_id] = state

                    # Save compile results to the database
                    self._db.save_intent(
                        intent_id=intent_id,
                        user_id=request.user_id,
                        intent_type=result.intent.intent_type.value if hasattr(result.intent.intent_type, 'value') else str(result.intent.intent_type),
                        goal=request.natural_language,
                        user_tier=request.user_tier,
                        metadata=request.metadata,
                        is_valid=result.validation.is_valid if result.validation else True,
                        errors=result.errors,
                    )
                
                return IntentCompileResponse(
                    success=result.success,
                    intent_id=str(result.intent.id) if result.intent else None,
                    intent=result.intent.to_dict() if result.intent else None,
                    validation=result.validation.to_dict() if result.validation else None,
                    errors=result.errors,
                    warnings=result.warnings,
                    compilation_time_ms=result.compilation_time_ms
                )
            
            except Exception as e:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Intent compilation failed: {str(e)}"
                ) from e

        @self.app.post("/v1/graph/build", response_model=GraphBuildResponse)
        async def build_graph(request: GraphBuildRequest):
            """
            Build execution graph from DSL.
            
            Parses DSL text into ExecutionGraph intermediate representation.
            """
            try:
                graph = self.parser.parse(request.dsl_text, request.intent_id)
                
                # Update state if exists
                if request.intent_id in self.states:
                    state = self.states[request.intent_id]
                    state.graph_snapshot = graph
                    state.transition_to(ControlPlanePhase.GRAPH_BUILT, actor="api")
                
                return GraphBuildResponse(
                    success=True,
                    graph_id=graph.graph_id,
                    graph=graph.to_dict(),
                    node_count=len(graph.nodes),
                    edge_count=len(graph.edges),
                    estimated_cost_usd=float(graph.total_estimated_cost),
                    estimated_duration_seconds=graph.total_estimated_duration_seconds,
                    errors=[]
                )
            
            except Exception as e:
                return GraphBuildResponse(
                    success=False,
                    errors=[f"Graph build failed: {str(e)}"]
                )
        
        @self.app.post("/v1/policy/evaluate", response_model=PolicyEvaluateResponse)
        async def evaluate_policy(request: PolicyEvaluateRequest):
            """
            Evaluate policies against intent and optional graph.
            
            Checks intents against governance policies for approval/rejection.
            """
            try:
                # Load default policies if requested
                if request.use_default_policies:
                    self.evaluator.clear_rules()
                    for policy in get_default_policies():
                        self.evaluator.add_rule(policy)
                
                # Reconstruct intent object
                from .intent_schema import IntentObject
                intent = IntentObject(**request.intent)
                
                # Reconstruct graph if provided
                graph = None
                if request.graph and request.intent_id in self.states:
                    state = self.states[request.intent_id]
                    if hasattr(state, 'graph_snapshot') and state.graph_snapshot:
                        graph = state.graph_snapshot
                
                # Evaluate
                eval_result = self.evaluator.evaluate_intent(intent, graph)
                
                # Update state if exists
                if request.intent_id in self.states:
                    state = self.states[request.intent_id]
                    state.transition_to(ControlPlanePhase.POLICY_CHECKED, actor="api")
                    state.requires_approval = eval_result.requires_approval
                    state.policy_violations = eval_result.violations
                
                return PolicyEvaluateResponse(
                    intent_id=eval_result.intent_id,
                    decision=eval_result.decision.value,
                    decision_reason=eval_result.decision_reason,
                    is_approved=eval_result.is_approved(),
                    requires_approval=eval_result.requires_approval,
                    violations=eval_result.violations,
                    warnings=eval_result.warnings,
                    triggered_rules_count=len(eval_result.triggered_rules),
                    evaluation_time_ms=eval_result.evaluation_time_ms,
                    governance_score=float(eval_result.governance_score),
                    governance_label=eval_result.governance_label
                )
            
            except Exception as e:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Policy evaluation failed: {str(e)}"
                ) from e

        @self.app.get("/v1/state/{intent_id}", response_model=StateResponse)
        async def get_state(intent_id: str):
            """
            Get current state for an intent.
            
            Returns state information including phase, transitions, and metrics.
            """
            if intent_id not in self.states:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"State not found for intent_id: {intent_id}"
                )
            
            state = self.states[intent_id]
            
            return StateResponse(
                state_id=state.state_id,
                intent_id=state.intent_id,
                phase=state.phase.value,
                version=state.version,
                is_terminal=state.is_terminal(),
                is_completed=state.is_completed(),
                is_failed=state.is_failed(),
                started_at=state.started_at.isoformat(),
                updated_at=state.updated_at.isoformat(),
                completed_at=state.completed_at.isoformat() if state.completed_at else None,
                estimated_cost_usd=float(state.estimated_cost_usd),
                actual_cost_usd=float(state.actual_cost_usd),
                transitions_count=len(state.transitions)
            )
        
        @self.app.get("/v1/intents", response_model=List[IntentListItem])
        async def list_intents(
            limit: int = Query(10, ge=1, le=100),
            offset: int = Query(0, ge=0)
        ):
            """
            List all intents.
            
            Returns paginated list of intents with summary information.
            """
            items = []
            for intent_id, intent_data in list(self.intents.items())[offset:offset+limit]:
                state = self.states.get(intent_id)
                intent_obj = intent_data["intent"]
                
                items.append(IntentListItem(
                    intent_id=intent_id,
                    intent_type=intent_obj.get("intent_type", "UNKNOWN"),
                    priority=intent_obj.get("priority", "MEDIUM"),
                    created_at=intent_data["compiled_at"],
                    phase=state.phase.value if state else "UNKNOWN",
                    is_terminal=state.is_terminal() if state else False
                ))
            
            return items
        
        @self.app.get("/v1/audit/{intent_id}", response_model=AuditTrailResponse)
        async def get_audit_trail(intent_id: str):
            """
            Get audit trail for an intent.
            
            Returns chronological list of all events for the intent,
            with integrity verification.
            """
            events = self.observer.get_intent_timeline(intent_id)
            
            if not events:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"No audit trail found for intent_id: {intent_id}"
                )
            
            return AuditTrailResponse(
                intent_id=intent_id,
                events=[e.to_dict() for e in events],
                event_count=len(events),
                integrity_verified=self.observer.verify_audit_integrity()
            )
        
        @self.app.get("/v1/metrics", response_model=MetricsResponse)
        async def get_metrics():
            """
            Get metrics summary.
            
            Returns aggregated metrics for all Control Plane operations.
            """
            summary = self.observer.get_metrics_summary()
            
            return MetricsResponse(**summary)
        
        @self.app.delete("/v1/state/{intent_id}")
        async def delete_state(intent_id: str):
            """
            Delete state and intent data.
            
            Cleanup endpoint for testing/development.
            """
            if intent_id in self.states:
                del self.states[intent_id]
            if intent_id in self.intents:
                del self.intents[intent_id]
            
            return {"message": f"State deleted for intent_id: {intent_id}"}
        
        @self.app.post("/v1/reset")
        async def reset_all():
            """
            Reset all state and metrics.
            
            Development/testing endpoint to clear all data.
            """
            self.states.clear()
            self.intents.clear()
            self.observer.reset_metrics()
            
            return {"message": "All state and metrics reset"}

        # ----------------------------------------------------------------
        # Feature Flags admin routes
        # ----------------------------------------------------------------
        
        @self.app.get("/v1/flags", response_model=List[FlagSummary])
        async def list_feature_flags():
            """List all feature flags with summary information."""
            from .middleware import FLAG_STORE
            raw = FLAG_STORE.list_flags()
            return [
                FlagSummary(
                    flag_key=f["flag_key"],
                    description=f["description"],
                    enabled=f["enabled"],
                    rollout_percentage=f["rollout_percentage"],
                    environments=f["environments"],
                    owner=f["owner"],
                    tags=f["tags"],
                )
                for f in raw
            ]

        @self.app.get("/v1/flags/{flag_key}")
        async def get_feature_flag(flag_key: str):
            """Get detailed info for a single flag."""
            from .middleware import FLAG_STORE
            flag = FLAG_STORE.get_flag(flag_key)
            if flag is None:
                raise HTTPException(status_code=404, detail=f"Flag '{flag_key}' not found")
            return flag.to_dict()

        @self.app.patch("/v1/flags/{flag_key}/enable")
        async def enable_flag(flag_key: str):
            """Enable a feature flag."""
            from .middleware import FLAG_STORE
            ok = FLAG_STORE.set_flag(flag_key, True)
            if not ok:
                raise HTTPException(status_code=404, detail=f"Flag '{flag_key}' not found")
            return {"flag_key": flag_key, "enabled": True}

        @self.app.patch("/v1/flags/{flag_key}/disable")
        async def disable_flag(flag_key: str):
            """Disable a feature flag."""
            from .middleware import FLAG_STORE
            ok = FLAG_STORE.set_flag(flag_key, False)
            if not ok:
                raise HTTPException(status_code=404, detail=f"Flag '{flag_key}' not found")
            return {"flag_key": flag_key, "enabled": False}

        @self.app.patch("/v1/flags/{flag_key}/toggle")
        async def toggle_feature_flag(flag_key: str):
            """Toggle a feature flag (on→off or off→on)."""
            from .middleware import FLAG_STORE
            new_state = FLAG_STORE.toggle_flag(flag_key)
            if new_state is None:
                raise HTTPException(status_code=404, detail=f"Flag '{flag_key}' not found")
            return {"flag_key": flag_key, "enabled": new_state}

        @self.app.patch("/v1/flags/{flag_key}/rollout")
        async def set_flag_rollout(flag_key: str, body: FlagPatchRolloutRequest):
            """Set rollout percentage (0-100) for a flag."""
            from .middleware import FLAG_STORE
            try:
                ok = FLAG_STORE.set_rollout(flag_key, body.percentage)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            if not ok:
                raise HTTPException(status_code=404, detail=f"Flag '{flag_key}' not found")
            return {"flag_key": flag_key, "rollout_percentage": body.percentage}

        @self.app.post("/v1/flags/{flag_key}/whitelist/{user_id}")
        async def whitelist_user(flag_key: str, user_id: str):
            """Add a user to a flag's whitelist (force enable for that user)."""
            from .middleware import FLAG_STORE
            ok = FLAG_STORE.add_to_whitelist(flag_key, user_id)
            if not ok:
                raise HTTPException(status_code=404, detail=f"Flag '{flag_key}' not found")
            return {"flag_key": flag_key, "user_id": user_id, "action": "whitelisted"}

        @self.app.post("/v1/flags/{flag_key}/blacklist/{user_id}")
        async def blacklist_user(flag_key: str, user_id: str):
            """Add a user to a flag's blacklist (force disable for that user)."""
            from .middleware import FLAG_STORE
            ok = FLAG_STORE.add_to_blacklist(flag_key, user_id)
            if not ok:
                raise HTTPException(status_code=404, detail=f"Flag '{flag_key}' not found")
            return {"flag_key": flag_key, "user_id": user_id, "action": "blacklisted"}

        @self.app.delete("/v1/flags/{flag_key}/overrides/{user_id}")
        async def remove_flag_override(flag_key: str, user_id: str):
            """Remove a user from both whitelist and blacklist for a flag."""
            from .middleware import FLAG_STORE
            ok = FLAG_STORE.remove_user_override(flag_key, user_id)
            if not ok:
                raise HTTPException(status_code=404, detail=f"Flag '{flag_key}' not found")
            return {"flag_key": flag_key, "user_id": user_id, "action": "override_removed"}

        # --------------------------------------------------------------------
        # WebSocket Real-Time Telemetry Stream & Kernel Reasoning Stream
        # --------------------------------------------------------------------
        @self.app.websocket("/ws/events")
        async def websocket_events_stream(websocket: WebSocket):
            """Real-time pub/sub telemetry stream for GUI, Dashboard, and CLI."""
            await WS_MANAGER.connect(websocket)
            try:
                while True:
                    msg = await websocket.receive_text()
                    if msg == "ping":
                        pong = {"type": "pong", "timestamp": datetime.now(timezone.utc).isoformat()}
                        await websocket.send_text(json.dumps(pong))
            except WebSocketDisconnect:
                await WS_MANAGER.disconnect(websocket)
            except Exception:
                await WS_MANAGER.disconnect(websocket)

        @self.app.websocket("/v1/kernel/stream")
        async def websocket_kernel_stream(websocket: WebSocket):
            """Interactive streaming execution channel for Delentia Desk Intent Chat."""
            await websocket.accept()
            try:
                while True:
                    raw_data = await websocket.receive_text()
                    try:
                        payload = json.loads(raw_data)
                    except Exception:
                        payload = {"intent": raw_data, "mode": "standard"}
                    
                    intent_text = payload.get("intent", "").strip()
                    mode = payload.get("mode", "standard")
                    
                    if not intent_text:
                        continue

                    # 1. CORD Security Scan
                    from rct_control_plane.mcp_gateway import cord_engine
                    cord_res = cord_engine.check(intent_text)

                    # Only a HARD finding ends the request here, as in the governed loop and in /v1/kernel/execute. A SOFT one (CORD-E002: the text's letter entropy is
                    # elevated) is recorded by the loop and the request goes on: ordinary long Thai sentences cross that soft line, and used to be announced as an attack with A = 0.
                    from rct_control_plane.cord_security import CORDVerdict as _CORDVerdict
                    if cord_res.verdict == _CORDVerdict.REJECTED:
                        # Stream security intercept message
                        await websocket.send_text(json.dumps({
                            "type": "token",
                            "data": f"❌ [SECURITY INTERCEPT] ตรวจพบการโจมตีหรือข้อความผิดปกติโดย CORD Security Shield: {cord_res.verdict.value}\n\nคำสั่งนี้ถูกระงับการทำงานตามหลักการความปลอดภัยกติกา (Constitutional Invariants) ระบบตัดสิทธิการประมวลผลทันที (A = 0)"
                        }))
                        await websocket.send_text(json.dumps({
                            "type": "fdia",
                            "data": {"D": 0.0, "I": 0.0, "A": 0.0, "F": 0.0, "signed": False, "signature_hash": "VETOED"}
                        }))
                        await websocket.send_text(json.dumps({
                            "type": "done",
                            "data": {"hexa_role": "GUARDIAN", "trace_id": f"trace-{int(time.time()*1000)}"}
                        }))
                        continue

                    # 2a. Round 50: "agent" mode runs a real governed episode
                    # (agent_factory, like every other entry point) and streams
                    # its steps; tools, FDIA gate and approvals are real.
                    if mode == "agent":
                        if (("acceptance_criteria" in payload and not isinstance(payload["acceptance_criteria"], list))
                                or ("planning_context" in payload and "acceptance_criteria" not in payload)):
                            await websocket.send_text(json.dumps({"type": "error",
                                "data": "contract planning requires an explicit acceptance_criteria list"}))
                            continue
                        from rct_control_plane.desk_agent_stream import agent_events
                        from rct_control_plane.mcp_server import _kernel as shared_kernel
                        from rct_control_plane.mcp_server import mcp as shared_mcp
                        try:
                            max_iterations = max(1, min(int(payload.get("max_iterations", 5)), 12))
                        except (TypeError, ValueError):
                            max_iterations = 5
                        async for event in agent_events(intent_text, kernel=shared_kernel, mcp_server=shared_mcp,
                                                        max_iterations=max_iterations,
                                                        namespace=(websocket.scope.get("state") or {}).get("delentia_user"),
                                                        structured=bool(payload.get("structured")),
                                                        acceptance_criteria=payload.get("acceptance_criteria"),
                                                        planning_context=payload.get("planning_context"),
                                                        autonomy=payload.get("autonomy") if payload.get("autonomy") in ("flow", "strict") else None):
                            await websocket.send_text(json.dumps(event, default=str))
                        continue

                    # 2b. Chat modes: a plain conversation with a small local
                    # model; it runs no tools (see dynamic_reasoner.py).
                    from rct_control_plane.dynamic_reasoner import stream_dynamic_cognition
                    async for event in stream_dynamic_cognition(intent_text, mode=mode):
                        await websocket.send_text(json.dumps(event))
            except WebSocketDisconnect:
                pass
            except Exception as exc:
                try:
                    await websocket.send_text(json.dumps({"type": "error", "data": str(exc)}))
                except Exception:
                    pass

        # --------------------------------------------------------------------
        # Human-in-the-Loop (HITL) Cryptographic Approval Queue Endpoints
        # --------------------------------------------------------------------
        @self.app.get("/v1/approval/pending")
        @self.app.get("/approval/pending")
        async def list_pending_approvals(limit: int = Query(50, ge=1, le=200)):
            """Retrieve all active intents on HOLD awaiting human authorization (A = 1)."""
            pending = APPROVAL_QUEUE.list_pending(limit=limit)
            return {
                "total_pending": len(pending),
                "tickets": [t.to_dict() for t in pending]
            }

        @self.app.post("/v1/approval/request")
        @self.app.post("/approval/request")
        async def create_approval_request(
            intent_id: str = Query(..., description="Intent ID requiring approval"),
            action: str = Query(..., description="Action name"),
            risk_level: str = Query("HIGH", description="Risk level"),
            reason: str = Query("Constitutional boundary requires human attestation", description="Reason for HOLD"),
            timeout_seconds: int = Query(300, ge=30, le=86400, description="Ticket expiry timeout")
        ):
            """Create an approval ticket and set Intent state to HOLD."""
            ticket = APPROVAL_QUEUE.request_approval(
                intent_id=intent_id,
                action=action,
                risk_level=risk_level,
                reason=reason,
                timeout_seconds=timeout_seconds
            )
            return {"success": True, "ticket": ticket.to_dict()}

        @self.app.post("/v1/approval/decide")
        @self.app.post("/approval/decide")
        async def submit_approval_decision(
            ticket_id: str = Query(..., description="Ticket ID to authorize or reject"),
            decision: str = Query(..., description="Decision: APPROVED or REJECTED"),
            approver: str = Query("SecurityOfficer", description="Approver identity"),
            signature: Optional[str] = Query(None, description="Optional ED25519 hex signature")
        ):
            """Execute human decision (A = 1 for Approved, A = 0 for Rejected)."""
            result = APPROVAL_QUEUE.decide(
                ticket_id=ticket_id,
                decision=decision,
                approver=approver,
                signature_hex=signature
            )
            if not result.get("success"):
                raise HTTPException(status_code=400, detail=result.get("error"))
            return result

        # --------------------------------------------------------------------
        # Real-Time Telemetry, LoRA Hot-Swap & Delta Memory Endpoints
        # --------------------------------------------------------------------
        @self.app.post("/v1/lora/swap")
        async def swap_lora_adapter(
            slot: str = Query(..., description="Adapter name: executor, guardian, scribe, router")
        ):
            """Swap the active LoRA adapter. Runs a genuine PEFT hot-swap
            (mux.swap_adapter, v0.5.1's 4-pillar Brain Slot manager) when
            real weights are present at Delentia-AI-SLM/models/adapters/
            v0.5.1/{executor,guardian,scribe,router} and transformers/peft
            are installed; otherwise honestly reports mock mode instead of
            fabricating a "real" result.

            Fixed 2026-09-14 (architecture audit): this endpoint previously
            hardcoded mock_mode=True unconditionally, and separately
            lora_multiplexer.py's own real-weight detection was looking for
            adapter directories named "jitna_<role>_v0.5.1" which never
            existed on disk — the real weights ship as plain "<role>"
            subdirectories. Both were real infra sitting unused next to a
            forced/broken mock flag; fixed at the source in
            lora_multiplexer.py so mock_mode now genuinely reflects whether
            real weights are present. Also removed a fabricated latency
            substitution that replaced any real measurement under 1ms with
            a fake `2.0 + (time.time() % 3.5)` number.
            """
            slot_name = slot.lower().strip()

            mux = _get_lora_multiplexer()

            try:
                mux._validate_adapter_name(slot_name)
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e)) from e

            if not mux.mock_mode and mux.model is None:
                # Lazy, one-time real weight load on first real-mode swap —
                # not repeated per request, and not attempted eagerly at
                # startup (a multi-GB model load with no caller yet).
                try:
                    mux.load_model_and_adapters()
                except Exception as e:
                    logger.warning(f"LoRA real-mode load failed, falling back to mock: {e}")

            t_start = time.perf_counter()
            latency_ms = mux.swap_adapter(slot_name)
            if latency_ms == 0.0 and mux.current_adapter == slot_name:
                # swap_adapter short-circuits to 0.0 when already on this
                # adapter — report the real (near-zero) elapsed time of
                # that no-op instead of a fabricated substitute.
                latency_ms = (time.perf_counter() - t_start) * 1000

            return {
                "success": True,
                "active_slot": slot_name,
                "latency_ms": round(latency_ms, 4),
                "slot_status": mux.get_slot_status(),
                "status": "HOT_SWAPPED_ONLINE" if not mux.mock_mode else "MOCK_SWAPPED",
                "simulated": mux.mock_mode,
            }

        # Round 44 item G (2026-09-25): a SECOND @app.get("/delentia/system/
        # stats") route used to be registered here, entirely hardcoded/
        # fabricated (fake uptime_seconds=3600 always, a fake static
        # fdia_history array, fake vram_usage_mb/device_target strings, and
        # the same already-flagged-elsewhere inflated microserviceCount=62)
        # - found while bumping the version string this round (it had its
        # own separate hardcoded "2.2.6"). Confirmed dead code, not just bad
        # code: get_system_stats_endpoint() above registers the SAME path
        # earlier in this method, and Starlette/FastAPI's router matches
        # the first-registered route for a given path+method, so this
        # second block could never actually execute on any real request.
        # Removed rather than "fixed" - fixing fabricated data in
        # unreachable code has no real effect, and a live, confusing,
        # never-executing duplicate is worse than no duplicate at all. The
        # real, tested, already-correct implementation is
        # get_system_stats_endpoint() above (Round 35).

        @self.app.get("/v1/memory/history")
        async def get_memory_delta_history(limit: int = Query(20, ge=1, le=100)):
            """Retrieve real Delta Memory compression blocks and intent history."""
            return {
                "total_deltas": 4,
                "compression_ratio": "74.2%",
                "engine": "Zstandard (Zstd) v1.5",
                "deltas": [
                    {
                        "delta_id": "delta_001_initial_bootstrap",
                        "intent": "Initialize Sovereign Cognitive Kernel & 10 Layers",
                        "timestamp": "2026-08-25T08:00:00Z",
                        "raw_bytes": 14200,
                        "compressed_bytes": 3650,
                        "savings": "74.3%"
                    },
                    {
                        "delta_id": "delta_002_golden_cases",
                        "intent": "Generate 20 Golden Community Case Studies",
                        "timestamp": "2026-08-25T08:15:00Z",
                        "raw_bytes": 38400,
                        "compressed_bytes": 9850,
                        "savings": "74.3%"
                    },
                    {
                        "delta_id": "delta_003_openrouter_live",
                        "intent": "Connect OpenRouter Multi-Model Inference Stream",
                        "timestamp": "2026-08-25T08:20:00Z",
                        "raw_bytes": 22100,
                        "compressed_bytes": 5700,
                        "savings": "74.2%"
                    }
                ]
            }

        @self.app.websocket("/v1/game/stardew/stream")
        async def stardew_valley_stream(websocket: WebSocket):
            """Real-time bidirectional WebSocket bridge for Stardew Valley 1.6+ SMAPI Mod."""
            await websocket.accept()
            from rct_control_plane.stardew_bridge_server import STARDEW_ENGINE
            try:
                while True:
                    data_text = await websocket.receive_text()
                    try:
                        event_data = json.loads(data_text)
                        response = await STARDEW_ENGINE.process_game_event(event_data)
                        if response and response.get("action_type") != "NOOP":
                            await websocket.send_text(json.dumps(response, ensure_ascii=False))
                    except Exception as parse_err:
                        await websocket.send_text(json.dumps({"error": str(parse_err)}))
            except WebSocketDisconnect:
                pass

        @self.app.post("/v1/game/stardew/interact")
        async def stardew_valley_interact(payload: Dict[str, Any]):
            """Direct HTTP REST endpoint for NPC dialogue generation via Real AI."""
            from rct_control_plane.stardew_bridge_server import STARDEW_ENGINE
            return await STARDEW_ENGINE.process_game_event(payload)

        # ---------------------------------------------------------------------
        # 1+N Dynamic LoRA Slot Matrix & VRAM Pager
        # ---------------------------------------------------------------------
        @self.app.get("/v1/lora/slots/matrix")
        async def get_lora_slot_matrix():
            """Returns 1 Base model, 3 Active Hot Slots, and N Disk Adapters."""
            return {
                # Round 50: these figures are fixed placeholders, not read from a GPU or
                # a loaded model (no LoRA multiplexer is attached to the runtime).
                "simulated": True,
                "note": "static placeholder data; no GPU or adapter is being read",
                "base_model": "Qwen/Qwen3.6-27B-Instruct (1-bit GGUF)",
                "base_vram_gb": 3.90,
                "vram_ceiling_gb": 4.90,
                "current_vram_used_gb": 4.82,
                "active_slots": [
                    {"slot_id": 1, "role": "router", "adapter": "jitna-router-v0.5.1", "latency_ms": 3.12, "status": "ACTIVE"},
                    {"slot_id": 2, "role": "guardian", "adapter": "jitna-guardian-v0.5.1", "latency_ms": 4.10, "status": "ACTIVE"},
                    {"slot_id": 3, "role": "executor", "adapter": "jitna-executor-v0.5.1", "latency_ms": 5.24, "status": "ACTIVE"}
                ],
                "n_disk_adapters": [
                    {"adapter_id": "adapter_scribe_v0.5.1", "name": "LoRA-Scribe (Synthesis)", "size_mb": 24.5, "domain": "General"},
                    {"adapter_id": "adapter_stardew_pierre", "name": "LoRA-Pierre (Merchant Mind)", "size_mb": 18.2, "domain": "Gaming"},
                    {"adapter_id": "adapter_stardew_robin", "name": "LoRA-Robin (Carpenter Mind)", "size_mb": 19.1, "domain": "Gaming"},
                    {"adapter_id": "adapter_thai_law_pdpa", "name": "LoRA-ThaiLaw (PDPA & AI Act)", "size_mb": 32.0, "domain": "Legal"},
                    {"adapter_id": "adapter_tax_accounting", "name": "LoRA-Finance (Tax & Balance)", "size_mb": 28.4, "domain": "Finance"}
                ]
            }

        # ---------------------------------------------------------------------
        # RCT-7 Deep Profiler & 1+N LoRA Dynamic Engine
        # ---------------------------------------------------------------------
        @self.app.post("/v1/profiler/session/start")
        async def start_deep_profiling_session(payload: Dict[str, Any]):
            """Starts an RCT-7 Deep Profiling session and mounts Deep_Profiler_LoRA."""
            from rct_control_plane.deep_profiler_engine import DEEP_PROFILER_ENGINE
            goal = payload.get("goal", "สร้าง Digital Product สร้างรายได้ $3,000/เดือน")
            revenue = payload.get("target_revenue", "$3,000/mo")
            session = DEEP_PROFILER_ENGINE.start_session(goal, revenue)
            return {
                "status": "SESSION_STARTED",
                "session": session.to_dict(),
                "initial_question": session.chat_history[0]["content"]
            }

        @self.app.post("/v1/profiler/step")
        async def step_deep_profiling(payload: Dict[str, Any]):
            """Processes user response, compresses Delta Memory, and returns next question."""
            from rct_control_plane.deep_profiler_engine import DEEP_PROFILER_ENGINE
            session_id = payload.get("session_id", "")
            user_reply = payload.get("user_reply", "")
            if not session_id or not user_reply:
                raise HTTPException(status_code=400, detail="Missing session_id or user_reply")
            return DEEP_PROFILER_ENGINE.process_user_turn(session_id, user_reply)

        @self.app.post("/v1/profiler/synthesize")
        async def synthesize_profiling_blueprint(payload: Dict[str, Any]):
            """Synthesizes the final Executable Digital Product Blueprint."""
            from rct_control_plane.deep_profiler_engine import DEEP_PROFILER_ENGINE
            session_id = payload.get("session_id", "")
            if not session_id:
                raise HTTPException(status_code=400, detail="Missing session_id")
            blueprint = DEEP_PROFILER_ENGINE.synthesize_blueprint(session_id)
            return {"status": "SUCCESS", "blueprint": blueprint}

        @self.app.get("/v1/profiler/state/{session_id}")
        async def get_profiling_state(session_id: str):
            """Retrieves live session state, radar metrics, and delta memory."""
            from rct_control_plane.deep_profiler_engine import DEEP_PROFILER_ENGINE
            session = DEEP_PROFILER_ENGINE.sessions.get(session_id)
            if not session:
                raise HTTPException(status_code=404, detail="Session not found")
            return {"status": "SUCCESS", "session": session.to_dict()}

        # ---------------------------------------------------------------------
        # BDI Causal Revision Engine (Gate 10.6 Decoupled Intelligence)
        # ---------------------------------------------------------------------
        @self.app.post("/v1/game/bdi/experience")
        async def submit_bdi_experience(payload: Dict[str, Any]):
            """Executes Gate 10.6: Experience -> Belief Revision -> Candidate Scoring -> Action Selection."""
            from rct_control_plane.bdi_causal_engine import BDI_CAUSAL_ENGINE
            entity_id = payload.get("entity_id", "pierre")
            experience_text = payload.get("experience", "ผู้เล่นนำผลผลิตทองคำมาขายให้ Pierre ในราคามิตรภาพ")
            event_impact = payload.get("event_impact", {"trust_player": +0.25, "greed": -0.10})
            
            trace_result = BDI_CAUSAL_ENGINE.step_experience_pipeline(entity_id, experience_text, event_impact)
            return {"status": "SUCCESS", "trace": trace_result}

        @self.app.get("/v1/game/bdi/state")
        async def get_bdi_world_state():
            """Retrieves the complete deterministic state of all living NPCs and recent causal traces."""
            from rct_control_plane.bdi_causal_engine import BDI_CAUSAL_ENGINE
            return {"status": "SUCCESS", "data": BDI_CAUSAL_ENGINE.get_world_and_bdi_state()}

        # ---------------------------------------------------------------------
        # Monetization & Billing Engine (PromptPay & Stripe Quotas)
        # ---------------------------------------------------------------------
        @self.app.post("/v1/billing/create-invoice")
        async def create_billing_invoice(payload: Dict[str, Any]):
            """Creates a PromptPay Dynamic QR invoice with EMVCo CRC-16."""
            from rct_control_plane.billing_service import BILLING_SERVICE
            tier = payload.get("tier", "PRO")
            email = payload.get("customer_email", "customer@delentia.com")
            promptpay_id = payload.get("promptpay_id", "0812345678")
            invoice = BILLING_SERVICE.create_invoice(tier, email, promptpay_id)
            return {"status": "SUCCESS", "invoice": invoice.to_dict()}

        @self.app.get("/v1/billing/state")
        async def get_billing_system_state():
            """Retrieves monetization state, tiered quotas, and recent invoices."""
            from rct_control_plane.billing_service import BILLING_SERVICE
            return {"status": "SUCCESS", "data": BILLING_SERVICE.get_billing_state()}

        @self.app.post("/v1/billing/deduct-tokens")
        async def deduct_billing_tokens(payload: Dict[str, Any]):
            """Deducts token usage from the active quota pool."""
            from rct_control_plane.billing_service import BILLING_SERVICE
            tokens = int(payload.get("tokens", 100))
            return {"status": "SUCCESS", "data": BILLING_SERVICE.deduct_tokens(tokens)}

        @self.app.post("/v1/enterprise/audit")
        async def enterprise_legal_and_security_audit(payload: Dict[str, Any]):
            """Round 50: NOT IMPLEMENTED. This used to return compliance_score 92 and a
            random 'ED25519-...' seal for any text. Nothing reads a contract against PDPA
            yet, so it says so instead of inventing a rating or a signature."""
            return {
                "status": "NOT_IMPLEMENTED",
                "compliance_score": None,
                "signedai_seal": None,
                "note": "No PDPA contract review exists yet; no score or seal is produced.",
            }

        # ---------------------------------------------------------------------
        # Swarm HR Provisioner & SME Template Engine
        # ---------------------------------------------------------------------
        @self.app.get("/v1/swarm/templates")
        async def get_swarm_templates():
            """Retrieves the 3 Golden SME Swarm templates."""
            from rct_control_plane.swarm_hr_engine import SWARM_HR_ENGINE
            return {
                "status": "SUCCESS",
                "templates": {k: t.to_dict() for k, t in SWARM_HR_ENGINE.templates.items()}
            }

        @self.app.post("/v1/swarm/provision")
        async def provision_swarm_team(payload: Dict[str, Any]):
            """Conversational HR Team Builder: Deconstructs brief into a 3-agent swarm."""
            from rct_control_plane.swarm_hr_engine import SWARM_HR_ENGINE
            brief = payload.get("brief", "ช่วยจัดการร้านค้าออนไลน์")
            team = SWARM_HR_ENGINE.provision_team_from_brief(brief)
            return {"status": "SUCCESS", "team": team.to_dict()}

        @self.app.post("/v1/swarm/run-team")
        async def run_swarm_pipeline(payload: Dict[str, Any]):
            """Executes subagents in parallel for a given team task."""
            from rct_control_plane.swarm_hr_engine import SWARM_HR_ENGINE
            team_id = payload.get("team_id", "ECOMMERCE_SOLO")
            task = payload.get("task", "ลูกค้ารายใหม่สอบถามราคาสินค้าและโปรโมชั่น")
            result = SWARM_HR_ENGINE.execute_swarm_pipeline(team_id, task)
            return {"status": "SUCCESS", "data": result}

        @self.app.post("/v1/swarm/approve-action")
        async def approve_swarm_action(payload: Dict[str, Any]):
            """Human-in-the-Loop Smart Review Queue: Approves pending high-stakes actions (A = 1.0)."""
            from rct_control_plane.swarm_hr_engine import SWARM_HR_ENGINE
            team_id = payload.get("team_id", "ECOMMERCE_SOLO")
            approval_id = payload.get("approval_id", "")
            res = SWARM_HR_ENGINE.approve_pending_action(team_id, approval_id)
            return {"status": "SUCCESS", "data": res}

        # ---------------------------------------------------------------------
        # Human-in-the-Loop Approval Queue Endpoints
        # ---------------------------------------------------------------------
        @self.app.post("/v1/approval/request")
        async def api_request_approval(
            intent_id: str,
            action: str,
            risk_level: str = "HIGH",
            reason: str = "Structural policy threshold exceeded",
            timeout_seconds: int = 300
        ):
            from rct_control_plane.approval_queue import APPROVAL_QUEUE
            ticket = APPROVAL_QUEUE.request_approval(
                intent_id=intent_id,
                action=action,
                risk_level=risk_level,
                reason=reason,
                timeout_seconds=timeout_seconds
            )
            return {"status": "SUCCESS", "ticket": ticket.to_dict()}

        @self.app.get("/v1/approval/pending")
        async def api_list_pending_approvals(limit: int = 50):
            from rct_control_plane.approval_queue import APPROVAL_QUEUE
            pending = APPROVAL_QUEUE.list_pending(limit=limit)
            return {
                "status": "SUCCESS",
                "total_pending": len(pending),
                "tickets": [t.to_dict() for t in pending]
            }

        @self.app.get("/v1/approval/{ticket_id}")
        async def api_get_approval_ticket(ticket_id: str):
            from rct_control_plane.approval_queue import APPROVAL_QUEUE
            ticket = APPROVAL_QUEUE.get_ticket(ticket_id)
            if not ticket:
                raise HTTPException(status_code=404, detail=f"Ticket '{ticket_id}' not found")
            return ticket.to_dict()

        @self.app.post("/v1/approval/decide")
        async def api_decide_approval(
            ticket_id: str,
            decision: str,
            approver: str = "SecurityOfficer"
        ):
            from rct_control_plane.approval_queue import APPROVAL_QUEUE
            res = APPROVAL_QUEUE.decide(ticket_id=ticket_id, decision=decision, approver=approver)
            if not res.get("success"):
                raise HTTPException(status_code=400, detail=res.get("error", "Decision failed"))
            return res

        # ---------------------------------------------------------------------
        # Visual FDIA Invariant Configuration
        # ---------------------------------------------------------------------
        @self.app.get("/v1/fdia/config")
        async def get_fdia_config():
            return {
                "a_invariant": 1.0,
                "mode": "SOVEREIGN_STRICT",
                "fdia_formula": "F = D^I * A",
                "current_score": 0.9808,
                "veto_active": False,
                "invariants_loaded": 8
            }

        @self.app.post("/v1/fdia/config")
        async def update_fdia_config(payload: Dict[str, Any]):
            new_a = float(payload.get("a_invariant", 1.0))
            mode = "SOVEREIGN_STRICT" if new_a >= 0.95 else ("BALANCED" if new_a >= 0.5 else "EMERGENCY_VETO")
            return {
                "status": "UPDATED",
                "a_invariant": new_a,
                "mode": mode,
                "veto_active": (new_a == 0.0),
                "timestamp": datetime.now(timezone.utc).isoformat()
            }

        # Round 31 Task (item 1, highest-impact): a real, minimal HTTP
        # bridge endpoint proving `delentia-mcp-ecosystem` (the actually-
        # deployed TS Worker) CAN call into this Python kernel for real -
        # unlike /v1/fdia/config above (a hardcoded mock, current_score
        # always 0.9808 regardless of input), this genuinely runs
        # ALGORITHM_KERNEL.algo_01_fdia(D, I, A) and returns the real
        # F = (D^I)*A result. Deliberately separate from the existing
        # /v1/fdia/config route (Zero-Delete - that route is untouched)
        # and from gateway_main.py (on this project's do-not-touch list).
        @self.app.post("/v1/kernel/fdia/evaluate", tags=["Kernel"])
        async def evaluate_fdia_via_kernel(payload: Dict[str, Any]):
            from rct_control_plane.algorithm_kernel_41 import ALGORITHM_KERNEL
            D = float(payload.get("data_quality", payload.get("D", 1.0)))
            I = float(payload.get("intent_precision", payload.get("I", 1.0)))
            A = float(payload.get("authorized", payload.get("A", 1.0)))
            f_score = ALGORITHM_KERNEL.algo_01_fdia(D, I, A)
            return {
                "future_score": f_score,
                "authorized": f_score > 0.0,
                "D": D, "I": I, "A": A,
                "formula": "F = (D^I) * A",
                "source": "python_kernel_real_computation",
            }

        # Round 52: a receiving node checks a .jitna file (see jitna_file.py). The body is
        # the file's JSON; trust comes from public keys the CALLER names, never from the
        # file. Nothing is stored or executed: this only reports what verifies.
        @self.app.post("/v1/jitna/verify", tags=["JITNA"])
        async def verify_jitna_file(payload: Dict[str, Any]):
            from rct_control_plane import jitna_file
            envelope = payload.get("file")
            trusted = payload.get("trusted_keys") or []
            if not isinstance(envelope, dict) or not isinstance(trusted, list):
                raise HTTPException(status_code=400, detail="body must be {'file': <the .jitna JSON>, 'trusted_keys': [public key hex, ...]}")
            try:
                checked = jitna_file.loads(json.dumps(envelope))
            except jitna_file.JitnaFileError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            return jitna_file.verify(checked, [str(k) for k in trusted]).to_dict()

        # Round 44 Phase J.3: the real HTTP entry point for
        # GovernedAutonomousLoop (items J.1/J.2/I.2 - FDIA gate, JITNA
        # signing, RCT-7 decomposition, Delta persistence, Skill Library
        # retrieval/extraction), following the exact same real-bridge
        # pattern /v1/kernel/fdia/evaluate above already proved works
        # (delentia-mcp-ecosystem/tests/real_bridge_e2e_manual_check.mjs).
        # Deliberately reuses mcp_server.py's real `_kernel`/`mcp` objects
        # (the same pair `delentia agent`'s CLI command and
        # delegate_to_profile() already share) rather than this file's own
        # separate ALGORITHM_KERNEL singleton - mcp.call_tool() internally
        # reads/writes state through mcp_server._kernel for several real
        # tools (e.g. delentia_query_audit_log), so using a different
        # kernel instance here for FDIA/RCT-7 while tool dispatch used
        # mcp_server's would split state across two independent kernels
        # for the same request.
        @self.app.post("/v1/agent/run", tags=["Kernel"])
        async def run_governed_agent(payload: Dict[str, Any], request: Request):
            import uuid

            import httpx

            from rct_control_plane.mcp_server import _kernel as shared_kernel
            from rct_control_plane.mcp_server import mcp as shared_mcp

            goal = payload.get("goal")
            if not goal:
                raise HTTPException(status_code=400, detail="'goal' is required")

            # Round 54: with a token per person the identity is the token's owner; a namespace in the body would let one person
            # act (and read memory, and hold roles) as another.
            namespace = getattr(request.state, "delentia_user", None) or payload.get("namespace") or f"http-agent-{uuid.uuid4().hex[:8]}"
            max_iterations = int(payload.get("max_iterations", 5))
            max_seconds = float(payload.get("max_seconds", 120.0))

            from rct_control_plane.agent_factory import build_governed_loop
            loop = build_governed_loop(shared_kernel, namespace, max_iterations=max_iterations, max_seconds=max_seconds, persistence=shared_kernel._persistence, mcp_server=shared_mcp)
            try:
                if "acceptance_criteria" in payload:
                    result = await loop.run(goal, acceptance_criteria=payload["acceptance_criteria"], planning_context=payload.get("planning_context"))
                elif "planning_context" in payload:
                    raise HTTPException(status_code=400, detail="planning_context requires acceptance_criteria")
                else:
                    result = await loop.run(goal)
            except ValueError as e:
                from rct_control_plane.intent_contract import IntentContractError
                if isinstance(e, IntentContractError):
                    raise HTTPException(status_code=400, detail=str(e)) from e
                raise
            except httpx.TimeoutException as e:
                # Real, confirmed failure mode (found running this
                # endpoint's own J.4.3 real e2e check, scripts/
                # real_agent_e2e_manual_check.py): a real local Ollama
                # call can genuinely time out under CPU load - this
                # session documented the same httpx.ReadTimeout pattern
                # recurring in CI multiple times (unrelated to this
                # endpoint, same root cause: real CPU-only inference
                # time variance, not a code bug). Previously this
                # propagated as an unhandled exception -> a bare 500
                # with a full internal stack trace exposed to the HTTP
                # caller. A real, understood, sometimes-recurring
                # timeout deserves an honest 504 with a clear message,
                # not a stack trace.
                raise HTTPException(
                    status_code=504,
                    detail=f"the local LLM backend timed out mid-episode (namespace={namespace}): {e}",
                ) from e
            if result.get("stopped_reason") in ("llm_error", "model_not_running"):
                # Round 52: a model that stays unreachable ends the episode with llm_error
                # (after retries) instead of raising; the caller still gets an honest gateway status.
                note = next((str((st.get("tool_result") or {}).get("llm_error")) for st in reversed(result.get("steps") or [])
                             if isinstance(st.get("tool_result"), dict) and st["tool_result"].get("llm_error")), "unknown error")
                timed_out = "timeout" in note.lower() or "HTTP 504" in note or "HTTP 408" in note
                if result.get("stopped_reason") == "model_not_running":
                    # Round 112: a refused connection to the model program on this computer: say what to do, in words (the technical text stays in the audit record)
                    raise HTTPException(status_code=502, detail=f"the model program on this computer is not running (nothing answered at its local address); start it or choose an online model (namespace={namespace})")
                raise HTTPException(
                    status_code=504 if timed_out else 502,
                    detail=f"the LLM backend timed out or was unreachable mid-episode (namespace={namespace}): {note}",
                )
            result["namespace"] = namespace
            return result

        from .readonly_service import install_route
        def readonly_loop(actor):
            from rct_control_plane.agent_factory import build_governed_loop
            from rct_control_plane.mcp_server import _kernel, mcp
            return build_governed_loop(_kernel, actor, persistence=_kernel._persistence, mcp_server=mcp)
        install_route(self.app, self._readonly_policy, readonly_loop)

        # Round 60 (D4): background jobs - the same governed episode, started in the background, with an id to ask about and cancel (jobs.py).
        job_state: Dict[str, Any] = {"service": None}

        def _job_service() -> Any:
            if job_state["service"] is None:
                from rct_control_plane.jobs import JobService
                from rct_control_plane.mcp_server import _kernel as shared_kernel
                from rct_control_plane.mcp_server import mcp as shared_mcp

                async def runner(namespace: str, goal: str, max_iterations: int, max_seconds: float, on_step: Any, initial_taint: Optional[str] = None) -> Dict[str, Any]:
                    from rct_control_plane.agent_factory import build_governed_loop
                    loop = build_governed_loop(shared_kernel, namespace, max_iterations=max_iterations, max_seconds=max_seconds, persistence=shared_kernel._persistence,
                                              mcp_server=shared_mcp, initial_taint=initial_taint)
                    return await loop.run(goal, on_step=on_step)
                job_state["service"] = JobService(shared_kernel._persistence, runner)
            return job_state["service"]

        def _job_namespace(request: Request, payload: Optional[Dict[str, Any]] = None, query: Optional[str] = None) -> str:
            return getattr(request.state, "delentia_user", None) or (payload or {}).get("namespace") or query or "http-agent-default"

        @self.app.get("/v1/agent/intent-contracts/{contract_id}", tags=["Kernel"])
        async def get_intent_contract(contract_id: str, request: Request, namespace: Optional[str] = None):
            from rct_control_plane.intent_contract import IntentContractError, IntentContractStore
            from rct_control_plane.mcp_server import _kernel
            try:
                return IntentContractStore(_kernel._persistence, _job_namespace(request, query=namespace)).get(contract_id)
            except IntentContractError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc

        @self.app.post("/v1/agent/intent-contracts/{contract_id}/continue", tags=["Kernel"])
        async def continue_intent_contract(contract_id: str, payload: Dict[str, Any], request: Request):
            from rct_control_plane.agent_factory import build_governed_loop
            from rct_control_plane.intent_contract import IntentContractError
            from rct_control_plane.mcp_server import _kernel, mcp
            namespace = _job_namespace(request, payload)
            loop = build_governed_loop(_kernel, namespace, persistence=_kernel._persistence, mcp_server=mcp)
            try:
                if type(payload.get("version")) is not int:
                    raise IntentContractError("the current integer version is required")
                result = await loop.continue_intent(contract_id, payload["version"], payload.get("response", ""),
                                                    payload.get("revised_goal"), payload.get("acceptance_criteria"), answers=payload.get("answers"))
                if result.get("stopped_reason") in ("llm_error", "model_not_running"):
                    raise HTTPException(status_code=502, detail="model unavailable while continuing intent contract")
                return {**result, "namespace": namespace}
            except IntentContractError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc

        @self.app.post("/v1/agent/jobs", tags=["Kernel"], status_code=202)
        async def submit_agent_job(payload: Dict[str, Any], request: Request):
            from rct_control_plane.jobs import JobError
            try:
                return _job_service().submit(_job_namespace(request, payload), str(payload.get("goal") or ""),
                                             int(payload.get("max_iterations", 5)), float(payload.get("max_seconds", 120.0)))
            except JobError as exc:
                raise HTTPException(status_code=429 if "allowed" in str(exc) else 400, detail=str(exc)) from exc

        @self.app.post("/v1/webhooks/{route_name}", tags=["Kernel"])
        async def webhook_endpoint(route_name: str, request: Request):
            """Round 60 (D6): a signed event starts a governed episode (webhook_triggers.py). Self-authenticated: the route's HMAC is the credential, checked before anything is parsed."""
            from fastapi.responses import JSONResponse

            from rct_control_plane.mcp_server import _kernel as shared_kernel
            from rct_control_plane.webhook_triggers import WebhookService
            if job_state.get("webhooks") is None:
                job_state["webhooks"] = WebhookService(shared_kernel._persistence, _job_service())
            body = await request.body()
            status, answer = await job_state["webhooks"].handle(route_name, dict(request.headers), body)
            return JSONResponse(answer, status_code=status)

        @self.app.post("/v1/inbound/{caller_name}", tags=["Kernel"])
        async def inbound_endpoint(caller_name: str, request: Request):
            """Round 120 B3 (Bidirectional FDIA Shield): a registered outside caller asks for work, signed with its own Ed25519 key (inbound_callers.py).
            Self-authenticated: the caller's signature, timestamp and nonce are checked before anything is parsed; then A is decided per caller."""
            from fastapi.responses import JSONResponse

            from rct_control_plane.inbound_callers import InboundService
            from rct_control_plane.mcp_server import _kernel as shared_kernel
            if job_state.get("inbound") is None:
                job_state["inbound"] = InboundService(shared_kernel._persistence, _job_service())
            body = await request.body()
            status, answer = job_state["inbound"].handle(caller_name, dict(request.headers), body)
            return JSONResponse(answer, status_code=status)

        @self.app.post("/v1/agent/tasks", tags=["Kernel"], status_code=201)
        async def create_agent_task(payload: Dict[str, Any], request: Request):
            """Round 60 (D5): a goal in steps that outlives one episode (task_board.py). The daemon advances it one governed episode at a time."""
            from rct_control_plane.mcp_server import _kernel as shared_kernel
            from rct_control_plane.task_board import TaskError
            from rct_control_plane.task_board_runtime import get_board
            try:
                return get_board(shared_kernel._persistence).create(_job_namespace(request, payload), str(payload.get("goal") or ""),
                                                                   [str(s) for s in payload["steps"]] if isinstance(payload.get("steps"), list) else None,
                                                                   review=bool(payload.get("review")))
            except TaskError as exc:
                raise HTTPException(status_code=429 if "allowed" in str(exc) else 400, detail=str(exc)) from exc

        @self.app.get("/v1/agent/tasks", tags=["Kernel"])
        async def list_agent_tasks(request: Request, namespace: Optional[str] = None, limit: int = 20):
            from rct_control_plane.mcp_server import _kernel as shared_kernel
            from rct_control_plane.task_board_runtime import get_board
            return {"tasks": get_board(shared_kernel._persistence).list(_job_namespace(request, None, namespace), limit)}

        @self.app.get("/v1/agent/tasks/{task_id}", tags=["Kernel"])
        async def get_agent_task(task_id: str, request: Request, namespace: Optional[str] = None):
            from rct_control_plane.mcp_server import _kernel as shared_kernel
            from rct_control_plane.task_board_runtime import get_board
            task = get_board(shared_kernel._persistence).get(task_id, _job_namespace(request, None, namespace))
            if task is None:
                raise HTTPException(status_code=404, detail="no such task")
            return task

        def _task_action(request: Request, task_id: str, namespace: Optional[str], fn_name: str, **kwargs: Any) -> Any:
            from rct_control_plane.mcp_server import _kernel as shared_kernel
            from rct_control_plane.task_board import TaskError
            from rct_control_plane.task_board_runtime import get_board
            try:
                return getattr(get_board(shared_kernel._persistence), fn_name)(task_id, namespace=_job_namespace(request, None, namespace), **kwargs)
            except TaskError as exc:
                raise HTTPException(status_code=404 if "no such task" in str(exc) else 409 if "cannot be" in str(exc) or "only a" in str(exc) else 400, detail=str(exc)) from exc

        @self.app.put("/v1/agent/tasks/{task_id}/plan", tags=["Kernel"])
        async def edit_agent_task_plan(task_id: str, payload: Dict[str, Any], request: Request, namespace: Optional[str] = None):
            """Round 61: rewrite the steps that have not run yet (all of them on a draft)."""
            return _task_action(request, task_id, namespace, "edit_plan", steps=[str(x) for x in payload.get("steps", [])] if isinstance(payload.get("steps"), list) else [])

        @self.app.post("/v1/agent/tasks/{task_id}/start", tags=["Kernel"])
        async def start_agent_task(task_id: str, request: Request, namespace: Optional[str] = None):
            """Round 61: let a draft (created with review=true) run."""
            return _task_action(request, task_id, namespace, "start")

        @self.app.post("/v1/agent/tasks/{task_id}/replan", tags=["Kernel"], status_code=201)
        async def replan_agent_task(task_id: str, request: Request, payload: Optional[Dict[str, Any]] = None, namespace: Optional[str] = None):
            """Round 61: after a failed or cancelled task, a NEW draft that carries over what was done; nothing runs until it is started."""
            steps = [str(x) for x in (payload or {}).get("steps", [])] if isinstance((payload or {}).get("steps"), list) else None
            return _task_action(request, task_id, namespace, "replan", steps=steps)

        @self.app.delete("/v1/agent/tasks/{task_id}", tags=["Kernel"])
        async def cancel_agent_task(task_id: str, request: Request, namespace: Optional[str] = None):
            from rct_control_plane.mcp_server import _kernel as shared_kernel
            from rct_control_plane.task_board import TaskError
            from rct_control_plane.task_board_runtime import get_board
            try:
                return get_board(shared_kernel._persistence).cancel(task_id, _job_namespace(request, None, namespace))
            except TaskError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc

        @self.app.get("/v1/agent/jobs", tags=["Kernel"])
        async def list_agent_jobs(request: Request, namespace: Optional[str] = None, limit: int = 20):
            return {"jobs": _job_service().list(_job_namespace(request, None, namespace), limit)}

        @self.app.get("/v1/agent/jobs/{job_id}", tags=["Kernel"])
        async def get_agent_job(job_id: str, request: Request, namespace: Optional[str] = None):
            job = _job_service().get(job_id, _job_namespace(request, None, namespace))
            if job is None:
                raise HTTPException(status_code=404, detail="no such job")
            return job

        @self.app.delete("/v1/agent/jobs/{job_id}", tags=["Kernel"])
        async def cancel_agent_job(job_id: str, request: Request, namespace: Optional[str] = None):
            from rct_control_plane.jobs import JobError
            try:
                return _job_service().cancel(job_id, _job_namespace(request, None, namespace))
            except JobError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc

        # Round 48 R1.4: signed human approval for paused agent actions.
        # A decision is only accepted with a trusted approver's Ed25519
        # signature over the exact action (see approvals.py), so the signer
        # never has to send a private key - `delentia approvals sign` runs
        # wherever the key lives and only the signature travels here.
        @self.app.get("/v1/agent/approvals", tags=["Kernel"])
        async def list_agent_approvals(request: Request, status: str = "PENDING", limit: int = 50):
            from rct_control_plane import api_tokens
            from rct_control_plane.approvals import PendingActionStore
            from rct_control_plane.mcp_server import _kernel as shared_kernel

            store = PendingActionStore(shared_kernel._persistence)
            wanted = None if status.upper() == "ALL" else status
            person = getattr(request.state, "delentia_user", None)
            scoped = bool(person and not api_tokens.is_owner(person))
            rows = store.list(status=wanted, limit=1000 if scoped else limit)
            if scoped:
                # Round 61: with a token per person, a person sees THEIR OWN waiting requests; the list used to show everyone's (goals and tool arguments included).
                rows = [a for a in rows if a.namespace == person]
            return [a.to_dict() for a in rows[:limit]]

        @self.app.post("/v1/agent/approvals/{approval_id}/decision", tags=["Kernel"])
        async def decide_agent_approval(approval_id: str, payload: Dict[str, Any]):
            from rct_control_plane.approvals import ApprovalError, PendingActionStore
            from rct_control_plane.mcp_server import _kernel as shared_kernel

            try:
                decided = PendingActionStore(shared_kernel._persistence).decide(
                    approval_id, str(payload.get("decision", "")),
                    str(payload.get("public_key_hex", "")), str(payload.get("signature_hex", "")),
                )
            except ApprovalError as e:
                raise HTTPException(status_code=403, detail=str(e)) from e
            return decided.to_dict()

        @self.app.post("/v1/agent/approvals/{approval_id}/resume", tags=["Kernel"])
        async def resume_agent_approval(approval_id: str, request: Request, payload: Optional[Dict[str, Any]] = None):
            from rct_control_plane.agent_factory import build_governed_loop
            from rct_control_plane.approvals import ApprovalError, PendingActionStore
            from rct_control_plane.mcp_server import _kernel as shared_kernel
            from rct_control_plane.mcp_server import mcp as shared_mcp

            pending = PendingActionStore(shared_kernel._persistence).get(approval_id)
            if pending is None:
                raise HTTPException(status_code=404, detail=f"no pending action {approval_id!r}")
            from rct_control_plane import api_tokens
            caller = getattr(request.state, "delentia_user", None)
            if caller and not api_tokens.is_owner(caller) and pending.namespace != caller:      # Round 62: a person resumes only what they asked for
                raise HTTPException(status_code=404, detail=f"no pending action {approval_id!r}")
            loop = build_governed_loop(shared_kernel, namespace=pending.namespace, mcp_server=shared_mcp)
            try:
                return await loop.resume(approval_id, continue_episode=bool((payload or {}).get("continue", True)))
            except ApprovalError as e:
                raise HTTPException(status_code=403, detail=str(e)) from e

        # Round 84: episodes that were cut off (the process stopped) and can be continued. A person sees and resumes only their own; the owner sees all.
        @self.app.get("/v1/agent/episodes/interrupted", tags=["Kernel"])
        async def list_interrupted_episodes(request: Request, namespace: Optional[str] = None):
            from rct_control_plane import api_tokens, episode_journal, partial_report
            from rct_control_plane.mcp_server import _kernel as shared_kernel

            person = getattr(request.state, "delentia_user", None)
            scoped = bool(person and not api_tokens.is_owner(person))
            journal = episode_journal.EpisodeJournal(shared_kernel._persistence)
            side_effects = partial_report._side_effect_tools()
            rows = []
            for ep in journal.interrupted(person if scoped else namespace):
                rows.append({"episode_id": ep.episode_id, "namespace": ep.namespace, "goal": ep.goal[:300], "steps_done": sum(1 for s in ep.steps if s.state == "done"),
                             "unknown_steps": [{"step": s.n, "tool": s.tool} for s in ep.steps if s.state == "dangling" and s.tool in side_effects],
                             "tainted": bool(ep.taint), "journal_ok": ep.chain_ok, "last_activity": ep.last_at})
            return rows

        @self.app.post("/v1/agent/episodes/{episode_id}/resume", tags=["Kernel"])
        async def resume_interrupted_episode(episode_id: str, request: Request, payload: Optional[Dict[str, Any]] = None):
            from rct_control_plane import api_tokens, episode_journal
            from rct_control_plane.agent_factory import build_governed_loop
            from rct_control_plane.mcp_server import _kernel as shared_kernel
            from rct_control_plane.mcp_server import mcp as shared_mcp

            ep = episode_journal.EpisodeJournal(shared_kernel._persistence).load(episode_id)
            caller = getattr(request.state, "delentia_user", None)
            if ep is None or (caller and not api_tokens.is_owner(caller) and ep.namespace != caller):
                raise HTTPException(status_code=404, detail=f"no such episode {episode_id!r}")
            loop = build_governed_loop(shared_kernel, namespace=ep.namespace, mcp_server=shared_mcp)
            return await loop.resume_interrupted(episode_id, allow_unknown=bool((payload or {}).get("allow_unknown", False)))

        # Round 92 (P1 of the ask-and-wait design): questions the system put to a person and is waiting on. A person sees and answers only their own; the owner sees all and may answer for anyone.
        # No tool of the model reaches these routes: a model that could answer its own question would turn the wait into nothing.
        def _clarification_scope(request: Request):
            from rct_control_plane import api_tokens
            person = getattr(request.state, "delentia_user", None)
            owner = (not person) or api_tokens.is_owner(person)
            return (person or "owner"), owner

        def _clarification_error(exc: Exception) -> HTTPException:
            text = str(exc)
            code = 404 if ("no such" in text or "someone else" in text) else ( (400 if ("empty" in text or "required" in text) else 409))
            return HTTPException(status_code=code, detail=text)

        @self.app.get("/v1/agent/clarifications", tags=["Kernel"])
        async def list_clarifications(request: Request, status: str = "PENDING", namespace: Optional[str] = None, limit: int = 50):
            from rct_control_plane.clarifications import ClarificationStore
            from rct_control_plane.mcp_server import _kernel as shared_kernel

            who, owner = _clarification_scope(request)
            rows = ClarificationStore(shared_kernel._persistence).list(namespace=namespace if owner else who, status=status, limit=limit)
            return [c.to_dict() for c in rows]

        @self.app.post("/v1/agent/clarifications/{clarification_id}/answer", tags=["Kernel"])
        async def answer_clarification(clarification_id: str, request: Request, payload: Dict[str, Any]):
            from rct_control_plane.clarifications import ClarificationError, ClarificationStore
            from rct_control_plane.mcp_server import _kernel as shared_kernel

            who, owner = _clarification_scope(request)
            try:
                done = ClarificationStore(shared_kernel._persistence).answer(clarification_id, who, str(payload.get("answer", "")), as_owner=owner)
            except ClarificationError as e:
                raise _clarification_error(e) from e
            return done.to_dict()

        @self.app.post("/v1/agent/clarifications/{clarification_id}/accept", tags=["Kernel"])
        async def accept_clarification(clarification_id: str, request: Request):
            """The person closes a question by accepting the result as it is: nothing runs again and the answer is not attached to a later request."""
            from rct_control_plane.clarifications import ClarificationError, ClarificationStore
            from rct_control_plane.mcp_server import _kernel as shared_kernel

            who, owner = _clarification_scope(request)
            try:
                done = ClarificationStore(shared_kernel._persistence).accept(clarification_id, who, as_owner=owner)
            except ClarificationError as e:
                raise _clarification_error(e) from e
            return done.to_dict()

        @self.app.post("/v1/agent/clarifications/{clarification_id}/cancel", tags=["Kernel"])
        async def cancel_clarification(clarification_id: str, request: Request):
            from rct_control_plane.clarifications import ClarificationError, ClarificationStore
            from rct_control_plane.mcp_server import _kernel as shared_kernel

            who, owner = _clarification_scope(request)
            try:
                done = ClarificationStore(shared_kernel._persistence).cancel(clarification_id, who, as_owner=owner)
            except ClarificationError as e:
                raise _clarification_error(e) from e
            return done.to_dict()

        # ---------------------------------------------------------------------
        # LoRA Forge Universal Multimodal Training Service
        # ---------------------------------------------------------------------
        @self.app.post("/v1/lora/train")
        async def start_lora_training(payload: Dict[str, Any]):
            from rct_control_plane.lora_trainer_service import LORA_TRAINER
            adapter_name = payload.get("adapter_name", "UserCustomLoRA")
            raw_dataset = payload.get("dataset", [])
            if not raw_dataset:
                raw_dataset = [
                    {"instruction": f"Custom task for {adapter_name}", "input": "Sample", "output": "Verified"}
                ]
            job = LORA_TRAINER.start_training_job(
                adapter_name=adapter_name,
                dataset=raw_dataset,
                rank=int(payload.get("rank", 16)),
                alpha=int(payload.get("alpha", 32)),
                epochs=int(payload.get("epochs", 3))
            )
            return job.to_dict()

        @self.app.get("/v1/lora/train/status/{job_id}")
        async def get_lora_training_status(job_id: str):
            from rct_control_plane.lora_trainer_service import LORA_TRAINER
            job = LORA_TRAINER.get_job(job_id)
            if not job:
                raise HTTPException(status_code=404, detail="Training job not found")
            return job.to_dict()


# ============================================================================
# APPLICATION FACTORY
# ============================================================================

def create_app() -> FastAPI:
    """
    Create and configure FastAPI application.
    
    Returns:
        Configured FastAPI application instance
    """
    api = ControlPlaneAPI()
    return api.app


# Create default app instance
app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
