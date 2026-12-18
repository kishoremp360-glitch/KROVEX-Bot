"""Asynchronous web server engine, routes, middleware, and lifecycle manager for KROVEX."""
from __future__ import annotations

import asyncio
import base64
import functools
import hashlib
import json
import os
import secrets
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional

from aiohttp import web
from cryptography.fernet import Fernet, InvalidToken

from bot.dashboard.oauth import (
    DiscordOAuth2Client,
    generate_pkce_pair,
    has_manage_guild_permission,
)
from bot.dashboard.session import OAuthStateData, Session, SessionManager
from bot.utils.logger import get_logger

if TYPE_CHECKING:
    from bot.core.bot import DeathBot

logger = get_logger("death_bot.dashboard.server")
SESSION_COOKIE_NAME = "krovex_session"
OAUTH_STATE_COOKIE_NAME = "krovex_oauth_state"

# App and Request Keys for clean typed storage without warnings
DASHBOARD_SERVER_KEY = web.AppKey("dashboard_server", Any)
SESSION_KEY = web.RequestKey("session", Optional[Session])
USER_ID_KEY = web.RequestKey("user_id", Optional[int])


# =============================================================================
# MIDDLEWARE & DECORATORS
# =============================================================================

ALLOWED_ORIGINS = {
    "https://krovex.bot",
    "https://krovex.vercel.app",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
}

# The dashboard AutoMod endpoint keeps the V2 response shape for compatibility,
# but must read/write the same legacy settings table the live enforcer uses.
AUTOMOD_DASHBOARD_TOGGLE_COLUMNS = {
    "anti_spam": ("repeat_enabled", "flood_enabled"),
    "anti_links": ("links_blocked",),
    "anti_invites": ("invites_blocked",),
    "anti_mentions": ("mentions_enabled",),
    "bad_words": ("bad_words_enabled",),
    "anti_caps": ("caps_enabled",),
}
AUTOMOD_DASHBOARD_THRESHOLDS = {
    "anti_spam": ("repeat_threshold", 2, 30),
    "anti_mentions": ("mention_limit", 1, 20),
    "anti_caps": ("caps_percentage", 50, 100),
}
AUTOMOD_DASHBOARD_ACTIONS = {
    "anti_spam": "timeout",
    "anti_links": "warn",
    "anti_invites": "warn",
    "anti_mentions": "timeout",
    "bad_words": "warn",
    "anti_caps": "warn",
}


class SimpleRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = {}

    def allow(self, key: str, limit: int, window_seconds: int) -> bool:
        now = time.time()
        window_start = now - window_seconds
        hits = [t for t in self._hits.get(key, []) if t >= window_start]
        if len(hits) >= limit:
            self._hits[key] = hits
            return False
        hits.append(now)
        self._hits[key] = hits
        return True


@web.middleware
async def cors_middleware(request: web.Request, handler: Callable) -> web.StreamResponse:
    """Handle Cross-Origin Resource Sharing (CORS) and preflight requests for Vercel."""
    origin = request.headers.get("Origin", "")
    frontend_url = os.getenv("DASHBOARD_FRONTEND_URL", "").strip().rstrip("/")
    is_allowed = (
        origin in ALLOWED_ORIGINS
        or origin.endswith(".vercel.app")
        or origin.endswith(".onrender.com")
        or origin.endswith("krovex.bot")
        or (bool(frontend_url) and origin == frontend_url)
    )

    if request.method == "OPTIONS":
        resp = web.Response(status=204)
        if is_allowed and origin:
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Access-Control-Allow-Credentials"] = "true"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS, PUT, DELETE"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-CSRF-Token"
            resp.headers["Access-Control-Max-Age"] = "86400"
        return resp

    response = await handler(request)
    if is_allowed and origin:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS, PUT, DELETE"
        response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-CSRF-Token"
    return response


@web.middleware
async def session_middleware(request: web.Request, handler: Callable) -> web.StreamResponse:
    """Extract and validate server-side session from cookie or Bearer token."""
    server: DashboardServer = request.app[DASHBOARD_SERVER_KEY]
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if not session_id:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            session_id = auth_header[7:].strip() or None
    if not session_id:
        session_id = (request.headers.get("X-Session-Token") or "").strip() or None
    session = server.session_manager.get_session(session_id)
    request[SESSION_KEY] = session
    request[USER_ID_KEY] = session.user_id if session else None
    return await handler(request)


def require_auth(handler: Callable) -> Callable:
    """Ensure endpoint can only be accessed with a valid, unexpired session."""
    @functools.wraps(handler)
    async def wrapper(*args: Any, **kwargs: Any) -> web.StreamResponse:
        request: web.Request = args[-1]
        session: Optional[Session] = request.get(SESSION_KEY)
        if not session or session.is_expired:
            return web.json_response(
                {"error": "Unauthorized", "message": "Authentication required"},
                status=401,
            )
        return await handler(*args, **kwargs)
    return wrapper


def require_csrf(handler: Callable) -> Callable:
    """Protect state-changing authenticated endpoints against Cross-Site Request Forgery."""
    @functools.wraps(handler)
    async def wrapper(*args: Any, **kwargs: Any) -> web.StreamResponse:
        request: web.Request = args[-1]
        session: Optional[Session] = request.get(SESSION_KEY)
        if not session:
            return web.json_response({"error": "Unauthorized"}, status=401)

        candidate_token = request.headers.get("X-CSRF-Token")
        if not candidate_token:
            # Also check JSON body if present
            if request.can_read_body and request.content_type == "application/json":
                try:
                    body = await request.clone().json()
                    candidate_token = body.get("csrf_token")
                except Exception:
                    pass

        if not session.validate_csrf(candidate_token):
            return web.json_response(
                {"error": "Forbidden", "message": "Invalid or missing CSRF token"},
                status=403,
            )
        return await handler(*args, **kwargs)
    return wrapper


# =============================================================================
# DASHBOARD WEB SERVER
# =============================================================================

class DashboardServer:
    """Asynchronous web server engine powering KROVEX authentication and REST API."""

    def __init__(
        self,
        bot: "DeathBot",
        host: str = "0.0.0.0",
        port: int = 8080,
        session_manager: Optional[SessionManager] = None,
        oauth_client: Optional[DiscordOAuth2Client] = None,
    ) -> None:
        self.bot = bot
        self.host = host
        self.port = port
        self.session_manager = session_manager or SessionManager()
        self.oauth_client = oauth_client or DiscordOAuth2Client(
            client_id=bot.config.client_id,
            client_secret=bot.config.discord_client_secret,
            redirect_uri=bot.config.dashboard_redirect_uri,
            session=bot.session,
        )

        self.app = web.Application(middlewares=[cors_middleware, session_middleware])
        self.app[DASHBOARD_SERVER_KEY] = self
        self._runner: Optional[web.AppRunner] = None
        self._site: Optional[web.TCPSite] = None
        self._running: bool = False
        self._rate_limiter = SimpleRateLimiter()

        self._register_routes()

    @property
    def is_running(self) -> bool:
        """Return True if the web server site is actively running."""
        return self._running

    def _register_routes(self) -> None:
        """Register API and OAuth2 endpoints."""
        self.app.router.add_get("/", self.handle_root)
        self.app.router.add_get("/health", self.handle_health)
        self.app.router.add_get("/login", self.handle_login)
        self.app.router.add_get("/callback", self.handle_callback)
        self.app.router.add_post("/logout", self.handle_logout)
        self.app.router.add_get("/api/auth/me", self.handle_api_me)
        self.app.router.add_post("/api/auth/session/exchange", self.handle_session_exchange)
        self.app.router.add_get("/api/auth/guilds", self.handle_api_guilds)
        self.app.router.add_get("/api/guilds/{guild_id}/permissions", self.handle_guild_permissions)
        self.app.router.add_get("/api/guilds/{guild_id}/security", self.handle_guild_security)
        self.app.router.add_post("/api/guilds/{guild_id}/security/settings", self.handle_guild_security_update)
        self.app.router.add_post("/api/guilds/{guild_id}/security/incidents/{incident_id}/status", self.handle_incident_status_update)
        self.app.router.add_get("/api/guilds/{guild_id}/security/snapshots", self.handle_guild_snapshots)
        self.app.router.add_post("/api/guilds/{guild_id}/security/snapshots", self.handle_guild_snapshot_create)
        self.app.router.add_get("/api/guilds/{guild_id}/security/snapshots/export", self.handle_guild_snapshot_export)
        self.app.router.add_post("/api/guilds/{guild_id}/security/lockdown", self.handle_guild_lockdown)
        self.app.router.add_get("/api/guilds/{guild_id}/security/allowlist", self.handle_guild_allowlist)
        self.app.router.add_post("/api/guilds/{guild_id}/security/allowlist", self.handle_guild_allowlist_update)
        self.app.router.add_get("/api/guilds/{guild_id}/security/whitelist", self.handle_guild_whitelist)
        self.app.router.add_post("/api/guilds/{guild_id}/security/whitelist", self.handle_guild_whitelist_update)
        self.app.router.add_post("/api/guilds/{guild_id}/security/snapshots/restore", self.handle_guild_snapshot_restore)
        self.app.router.add_get("/api/guilds/{guild_id}/modules", self.handle_guild_modules)
        self.app.router.add_get("/api/guilds/{guild_id}/logs", self.handle_guild_logs)
        self.app.router.add_post("/api/guilds/{guild_id}/logs/settings", self.handle_guild_logs_settings_update)
        self.app.router.add_post("/api/guilds/{guild_id}/logs/outbox/retry", self.handle_guild_logs_retry)
        self.app.router.add_get("/api/owner/status", self.handle_owner_status)
        self.app.router.add_post("/api/owner/presence", self.handle_owner_presence)
        self.app.router.add_post("/api/owner/presence/rotator", self.handle_owner_presence_rotator)
        self.app.router.add_get("/api/owner/audit", self.handle_owner_audit)
        self.app.router.add_get("/api/owner/audit/{audit_id}", self.handle_owner_audit_detail)
        self.app.router.add_get("/api/owner/guilds", self.handle_owner_guilds)
        self.app.router.add_post("/api/owner/guilds/{guild_id}/leave", self.handle_owner_guild_leave)
        self.app.router.add_get("/api/owner/health", self.handle_owner_health)
        self.app.router.add_get("/api/owner/runtime", self.handle_owner_runtime)
        self.app.router.add_post("/api/owner/runtime/reconnect", self.handle_owner_runtime_reconnect)
        self.app.router.add_post("/api/owner/runtime/maintenance", self.handle_owner_runtime_maintenance)
        self.app.router.add_get("/api/owner/backups", self.handle_owner_backups)
        self.app.router.add_get("/api/owner/recovery/health", self.handle_owner_recovery_health)
        self.app.router.add_get("/api/owner/recovery/backups", self.handle_owner_recovery_backups)
        self.app.router.add_post("/api/owner/recovery/verify", self.handle_owner_recovery_verify)
        self.app.router.add_post("/api/owner/recovery/drill", self.handle_owner_recovery_drill)
        self.app.router.add_post("/api/owner/recovery/preview", self.handle_owner_recovery_preview)
        self.app.router.add_post("/api/owner/recovery/restore", self.handle_owner_recovery_restore)
        self.app.router.add_get("/api/owner/governance/audit", self.handle_owner_governance_audit)
        self.app.router.add_post("/api/owner/governance/staff", self.handle_owner_governance_staff)
        self.app.router.add_post("/api/owner/governance/approvals/{request_id}/decide", self.handle_owner_governance_approval_decide)
        self.app.router.add_post("/api/owner/governance/sessions/revoke", self.handle_owner_governance_session_revoke)
        self.app.router.add_get("/api/owner/notifications", self.handle_owner_notifications_list)
        self.app.router.add_post("/api/owner/notifications/{notif_id}/read", self.handle_owner_notifications_read)
        self.app.router.add_post("/api/owner/notifications/preferences", self.handle_owner_notifications_preferences)
        self.app.router.add_get("/api/owner/config/registry", self.handle_owner_config_registry)
        self.app.router.add_post("/api/owner/config/set", self.handle_owner_config_set)
        self.app.router.add_post("/api/owner/config/rollback", self.handle_owner_config_rollback)
        self.app.router.add_get("/api/owner/extensions", self.handle_owner_extensions_list)
        self.app.router.add_post("/api/owner/extensions/{ext_id}/enable", self.handle_owner_extensions_enable)
        self.app.router.add_post("/api/owner/extensions/{ext_id}/disable", self.handle_owner_extensions_disable)
        self.app.router.add_get("/api/search", self.handle_global_search)
        self.app.router.add_get("/api/owner/search/analytics", self.handle_owner_search_analytics)
        self.app.router.add_get("/api/profile/me", self.handle_profile_me_get)
        self.app.router.add_post("/api/profile/me", self.handle_profile_me_update)
        self.app.router.add_get("/api/profile/me/export", self.handle_profile_me_export)
        self.app.router.add_get("/api/profile/{user_id}", self.handle_profile_view)
        self.app.router.add_get("/api/guilds/{guild_id}/events", self.handle_guild_events_list)
        self.app.router.add_post("/api/guilds/{guild_id}/events", self.handle_guild_events_create)
        self.app.router.add_get("/api/guilds/{guild_id}/trust/queue", self.handle_guild_trust_queue)
        self.app.router.add_post("/api/guilds/{guild_id}/trust/review", self.handle_guild_trust_review)
        self.app.router.add_get("/api/kb/articles", self.handle_kb_articles_list)
        self.app.router.add_post("/api/owner/kb/articles", self.handle_owner_kb_articles_create)
        self.app.router.add_get("/api/owner/performance/overview", self.handle_owner_performance_overview)
        self.app.router.add_get("/api/owner/performance/recommendations", self.handle_owner_performance_recommendations)
        self.app.router.add_post("/api/guilds/{guild_id}/voice/channel", self.handle_guild_voice_channel_control)
        self.app.router.add_post("/api/guilds/{guild_id}/voice/staff", self.handle_guild_voice_staff_assign)
        self.app.router.add_get("/api/owner/arcade/overview", self.handle_owner_arcade_overview)
        self.app.router.add_get("/api/guilds/{guild_id}/automod", self.handle_guild_automod_v2_get)
        self.app.router.add_post("/api/guilds/{guild_id}/automod", self.handle_guild_automod_v2_post)
        self.app.router.add_get("/api/owner/music", self.handle_owner_music)
        self.app.router.add_get("/api/owner/soul", self.handle_owner_soul)
        self.app.router.add_post("/api/owner/soul", self.handle_owner_soul_update)
        self.app.router.add_post("/api/owner/cogs/{name}/reload", self.handle_owner_cog_reload)
        self.app.router.add_get("/api/owner/staff/overview", self.handle_owner_staff_overview)
        self.app.router.add_post("/api/owner/staff/invite", self.handle_owner_staff_invite)
        self.app.router.add_post("/api/owner/staff/invitations/{invite_id}/{action}", self.handle_owner_staff_invitation_action)
        self.app.router.add_post("/api/owner/staff/members/{discord_id}/role", self.handle_owner_staff_member_role)
        self.app.router.add_post("/api/owner/staff/members/{discord_id}/status", self.handle_owner_staff_member_status)
        self.app.router.add_delete("/api/owner/staff/members/{discord_id}", self.handle_owner_staff_member_remove)
        self.app.router.add_post("/api/owner/console", self.handle_owner_console)
        self.app.router.add_get("/api/owner/commands/registry", self.handle_owner_commands_registry)
        self.app.router.add_post("/api/owner/commands/{name}/toggle", self.handle_owner_command_toggle)
        self.app.router.add_post("/api/owner/commands/{name}/rename", self.handle_owner_command_rename)
        self.app.router.add_post("/api/owner/commands/{name}/aliases", self.handle_owner_command_aliases)
        self.app.router.add_post("/api/owner/emergency/lockdown", self.handle_owner_emergency_lockdown)
        self.app.router.add_get("/api/owner/repo-intel/scan", self.handle_owner_repo_intel_scan)
        self.app.router.add_post("/api/owner/repo-intel/decisions", self.handle_owner_repo_intel_decision)
        self.app.router.add_get("/api/owner/ai/router", self.handle_owner_ai_router)
        self.app.router.add_post("/api/owner/ai/router/models/{model_id}/toggle", self.handle_owner_ai_router_toggle)
        self.app.router.add_get("/api/owner/analytics/overview", self.handle_owner_analytics_overview)
        self.app.router.add_get("/api/owner/analytics/export", self.handle_owner_analytics_export)
        self.app.router.add_get("/api/owner/integrations/keys", self.handle_owner_api_keys_list)
        self.app.router.add_post("/api/owner/integrations/keys", self.handle_owner_api_keys_create)
        self.app.router.add_delete("/api/owner/integrations/keys/{key_id}", self.handle_owner_api_keys_revoke)
        self.app.router.add_get("/api/v1/server/{guild_id}/info", self.handle_v1_server_info)
        self.app.router.add_get("/api/owner/licensing/overview", self.handle_owner_licensing_overview)
        self.app.router.add_post("/api/owner/licensing/grant", self.handle_owner_licensing_grant)
        self.app.router.add_post("/api/owner/licensing/licenses", self.handle_owner_licensing_create_license)
        self.app.router.add_get("/api/guilds/{guild_id}/workflows", self.handle_guild_workflows_list)
        self.app.router.add_post("/api/guilds/{guild_id}/workflows", self.handle_guild_workflows_save)
        self.app.router.add_get("/api/owner/commands", self.handle_owner_commands)
        self.app.router.add_post("/api/owner/backup", self.handle_owner_backup)
        self.app.router.add_post("/api/owner/restart", self.handle_owner_restart)
        self.app.router.add_get("/api/guilds/{guild_id}/workflows", self.handle_guild_workflows)
        self.app.router.add_post("/api/guilds/{guild_id}/workflows/{workflow_id}/toggle", self.handle_guild_workflow_toggle)
        self.app.router.add_get("/api/guilds/{guild_id}/modcases", self.handle_guild_modcases)
        self.app.router.add_get("/api/guilds/{guild_id}/soul", self.handle_guild_soul)
        self.app.router.add_get("/api/owner/platform/overview", self.handle_owner_platform_overview)
        self.app.router.add_post("/api/owner/platform/modules/{module_name}/toggle", self.handle_owner_module_toggle)
        self.app.router.add_get("/dashboard", self.handle_dashboard_redirect)
        self.app.router.add_get("/dashboard/security", self.handle_security_dashboard_page)

    # =========================================================================
    # ROUTE HANDLERS
    # =========================================================================

    async def handle_root(self, request: web.Request) -> web.StreamResponse:
        """Redirect root API traffic to external frontend website, guarding against self-redirect loops."""
        frontend_url = os.getenv("DASHBOARD_FRONTEND_URL", "").strip().rstrip("/")
        req_host = (request.host or "").lower()
        if frontend_url and req_host and req_host not in frontend_url.lower():
            raise web.HTTPFound(location=frontend_url)
        return web.json_response({"service": "KROVEX API", "status": "ok", "security_ui": "/dashboard/security"})

    @staticmethod
    def _resolve_frontend_url(request: web.Request) -> str:
        """Resolve external frontend URL, guarding against self-redirect loops."""
        frontend_url = os.getenv("DASHBOARD_FRONTEND_URL", "").strip().rstrip("/")
        if not frontend_url:
            return ""
        req_host = (request.host or "").lower()
        if req_host and req_host in frontend_url.lower():
            return "https://krovex-web.onrender.com"
        return frontend_url

    @classmethod
    def _build_frontend_redirect(cls, request: web.Request, path: str) -> str:
        """Prefix relative redirect paths with the resolved external frontend URL."""
        clean_path = path if path.startswith("/") and not path.startswith("//") else "/dashboard"
        return f"{cls._resolve_frontend_url(request)}{clean_path}"

    async def handle_dashboard_redirect(self, request: web.Request) -> web.Response:
        """Redirect /dashboard requests on the API host to the frontend dashboard."""
        raise web.HTTPFound(location=self._build_frontend_redirect(request, "/dashboard"))

    async def handle_health(self, request: web.Request) -> web.Response:
        """Minimal public health check endpoint."""
        return web.json_response({"status": "ok"})

    def _client_ip(self, request: web.Request) -> str:
        fwd = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
        return fwd or (request.remote or "unknown")

    def _rate_limit_or_429(self, request: web.Request, bucket: str, limit: int, window: int) -> Optional[web.Response]:
        key = f"{bucket}:{self._client_ip(request)}"
        if self._rate_limiter.allow(key, limit, window):
            return None
        logger.warning("Rate limit hit (bucket=%s, ip=%s)", bucket, self._client_ip(request))
        return web.json_response({"error": "RateLimited", "message": "Too many requests. Please wait and try again."}, status=429)

    async def handle_login(self, request: web.Request) -> web.Response:
        """Initiate OAuth2 handshake with encrypted state that survives instance changes."""
        limited = self._rate_limit_or_429(request, "oauth_login", 20, 60)
        if limited is not None:
            return limited
        code_verifier, code_challenge = generate_pkce_pair()
        redirect_after = request.query.get("redirect", "/dashboard")
        if not redirect_after.startswith("/") or redirect_after.startswith("//"):
            redirect_after = "/dashboard"
        state = secrets.token_urlsafe(32)

        try:
            auth_url = self.oauth_client.get_authorization_url(
                state=state, code_challenge=code_challenge
            )
            logger.info("Dashboard login initiated (redirect_after=%s)", redirect_after)
            response = web.HTTPFound(location=auth_url)
            self._set_oauth_state_cookie(
                response,
                self._encode_oauth_state(state, code_verifier, redirect_after),
            )
            raise response
        except web.HTTPException:
            raise
        except Exception as err:
            logger.error("Failed to generate authorization URL: %s", err)
            return web.json_response(
                {"error": "ConfigurationError", "message": "OAuth2 configuration is incomplete"},
                status=500,
            )

    async def handle_callback(self, request: web.Request) -> web.Response:
        """Process Discord authorization callback, validate state, and establish session."""
        limited = self._rate_limit_or_429(request, "oauth_callback", 30, 60)
        if limited is not None:
            return limited
        # 1. Check for Discord error response (e.g. user cancelled)
        error = request.query.get("error")
        if error:
            error_desc = request.query.get("error_description", "Authorization cancelled")
            logger.warning("OAuth2 callback received error: %s (%s)", error, error_desc)
            for guild in self.bot.guilds:
                self.bot.dispatch(
                    "krovex_audit_event", guild, "dashboard_login",
                    "Dashboard Login Cancelled",
                    f"Discord OAuth callback returned an error ({str(error)[:80]}).",
                    None, None, 0xF59E0B,
                )
            response = web.HTTPFound(location=self._build_frontend_redirect(request, f"/?auth_error={error}"))
            self._clear_oauth_state_cookie(response)
            raise response

        code = request.query.get("code")
        state = request.query.get("state")
        if not code or not state:
            response = web.json_response(
                {"error": "BadRequest", "message": "Missing authorization code or state"},
                status=400,
            )
            self._clear_oauth_state_cookie(response)
            return response

        # 2. Validate state against the browser-bound cookie; clearing it makes the flow single-use.
        state_data = self._decode_oauth_state(request.cookies.get(OAUTH_STATE_COOKIE_NAME), state)
        if not state_data:
            logger.warning("OAuth callback rejected: invalid/expired/replayed state")
            response = web.json_response(
                {"error": "InvalidState", "message": "Invalid, expired, or replayed state token"},
                status=400,
            )
            self._clear_oauth_state_cookie(response)
            return response

        # 3. Exchange code for access token using stored PKCE code_verifier
        token_data = await self.oauth_client.exchange_code(
            code=code, code_verifier=state_data.code_verifier
        )
        if not token_data or "access_token" not in token_data:
            logger.error("OAuth token exchange failed (missing access_token in response)")
            for guild in self.bot.guilds:
                self.bot.dispatch(
                    "krovex_audit_event", guild, "api",
                    "Discord OAuth API Failure",
                    "The OAuth token exchange did not return an access token.",
                    None, None, 0xEF4444,
                )
            response = web.json_response(
                {
                    "error": "TokenExchangeFailed",
                    "message": (
                        "Discord rejected the OAuth token exchange. Check that DISCORD_CLIENT_ID and "
                        "DISCORD_CLIENT_SECRET belong to the same application, and that "
                        "DASHBOARD_REDIRECT_URI exactly matches the URL registered in Discord Developer Portal."
                    ),
                },
                status=400,
            )
            self._clear_oauth_state_cookie(response)
            return response

        access_token = token_data["access_token"]
        refresh_token = token_data.get("refresh_token")
        expires_in = float(token_data.get("expires_in", 604800.0))

        # 4. Fetch authenticated user profile
        user_data = await self.oauth_client.fetch_user_profile(access_token)
        if not user_data or "id" not in user_data:
            logger.error("OAuth profile fetch failed after token exchange")
            for guild in self.bot.guilds:
                self.bot.dispatch(
                    "krovex_audit_event", guild, "api",
                    "Discord OAuth API Failure",
                    "The authenticated Discord profile could not be retrieved.",
                    None, None, 0xEF4444,
                )
            response = web.json_response(
                {"error": "ProfileFetchFailed", "message": "Failed to retrieve Discord user profile"},
                status=502,
            )
            self._clear_oauth_state_cookie(response)
            return response

        # 5. Destroy any pre-existing session associated with the request cookie to prevent fixation
        existing_session_id = request.cookies.get(SESSION_COOKIE_NAME)
        if existing_session_id:
            self.session_manager.destroy_session(existing_session_id)

        # 6. Issue a new server-side session with fresh session ID and CSRF token
        session = self.session_manager.create_session(
            user_id=int(user_data["id"]),
            username=user_data.get("username", "Unknown"),
            discriminator=user_data.get("discriminator", "0"),
            avatar=user_data.get("avatar"),
            access_token=access_token,
            refresh_token=refresh_token,
            token_expires_in=expires_in,
        )
        logger.info("OAuth login success (user_id=%s, username=%s)", session.user_id, session.username)
        for guild in self.bot.guilds:
            self.bot.dispatch(
                "krovex_audit_event", guild, "dashboard_login",
                "Dashboard Login Successful",
                f"Discord user {session.user_id} authenticated successfully.",
                session.user_id, None, 0x22C55E,
            )

        redirect_target = self._build_frontend_redirect(request, state_data.redirect_after or "/dashboard")
        # Cross-site cookie fallback: issue a one-time handoff code (preferred) and also include
        # legacy #session= for backward compatibility with already-deployed frontends.
        handoff = self.session_manager.create_handoff_code(session.session_id)
        sep = "#" if "#" not in redirect_target else "&"
        redirect_target = f"{redirect_target}{sep}handoff={handoff.code}&session={session.session_id}"
        response = web.HTTPFound(location=redirect_target)
        self._clear_oauth_state_cookie(response)
        self._set_session_cookie(response, session.session_id)
        raise response

    @require_auth
    @require_csrf
    async def handle_logout(self, request: web.Request) -> web.Response:
        """Invalidate server-side session and clear client session cookie via authenticated POST."""
        session: Optional[Session] = request.get(SESSION_KEY)
        session_id = session.session_id if session else request.cookies.get(SESSION_COOKIE_NAME)
        if session_id:
            destroyed = self.session_manager.destroy_session(session_id)
            logger.info("Dashboard logout (user_id=%s, session_destroyed=%s)", getattr(session, "user_id", None), bool(destroyed))
        self._audit_log(request, "logout", "success", "session", str(session.user_id) if session else None)

        response = web.json_response({"success": True, "message": "Logged out successfully"})
        self._clear_session_cookie(response)
        return response

    async def handle_session_exchange(self, request: web.Request) -> web.Response:
        """Exchange a short-lived one-time handoff code for a session token (cross-site cookie fallback)."""
        limited = self._rate_limit_or_429(request, "session_exchange", 20, 60)
        if limited is not None:
            return limited
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            return web.json_response({"error": "BadRequest", "message": "Invalid JSON body"}, status=400)
        code = body.get("code")
        if not code or not isinstance(code, str) or len(code) > 256:
            return web.json_response({"error": "BadRequest", "message": "Missing or invalid exchange code"}, status=400)
        handoff = self.session_manager.consume_handoff_code(code)
        if not handoff:
            logger.warning("Session handoff exchange failed: invalid/expired/used code")
            return web.json_response({"error": "InvalidCode", "message": "Exchange code is invalid, expired, or already used"}, status=401)
        sess = self.session_manager.get_session(handoff.session_id)
        if not sess:
            logger.warning("Session handoff exchange failed: session missing/expired (handoff consumed)")
            return web.json_response({"error": "InvalidSession", "message": "Session no longer valid"}, status=401)
        logger.info("Session handoff exchange success (user_id=%s)", sess.user_id)
        self._audit_log(request, "session_handoff", "success", "session", str(sess.user_id))
        response = web.json_response({"session_token": sess.session_id, "expires_in": max(0, int(sess.max_age_seconds - (time.time() - sess.created_at)))})
        # Also set cookie (helps when cookies work but redirect fragment fallback was used).
        self._set_session_cookie(response, sess.session_id)
        return response

    @require_auth
    async def handle_api_me(self, request: web.Request) -> web.Response:
        """Return authenticated user profile and CSRF token (never exposes OAuth tokens)."""
        session: Session = request[SESSION_KEY]  # type: ignore
        return web.json_response(
            {
                "user": {
                    "id": str(session.user_id),
                    "username": session.username,
                    "discriminator": session.discriminator,
                    "avatar": session.avatar,
                    "csrf_token": session.csrf_token,
                }
            }
        )

    @require_auth
    async def handle_api_guilds(self, request: web.Request) -> web.Response:
        """Fetch user's Discord guilds and annotate with bot presence and management rights."""
        session: Session = request[SESSION_KEY]  # type: ignore
        guilds = await self.oauth_client.fetch_user_guilds(session.access_token)
        if guilds is None:
            return web.json_response(
                {"error": "DiscordAPIError", "message": "Failed to fetch guilds from Discord"},
                status=502,
            )

        is_bot_owner = self._is_bot_owner(int(session.user_id))
        annotated_guilds: List[Dict[str, Any]] = []
        for g in guilds:
            g_id = int(g["id"])
            can_manage = has_manage_guild_permission(g)
            bot_present = (
                self.bot.get_guild(g_id) is not None if hasattr(self.bot, "get_guild") else False
            )
            annotated_guilds.append(
                {
                    "id": str(g_id),
                    "name": g.get("name"),
                    "icon": g.get("icon"),
                    "owner": g.get("owner", False),
                    "can_manage": can_manage,
                    "has_bot": bot_present,
                    "bot_owner_access": bool(is_bot_owner and bot_present),
                }
            )

        owner_count = sum(1 for g in annotated_guilds if g.get("owner"))
        logger.info("Dashboard guilds listed (user_id=%s, total=%d, owner=%d, bot_owner=%s)", session.user_id, len(annotated_guilds), owner_count, is_bot_owner)
        return web.json_response({"guilds": annotated_guilds, "bot_owner": is_bot_owner})

    @require_auth
    async def handle_guild_permissions(self, request: web.Request) -> web.Response:
        """Validate whether current session user has Manage Server rights on a specific guild."""
        session: Session = request[SESSION_KEY]  # type: ignore
        guild_id_str = request.match_info.get("guild_id")
        try:
            guild_id = int(guild_id_str)  # type: ignore
        except (ValueError, TypeError):
            return web.json_response(
                {"error": "BadRequest", "message": "Invalid guild ID"}, status=400
            )

        guilds = await self.oauth_client.fetch_user_guilds(session.access_token)
        if guilds is None:
            return web.json_response(
                {"error": "DiscordAPIError", "message": "Unable to verify permissions with Discord"},
                status=502,
            )

        matched_guild = next((g for g in guilds if int(g["id"]) == guild_id), None)
        if not matched_guild or not has_manage_guild_permission(matched_guild):
            return web.json_response(
                {
                    "error": "Forbidden",
                    "message": "You lack Administrator or Manage Server permissions for this guild",
                },
                status=403,
            )

        bot_present = (
            self.bot.get_guild(guild_id) is not None if hasattr(self.bot, "get_guild") else False
        )
        return web.json_response(
            {
                "guild_id": str(guild_id),
                "can_manage": True,
                "has_bot": bot_present,
            }
        )

    def _is_bot_owner(self, user_id: int) -> bool:
        owner_ids = set(getattr(getattr(self.bot, "config", None), "owner_ids", []) or [])
        for raw in (os.getenv("BOT_OWNER_ID", ""), os.getenv("OWNER_IDS", "")):
            for item in str(raw).replace(";", ",").split(","):
                cleaned = item.strip()
                if cleaned.isdigit():
                    owner_ids.add(int(cleaned))
        return int(user_id) in owner_ids

    async def _authorize_bot_owner_request(self, request: web.Request) -> Optional[web.Response]:
        session: Session = request[SESSION_KEY]  # type: ignore
        if not session or not self._is_bot_owner(int(session.user_id)):
            return web.json_response(
                {"error": "Forbidden", "message": "Bot owner access required."},
                status=403,
            )
        return None

    def _audit_log(
        self,
        request: web.Request,
        action: str,
        outcome: str,
        target_type: Optional[str] = None,
        target_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Log an owner dashboard audit entry (fire-and-forget)."""
        audit_repo = getattr(self.bot, "owner_dashboard_audit_repo", None)
        if not audit_repo:
            return
        try:
            session = request.get(SESSION_KEY)
            actor_id = session.user_id if session else request.get(USER_ID_KEY)
            if actor_id is None:
                return
            meta = metadata or {}
            if target_id is not None:
                meta["target_id"] = target_id
            if target_type is not None:
                meta["target_type"] = target_type
            # Fire-and-forget; failures should not block the main operation
            asyncio.create_task(
                audit_repo.log_action(
                    actor_discord_id=int(actor_id),
                    action=action,
                    outcome=outcome,
                    target_type=target_type,
                    target_id=str(target_id) if target_id is not None else None,
                    metadata=meta,
                )
            )
            # Only guild-scoped actions are mirrored into that guild's audit
            # channels. Never fan out global login/session metadata to all servers.
            guild_id_raw = request.match_info.get("guild_id")
            guild = self.bot.get_guild(int(guild_id_raw)) if guild_id_raw and hasattr(self.bot, "get_guild") else None
            if guild:
                lowered_action = action.lower()
                if "security" in lowered_action or "incident" in lowered_action or "lockdown" in lowered_action:
                    event_name, title, color = "dashboard_security", "Dashboard Security Action", 0xFB4565
                elif "setting" in lowered_action or "config" in lowered_action:
                    event_name, title, color = "dashboard_settings", "Dashboard Settings Changed", 0x8B5CF6
                else:
                    event_name, title, color = "dashboard_admin", "Dashboard Admin Action", 0x22D3EE
                summary = f"Action: {action}\nOutcome: {outcome}\nActor ID: {actor_id}\nTarget type: {target_type or 'None'}\nTarget ID: {target_id or 'None'}"
                self.bot.dispatch("krovex_audit_event", guild, event_name, title, summary, int(actor_id), None, color)
        except Exception:
            logger.exception("Dashboard audit mirror failed")

    async def _authorize_guild_request(self, request: web.Request) -> tuple[Optional[int], Optional[web.Response]]:
        """Validate session user is the verified Discord Server Owner (or configured bot owner) for match_info guild_id."""
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            guild_id = int(request.match_info.get("guild_id"))  # type: ignore
        except (ValueError, TypeError):
            return None, web.json_response({"error": "BadRequest", "message": "Invalid guild ID"}, status=400)
        guilds = await self.oauth_client.fetch_user_guilds(session.access_token)
        if guilds is None:
            return None, web.json_response({"error": "DiscordAPIError", "message": "Unable to verify permissions"}, status=502)
        matched = next((g for g in guilds if int(g["id"]) == guild_id), None)
        is_server_owner = bool(matched and matched.get("owner", False))
        is_bot_owner = self._is_bot_owner(int(session.user_id))
        if not is_server_owner and not is_bot_owner:
            logger.warning("Dashboard owner check denied (user_id=%s, guild_id=%s, matched=%s)", session.user_id, guild_id, bool(matched))
            return None, web.json_response(
                {
                    "error": "Forbidden",
                    "message": "Owner-Only Access Required: Only the verified Discord Server Owner (or configured bot owner) can access this dashboard.",
                },
                status=403,
            )
        if is_bot_owner and not is_server_owner:
            logger.info("Dashboard access granted via bot-owner exception (user_id=%s, guild_id=%s)", session.user_id, guild_id)
        # Check if bot is in the guild
        bot_in_guild = self.bot.get_guild(guild_id) is not None if hasattr(self.bot, "get_guild") else False
        if not bot_in_guild:
            invite_url = (
                f"https://discord.com/oauth2/authorize?client_id={self.oauth_client.client_id}"
                f"&permissions=1374690864374&scope=bot%20applications.commands&guild_id={guild_id}"
            )
            logger.info("Bot not in guild (guild_id=%s, user_id=%s)", guild_id, session.user_id)
            return None, web.json_response(
                {
                    "error": "BotNotInGuild",
                    "message": "KROVEX is not in this server. You need to add the bot to access the security dashboard.",
                    "invite_url": invite_url,
                    "guild_id": str(guild_id),
                    "instructions": [
                        "1. Click the invite link below or copy it to your browser",
                        "2. Select the server you want to add KROVEX to",
                        "3. Authorize the bot with the recommended permissions",
                        "4. Return here and refresh the page"
                    ]
                },
                status=400,
            )
        return guild_id, None

    @require_auth
    async def handle_guild_security(self, request: web.Request) -> web.Response:
        """Return guild-isolated security status, incidents, cases, and automod violations."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        from bot.dashboard.router import DashboardAPI
        api = DashboardAPI(self.bot)
        data = await api.get_security_dashboard_data(guild_id)
        return web.json_response(data)

    @require_auth
    @require_csrf
    async def handle_guild_security_update(self, request: web.Request) -> web.Response:
        """Update guild security toggles and response level safely."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        repo = getattr(self.bot, "security_repo", None)
        if not repo:
            return web.json_response({"error": "ServiceUnavailable"}, status=503)
        try:
            payload = await request.json()
        except Exception:
            return web.json_response({"error": "BadRequest", "message": "Invalid JSON body"}, status=400)
        allowed_bools = ("anti_nuke", "anti_raid", "anti_spam", "anti_phishing", "anti_bot", "anti_webhook", "auto_lockdown_enabled")
        updates: Dict[str, Any] = {}
        for key in allowed_bools:
            if key in payload:
                updates[key] = 1 if bool(payload[key]) else 0
        if "response_level" in payload:
            try:
                lvl = int(payload["response_level"])
                if 0 <= lvl <= 4:
                    updates["response_level"] = lvl
            except (ValueError, TypeError):
                return web.json_response({"error": "BadRequest", "message": "Invalid response_level"}, status=400)
        int_bounds = {
            "mass_ban_threshold": (1, 20),
            "mass_kick_threshold": (1, 20),
            "channel_del_threshold": (1, 20),
            "role_del_threshold": (1, 20),
            "time_window_seconds": (5, 120),
            "join_rate_max": (2, 50),
            "join_rate_seconds": (5, 60),
            "account_age_threshold_hours": (0, 720),
        }
        for key, (lo, hi) in int_bounds.items():
            if key in payload:
                try:
                    val = int(payload[key])
                    if lo <= val <= hi:
                        updates[key] = val
                except (ValueError, TypeError):
                    return web.json_response({"error": "BadRequest", "message": f"Invalid {key}"}, status=400)
        if updates:
            await repo.update_settings(guild_id, **updates)
            logger.info("Security settings updated (guild_id=%s, user_id=%s, keys=%s)", guild_id, request.get(USER_ID_KEY), ",".join(sorted(updates.keys())))
            self._audit_log(request, "security_settings_update", "success", "guild_security", str(guild_id), {"keys": list(updates.keys())})
        else:
            logger.info("Security settings update ignored (no valid keys) (guild_id=%s, user_id=%s)", guild_id, request.get(USER_ID_KEY))
        return web.json_response({"status": "updated", "guild_id": str(guild_id), "updates": updates})

    @require_auth
    async def handle_guild_logs(self, request: web.Request) -> web.Response:
        """Return guild-isolated recent audit logs, outbox counts, and delivery health."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        repo = getattr(self.bot, "logging_repo", None)
        if not repo:
            return web.json_response({"error": "ServiceUnavailable"}, status=503)

        event_type = (request.query.get("event_type") or "").strip() or None
        try:
            limit = max(1, min(int(request.query.get("limit", "25")), 100))
        except (ValueError, TypeError):
            limit = 25

        settings = await repo.get_settings(guild_id)
        recent_logs = await repo.get_recent_logs(guild_id, limit=limit, event_type=event_type)
        outbox_counts = await repo.get_log_delivery_counts(guild_id)
        delivery_health = (
            await repo.get_log_delivery_health(guild_id)
            if hasattr(repo, "get_log_delivery_health")
            else {}
        )
        dead_letters = (
            await repo.get_dead_letter_deliveries(guild_id, limit=25)
            if hasattr(repo, "get_dead_letter_deliveries")
            else []
        )
        return web.json_response({
            "guild_id": str(guild_id),
            "logging_enabled": bool(settings.get("logging_enabled", 1)),
            "silent_notifications": bool(settings.get("silent_notifications", 0)),
            "outbox_counts": {
                "pending": int(outbox_counts.get("pending", 0)),
                "sent": int(outbox_counts.get("sent", 0)),
                "dead": int(outbox_counts.get("dead", 0)),
            },
            "delivery_health": delivery_health,
            "dead_letters": dead_letters,
            "recent_logs": [dict(r) for r in recent_logs],
        })

    @require_auth
    @require_csrf
    async def handle_guild_logs_settings_update(self, request: web.Request) -> web.Response:
        """Toggle logging_enabled or silent_notifications for a guild."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        repo = getattr(self.bot, "logging_repo", None)
        if not repo:
            return web.json_response({"error": "ServiceUnavailable"}, status=503)
        try:
            payload = await request.json()
        except Exception:
            return web.json_response({"error": "BadRequest", "message": "Invalid JSON body"}, status=400)
        updates: Dict[str, Any] = {}
        if "logging_enabled" in payload:
            updates["logging_enabled"] = 1 if bool(payload["logging_enabled"]) else 0
        if "silent_notifications" in payload:
            updates["silent_notifications"] = 1 if bool(payload["silent_notifications"]) else 0
        if updates:
            await repo.update_settings(guild_id, **updates)
        self._audit_log(
            request,
            "logs_settings_update",
            "success",
            "guild_logs",
            str(guild_id),
            {"guild_id": guild_id, "updated_keys": list(updates.keys())},
        )
        return web.json_response({"status": "updated", "guild_id": str(guild_id), "updated": updates})

    @require_auth
    @require_csrf
    async def handle_guild_logs_retry(self, request: web.Request) -> web.Response:
        """Requeue dead-lettered log deliveries for a guild."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        repo = getattr(self.bot, "logging_repo", None)
        if not repo or not hasattr(repo, "requeue_dead_letter_deliveries"):
            return web.json_response({"error": "ServiceUnavailable"}, status=503)
        requeued = await repo.requeue_dead_letter_deliveries(guild_id)
        self._audit_log(
            request,
            "logs_outbox_retry",
            "success",
            "guild_logs",
            str(guild_id),
            {"guild_id": guild_id, "requeued": requeued},
        )
        return web.json_response({"status": "ok", "guild_id": str(guild_id), "requeued": requeued})

    @require_auth
    @require_csrf
    async def handle_incident_status_update(self, request: web.Request) -> web.Response:
        """Acknowledge or close a security incident for an owned guild."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        session: Session = request[SESSION_KEY]  # type: ignore
        repo = getattr(self.bot, "security_repo", None)
        if not repo:
            return web.json_response({"error": "ServiceUnavailable"}, status=503)
        try:
            inc_id = int(request.match_info.get("incident_id"))  # type: ignore
            payload = await request.json()
        except Exception:
            return web.json_response({"error": "BadRequest", "message": "Invalid incident ID or JSON"}, status=400)
        status_val = str(payload.get("status", "")).lower().strip()
        if status_val not in ("acknowledged", "closed", "open"):
            return web.json_response({"error": "BadRequest", "message": "Status must be open, acknowledged, or closed"}, status=400)
        note = payload.get("note")
        ok = await repo.update_incident_status(guild_id, inc_id, status_val, int(session.user_id), note=note)
        if not ok:
            logger.warning("Incident status update failed (not found) (guild_id=%s, incident_id=%s, user_id=%s)", guild_id, inc_id, session.user_id)
            return web.json_response({"error": "NotFound", "message": "Incident not found"}, status=404)
        logger.info("Incident status updated (guild_id=%s, incident_id=%s, status=%s, user_id=%s)", guild_id, inc_id, status_val, session.user_id)
        self._audit_log(request, "incident_status_update", "success", "incident", str(inc_id), {"guild_id": str(guild_id), "new_status": status_val})
        return web.json_response({"status": "updated", "incident_id": inc_id, "new_status": status_val})

    @require_auth
    async def handle_guild_snapshots(self, request: web.Request) -> web.Response:
        """Return guild structure snapshot history and live diff against the latest snapshot."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        db = getattr(self.bot, "db", None)
        if db is None:
            return web.json_response({"snapshots": [], "latest_diff": None})
        rows = await db.fetchall(
            "SELECT id, created_by, sha256, created_at, snapshot_json FROM guild_structure_snapshots WHERE guild_id = ? ORDER BY id DESC LIMIT 10",
            (guild_id,),
        ) or []
        snapshots = [
            {"id": r["id"], "created_by": r["created_by"], "sha256": r["sha256"], "created_at": r["created_at"]}
            for r in rows
        ]
        latest_diff = None
        guild = self.bot.get_guild(guild_id) if hasattr(self.bot, "get_guild") else None
        if rows and guild is not None:
            try:
                import json as _json
                from bot.services.security_service import diff_guild_structure
                latest_diff = diff_guild_structure(guild, _json.loads(rows[0]["snapshot_json"]))
            except Exception:
                latest_diff = None
        return web.json_response({"snapshots": snapshots, "latest_diff": latest_diff})

    @require_auth
    @require_csrf
    async def handle_guild_snapshot_create(self, request: web.Request) -> web.Response:
        """Capture a new SHA-256 guild structure snapshot for an owned guild."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        session: Session = request[SESSION_KEY]  # type: ignore
        db = getattr(self.bot, "db", None)
        guild = self.bot.get_guild(guild_id) if hasattr(self.bot, "get_guild") else None
        if db is None or guild is None:
            return web.json_response({"error": "ServiceUnavailable", "message": "Guild or DB unavailable"}, status=503)
        import json as _json
        from bot.services.security_service import capture_guild_structure_snapshot
        snap = capture_guild_structure_snapshot(guild)
        await db.execute(
            "INSERT INTO guild_structure_snapshots (guild_id, created_by, snapshot_json, sha256) VALUES (?, ?, ?, ?)",
            (guild_id, int(session.user_id), _json.dumps(snap), snap["sha256"]),
        )
        logger.info("Guild snapshot created (guild_id=%s, user_id=%s, roles=%d, channels=%d)", guild_id, session.user_id, len(snap["roles"]), len(snap["channels"]))
        return web.json_response({"status": "created", "sha256": snap["sha256"], "roles": len(snap["roles"]), "channels": len(snap["channels"])})

    @require_auth
    async def handle_guild_snapshot_export(self, request: web.Request) -> web.Response:
        """Export a guild structure snapshot as a downloadable JSON template."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        db = getattr(self.bot, "db", None) or getattr(self.bot, "db_manager", None)
        if db is None:
            return web.json_response({"error": "ServiceUnavailable"}, status=503)
        snap_id = request.query.get("snapshot_id")
        if snap_id and snap_id.isdigit():
            row = await db.fetchone(
                "SELECT id, sha256, created_at, snapshot_json FROM guild_structure_snapshots WHERE guild_id = ? AND id = ?",
                (guild_id, int(snap_id)),
            )
        else:
            row = await db.fetchone(
                "SELECT id, sha256, created_at, snapshot_json FROM guild_structure_snapshots WHERE guild_id = ? ORDER BY id DESC LIMIT 1",
                (guild_id,),
            )
        if not row:
            return web.json_response({"error": "NotFound", "message": "No snapshot found for this guild"}, status=404)
        import json as _json
        template_payload = {
            "format": "krovex-server-template-v1",
            "guild_id": str(guild_id),
            "snapshot_id": row["id"],
            "sha256": row["sha256"],
            "created_at": str(row["created_at"]),
            "structure": _json.loads(row["snapshot_json"]),
        }
        return web.Response(
            text=_json.dumps(template_payload, indent=2),
            content_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="krovex-template-{guild_id}.json"'},
        )

    @require_auth
    @require_csrf
    async def handle_guild_lockdown(self, request: web.Request) -> web.Response:
        """Engage or lift safe channel-overwrite-preserving lockdown for an owned guild."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        guild = self.bot.get_guild(guild_id) if hasattr(self.bot, "get_guild") else None
        if guild is None:
            return web.json_response({"error": "NotFound", "message": "Bot is not in this server"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        action = str(payload.get("action", "lock")).lower().strip()
        from bot.services.security_service import safe_lockdown_guild, safe_unlockdown_guild
        db = getattr(self.bot, "db", None)
        if action == "unlock":
            cnt, failed = await safe_unlockdown_guild(guild, db, reason="KROVEX Web Dashboard Owner Unlockdown")
        else:
            cnt, failed = await safe_lockdown_guild(guild, db, reason="KROVEX Web Dashboard Owner Lockdown")
        logger.warning("Guild lockdown action executed (guild_id=%s, user_id=%s, action=%s, channels_updated=%d, failed=%d)", guild_id, request.get(USER_ID_KEY), action, cnt, failed)
        self._audit_log(request, "guild_lockdown", "success", "guild_lockdown", str(guild_id), {"action": action, "channels_updated": cnt, "failed": failed})
        return web.json_response({"status": "ok", "action": action, "channels_updated": cnt, "failed": failed})

    @require_auth
    async def handle_guild_allowlist(self, request: web.Request) -> web.Response:
        """Return per-guild phishing domain allowlist."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        db = getattr(self.bot, "db", None)
        allowlist: List[str] = []
        if db is not None:
            row = await db.fetchone("SELECT phishing_allowlist FROM automod_settings WHERE guild_id = ?", (guild_id,))
            if row and row.get("phishing_allowlist"):
                import json as _json
                try:
                    allowlist = _json.loads(row["phishing_allowlist"]) or []
                except Exception:
                    allowlist = []
        return web.json_response({"allowlist": allowlist})

    @require_auth
    @require_csrf
    async def handle_guild_allowlist_update(self, request: web.Request) -> web.Response:
        """Add or remove a domain from a guild's phishing allowlist."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        db = getattr(self.bot, "db", None)
        if db is None:
            return web.json_response({"error": "ServiceUnavailable"}, status=503)
        try:
            payload = await request.json()
        except Exception:
            return web.json_response({"error": "BadRequest"}, status=400)
        action = str(payload.get("action", "")).lower().strip()
        domain = str(payload.get("domain", "")).lower().strip().lstrip("https://").lstrip("http://").split("/")[0]
        if action not in ("add", "remove") or not domain or "." not in domain:
            return web.json_response({"error": "BadRequest", "message": "Provide valid action and domain"}, status=400)
        import json as _json
        await db.execute("INSERT OR IGNORE INTO automod_settings (guild_id) VALUES (?)", (guild_id,))
        row = await db.fetchone("SELECT phishing_allowlist FROM automod_settings WHERE guild_id = ?", (guild_id,))
        try:
            allowlist = _json.loads((row or {}).get("phishing_allowlist") or "[]")
        except Exception:
            allowlist = []
        if action == "add" and domain not in allowlist:
            allowlist.append(domain)
        elif action == "remove" and domain in allowlist:
            allowlist.remove(domain)
        await db.execute(
            "UPDATE automod_settings SET phishing_allowlist = ? WHERE guild_id = ?",
            (_json.dumps(allowlist), guild_id),
        )
        am_svc = self.bot.get_cog("AutoModService") if hasattr(self.bot, "get_cog") else None
        if am_svc and hasattr(am_svc, "invalidate_guild_cache"):
            am_svc.invalidate_guild_cache(guild_id)
        logger.info("Phishing allowlist updated (guild_id=%s, user_id=%s, action=%s, domain=%s, count=%d)", guild_id, request.get(USER_ID_KEY), action, domain, len(allowlist))
        return web.json_response({"status": "updated", "allowlist": allowlist})

    @require_auth
    async def handle_guild_whitelist(self, request: web.Request) -> web.Response:
        """Return trusted users, whitelisted roles, log channel, and guild roles/channels."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        repo = getattr(self.bot, "security_repo", None)
        if not repo:
            return web.json_response({"error": "ServiceUnavailable"}, status=503)
        settings = await repo.get_settings(guild_id)
        guild = self.bot.get_guild(guild_id) if hasattr(self.bot, "get_guild") else None
        roles = (
            [{"id": str(r.id), "name": r.name} for r in getattr(guild, "roles", []) if not r.is_default()]
            if guild is not None
            else []
        )
        channels = (
            [{"id": str(c.id), "name": c.name} for c in getattr(guild, "text_channels", [])]
            if guild is not None
            else []
        )
        return web.json_response({
            "whitelist_users": [str(u) for u in (settings.get("whitelist_users") or [])],
            "whitelist_roles": [str(r) for r in (settings.get("whitelist_roles") or [])],
            "log_channel_id": str(settings["log_channel_id"]) if settings.get("log_channel_id") else "",
            "roles": roles,
            "channels": channels,
        })

    @require_auth
    @require_csrf
    async def handle_guild_whitelist_update(self, request: web.Request) -> web.Response:
        """Update trusted users, whitelisted roles, or security log channel for an owned guild."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        session: Session = request[SESSION_KEY]  # type: ignore
        repo = getattr(self.bot, "security_repo", None)
        if not repo:
            return web.json_response({"error": "ServiceUnavailable"}, status=503)
        try:
            payload = await request.json()
        except Exception:
            return web.json_response({"error": "BadRequest"}, status=400)
        settings = await repo.get_settings(guild_id)
        users = [int(u) for u in (settings.get("whitelist_users") or [])]
        roles = [int(r) for r in (settings.get("whitelist_roles") or [])]
        action = str(payload.get("action", "")).lower().strip()
        if action == "add_user":
            uid = int(payload["user_id"])
            if uid not in users:
                users.append(uid)
            await repo.add_trusted_user(guild_id, uid, int(session.user_id))
            await repo.update_settings(guild_id, whitelist_users=users)
        elif action == "remove_user":
            uid = int(payload["user_id"])
            users = [u for u in users if u != uid]
            await repo.remove_trusted_user(guild_id, uid)
            await repo.update_settings(guild_id, whitelist_users=users)
        elif action == "add_role":
            rid = int(payload["role_id"])
            if rid not in roles:
                roles.append(rid)
            await repo.update_settings(guild_id, whitelist_roles=roles)
        elif action == "remove_role":
            rid = int(payload["role_id"])
            roles = [r for r in roles if r != rid]
            await repo.update_settings(guild_id, whitelist_roles=roles)
        elif action == "set_log_channel":
            raw_cid = payload.get("channel_id")
            cid = int(raw_cid) if raw_cid else None
            await repo.update_settings(guild_id, log_channel_id=cid)
        else:
            return web.json_response({"error": "BadRequest", "message": "Unsupported action"}, status=400)
        logger.info("Whitelist/settings updated (guild_id=%s, user_id=%s, action=%s)", guild_id, session.user_id, action)
        return web.json_response({"status": "updated"})

    @require_auth
    @require_csrf
    async def handle_guild_snapshot_restore(self, request: web.Request) -> web.Response:
        """Owner-confirmed restoration of missing roles/channels from latest snapshot (strips dangerous perms)."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        db = getattr(self.bot, "db", None)
        guild = self.bot.get_guild(guild_id) if hasattr(self.bot, "get_guild") else None
        if db is None or guild is None:
            return web.json_response({"error": "ServiceUnavailable"}, status=503)
        row = await db.fetchone(
            "SELECT snapshot_json FROM guild_structure_snapshots WHERE guild_id = ? ORDER BY id DESC LIMIT 1",
            (guild_id,),
        )
        if not row:
            return web.json_response({"error": "NotFound", "message": "No snapshot found"}, status=404)
        import json as _json
        import discord as _discord
        snap = _json.loads(row["snapshot_json"])
        live_role_ids = {int(r.id) for r in getattr(guild, "roles", [])}
        live_ch_ids = {int(c.id) for c in getattr(guild, "channels", [])}
        restored_roles = 0
        restored_channels = 0
        for r in snap.get("roles", []):
            if int(r["id"]) not in live_role_ids:
                try:
                    perms = _discord.Permissions(int(r.get("permissions", 0)))
                    # Safety rule: never auto-restore dangerous permissions
                    perms.update(
                        administrator=False,
                        manage_guild=False,
                        manage_roles=False,
                        manage_channels=False,
                        ban_members=False,
                        kick_members=False,
                        manage_webhooks=False,
                    )
                    await guild.create_role(name=str(r["name"])[:100], permissions=perms, reason="KROVEX Snapshot Restore")
                    restored_roles += 1
                except Exception:
                    pass
        for c in snap.get("channels", []):
            if int(c["id"]) not in live_ch_ids and str(c.get("type", "text")) == "text":
                try:
                    await guild.create_text_channel(name=str(c["name"])[:100], reason="KROVEX Snapshot Restore")
                    restored_channels += 1
                except Exception:
                    pass
        logger.warning("Guild snapshot restore executed (guild_id=%s, user_id=%s, restored_roles=%d, restored_channels=%d)", guild_id, request.get(USER_ID_KEY), restored_roles, restored_channels)
        return web.json_response({
            "status": "restored",
            "restored_roles": restored_roles,
            "restored_channels": restored_channels,
        })

    @require_auth
    async def handle_guild_modules(self, request: web.Request) -> web.Response:
        """Return All-in-One module summaries (Tickets, Leveling, Economy, Shop, Minigames, Giveaways, Welcome, Reaction Roles, Starboard, Social, Music, OwnerVC, Logging)."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        from bot.dashboard.router import DashboardAPI
        api = DashboardAPI(self.bot)
        tickets = await api.get_ticket_dashboard_data(guild_id)
        leveling = await api.get_leveling_dashboard_data(guild_id)
        economy = await api.get_economy_dashboard_data(guild_id)
        shop = await api.get_shop_dashboard_data(guild_id)
        minigames = await api.get_minigames_dashboard_data(guild_id)
        giveaways = await api.get_giveaway_dashboard_data(guild_id)
        welcome = await api.get_welcome_dashboard_data(guild_id)
        reactionroles = await api.get_reactionroles_dashboard_data(guild_id)
        starboard = await api.get_starboard_dashboard_data(guild_id)
        social = await api.get_social_dashboard_data(guild_id)
        music = await api.get_music_dashboard_data(guild_id)
        ownervc = await api.get_ownervc_dashboard_data(guild_id)
        logging = await api.get_logging_dashboard_data(guild_id)
        return web.json_response({
            "tickets": tickets,
            "leveling": leveling,
            "economy": economy,
            "shop": shop,
            "minigames": minigames,
            "giveaways": giveaways,
            "welcome": welcome,
            "reactionroles": reactionroles,
            "starboard": starboard,
            "social": social,
            "music": music,
            "ownervc": ownervc,
            "logging": logging,
        })

    @require_auth
    async def handle_owner_status(self, request: web.Request) -> web.Response:
        """Return bot runtime status for the configured bot owner."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        bot = self.bot
        user = getattr(bot, "user", None)
        activity = None
        presence = getattr(bot, "activity", None)
        if presence is not None:
            activity = {
                "type": getattr(presence, "type", None).name.lower() if getattr(presence, "type", None) else None,
                "name": getattr(presence, "name", None),
                "state": getattr(presence, "state", None),
                "url": getattr(presence, "url", None),
            }
        status = "online"
        try:
            # discord.py stores status on guild.me or bot status; fallback to online.
            if getattr(bot, "guilds", None):
                me = bot.guilds[0].me  # type: ignore[attr-defined]
                status = str(getattr(me, "status", "online"))
        except Exception:
            status = "online"
        return web.json_response({
            "bot": {
                "id": str(user.id) if user else None,
                "username": getattr(user, "name", None),
                "discriminator": getattr(user, "discriminator", None),
                "avatar": str(user.display_avatar.url) if user and getattr(user, "display_avatar", None) else None,
                "ready": bool(getattr(bot, "is_ready", lambda: False)()),
                "latency_ms": round(float(getattr(bot, "latency", 0.0)) * 1000),
                "guild_count": len(getattr(bot, "guilds", []) or []),
                "uptime_seconds": int(getattr(bot, "uptime_seconds", 0)),
            },
            "presence": {
                "status": status,
                "activity": activity,
                "platform": getattr(bot, "presence_platform", "desktop"),
                "rotator": getattr(bot, "_presence_rotator", {"enabled": False, "interval_seconds": 30, "entries": []}),
                "desired": getattr(bot, "_presence_desired", None),
                "sync_status": getattr(bot, "_presence_sync_state", "synchronized" if getattr(bot, "is_ready", lambda: False)() else "pending"),
                "last_synced_at": getattr(bot, "_presence_last_synced_at", None),
                "last_error": getattr(bot, "_presence_last_error", None),
                "gateway_connected": bool(getattr(bot, "is_ready", lambda: False)()),
            },
        })

    @require_auth
    @require_csrf
    async def handle_owner_presence(self, request: web.Request) -> web.Response:
        """Update bot presence/activity (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            return web.json_response({"error": "BadRequest", "message": "Invalid JSON body"}, status=400)
        allowed_keys = {"status", "activity_type", "activity_name", "url", "platform"}
        unknown = set(payload.keys()) - allowed_keys
        if unknown:
            return web.json_response({"error": "BadRequest", "message": f"Unknown fields: {', '.join(sorted(unknown))}"}, status=400)
        status_name = str(payload.get("status", "online")).lower().strip()
        activity_type = str(payload.get("activity_type", "playing")).lower().strip()
        activity_name = str(payload.get("activity_name", "")).strip()
        activity_url = str(payload.get("url", "")).strip() or None
        platform_map = {
            "desktop": "Discord Client",
            "web": "Discord Web",
            "mobile": "Discord Android",
            "console": "Discord Embedded",
            "vr": "Discord VR",
        }
        prev_platform = getattr(self.bot, "presence_platform", "desktop")
        platform_name = str(payload.get("platform", prev_platform)).lower().strip()
        if platform_name not in platform_map:
            return web.json_response({"error": "BadRequest", "message": "Invalid platform (must be desktop, web, mobile, console, or vr)"}, status=400)
        if activity_url and not (activity_url.startswith("https://") or activity_url.startswith("http://")):
            return web.json_response({"error": "BadRequest", "message": "URL must start with http:// or https://"}, status=400)

        import discord
        status_map = {
            "online": discord.Status.online,
            "idle": discord.Status.idle,
            "dnd": discord.Status.dnd,
            "invisible": discord.Status.invisible,
        }
        if status_name not in status_map:
            return web.json_response({"error": "BadRequest", "message": "Invalid status"}, status=400)
        if len(activity_name) > 128:
            return web.json_response({"error": "BadRequest", "message": "Activity name too long (max 128)"}, status=400)

        activity = None
        if activity_name:
            if activity_type == "playing":
                activity = discord.Game(name=activity_name)
            elif activity_type == "listening":
                activity = discord.Activity(type=discord.ActivityType.listening, name=activity_name)
            elif activity_type == "watching":
                activity = discord.Activity(type=discord.ActivityType.watching, name=activity_name)
            elif activity_type == "competing":
                activity = discord.Activity(type=discord.ActivityType.competing, name=activity_name)
            elif activity_type == "streaming":
                activity = discord.Streaming(name=activity_name, url=activity_url or "https://twitch.tv/krovex")
            else:
                return web.json_response({"error": "BadRequest", "message": "Invalid activity type"}, status=400)

        from datetime import datetime, timezone
        desired_cfg = {
            "status": status_name,
            "activity_type": activity_type,
            "activity_name": activity_name,
            "url": activity_url,
            "platform": platform_name,
        }
        now_iso = datetime.now(timezone.utc).isoformat()
        self.bot._owner_presence_override = True  # type: ignore[attr-defined]
        self.bot._presence_desired = desired_cfg  # type: ignore[attr-defined]
        self.bot.presence_platform = platform_name  # type: ignore[attr-defined]
        self.bot._presence_browser = platform_map[platform_name]  # type: ignore[attr-defined]

        # Persist desired presence in SQLite so it survives restarts and reconnects
        db = getattr(self.bot, "db", None)
        if db is not None:
            try:
                await db.execute(
                    """
                    CREATE TABLE IF NOT EXISTS bot_presence_config (
                        id INTEGER PRIMARY KEY CHECK (id = 1),
                        status TEXT NOT NULL,
                        activity_type TEXT NOT NULL,
                        activity_name TEXT NOT NULL,
                        url TEXT,
                        platform TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                await db.execute(
                    """
                    INSERT INTO bot_presence_config (id, status, activity_type, activity_name, url, platform, updated_at)
                    VALUES (1, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        status = excluded.status,
                        activity_type = excluded.activity_type,
                        activity_name = excluded.activity_name,
                        url = excluded.url,
                        platform = excluded.platform,
                        updated_at = excluded.updated_at
                    """,
                    (status_name, activity_type, activity_name, activity_url, platform_name, now_iso),
                )
            except Exception as db_exc:
                logger.warning("Failed to persist bot presence config: %s", db_exc)

        import discord.gateway
        if not getattr(discord.gateway.DiscordWebSocket, "_krovex_platform_patched", False):
            _orig_send_as_json = discord.gateway.DiscordWebSocket.send_as_json
            _bot_ref = self.bot

            async def _krovex_send_as_json(ws_self, data):
                if isinstance(data, dict) and data.get("op") == ws_self.IDENTIFY:
                    d = data.get("d")
                    if isinstance(d, dict) and isinstance(d.get("properties"), dict):
                        browser = getattr(_bot_ref, "_presence_browser", None)
                        if browser:
                            d["properties"]["browser"] = browser
                return await _orig_send_as_json(ws_self, data)

            discord.gateway.DiscordWebSocket.send_as_json = _krovex_send_as_json  # type: ignore[method-assign]
            discord.gateway.DiscordWebSocket._krovex_platform_patched = True  # type: ignore[attr-defined]

        is_ready = bool(getattr(self.bot, "is_ready", lambda: True)())
        if not is_ready:
            self.bot._presence_sync_state = "pending"  # type: ignore[attr-defined]
            self.bot._presence_last_error = "Bot Gateway is not ready yet; presence will sync on connect."  # type: ignore[attr-defined]
            return web.json_response(
                {
                    "status": "pending",
                    "config_saved": True,
                    "sync_status": "pending",
                    "message": "Configuration saved, but Discord Gateway is not ready yet.",
                    "presence": desired_cfg,
                },
                status=503,
            )

        try:
            await self.bot.change_presence(status=status_map[status_name], activity=activity)
            self.bot._presence_sync_state = "synchronized"  # type: ignore[attr-defined]
            self.bot._presence_last_synced_at = now_iso  # type: ignore[attr-defined]
            self.bot._presence_last_error = None  # type: ignore[attr-defined]
        except Exception as exc:
            self.bot._presence_sync_state = "failed"  # type: ignore[attr-defined]
            self.bot._presence_last_error = str(exc)  # type: ignore[attr-defined]
            return web.json_response(
                {
                    "error": "GatewaySyncFailed",
                    "config_saved": True,
                    "sync_status": "failed",
                    "message": f"Configuration saved, but Discord Gateway sync failed: {exc}",
                },
                status=502,
            )

        if platform_name != prev_platform:
            ws = getattr(self.bot, "ws", None)
            if ws is not None and hasattr(ws, "close"):
                try:
                    # Clear session_id so discord.py performs a fresh IDENTIFY (op 2)
                    # instead of RESUME (op 6), applying the new properties.browser.
                    if hasattr(ws, "session_id"):
                        ws.session_id = None
                    await ws.close(code=1000)
                except Exception:
                    pass
        session: Session = request[SESSION_KEY]  # type: ignore
        logger.info("Bot presence updated by owner (user_id=%s, status=%s, activity_type=%s, platform=%s)", session.user_id, status_name, activity_type, platform_name)
        return web.json_response({
            "status": "updated",
            "presence": {
                "status": status_name,
                "activity_type": activity_type,
                "activity_name": activity_name,
                "platform": platform_name,
            },
            "reconnect_required": platform_name != prev_platform,
        })

    @require_auth
    @require_csrf
    async def handle_owner_presence_rotator(self, request: web.Request) -> web.Response:
        """Configure automatic bot presence rotation (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        if not isinstance(payload, dict):
            return web.json_response({"error": "BadRequest", "message": "Invalid JSON body"}, status=400)

        enabled = bool(payload.get("enabled", False))
        try:
            interval = int(payload.get("interval_seconds", 30))
        except (TypeError, ValueError):
            return web.json_response({"error": "BadRequest", "message": "interval_seconds must be an integer"}, status=400)
        interval = max(10, min(3600, interval))

        raw_entries = payload.get("entries", [])
        if not isinstance(raw_entries, list) or len(raw_entries) > 20:
            return web.json_response({"error": "BadRequest", "message": "entries must be a list of at most 20 items"}, status=400)

        valid_statuses = {"online", "idle", "dnd", "invisible"}
        valid_types = {"playing", "listening", "watching", "competing", "streaming"}
        entries = []
        for item in raw_entries:
            if not isinstance(item, dict):
                continue
            st = str(item.get("status", "online")).lower().strip()
            tp = str(item.get("activity_type", "playing")).lower().strip()
            nm = str(item.get("activity_name", "")).strip()[:128]
            url = str(item.get("url", "")).strip() or None
            if st in valid_statuses and tp in valid_types and nm:
                entries.append({"status": st, "activity_type": tp, "activity_name": nm, "url": url})

        rotator_cfg = {"enabled": enabled, "interval_seconds": interval, "entries": entries}
        self.bot._presence_rotator = rotator_cfg  # type: ignore[attr-defined]
        if enabled and entries:
            self.bot._owner_presence_override = True  # type: ignore[attr-defined]

        existing_task = getattr(self.bot, "_presence_rotator_task", None)
        if existing_task is not None and not existing_task.done():
            existing_task.cancel()

        if enabled and entries:
            import asyncio
            import discord

            status_map = {
                "online": discord.Status.online,
                "idle": discord.Status.idle,
                "dnd": discord.Status.dnd,
                "invisible": discord.Status.invisible,
            }

            async def _rotator_loop() -> None:
                idx = 0
                while True:
                    cfg = getattr(self.bot, "_presence_rotator", {})
                    if not cfg.get("enabled") or not cfg.get("entries"):
                        break
                    cur = cfg["entries"][idx % len(cfg["entries"])]
                    idx += 1
                    tp = cur["activity_type"]
                    nm = cur["activity_name"]
                    if tp == "playing":
                        act = discord.Game(name=nm)
                    elif tp == "listening":
                        act = discord.Activity(type=discord.ActivityType.listening, name=nm)
                    elif tp == "watching":
                        act = discord.Activity(type=discord.ActivityType.watching, name=nm)
                    elif tp == "competing":
                        act = discord.Activity(type=discord.ActivityType.competing, name=nm)
                    else:
                        act = discord.Streaming(name=nm, url=cur.get("url") or "https://twitch.tv/krovex")
                    try:
                        await self.bot.change_presence(status=status_map[cur["status"]], activity=act)
                    except Exception:
                        pass
                    await asyncio.sleep(cfg.get("interval_seconds", 30))

            self.bot._presence_rotator_task = asyncio.create_task(_rotator_loop())  # type: ignore[attr-defined]

        return web.json_response({"status": "updated", "rotator": rotator_cfg})

    @require_auth
    async def handle_owner_audit(self, request: web.Request) -> web.Response:
        """Get recent owner dashboard audit logs (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            limit = int(request.query.get("limit", "100"))
        except ValueError:
            limit = 100
        limit = max(1, min(limit, 500))
        actor_filter = request.query.get("actor")
        action_filter = request.query.get("action")
        actor_id = int(actor_filter) if actor_filter and actor_filter.isdigit() else None
        action = action_filter if action_filter else None

        audit_repo = getattr(self.bot, "owner_dashboard_audit_repo", None)
        if not audit_repo:
            return web.json_response({"error": "ServiceUnavailable", "message": "Audit service not available"}, status=503)

        records = await audit_repo.get_recent(limit=limit, actor_discord_id=actor_id, action=action)
        return web.json_response({"audit": [r.to_dict() for r in records]})

    @require_auth
    async def handle_owner_audit_detail(self, request: web.Request) -> web.Response:
        """Get a single audit log entry by ID (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            audit_id = int(request.match_info.get("audit_id"))
        except (ValueError, TypeError):
            return web.json_response({"error": "BadRequest", "message": "Invalid audit ID"}, status=400)

        audit_repo = getattr(self.bot, "owner_dashboard_audit_repo", None)
        if not audit_repo:
            return web.json_response({"error": "ServiceUnavailable", "message": "Audit service not available"}, status=503)

        record = await audit_repo.get_by_id(audit_id)
        if not record:
            return web.json_response({"error": "NotFound", "message": "Audit record not found"}, status=404)
        return web.json_response(record.to_dict())

    @require_auth
    async def handle_owner_guilds(self, request: web.Request) -> web.Response:
        """List all guilds with bot presence info for bot owner."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        bot = self.bot
        oauth = self.oauth_client

        # Fetch user guilds from Discord
        user_guilds = await oauth.fetch_user_guilds(session.access_token)
        if user_guilds is None:
            return web.json_response({"error": "DiscordAPIError", "message": "Unable to fetch guilds"}, status=502)

        # Get bot's guild objects
        bot_guilds = {g.id: g for g in getattr(bot, "guilds", [])}

        guilds = []
        for g in user_guilds:
            guild_id = int(g["id"])
            bot_guild = bot_guilds.get(guild_id)
            guilds.append({
                "id": str(guild_id),
                "name": g.get("name"),
                "icon": g.get("icon"),
                "member_count": g.get("approximate_member_count") or g.get("member_count") or 0,
                "owner_id": str(g.get("owner_id")) if g.get("owner_id") else None,
                "owner": bool(g.get("owner", False)),
                "bot_present": bot_guild is not None,
                "security_level": 3,  # Default, could be fetched from security_repo
            })

        return web.json_response({"guilds": guilds})

    @require_auth
    @require_csrf
    async def handle_owner_guild_leave(self, request: web.Request) -> web.Response:
        """Make the bot leave a guild (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            guild_id = int(request.match_info.get("guild_id"))
        except (ValueError, TypeError):
            return web.json_response({"error": "BadRequest", "message": "Invalid guild ID"}, status=400)

        bot = self.bot
        guild = bot.get_guild(guild_id) if hasattr(bot, "get_guild") else None
        if not guild:
            return web.json_response({"error": "NotFound", "message": "Bot is not in this guild"}, status=404)

        await guild.leave()
        session: Session = request[SESSION_KEY]  # type: ignore
        logger.warning("Bot left guild via owner command (guild_id=%s, user_id=%s)", guild_id, session.user_id)
        return web.json_response({"status": "left", "guild_id": str(guild_id)})

    @require_auth
    async def handle_owner_health(self, request: web.Request) -> web.Response:
        """Return system health metrics (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err

        import psutil
        import sys
        import os

        process = psutil.Process(os.getpid())
        cpu_usage = process.cpu_percent(interval=0.1)
        mem_info = process.memory_info()
        mem_usage = (mem_info.rss / (1024 * 1024))  # MB

        # Disk usage
        db_path = getattr(getattr(self.bot, "db_manager", None), "db_path", None)
        disk_usage = 0
        wal_size = 0
        if db_path and os.path.exists(db_path):
            if hasattr(os, "statvfs"):
                stat = os.statvfs(db_path)
                disk_usage = (stat.f_blocks - stat.f_bfree) * stat.f_frsize / (1024 * 1024)
            else:
                import shutil
                du = shutil.disk_usage(os.path.dirname(os.path.abspath(db_path)))
                disk_usage = du.used / (1024 * 1024)
            wal_path = f"{db_path}-wal"
            if os.path.exists(wal_path):
                wal_size = os.path.getsize(wal_path) / (1024 * 1024)

        # Event loop lag
        loop = asyncio.get_event_loop()
        start = loop.time()
        await asyncio.sleep(0)
        event_loop_lag = (loop.time() - start) * 1000

        # Database info
        db_size = 0
        if db_path and os.path.exists(db_path):
            db_size = os.path.getsize(db_path) / (1024 * 1024)

        # Backup status
        backup_dir = getattr(getattr(self.bot, "db_manager", None), "backups_dir", None)
        backup_count = 0
        last_backup = None
        backup_healthy = False
        if backup_dir and backup_dir.exists():
            backups = sorted(backup_dir.glob("*.sqlite"), key=os.path.getmtime, reverse=True)
            backup_count = len(backups)
            if backups:
                last_backup = datetime.fromtimestamp(os.path.getmtime(backups[0]), tz=timezone.utc).isoformat()
                # Check if last backup is recent (within 24 hours)
                import time
                last_mtime = os.path.getmtime(backups[0])
                backup_healthy = (time.time() - last_mtime) < 86400

        return web.json_response({
            "cpu_usage": round(cpu_usage, 1),
            "memory_usage": round(mem_usage, 1),
            "disk_usage": round(disk_usage, 1),
            "event_loop_lag": round(event_loop_lag, 1),
            "db_size_mb": round(db_size, 1),
            "wal_size_mb": round(wal_size, 1),
            "backup_status": {
                "last_backup": last_backup,
                "backup_count": backup_count,
                "healthy": backup_healthy,
            },
            "rate_limits": {"active": 0, "blocked_today": 0},  # Placeholder
            "errors_last_hour": 0,  # Placeholder
        })

    @require_auth
    async def handle_owner_commands(self, request: web.Request) -> web.Response:
        """Return command usage statistics (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err

        repo = getattr(self.bot, "command_usage_repo", None)
        if not repo:
            return web.json_response({"commands": []})

        # Get recent command usage (last 24 hours)
        from datetime import datetime, timezone, timedelta
        since = datetime.now(timezone.utc) - timedelta(hours=24)
        # This would need a method in the repo to get aggregated stats
        # For now, return empty array
        return web.json_response({"commands": []})

    @require_auth
    @require_csrf
    async def handle_owner_backup(self, request: web.Request) -> web.Response:
        """Trigger a manual database backup (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err

        db_manager = getattr(self.bot, "db_manager", None)
        if not db_manager:
            return web.json_response({"error": "ServiceUnavailable", "message": "Database manager not available"}, status=503)

        try:
            backup_path = await db_manager.create_backup()
            logger.info("Manual backup triggered by owner (path=%s)", backup_path)
            return web.json_response({"status": "started", "backup_path": str(backup_path)})
        except Exception as e:
            logger.error("Failed to create manual backup: %s", e)
            return web.json_response({"error": "InternalError", "message": str(e)}, status=500)

    def _get_recovery_manager(self):
        from bot.services.backup_recovery import BackupRecoveryManager
        mgr = getattr(self.bot, "_backup_recovery_manager", None)
        if mgr is None:
            db_manager = getattr(self.bot, "db_manager", None)
            db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
            backups_dir = getattr(db_manager, "backups_dir", Path("db/backups"))
            env_key = os.getenv("VAULT_ENCRYPTION_KEY", "").strip()
            fernet_key = env_key.encode("utf-8") if env_key else None
            mgr = BackupRecoveryManager(db_path=db_path, backups_dir=backups_dir, fernet_key=fernet_key)
            self.bot._backup_recovery_manager = mgr  # type: ignore[attr-defined]
        return mgr

    @require_auth
    async def handle_owner_recovery_health(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response(self._get_recovery_manager().get_health_summary())

    @require_auth
    async def handle_owner_recovery_backups(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        q = request.query.get("q", "").strip()
        return web.json_response({"backups": self._get_recovery_manager().list_backups(query=q)})

    @require_auth
    @require_csrf
    async def handle_owner_recovery_verify(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        data = await request.json()
        backup_id = str(data.get("backup_id", "")).strip()
        if not backup_id:
            return web.json_response({"error": "BadRequest", "message": "backup_id is required"}, status=400)
        res = await self._get_recovery_manager().verify_backup(backup_id, actor_id=int(request["session"]["user_id"]))
        return web.json_response(res)

    @require_auth
    @require_csrf
    async def handle_owner_recovery_drill(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        data = await request.json() if request.can_read_body else {}
        backup_id = data.get("backup_id")
        res = await self._get_recovery_manager().run_recovery_drill(backup_id=backup_id, actor_id=int(request["session"]["user_id"]))
        return web.json_response(res)

    @require_auth
    @require_csrf
    async def handle_owner_recovery_preview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        data = await request.json()
        backup_id = str(data.get("backup_id", "")).strip()
        mode = str(data.get("mode", "database_only")).strip()
        mgr = self._get_recovery_manager()
        preview = mgr.generate_restore_preview(backup_id=backup_id, mode=mode)
        if preview.get("valid"):
            preview["confirmation_token"] = mgr.issue_confirmation_token(backup_id, mode, int(request["session"]["user_id"]))
        return web.json_response(preview)

    @require_auth
    @require_csrf
    async def handle_owner_recovery_restore(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        data = await request.json()
        backup_id = str(data.get("backup_id", "")).strip()
        mode = str(data.get("mode", "database_only")).strip()
        token = str(data.get("confirmation_token", "")).strip()
        try:
            res = await self._get_recovery_manager().execute_restore(
                backup_id=backup_id,
                mode=mode,
                owner_id=int(request["session"]["user_id"]),
                confirmation_token=token,
            )
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": "RestoreRejected", "message": str(exc)}, status=403)

    def _get_governance_service(self):
        from bot.services.access_governance import AccessGovernanceService
        svc = getattr(self.bot, "_access_governance_service", None)
        if svc is None:
            db_manager = getattr(self.bot, "db_manager", None)
            db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
            gov_db = Path(db_path).parent / "access_governance.sqlite"
            owner_ids = set(int(x) for x in (getattr(getattr(self.bot, "config", None), "owner_ids", []) or []))
            svc = AccessGovernanceService(db_path=gov_db, bot_owner_ids=owner_ids)
            self.bot._access_governance_service = svc  # type: ignore[attr-defined]
        return svc

    @require_auth
    async def handle_owner_governance_audit(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response({"events": self._get_governance_service().get_audit_log(limit=100)})

    @require_auth
    @require_csrf
    async def handle_owner_governance_staff(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        data = await request.json()
        try:
            self._get_governance_service().assign_staff(
                actor_id=int(request["session"]["user_id"]),
                guild_id=str(data.get("guild_id", "global")),
                user_id=int(data["user_id"]),
                role_name=str(data["role_name"]),
                allow=data.get("allow"),
                deny=data.get("deny"),
                expires_at=data.get("expires_at"),
                notes=str(data.get("notes", "")),
            )
            return web.json_response({"status": "ok"})
        except Exception as exc:
            return web.json_response({"error": "GovernanceError", "message": str(exc)}, status=403)

    @require_auth
    @require_csrf
    async def handle_owner_governance_approval_decide(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        request_id = request.match_info["request_id"]
        data = await request.json()
        try:
            res = self._get_governance_service().decide_approval(
                approver_id=int(request["session"]["user_id"]),
                request_id=request_id,
                approve=bool(data.get("approve", False)),
            )
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": "ApprovalError", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_governance_session_revoke(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        data = await request.json()
        session_id = str(data.get("session_id", "")).strip()
        if not session_id:
            return web.json_response({"error": "BadRequest", "message": "session_id is required"}, status=400)
        self._get_governance_service().revoke_session(
            actor_id=int(request["session"]["user_id"]),
            session_id=session_id,
            reason=str(data.get("reason", "")),
        )
        return web.json_response({"status": "revoked", "session_id": session_id})

    def _get_notification_hub(self):
        from bot.services.notification_hub import NotificationHubService
        svc = getattr(self.bot, "_notification_hub_service", None)
        if svc is None:
            db_manager = getattr(self.bot, "db_manager", None)
            db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
            notif_db = Path(db_path).parent / "notifications.sqlite"
            svc = NotificationHubService(db_path=notif_db)
            self.bot._notification_hub_service = svc  # type: ignore[attr-defined]
        return svc

    @require_auth
    async def handle_owner_notifications_list(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        unread_only = request.query.get("unread", "").lower() in {"1", "true"}
        owner_id = str(request["session"]["user_id"])
        items = self._get_notification_hub().list_notifications("global", owner_id, unread_only=unread_only)
        return web.json_response({"notifications": items})

    @require_auth
    @require_csrf
    async def handle_owner_notifications_read(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        notif_id = request.match_info["notif_id"]
        owner_id = str(request["session"]["user_id"])
        updated = self._get_notification_hub().mark_read("global", owner_id, notif_id)
        return web.json_response({"updated": updated, "notif_id": notif_id})

    @require_auth
    @require_csrf
    async def handle_owner_notifications_preferences(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        data = await request.json()
        owner_id = str(request["session"]["user_id"])
        self._get_notification_hub().set_preferences(
            guild_id="global",
            user_id=owner_id,
            min_priority=str(data.get("min_priority", "informational")),
            quiet_start_hour=data.get("quiet_start_hour"),
            quiet_end_hour=data.get("quiet_end_hour"),
            channels=data.get("channels"),
        )
        return web.json_response({"status": "ok"})

    def _get_config_center(self):
        from bot.services.config_center import ConfigCenterService
        svc = getattr(self.bot, "_config_center_service", None)
        if svc is None:
            db_manager = getattr(self.bot, "db_manager", None)
            db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
            cfg_db = Path(db_path).parent / "config_center.sqlite"
            svc = ConfigCenterService(db_path=cfg_db)
            self.bot._config_center_service = svc  # type: ignore[attr-defined]
        return svc

    @require_auth
    async def handle_owner_config_registry(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        svc = self._get_config_center()
        scope = request.query.get("scope", "global").strip()
        items = [
            {
                "key": d.key,
                "display_name": d.display_name,
                "category": d.category,
                "data_type": d.data_type,
                "default": d.default,
                "value": svc.get(d.key, scope=scope),
                "scope": d.scope,
                "requires_restart": d.requires_restart,
            }
            for d in svc._definitions.values()
        ]
        return web.json_response({"settings": items})

    @require_auth
    @require_csrf
    async def handle_owner_config_set(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        data = await request.json()
        try:
            res = self._get_config_center().set(
                key=str(data["key"]),
                value=data["value"],
                scope=str(data.get("scope", "global")),
                actor_id=int(request["session"]["user_id"]),
                reason=str(data.get("reason", "")),
                is_bot_owner=True,
            )
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": "ConfigError", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_config_rollback(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        data = await request.json()
        try:
            res = self._get_config_center().rollback(
                key=str(data["key"]),
                target_version=int(data["version"]),
                scope=str(data.get("scope", "global")),
                actor_id=int(request["session"]["user_id"]),
                is_bot_owner=True,
            )
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": "ConfigError", "message": str(exc)}, status=400)

    def _get_extension_manager(self):
        from bot.services.extension_manager import ExtensionManagerService
        svc = getattr(self.bot, "_extension_manager_service", None)
        if svc is None:
            db_manager = getattr(self.bot, "db_manager", None)
            db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
            ext_db = Path(db_path).parent / "extensions.sqlite"
            svc = ExtensionManagerService(db_path=ext_db)
            self.bot._extension_manager_service = svc  # type: ignore[attr-defined]
        return svc

    @require_auth
    async def handle_owner_extensions_list(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response({"extensions": self._get_extension_manager().list_extensions()})

    @require_auth
    @require_csrf
    async def handle_owner_extensions_enable(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        ext_id = request.match_info["ext_id"]
        try:
            res = self._get_extension_manager().enable_extension(ext_id, actor_id=int(request["session"]["user_id"]))
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": "ExtensionError", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_extensions_disable(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        ext_id = request.match_info["ext_id"]
        try:
            res = self._get_extension_manager().disable_extension(ext_id, actor_id=int(request["session"]["user_id"]))
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": "ExtensionError", "message": str(exc)}, status=400)

    def _get_global_search(self):
        from bot.services.global_search import GlobalSearchService
        svc = getattr(self.bot, "_global_search_service", None)
        if svc is None:
            db_manager = getattr(self.bot, "db_manager", None)
            db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
            search_db = Path(db_path).parent / "global_search.sqlite"
            svc = GlobalSearchService(db_path=search_db)
            self.bot._global_search_service = svc  # type: ignore[attr-defined]
        return svc

    @require_auth
    async def handle_global_search(self, request: web.Request) -> web.Response:
        q = request.query.get("q", "").strip()
        guild_id = request.query.get("guild_id", "global").strip()
        category = request.query.get("category", "").strip()
        page = max(1, int(request.query.get("page", "1")))
        user_id = int(request["session"]["user_id"])
        is_owner = (await self._authorize_bot_owner_request(request)) is None
        if guild_id != "global" and not is_owner:
            err = await self._authorize_guild_request(request, guild_id)
            if err is not None:
                return err
        res = self._get_global_search().search(
            query=q,
            user_id=user_id,
            guild_id=guild_id,
            is_bot_owner=is_owner,
            category=category,
            page=page,
        )
        return web.json_response(res)

    @require_auth
    async def handle_owner_search_analytics(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response(self._get_global_search().get_analytics_summary())

    def _get_user_profile_service(self):
        from bot.services.user_profile import UserProfileService
        svc = getattr(self.bot, "_user_profile_service", None)
        if svc is None:
            db_manager = getattr(self.bot, "db_manager", None)
            db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
            prof_db = Path(db_path).parent / "user_profiles.sqlite"
            svc = UserProfileService(db_path=prof_db)
            self.bot._user_profile_service = svc  # type: ignore[attr-defined]
        return svc

    @require_auth
    async def handle_profile_me_get(self, request: web.Request) -> web.Response:
        uid = str(request["session"]["user_id"])
        return web.json_response(self._get_user_profile_service().get_profile(uid, viewer_id=uid, same_server=True))

    @require_auth
    @require_csrf
    async def handle_profile_me_update(self, request: web.Request) -> web.Response:
        uid = str(request["session"]["user_id"])
        data = await request.json()
        try:
            res = self._get_user_profile_service().update_profile(
                user_id=uid,
                display_name=data.get("display_name"),
                bio=data.get("bio"),
                accent_color=data.get("accent_color"),
                layout=data.get("layout"),
                visibility=data.get("visibility"),
                links=data.get("links"),
                language=data.get("language"),
                ai_personalization=data.get("ai_personalization"),
                favorite_modules=data.get("favorite_modules"),
            )
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": "ProfileError", "message": str(exc)}, status=400)

    @require_auth
    async def handle_profile_me_export(self, request: web.Request) -> web.Response:
        uid = str(request["session"]["user_id"])
        return web.json_response(self._get_user_profile_service().export_user_data(uid))

    @require_auth
    async def handle_profile_view(self, request: web.Request) -> web.Response:
        target_id = request.match_info["user_id"]
        viewer_id = str(request["session"]["user_id"])
        try:
            res = self._get_user_profile_service().get_profile(target_id, viewer_id=viewer_id, same_server=True)
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": "ProfilePrivacyError", "message": str(exc)}, status=403)

    def _get_event_service(self):
        from bot.services.event_community import EventCommunityService
        svc = getattr(self.bot, "_event_community_service", None)
        if svc is None:
            db_manager = getattr(self.bot, "db_manager", None)
            db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
            evt_db = Path(db_path).parent / "events.sqlite"
            svc = EventCommunityService(db_path=evt_db)
            self.bot._event_community_service = svc  # type: ignore[attr-defined]
        return svc

    @require_auth
    async def handle_guild_events_list(self, request: web.Request) -> web.Response:
        guild_id = request.match_info["guild_id"]
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        return web.json_response({"events": self._get_event_service().list_events(guild_id)})

    @require_auth
    @require_csrf
    async def handle_guild_events_create(self, request: web.Request) -> web.Response:
        guild_id = request.match_info["guild_id"]
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        data = await request.json()
        evt = self._get_event_service().create_event(
            guild_id=guild_id,
            name=str(data["name"]),
            category=str(data.get("category", "community_hangout")),
            start_time=str(data["start_time"]),
            organizer_id=int(request["session"]["user_id"]),
            capacity=int(data.get("capacity", 0)),
            description=str(data.get("description", "")),
        )
        return web.json_response(evt)

    def _get_trust_service(self):
        from bot.services.trust_intelligence import TrustIntelligenceService
        svc = getattr(self.bot, "_trust_intelligence_service", None)
        if svc is None:
            db_manager = getattr(self.bot, "db_manager", None)
            db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
            trust_db = Path(db_path).parent / "trust_intelligence.sqlite"
            svc = TrustIntelligenceService(db_path=trust_db)
            self.bot._trust_intelligence_service = svc  # type: ignore[attr-defined]
        return svc

    @require_auth
    async def handle_guild_trust_queue(self, request: web.Request) -> web.Response:
        guild_id = request.match_info["guild_id"]
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        return web.json_response({"queue": self._get_trust_service().list_review_queue(guild_id)})

    @require_auth
    @require_csrf
    async def handle_guild_trust_review(self, request: web.Request) -> web.Response:
        guild_id = request.match_info["guild_id"]
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        data = await request.json()
        try:
            res = self._get_trust_service().review_assessment(
                guild_id=guild_id,
                assessment_id=str(data["assessment_id"]),
                reviewer_id=int(request["session"]["user_id"]),
                outcome=str(data.get("outcome", "reviewed")),
                false_positive=bool(data.get("false_positive", False)),
            )
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": "TrustError", "message": str(exc)}, status=400)

    def _get_kb_service(self):
        from bot.services.knowledge_base import KnowledgeBaseService
        svc = getattr(self.bot, "_knowledge_base_service", None)
        if svc is None:
            db_manager = getattr(self.bot, "db_manager", None)
            db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
            kb_db = Path(db_path).parent / "knowledge_base.sqlite"
            svc = KnowledgeBaseService(db_path=kb_db)
            self.bot._knowledge_base_service = svc  # type: ignore[attr-defined]
        return svc

    @require_auth
    async def handle_kb_articles_list(self, request: web.Request) -> web.Response:
        is_owner = (await self._authorize_bot_owner_request(request)) is None
        return web.json_response({"articles": self._get_kb_service().list_published(is_bot_owner=is_owner)})

    @require_auth
    @require_csrf
    async def handle_owner_kb_articles_create(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        data = await request.json()
        kb = self._get_kb_service()
        art = kb.create_article(
            title=str(data["title"]),
            category=str(data.get("category", "general")),
            content=str(data["content"]),
            author_id=int(request["session"]["user_id"]),
            visibility=str(data.get("visibility", "public")),
            status="draft",
        )
        if data.get("publish", True):
            art = kb.publish_article(art["article_id"], search_svc=self._get_global_search())
        return web.json_response(art)

    def _get_perf_monitor(self):
        from bot.services.performance_monitor import PerformanceMonitorService
        svc = getattr(self.bot, "_performance_monitor_service", None)
        if svc is None:
            db_manager = getattr(self.bot, "db_manager", None)
            db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
            perf_db = Path(db_path).parent / "performance_monitor.sqlite"
            svc = PerformanceMonitorService(db_path=perf_db)
            self.bot._performance_monitor_service = svc  # type: ignore[attr-defined]
        return svc

    @require_auth
    async def handle_owner_performance_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        lat = getattr(self.bot, "latency", None)
        lat_ms = round(float(lat) * 1000, 2) if isinstance(lat, (int, float)) else None
        svc = self._get_perf_monitor()
        return web.json_response({
            "system": svc.get_system_overview(gateway_latency_ms=lat_ms),
            "commands": svc.get_operation_stats("command"),
            "database": svc.get_operation_stats("database"),
            "ai": svc.get_operation_stats("ai"),
            "music": svc.get_operation_stats("music"),
        })

    @require_auth
    async def handle_owner_performance_recommendations(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response({"recommendations": self._get_perf_monitor().get_recommendations()})

    def _get_voice_control_center(self):
        from bot.services.voice_control_center import VoiceControlCenterService
        svc = getattr(self.bot, "_voice_control_center_service", None)
        if svc is None:
            db_manager = getattr(self.bot, "db_manager", None)
            db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
            vc_db = Path(db_path).parent / "voice_control_center.sqlite"
            svc = VoiceControlCenterService(db_path=vc_db)
            self.bot._voice_control_center_service = svc  # type: ignore[attr-defined]
        return svc

    @require_auth
    @require_csrf
    async def handle_guild_voice_channel_control(self, request: web.Request) -> web.Response:
        guild_id = request.match_info["guild_id"]
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        data = await request.json()
        is_owner = (await self._authorize_bot_owner_request(request)) is None
        try:
            res = self._get_voice_control_center().update_channel_control(
                guild_id=guild_id,
                channel_id=str(data["channel_id"]),
                actor_id=int(request["session"]["user_id"]),
                is_owner=is_owner,
                locked=data.get("locked"),
                ghost=data.get("ghost"),
                hidden=data.get("hidden"),
                user_limit=data.get("user_limit"),
                bitrate=data.get("bitrate"),
                chat_enabled=data.get("chat_enabled"),
            )
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": "VoiceControlError", "message": str(exc)}, status=403)

    @require_auth
    @require_csrf
    async def handle_guild_voice_staff_assign(self, request: web.Request) -> web.Response:
        guild_id = request.match_info["guild_id"]
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        data = await request.json()
        is_owner = (await self._authorize_bot_owner_request(request)) is None
        try:
            res = self._get_voice_control_center().assign_staff_groups(
                guild_id=guild_id,
                target_id=int(data["target_id"]),
                groups=list(data.get("groups", [])),
                actor_id=int(request["session"]["user_id"]),
                is_owner=is_owner,
            )
            return web.json_response(res)
        except Exception as exc:
            return web.json_response({"error": "VoiceAuthorizationError", "message": str(exc)}, status=403)

    @require_auth
    async def handle_owner_arcade_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        from bot.services.action_engine import ActionEngineService
        db_manager = getattr(self.bot, "db_manager", None)
        db_path = getattr(db_manager, "db_path", Path("db/death_bot.sqlite"))
        svc = ActionEngineService(Path(db_path).parent / "action_engine.sqlite")
        return web.json_response(svc.get_overview())

    async def _get_automod_dashboard_settings(self, guild_id: int) -> Dict[str, Any]:
        """Read the same automod_settings row the live AutoModService enforces."""
        repo = getattr(self.bot, "automod_repo", None)
        if repo is not None and hasattr(repo, "get_settings"):
            settings = await repo.get_settings(guild_id)
            return dict(settings or {})
        db = getattr(self.bot, "db", None)
        if db is None:
            return {}
        row = await db.fetchone("SELECT * FROM automod_settings WHERE guild_id=?", (guild_id,))
        if not row:
            await db.execute("INSERT OR IGNORE INTO automod_settings (guild_id) VALUES (?)", (guild_id,))
            row = await db.fetchone("SELECT * FROM automod_settings WHERE guild_id=?", (guild_id,))
        settings = dict(row) if row else {}
        for key in ("bad_words_list", "exempt_roles", "exempt_channels", "invite_whitelist", "phishing_allowlist"):
            value = settings.get(key)
            if isinstance(value, str):
                try:
                    settings[key] = json.loads(value or "[]")
                except Exception:
                    settings[key] = []
        return settings

    def _invalidate_automod_runtime_cache(self, guild_id: int) -> None:
        """Ensure dashboard writes are seen immediately by loaded AutoMod cogs."""
        get_cog = getattr(self.bot, "get_cog", None)
        if not callable(get_cog):
            return
        for cog_name in ("AutoModService", "AutoMod"):
            cog = get_cog(cog_name)
            if cog is not None and hasattr(cog, "invalidate_guild_cache"):
                cog.invalidate_guild_cache(guild_id)

    @staticmethod
    def _automod_dashboard_config(guild_id: int, settings: Dict[str, Any]) -> Dict[str, Any]:
        """Expose legacy AutoMod settings in the existing V2 API response shape."""
        def flag(key: str, default: int = 1) -> bool:
            return bool(settings.get(key, default))

        def as_ids(value: Any) -> List[str]:
            if isinstance(value, str):
                try:
                    value = json.loads(value or "[]")
                except Exception:
                    value = []
            return [str(item) for item in (value or [])]

        anti_spam_enabled = flag("flood_enabled", 1) and flag("repeat_enabled", 1)
        anti_spam_threshold = int(settings.get("flood_messages") or settings.get("repeat_threshold") or 5)
        return {
            "guild_id": str(guild_id),
            "enabled": flag("enabled", 1),
            "rules": {
                "anti_spam": {
                    "enabled": anti_spam_enabled,
                    "threshold": max(2, min(30, anti_spam_threshold)),
                    "action": AUTOMOD_DASHBOARD_ACTIONS["anti_spam"],
                },
                "anti_links": {
                    "enabled": flag("links_blocked", 0),
                    "threshold": 1,
                    "action": AUTOMOD_DASHBOARD_ACTIONS["anti_links"],
                },
                "anti_invites": {
                    "enabled": flag("invites_blocked", 1),
                    "threshold": 1,
                    "action": AUTOMOD_DASHBOARD_ACTIONS["anti_invites"],
                },
                "anti_mentions": {
                    "enabled": flag("mentions_enabled", 1),
                    "threshold": int(settings.get("mention_limit") or 5),
                    "action": AUTOMOD_DASHBOARD_ACTIONS["anti_mentions"],
                },
                "bad_words": {
                    "enabled": flag("bad_words_enabled", 1),
                    "threshold": 1,
                    "action": AUTOMOD_DASHBOARD_ACTIONS["bad_words"],
                },
                "anti_caps": {
                    "enabled": flag("caps_enabled", 1),
                    "threshold": int(settings.get("caps_percentage") or 70),
                    "action": AUTOMOD_DASHBOARD_ACTIONS["anti_caps"],
                },
            },
            "whitelist_roles": as_ids(settings.get("exempt_roles")),
            "whitelist_channels": as_ids(settings.get("exempt_channels")),
        }

    @require_auth
    async def handle_guild_automod_v2_get(self, request: web.Request) -> web.Response:
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        settings = await self._get_automod_dashboard_settings(guild_id)
        return web.json_response(self._automod_dashboard_config(guild_id, settings))

    @require_auth
    @require_csrf
    async def handle_guild_automod_v2_post(self, request: web.Request) -> web.Response:
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": "BadRequest", "message": "Invalid JSON body"}, status=400)
        if not isinstance(data, dict):
            return web.json_response({"error": "BadRequest", "message": "JSON object required"}, status=400)

        rule = str(data.get("rule", "")).strip()
        known_rules = set(AUTOMOD_DASHBOARD_TOGGLE_COLUMNS)
        if "enabled" not in data and "threshold" not in data and "action" not in data:
            settings = await self._get_automod_dashboard_settings(guild_id)
            return web.json_response(self._automod_dashboard_config(guild_id, settings))
        if rule != "all" and rule not in known_rules:
            return web.json_response({"error": "UnknownRule", "rule": rule}, status=400)

        updates: Dict[str, Any] = {}
        if "enabled" in data:
            enabled_value = 1 if bool(data["enabled"]) else 0
            if rule == "all":
                updates["enabled"] = enabled_value
            else:
                for column in AUTOMOD_DASHBOARD_TOGGLE_COLUMNS[rule]:
                    updates[column] = enabled_value

        requested_action = data.get("action")
        if "action" in data or "threshold" in data:
            if rule == "all":
                return web.json_response(
                    {"error": "UnsupportedRule", "message": "Per-rule thresholds/actions cannot be applied to 'all'."},
                    status=400,
                )
            expected_action = AUTOMOD_DASHBOARD_ACTIONS[rule]
            if "action" in data and str(requested_action).lower() != expected_action:
                return web.json_response(
                    {
                        "error": "UnsupportedAction",
                        "message": f"Legacy AutoMod enforces '{expected_action}' for {rule}; '{requested_action}' would not take effect.",
                    },
                    status=400,
                )
            if "threshold" in data:
                try:
                    threshold = int(data["threshold"])
                except (ValueError, TypeError):
                    return web.json_response({"error": "BadRequest", "message": "Invalid threshold"}, status=400)
                if rule not in AUTOMOD_DASHBOARD_THRESHOLDS:
                    if threshold != 1:
                        return web.json_response(
                            {"error": "UnsupportedThreshold", "message": f"{rule} has a fixed threshold of 1."},
                            status=400,
                        )
                else:
                    column, low, high = AUTOMOD_DASHBOARD_THRESHOLDS[rule]
                    if not (low <= threshold <= high):
                        return web.json_response(
                            {"error": "BadRequest", "message": f"threshold must be between {low} and {high}"},
                            status=400,
                        )
                    updates[column] = threshold
                    if rule == "anti_spam":
                        updates["flood_messages"] = threshold

        db = getattr(self.bot, "db", None)
        if db is None:
            return web.json_response({"error": "ServiceUnavailable"}, status=503)
        if updates:
            await db.execute("INSERT OR IGNORE INTO automod_settings (guild_id) VALUES (?)", (guild_id,))
            set_clause = ", ".join(f"{column}=?" for column in updates)
            await db.execute(
                f"UPDATE automod_settings SET {set_clause} WHERE guild_id=?",
                tuple(list(updates.values()) + [guild_id]),
            )
            self._invalidate_automod_runtime_cache(guild_id)
            self._audit_log(request, "automod_settings_update", "success", "guild_automod", str(guild_id), {"rule": rule, "keys": list(updates.keys())})
        settings = await self._get_automod_dashboard_settings(guild_id)
        return web.json_response(self._automod_dashboard_config(guild_id, settings))

    @require_auth
    @require_csrf
    async def handle_owner_restart(self, request: web.Request) -> web.Response:
        """Request bot restart (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err

        if getattr(self.bot, "_restart_in_progress", False):
            return web.json_response({"error": "Conflict", "message": "A restart is already in progress."}, status=409)
        self.bot._restart_in_progress = True  # type: ignore[attr-defined]

        # Schedule restart after response is sent
        async def delayed_close():
            await asyncio.sleep(1)
            await self.bot.close()

        asyncio.create_task(delayed_close())
        logger.warning("Bot restart requested by owner")
        return web.json_response({"status": "restarting", "message": "Bot will restart shortly"})

    @require_auth
    async def handle_owner_runtime(self, request: web.Request) -> web.Response:
        """Return live bot runtime metrics, cogs, tasks, and recent logs (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err

        import psutil
        import os

        process = psutil.Process(os.getpid())
        cpu_usage = round(process.cpu_percent(interval=0.05), 1)
        mem_mb = round(process.memory_info().rss / (1024 * 1024), 1)
        cogs = sorted(list(getattr(self.bot, "cogs", {}).keys()))
        all_tasks = [t for t in asyncio.all_tasks() if not t.done()]
        log_buf = list(getattr(self.bot, "_runtime_log_buffer", []))
        errors_warnings = [x for x in log_buf if x.get("level") in ("ERROR", "WARNING", "CRITICAL")]

        return web.json_response({
            "gateway_connected": bool(getattr(self.bot, "is_ready", lambda: False)()),
            "latency_ms": round(float(getattr(self.bot, "latency", 0.0)) * 1000),
            "uptime_seconds": int(getattr(self.bot, "uptime_seconds", 0)),
            "cpu_usage": cpu_usage,
            "memory_mb": mem_mb,
            "cog_count": len(cogs),
            "cogs": cogs,
            "active_task_count": len(all_tasks),
            "maintenance_mode": bool(getattr(self.bot, "maintenance_mode", False)),
            "restart_in_progress": bool(getattr(self.bot, "_restart_in_progress", False)),
            "last_gateway_sync": getattr(self.bot, "_presence_last_synced_at", None),
            "recent_logs": log_buf[-40:],
            "recent_errors": errors_warnings[-20:],
        })

    @require_auth
    @require_csrf
    async def handle_owner_runtime_reconnect(self, request: web.Request) -> web.Response:
        """Safely reconnect the Discord Gateway (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err

        ws = getattr(self.bot, "ws", None)
        if ws is None or not hasattr(ws, "close"):
            return web.json_response({"error": "ServiceUnavailable", "message": "Gateway WebSocket is not connected."}, status=503)
        try:
            await ws.close(code=1000)
            logger.warning("Gateway reconnect triggered by bot owner")
            return web.json_response({"status": "reconnecting", "message": "Gateway reconnect initiated."})
        except Exception as exc:
            return web.json_response({"error": "InternalError", "message": str(exc)}, status=500)

    @require_auth
    @require_csrf
    async def handle_owner_runtime_maintenance(self, request: web.Request) -> web.Response:
        """Toggle bot maintenance mode (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", not getattr(self.bot, "maintenance_mode", False)))
        self.bot.maintenance_mode = enabled  # type: ignore[attr-defined]
        logger.warning("Maintenance mode %s by bot owner", "ENABLED" if enabled else "DISABLED")
        return web.json_response({"status": "updated", "maintenance_mode": enabled})

    def _get_staff_manager(self):
        from bot.services.staff_manager import StaffManager
        mgr = getattr(self.bot, "_staff_manager", None)
        if mgr is None:
            mgr = StaffManager(getattr(self.bot, "db", None))
            self.bot._staff_manager = mgr  # type: ignore[attr-defined]
        return mgr

    @require_auth
    async def handle_owner_backups(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        import os
        from datetime import datetime, timezone
        backup_dir = getattr(getattr(self.bot, "db_manager", None), "backups_dir", None)
        items = []
        if backup_dir and backup_dir.exists():
            for p in sorted(backup_dir.glob("*.sqlite"), key=os.path.getmtime, reverse=True)[:30]:
                st = os.stat(p)
                items.append({
                    "name": p.name,
                    "size_bytes": st.st_size,
                    "created_at": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
                })
        return web.json_response({"backups": items})

    @require_auth
    async def handle_owner_music(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        players = []
        for g in getattr(self.bot, "guilds", []) or []:
            vc = getattr(g, "voice_client", None)
            if vc is not None:
                cur = getattr(vc, "current", None)
                players.append({
                    "guild_id": str(g.id),
                    "guild_name": g.name,
                    "playing": bool(getattr(vc, "playing", False)),
                    "paused": bool(getattr(vc, "paused", False)),
                    "track": getattr(cur, "title", None) if cur else None,
                })
        return web.json_response({"active_players": len(players), "players": players})

    @require_auth
    async def handle_owner_soul(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        import os
        cfg = self.bot.config
        return web.json_response({
            "enabled": bool(cfg.soul_enabled),
            "provider": cfg.soul_provider,
            "model": getattr(self.bot, "_soul_model_override", None) or cfg.soul_model,
            "providers": {
                "gemini": {
                    "configured": bool(cfg.gemini_api_key),
                    "model": cfg.soul_model,
                },
                "openai": {
                    "configured": bool(cfg.openai_api_key),
                    "model": cfg.openai_model,
                },
                "anthropic": {
                    "configured": bool(cfg.anthropic_api_key),
                    "model": cfg.anthropic_model,
                },
                "groq": {
                    "configured": bool(cfg.groq_api_key),
                    "model": cfg.groq_model,
                },
            },
        })

    @require_auth
    @require_csrf
    async def handle_owner_soul_update(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        
        provider = str(payload.get("provider", "")).strip().lower()
        model = str(payload.get("model", "")).strip()
        
        if provider and provider not in ("gemini", "openai", "anthropic", "groq"):
            return web.json_response({"error": "BadRequest", "message": "Invalid provider"}, status=400)
        
        if provider:
            self.bot.config.soul_provider = provider
        if model:
            if len(model) > 100:
                return web.json_response({"error": "BadRequest", "message": "Invalid model name"}, status=400)
            self.bot._soul_model_override = model  # type: ignore[attr-defined]
            # Also update the config model based on provider
            if provider == "openai":
                self.bot.config.openai_model = model
            elif provider == "anthropic":
                self.bot.config.anthropic_model = model
            elif provider == "groq":
                self.bot.config.groq_model = model
            else:
                self.bot.config.soul_model = model
        
        # Recreate provider with new settings
        from bot.services.ai.provider_factory import create_soul_provider
        self.bot.soul_provider = create_soul_provider(self.bot.config, session=self.bot.session)
        self.bot.soul_service.provider = self.bot.soul_provider
        
        return web.json_response({
            "status": "updated",
            "provider": self.bot.config.soul_provider,
            "model": getattr(self.bot, "_soul_model_override", None) or self.bot.config.soul_model,
        })

    @require_auth
    @require_csrf
    async def handle_owner_cog_reload(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cog = getattr(self.bot, "cogs", {}).get(name)
        if cog is None:
            return web.json_response({"error": "NotFound", "message": f"Cog '{name}' not found"}, status=404)
        ext = cog.__module__
        try:
            await self.bot.reload_extension(ext)
            return web.json_response({"status": "reloaded", "cog": name, "extension": ext})
        except Exception as exc:
            return web.json_response({"error": "ReloadFailed", "message": str(exc)}, status=500)

    @require_auth
    async def handle_owner_staff_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        mgr = self._get_staff_manager()
        if mgr.db is None:
            return web.json_response({"roles": [], "members": [], "invitations": [], "activity_logs": []})
        return web.json_response(await mgr.get_overview())

    @require_auth
    @require_csrf
    async def handle_owner_staff_invite(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        discord_id = str(payload.get("discord_id", "")).strip()
        role_name = str(payload.get("role_name", "Support Staff")).strip()
        try:
            inv = await self._get_staff_manager().create_invitation(discord_id, role_name, str(session.user_id))
            return web.json_response({"status": "invited", "invitation": inv})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_console(self, request: web.Request) -> web.Response:
        """Execute an allowlisted Owner Power Console command (no shell/eval/raw SQL)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        raw_cmd = str(payload.get("command", "")).strip()
        if not raw_cmd:
            return web.json_response({"error": "BadRequest", "message": "Command is required"}, status=400)

        from datetime import datetime, timezone
        ts = datetime.now(timezone.utc).isoformat()
        parts = raw_cmd.split()
        cmd_lower = raw_cmd.lower()

        output = ""
        if cmd_lower == "bot status":
            output = (
                f"Gateway: {'Connected' if getattr(self.bot, 'is_ready', lambda: False)() else 'Disconnected'} | "
                f"Latency: {round(float(getattr(self.bot, 'latency', 0.0)) * 1000)}ms | "
                f"Guilds: {len(getattr(self.bot, 'guilds', []) or [])} | "
                f"Cogs: {len(getattr(self.bot, 'cogs', {}) or {})}"
            )
        elif cmd_lower == "bot presence":
            output = f"Platform: {getattr(self.bot, 'presence_platform', 'desktop')} | Sync: {getattr(self.bot, '_presence_sync_state', 'unknown')}"
        elif cmd_lower == "database health":
            db = getattr(self.bot, "db", None)
            output = "SQLite DB: Connected (WAL)" if db is not None else "SQLite DB: Unavailable"
        elif cmd_lower == "vault verify":
            import os
            has_key = bool(os.getenv("VAULT_ENCRYPTION_KEY"))
            output = f"Vault Encryption Key: {'Configured' if has_key else 'Missing'}"
        elif cmd_lower == "security status":
            output = f"Maintenance Mode: {bool(getattr(self.bot, 'maintenance_mode', False))} | Owner IDs: {len(getattr(self.bot, 'owner_ids', []) or [])}"
        elif cmd_lower == "system diagnostics":
            import psutil, os
            proc = psutil.Process(os.getpid())
            output = f"PID: {os.getpid()} | CPU: {proc.cpu_percent(interval=0.05)}% | RSS: {round(proc.memory_info().rss / (1024 * 1024), 1)} MB"
        elif len(parts) == 3 and parts[0].lower() == "server" and parts[1].lower() == "inspect" and parts[2].isdigit():
            g = self.bot.get_guild(int(parts[2])) if hasattr(self.bot, "get_guild") else None
            output = f"Guild {g.name} ({g.id}) | Members: {g.member_count}" if g else f"Guild {parts[2]} not found."
        else:
            return web.json_response(
                {"error": "ForbiddenCommand", "message": f"Command '{raw_cmd}' is not in the allowlist."},
                status=400,
            )

        logger.info("Owner console executed by %s: %s", session.user_id, raw_cmd)
        return web.json_response({"status": "ok", "command": raw_cmd, "output": output, "timestamp": ts})

    @require_auth
    async def handle_owner_commands_registry(self, request: web.Request) -> web.Response:
        """List registered bot commands and their enabled state."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        cmds = [
            {"name": c.name, "cog": c.cog_name or "Core", "enabled": bool(getattr(c, "enabled", True))}
            for c in getattr(self.bot, "commands", [])
        ]
        cmds.sort(key=lambda x: x["name"])
        return web.json_response({"commands": cmds})

    @require_auth
    @require_csrf
    async def handle_owner_command_toggle(self, request: web.Request) -> web.Response:
        """Enable or disable a registered bot command."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", not cmd.enabled))
        cmd.enabled = enabled
        return web.json_response({"status": "updated", "name": cmd.name, "enabled": cmd.enabled})

    def _get_command_registry(self):
        from bot.services.command_registry import CommandNamingRegistry
        reg = getattr(self.bot, "_command_naming_registry", None)
        if reg is None:
            reg = CommandNamingRegistry(getattr(self.bot, "db", None))
            self.bot._command_naming_registry = reg  # type: ignore[attr-defined]
        return reg

    @require_auth
    @require_csrf
    async def handle_owner_command_rename(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        new_name = str(payload.get("new_name", "")).strip()
        try:
            res = await self._get_command_registry().set_rename(cmd.qualified_name, cmd.name, new_name)
            return web.json_response({"status": "renamed", **res})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_command_aliases(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        aliases = payload.get("aliases", [])
        if not isinstance(aliases, list):
            return web.json_response({"error": "BadRequest", "message": "aliases must be a list"}, status=400)
        try:
            saved = await self._get_command_registry().update_aliases(cmd.qualified_name, cmd.name, [str(a) for a in aliases])
            cmd.aliases = saved
            return web.json_response({"status": "updated", "name": cmd.name, "aliases": saved})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_emergency_lockdown(self, request: web.Request) -> web.Response:
        """Activate or deactivate global emergency lockdown (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", not getattr(self.bot, "_emergency_lockdown", False)))
        self.bot._emergency_lockdown = enabled  # type: ignore[attr-defined]
        self.bot.maintenance_mode = enabled  # type: ignore[attr-defined]
        logger.warning("EMERGENCY LOCKDOWN %s by owner %s", "ACTIVATED" if enabled else "DEACTIVATED", session.user_id)
        return web.json_response({"status": "updated", "emergency_lockdown": enabled, "maintenance_mode": enabled})

    def _get_repo_scanner(self):
        from bot.services.repo_intelligence import RepoIntelligenceScanner
        scanner = getattr(self.bot, "_repo_scanner", None)
        if scanner is None:
            scanner = RepoIntelligenceScanner()
            self.bot._repo_scanner = scanner  # type: ignore[attr-defined]
        return scanner

    @require_auth
    async def handle_owner_repo_intel_scan(self, request: web.Request) -> web.Response:
        """Run a read-only static AST + runtime repository scan (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        report = self._get_repo_scanner().scan(self.bot)
        return web.json_response(report)

    @require_auth
    @require_csrf
    async def handle_owner_repo_intel_decision(self, request: web.Request) -> web.Response:
        """Record owner decision (approved/rejected/saved) for a recommended command."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        decision = str(payload.get("decision", "")).strip().lower()
        if not name or decision not in ("approved", "rejected", "saved"):
            return web.json_response({"error": "BadRequest", "message": "Invalid name or decision"}, status=400)
        self._get_repo_scanner().set_decision(name, decision)
        return web.json_response({"status": "updated", "name": name, "decision": decision})

    def _get_ai_router(self):
        from bot.services.ai.router import MultiModelAIRouter
        router = getattr(self.bot, "_ai_router", None)
        if router is None:
            router = MultiModelAIRouter(getattr(self.bot, "db", None))
            self.bot._ai_router = router  # type: ignore[attr-defined]
        return router

    @require_auth
    async def handle_owner_ai_router(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response(await self._get_ai_router().get_overview())

    @require_auth
    @require_csrf
    async def handle_owner_ai_router_toggle(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        model_id = request.match_info.get("model_id", "").strip()
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", True))
        await self._get_ai_router().set_model_enabled(model_id, enabled)
        return web.json_response({"status": "updated", "model_id": model_id, "enabled": enabled})

    def _get_analytics_engine(self):
        from bot.services.analytics_engine import AnalyticsEngine
        eng = getattr(self.bot, "_analytics_engine", None)
        if eng is None:
            eng = AnalyticsEngine(getattr(self.bot, "db", None))
            self.bot._analytics_engine = eng  # type: ignore[attr-defined]
        return eng

    @require_auth
    async def handle_owner_analytics_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            days = int(request.query.get("days", "7"))
        except ValueError:
            days = 7
        return web.json_response(await self._get_analytics_engine().get_overview(days=days))

    @require_auth
    async def handle_owner_analytics_export(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        fmt = request.query.get("format", "json").lower().strip()
        try:
            days = int(request.query.get("days", "7"))
        except ValueError:
            days = 7
        eng = self._get_analytics_engine()
        if fmt == "csv":
            csv_text = await eng.export_csv(days=days)
            return web.Response(
                text=csv_text,
                content_type="text/csv",
                headers={"Content-Disposition": 'attachment; filename="krovex-analytics.csv"'},
            )
        return web.json_response(await eng.get_overview(days=days))

    def _get_dev_api_mgr(self):
        from bot.services.developer_api import DeveloperAPIManager
        mgr = getattr(self.bot, "_dev_api_mgr", None)
        if mgr is None:
            mgr = DeveloperAPIManager(getattr(self.bot, "db", None))
            self.bot._dev_api_mgr = mgr  # type: ignore[attr-defined]
        return mgr

    @require_auth
    async def handle_owner_api_keys_list(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response({"keys": await self._get_dev_api_mgr().list_keys()})

    @require_auth
    @require_csrf
    async def handle_owner_api_keys_create(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        if not name:
            return web.json_response({"error": "BadRequest", "message": "Key name is required"}, status=400)
        scopes = payload.get("scopes", ["server:read"])
        guild_id = payload.get("guild_id")
        res = await self._get_dev_api_mgr().create_key(name, [str(s) for s in scopes], str(session.user_id), guild_id=str(guild_id) if guild_id else None)
        return web.json_response(res)

    @require_auth
    @require_csrf
    async def handle_owner_api_keys_revoke(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        key_id = request.match_info.get("key_id", "")
        await self._get_dev_api_mgr().revoke_key(key_id)
        return web.json_response({"status": "revoked", "id": key_id})

    async def handle_v1_server_info(self, request: web.Request) -> web.Response:
        auth_hdr = request.headers.get("Authorization", "")
        token = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else ""
        key_info = await self._get_dev_api_mgr().authenticate_bearer(token)
        if not key_info:
            return web.json_response({"error": "Unauthorized", "message": "Invalid or revoked API key"}, status=401)
        guild_id = request.match_info.get("guild_id", "")
        if key_info.get("guild_id") and str(key_info["guild_id"]) != guild_id:
            return web.json_response({"error": "Forbidden", "message": "API key is not scoped to this guild"}, status=403)
        if "server:read" not in key_info.get("scopes", []):
            return web.json_response({"error": "Forbidden", "message": "Missing server:read scope"}, status=403)
        guild = self.bot.get_guild(int(guild_id)) if guild_id.isdigit() and hasattr(self.bot, "get_guild") else None
        if guild is None:
            return web.json_response({"error": "NotFound", "message": "Guild not found"}, status=404)
        return web.json_response({
            "id": str(guild.id),
            "name": guild.name,
            "member_count": guild.member_count,
            "channel_count": len(guild.channels),
            "role_count": len(guild.roles),
        })

    def _get_licensing_mgr(self):
        from bot.services.licensing import LicensingManager
        mgr = getattr(self.bot, "_licensing_mgr", None)
        if mgr is None:
            mgr = LicensingManager(getattr(self.bot, "db", None))
            self.bot._licensing_mgr = mgr  # type: ignore[attr-defined]
        return mgr

    @require_auth
    async def handle_owner_licensing_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response(await self._get_licensing_mgr().get_overview())

    @require_auth
    @require_csrf
    async def handle_owner_licensing_grant(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        guild_id = str(payload.get("guild_id", "")).strip()
        plan_id = str(payload.get("plan_id", "premium")).strip()
        days = payload.get("days")
        if not guild_id.isdigit():
            return web.json_response({"error": "BadRequest", "message": "guild_id must be numeric"}, status=400)
        try:
            res = await self._get_licensing_mgr().grant_plan(guild_id, plan_id, str(session.user_id), days=int(days) if days else None)
            return web.json_response({"status": "granted", **res})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_licensing_create_license(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        plan_id = str(payload.get("plan_id", "premium")).strip()
        guild_id = payload.get("guild_id")
        days = payload.get("days")
        res = await self._get_licensing_mgr().create_license(plan_id, str(session.user_id), guild_id=str(guild_id) if guild_id else None, days=int(days) if days else None)
        return web.json_response(res)

    @require_auth
    async def handle_guild_workflows_list(self, request: web.Request) -> web.Response:
        guild_id = request.match_info.get("guild_id", "")
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        db = getattr(self.bot, "db", None)
        if db is None:
            return web.json_response({"workflows": []})
        await db.execute(
            "CREATE TABLE IF NOT EXISTS guild_workflows (id TEXT PRIMARY KEY, guild_id TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, nodes_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        rows = await db.fetchall("SELECT id, name, enabled, nodes_json, updated_at FROM guild_workflows WHERE guild_id = ? ORDER BY updated_at DESC", (guild_id,))
        import json
        return web.json_response({"workflows": [{**dict(r), "enabled": bool(r["enabled"]), "nodes": json.loads(r["nodes_json"])} for r in rows]})

    @require_auth
    @require_csrf
    async def handle_guild_workflows_save(self, request: web.Request) -> web.Response:
        guild_id = request.match_info.get("guild_id", "")
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        nodes = payload.get("nodes", [])
        if not name or not isinstance(nodes, list):
            return web.json_response({"error": "BadRequest", "message": "name and nodes list are required"}, status=400)
        import json, secrets
        from datetime import datetime, timezone
        wf_id = str(payload.get("id") or secrets.token_hex(6))
        enabled = 1 if payload.get("enabled", True) else 0
        now = datetime.now(timezone.utc).isoformat()
        db = getattr(self.bot, "db", None)
        if db is not None:
            await db.execute(
                "CREATE TABLE IF NOT EXISTS guild_workflows (id TEXT PRIMARY KEY, guild_id TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, nodes_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            await db.execute(
                "INSERT INTO guild_workflows (id, guild_id, name, enabled, nodes_json, updated_at) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET name = excluded.name, enabled = excluded.enabled, nodes_json = excluded.nodes_json, updated_at = excluded.updated_at",
                (wf_id, guild_id, name[:80], enabled, json.dumps(nodes), now),
            )
        return web.json_response({"status": "saved", "id": wf_id, "name": name, "enabled": bool(enabled)})

    @require_auth
    @require_csrf
    async def handle_owner_staff_invitation_action(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        invite_id = request.match_info.get("invite_id", "")
        action = request.match_info.get("action", "")
        try:
            res = await self._get_staff_manager().update_invitation(invite_id, action, str(session.user_id))
            return web.json_response(res)
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_console(self, request: web.Request) -> web.Response:
        """Execute an allowlisted Owner Power Console command (no shell/eval/raw SQL)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        raw_cmd = str(payload.get("command", "")).strip()
        if not raw_cmd:
            return web.json_response({"error": "BadRequest", "message": "Command is required"}, status=400)

        from datetime import datetime, timezone
        ts = datetime.now(timezone.utc).isoformat()
        parts = raw_cmd.split()
        cmd_lower = raw_cmd.lower()

        output = ""
        if cmd_lower == "bot status":
            output = (
                f"Gateway: {'Connected' if getattr(self.bot, 'is_ready', lambda: False)() else 'Disconnected'} | "
                f"Latency: {round(float(getattr(self.bot, 'latency', 0.0)) * 1000)}ms | "
                f"Guilds: {len(getattr(self.bot, 'guilds', []) or [])} | "
                f"Cogs: {len(getattr(self.bot, 'cogs', {}) or {})}"
            )
        elif cmd_lower == "bot presence":
            output = f"Platform: {getattr(self.bot, 'presence_platform', 'desktop')} | Sync: {getattr(self.bot, '_presence_sync_state', 'unknown')}"
        elif cmd_lower == "database health":
            db = getattr(self.bot, "db", None)
            output = "SQLite DB: Connected (WAL)" if db is not None else "SQLite DB: Unavailable"
        elif cmd_lower == "vault verify":
            import os
            has_key = bool(os.getenv("VAULT_ENCRYPTION_KEY"))
            output = f"Vault Encryption Key: {'Configured' if has_key else 'Missing'}"
        elif cmd_lower == "security status":
            output = f"Maintenance Mode: {bool(getattr(self.bot, 'maintenance_mode', False))} | Owner IDs: {len(getattr(self.bot, 'owner_ids', []) or [])}"
        elif cmd_lower == "system diagnostics":
            import psutil, os
            proc = psutil.Process(os.getpid())
            output = f"PID: {os.getpid()} | CPU: {proc.cpu_percent(interval=0.05)}% | RSS: {round(proc.memory_info().rss / (1024 * 1024), 1)} MB"
        elif len(parts) == 3 and parts[0].lower() == "server" and parts[1].lower() == "inspect" and parts[2].isdigit():
            g = self.bot.get_guild(int(parts[2])) if hasattr(self.bot, "get_guild") else None
            output = f"Guild {g.name} ({g.id}) | Members: {g.member_count}" if g else f"Guild {parts[2]} not found."
        else:
            return web.json_response(
                {"error": "ForbiddenCommand", "message": f"Command '{raw_cmd}' is not in the allowlist."},
                status=400,
            )

        logger.info("Owner console executed by %s: %s", session.user_id, raw_cmd)
        return web.json_response({"status": "ok", "command": raw_cmd, "output": output, "timestamp": ts})

    @require_auth
    async def handle_owner_commands_registry(self, request: web.Request) -> web.Response:
        """List registered bot commands and their enabled state."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        cmds = [
            {"name": c.name, "cog": c.cog_name or "Core", "enabled": bool(getattr(c, "enabled", True))}
            for c in getattr(self.bot, "commands", [])
        ]
        cmds.sort(key=lambda x: x["name"])
        return web.json_response({"commands": cmds})

    @require_auth
    @require_csrf
    async def handle_owner_command_toggle(self, request: web.Request) -> web.Response:
        """Enable or disable a registered bot command."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", not cmd.enabled))
        cmd.enabled = enabled
        return web.json_response({"status": "updated", "name": cmd.name, "enabled": cmd.enabled})

    def _get_command_registry(self):
        from bot.services.command_registry import CommandNamingRegistry
        reg = getattr(self.bot, "_command_naming_registry", None)
        if reg is None:
            reg = CommandNamingRegistry(getattr(self.bot, "db", None))
            self.bot._command_naming_registry = reg  # type: ignore[attr-defined]
        return reg

    @require_auth
    @require_csrf
    async def handle_owner_command_rename(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        new_name = str(payload.get("new_name", "")).strip()
        try:
            res = await self._get_command_registry().set_rename(cmd.qualified_name, cmd.name, new_name)
            return web.json_response({"status": "renamed", **res})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_command_aliases(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        aliases = payload.get("aliases", [])
        if not isinstance(aliases, list):
            return web.json_response({"error": "BadRequest", "message": "aliases must be a list"}, status=400)
        try:
            saved = await self._get_command_registry().update_aliases(cmd.qualified_name, cmd.name, [str(a) for a in aliases])
            cmd.aliases = saved
            return web.json_response({"status": "updated", "name": cmd.name, "aliases": saved})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_emergency_lockdown(self, request: web.Request) -> web.Response:
        """Activate or deactivate global emergency lockdown (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", not getattr(self.bot, "_emergency_lockdown", False)))
        self.bot._emergency_lockdown = enabled  # type: ignore[attr-defined]
        self.bot.maintenance_mode = enabled  # type: ignore[attr-defined]
        logger.warning("EMERGENCY LOCKDOWN %s by owner %s", "ACTIVATED" if enabled else "DEACTIVATED", session.user_id)
        return web.json_response({"status": "updated", "emergency_lockdown": enabled, "maintenance_mode": enabled})

    def _get_repo_scanner(self):
        from bot.services.repo_intelligence import RepoIntelligenceScanner
        scanner = getattr(self.bot, "_repo_scanner", None)
        if scanner is None:
            scanner = RepoIntelligenceScanner()
            self.bot._repo_scanner = scanner  # type: ignore[attr-defined]
        return scanner

    @require_auth
    async def handle_owner_repo_intel_scan(self, request: web.Request) -> web.Response:
        """Run a read-only static AST + runtime repository scan (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        report = self._get_repo_scanner().scan(self.bot)
        return web.json_response(report)

    @require_auth
    @require_csrf
    async def handle_owner_repo_intel_decision(self, request: web.Request) -> web.Response:
        """Record owner decision (approved/rejected/saved) for a recommended command."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        decision = str(payload.get("decision", "")).strip().lower()
        if not name or decision not in ("approved", "rejected", "saved"):
            return web.json_response({"error": "BadRequest", "message": "Invalid name or decision"}, status=400)
        self._get_repo_scanner().set_decision(name, decision)
        return web.json_response({"status": "updated", "name": name, "decision": decision})

    def _get_ai_router(self):
        from bot.services.ai.router import MultiModelAIRouter
        router = getattr(self.bot, "_ai_router", None)
        if router is None:
            router = MultiModelAIRouter(getattr(self.bot, "db", None))
            self.bot._ai_router = router  # type: ignore[attr-defined]
        return router

    @require_auth
    async def handle_owner_ai_router(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response(await self._get_ai_router().get_overview())

    @require_auth
    @require_csrf
    async def handle_owner_ai_router_toggle(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        model_id = request.match_info.get("model_id", "").strip()
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", True))
        await self._get_ai_router().set_model_enabled(model_id, enabled)
        return web.json_response({"status": "updated", "model_id": model_id, "enabled": enabled})

    def _get_analytics_engine(self):
        from bot.services.analytics_engine import AnalyticsEngine
        eng = getattr(self.bot, "_analytics_engine", None)
        if eng is None:
            eng = AnalyticsEngine(getattr(self.bot, "db", None))
            self.bot._analytics_engine = eng  # type: ignore[attr-defined]
        return eng

    @require_auth
    async def handle_owner_analytics_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            days = int(request.query.get("days", "7"))
        except ValueError:
            days = 7
        return web.json_response(await self._get_analytics_engine().get_overview(days=days))

    @require_auth
    async def handle_owner_analytics_export(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        fmt = request.query.get("format", "json").lower().strip()
        try:
            days = int(request.query.get("days", "7"))
        except ValueError:
            days = 7
        eng = self._get_analytics_engine()
        if fmt == "csv":
            csv_text = await eng.export_csv(days=days)
            return web.Response(
                text=csv_text,
                content_type="text/csv",
                headers={"Content-Disposition": 'attachment; filename="krovex-analytics.csv"'},
            )
        return web.json_response(await eng.get_overview(days=days))

    def _get_dev_api_mgr(self):
        from bot.services.developer_api import DeveloperAPIManager
        mgr = getattr(self.bot, "_dev_api_mgr", None)
        if mgr is None:
            mgr = DeveloperAPIManager(getattr(self.bot, "db", None))
            self.bot._dev_api_mgr = mgr  # type: ignore[attr-defined]
        return mgr

    @require_auth
    async def handle_owner_api_keys_list(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response({"keys": await self._get_dev_api_mgr().list_keys()})

    @require_auth
    @require_csrf
    async def handle_owner_api_keys_create(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        if not name:
            return web.json_response({"error": "BadRequest", "message": "Key name is required"}, status=400)
        scopes = payload.get("scopes", ["server:read"])
        guild_id = payload.get("guild_id")
        res = await self._get_dev_api_mgr().create_key(name, [str(s) for s in scopes], str(session.user_id), guild_id=str(guild_id) if guild_id else None)
        return web.json_response(res)

    @require_auth
    @require_csrf
    async def handle_owner_api_keys_revoke(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        key_id = request.match_info.get("key_id", "")
        await self._get_dev_api_mgr().revoke_key(key_id)
        return web.json_response({"status": "revoked", "id": key_id})

    async def handle_v1_server_info(self, request: web.Request) -> web.Response:
        auth_hdr = request.headers.get("Authorization", "")
        token = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else ""
        key_info = await self._get_dev_api_mgr().authenticate_bearer(token)
        if not key_info:
            return web.json_response({"error": "Unauthorized", "message": "Invalid or revoked API key"}, status=401)
        guild_id = request.match_info.get("guild_id", "")
        if key_info.get("guild_id") and str(key_info["guild_id"]) != guild_id:
            return web.json_response({"error": "Forbidden", "message": "API key is not scoped to this guild"}, status=403)
        if "server:read" not in key_info.get("scopes", []):
            return web.json_response({"error": "Forbidden", "message": "Missing server:read scope"}, status=403)
        guild = self.bot.get_guild(int(guild_id)) if guild_id.isdigit() and hasattr(self.bot, "get_guild") else None
        if guild is None:
            return web.json_response({"error": "NotFound", "message": "Guild not found"}, status=404)
        return web.json_response({
            "id": str(guild.id),
            "name": guild.name,
            "member_count": guild.member_count,
            "channel_count": len(guild.channels),
            "role_count": len(guild.roles),
        })

    def _get_licensing_mgr(self):
        from bot.services.licensing import LicensingManager
        mgr = getattr(self.bot, "_licensing_mgr", None)
        if mgr is None:
            mgr = LicensingManager(getattr(self.bot, "db", None))
            self.bot._licensing_mgr = mgr  # type: ignore[attr-defined]
        return mgr

    @require_auth
    async def handle_owner_licensing_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response(await self._get_licensing_mgr().get_overview())

    @require_auth
    @require_csrf
    async def handle_owner_licensing_grant(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        guild_id = str(payload.get("guild_id", "")).strip()
        plan_id = str(payload.get("plan_id", "premium")).strip()
        days = payload.get("days")
        if not guild_id.isdigit():
            return web.json_response({"error": "BadRequest", "message": "guild_id must be numeric"}, status=400)
        try:
            res = await self._get_licensing_mgr().grant_plan(guild_id, plan_id, str(session.user_id), days=int(days) if days else None)
            return web.json_response({"status": "granted", **res})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_licensing_create_license(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        plan_id = str(payload.get("plan_id", "premium")).strip()
        guild_id = payload.get("guild_id")
        days = payload.get("days")
        res = await self._get_licensing_mgr().create_license(plan_id, str(session.user_id), guild_id=str(guild_id) if guild_id else None, days=int(days) if days else None)
        return web.json_response(res)

    @require_auth
    async def handle_guild_workflows_list(self, request: web.Request) -> web.Response:
        guild_id = request.match_info.get("guild_id", "")
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        db = getattr(self.bot, "db", None)
        if db is None:
            return web.json_response({"workflows": []})
        await db.execute(
            "CREATE TABLE IF NOT EXISTS guild_workflows (id TEXT PRIMARY KEY, guild_id TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, nodes_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        rows = await db.fetchall("SELECT id, name, enabled, nodes_json, updated_at FROM guild_workflows WHERE guild_id = ? ORDER BY updated_at DESC", (guild_id,))
        import json
        return web.json_response({"workflows": [{**dict(r), "enabled": bool(r["enabled"]), "nodes": json.loads(r["nodes_json"])} for r in rows]})

    @require_auth
    @require_csrf
    async def handle_guild_workflows_save(self, request: web.Request) -> web.Response:
        guild_id = request.match_info.get("guild_id", "")
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        nodes = payload.get("nodes", [])
        if not name or not isinstance(nodes, list):
            return web.json_response({"error": "BadRequest", "message": "name and nodes list are required"}, status=400)
        import json, secrets
        from datetime import datetime, timezone
        wf_id = str(payload.get("id") or secrets.token_hex(6))
        enabled = 1 if payload.get("enabled", True) else 0
        now = datetime.now(timezone.utc).isoformat()
        db = getattr(self.bot, "db", None)
        if db is not None:
            await db.execute(
                "CREATE TABLE IF NOT EXISTS guild_workflows (id TEXT PRIMARY KEY, guild_id TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, nodes_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            await db.execute(
                "INSERT INTO guild_workflows (id, guild_id, name, enabled, nodes_json, updated_at) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET name = excluded.name, enabled = excluded.enabled, nodes_json = excluded.nodes_json, updated_at = excluded.updated_at",
                (wf_id, guild_id, name[:80], enabled, json.dumps(nodes), now),
            )
        return web.json_response({"status": "saved", "id": wf_id, "name": name, "enabled": bool(enabled)})

    @require_auth
    @require_csrf
    async def handle_owner_staff_member_role(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        discord_id = request.match_info.get("discord_id", "")
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        role_name = str(payload.get("role_name", "")).strip()
        try:
            await self._get_staff_manager().update_member_role(discord_id, role_name, str(session.user_id))
            return web.json_response({"status": "updated"})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_console(self, request: web.Request) -> web.Response:
        """Execute an allowlisted Owner Power Console command (no shell/eval/raw SQL)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        raw_cmd = str(payload.get("command", "")).strip()
        if not raw_cmd:
            return web.json_response({"error": "BadRequest", "message": "Command is required"}, status=400)

        from datetime import datetime, timezone
        ts = datetime.now(timezone.utc).isoformat()
        parts = raw_cmd.split()
        cmd_lower = raw_cmd.lower()

        output = ""
        if cmd_lower == "bot status":
            output = (
                f"Gateway: {'Connected' if getattr(self.bot, 'is_ready', lambda: False)() else 'Disconnected'} | "
                f"Latency: {round(float(getattr(self.bot, 'latency', 0.0)) * 1000)}ms | "
                f"Guilds: {len(getattr(self.bot, 'guilds', []) or [])} | "
                f"Cogs: {len(getattr(self.bot, 'cogs', {}) or {})}"
            )
        elif cmd_lower == "bot presence":
            output = f"Platform: {getattr(self.bot, 'presence_platform', 'desktop')} | Sync: {getattr(self.bot, '_presence_sync_state', 'unknown')}"
        elif cmd_lower == "database health":
            db = getattr(self.bot, "db", None)
            output = "SQLite DB: Connected (WAL)" if db is not None else "SQLite DB: Unavailable"
        elif cmd_lower == "vault verify":
            import os
            has_key = bool(os.getenv("VAULT_ENCRYPTION_KEY"))
            output = f"Vault Encryption Key: {'Configured' if has_key else 'Missing'}"
        elif cmd_lower == "security status":
            output = f"Maintenance Mode: {bool(getattr(self.bot, 'maintenance_mode', False))} | Owner IDs: {len(getattr(self.bot, 'owner_ids', []) or [])}"
        elif cmd_lower == "system diagnostics":
            import psutil, os
            proc = psutil.Process(os.getpid())
            output = f"PID: {os.getpid()} | CPU: {proc.cpu_percent(interval=0.05)}% | RSS: {round(proc.memory_info().rss / (1024 * 1024), 1)} MB"
        elif len(parts) == 3 and parts[0].lower() == "server" and parts[1].lower() == "inspect" and parts[2].isdigit():
            g = self.bot.get_guild(int(parts[2])) if hasattr(self.bot, "get_guild") else None
            output = f"Guild {g.name} ({g.id}) | Members: {g.member_count}" if g else f"Guild {parts[2]} not found."
        else:
            return web.json_response(
                {"error": "ForbiddenCommand", "message": f"Command '{raw_cmd}' is not in the allowlist."},
                status=400,
            )

        logger.info("Owner console executed by %s: %s", session.user_id, raw_cmd)
        return web.json_response({"status": "ok", "command": raw_cmd, "output": output, "timestamp": ts})

    @require_auth
    async def handle_owner_commands_registry(self, request: web.Request) -> web.Response:
        """List registered bot commands and their enabled state."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        cmds = [
            {"name": c.name, "cog": c.cog_name or "Core", "enabled": bool(getattr(c, "enabled", True))}
            for c in getattr(self.bot, "commands", [])
        ]
        cmds.sort(key=lambda x: x["name"])
        return web.json_response({"commands": cmds})

    @require_auth
    @require_csrf
    async def handle_owner_command_toggle(self, request: web.Request) -> web.Response:
        """Enable or disable a registered bot command."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", not cmd.enabled))
        cmd.enabled = enabled
        return web.json_response({"status": "updated", "name": cmd.name, "enabled": cmd.enabled})

    def _get_command_registry(self):
        from bot.services.command_registry import CommandNamingRegistry
        reg = getattr(self.bot, "_command_naming_registry", None)
        if reg is None:
            reg = CommandNamingRegistry(getattr(self.bot, "db", None))
            self.bot._command_naming_registry = reg  # type: ignore[attr-defined]
        return reg

    @require_auth
    @require_csrf
    async def handle_owner_command_rename(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        new_name = str(payload.get("new_name", "")).strip()
        try:
            res = await self._get_command_registry().set_rename(cmd.qualified_name, cmd.name, new_name)
            return web.json_response({"status": "renamed", **res})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_command_aliases(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        aliases = payload.get("aliases", [])
        if not isinstance(aliases, list):
            return web.json_response({"error": "BadRequest", "message": "aliases must be a list"}, status=400)
        try:
            saved = await self._get_command_registry().update_aliases(cmd.qualified_name, cmd.name, [str(a) for a in aliases])
            cmd.aliases = saved
            return web.json_response({"status": "updated", "name": cmd.name, "aliases": saved})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_emergency_lockdown(self, request: web.Request) -> web.Response:
        """Activate or deactivate global emergency lockdown (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", not getattr(self.bot, "_emergency_lockdown", False)))
        self.bot._emergency_lockdown = enabled  # type: ignore[attr-defined]
        self.bot.maintenance_mode = enabled  # type: ignore[attr-defined]
        logger.warning("EMERGENCY LOCKDOWN %s by owner %s", "ACTIVATED" if enabled else "DEACTIVATED", session.user_id)
        return web.json_response({"status": "updated", "emergency_lockdown": enabled, "maintenance_mode": enabled})

    def _get_repo_scanner(self):
        from bot.services.repo_intelligence import RepoIntelligenceScanner
        scanner = getattr(self.bot, "_repo_scanner", None)
        if scanner is None:
            scanner = RepoIntelligenceScanner()
            self.bot._repo_scanner = scanner  # type: ignore[attr-defined]
        return scanner

    @require_auth
    async def handle_owner_repo_intel_scan(self, request: web.Request) -> web.Response:
        """Run a read-only static AST + runtime repository scan (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        report = self._get_repo_scanner().scan(self.bot)
        return web.json_response(report)

    @require_auth
    @require_csrf
    async def handle_owner_repo_intel_decision(self, request: web.Request) -> web.Response:
        """Record owner decision (approved/rejected/saved) for a recommended command."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        decision = str(payload.get("decision", "")).strip().lower()
        if not name or decision not in ("approved", "rejected", "saved"):
            return web.json_response({"error": "BadRequest", "message": "Invalid name or decision"}, status=400)
        self._get_repo_scanner().set_decision(name, decision)
        return web.json_response({"status": "updated", "name": name, "decision": decision})

    def _get_ai_router(self):
        from bot.services.ai.router import MultiModelAIRouter
        router = getattr(self.bot, "_ai_router", None)
        if router is None:
            router = MultiModelAIRouter(getattr(self.bot, "db", None))
            self.bot._ai_router = router  # type: ignore[attr-defined]
        return router

    @require_auth
    async def handle_owner_ai_router(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response(await self._get_ai_router().get_overview())

    @require_auth
    @require_csrf
    async def handle_owner_ai_router_toggle(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        model_id = request.match_info.get("model_id", "").strip()
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", True))
        await self._get_ai_router().set_model_enabled(model_id, enabled)
        return web.json_response({"status": "updated", "model_id": model_id, "enabled": enabled})

    def _get_analytics_engine(self):
        from bot.services.analytics_engine import AnalyticsEngine
        eng = getattr(self.bot, "_analytics_engine", None)
        if eng is None:
            eng = AnalyticsEngine(getattr(self.bot, "db", None))
            self.bot._analytics_engine = eng  # type: ignore[attr-defined]
        return eng

    @require_auth
    async def handle_owner_analytics_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            days = int(request.query.get("days", "7"))
        except ValueError:
            days = 7
        return web.json_response(await self._get_analytics_engine().get_overview(days=days))

    @require_auth
    async def handle_owner_analytics_export(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        fmt = request.query.get("format", "json").lower().strip()
        try:
            days = int(request.query.get("days", "7"))
        except ValueError:
            days = 7
        eng = self._get_analytics_engine()
        if fmt == "csv":
            csv_text = await eng.export_csv(days=days)
            return web.Response(
                text=csv_text,
                content_type="text/csv",
                headers={"Content-Disposition": 'attachment; filename="krovex-analytics.csv"'},
            )
        return web.json_response(await eng.get_overview(days=days))

    def _get_dev_api_mgr(self):
        from bot.services.developer_api import DeveloperAPIManager
        mgr = getattr(self.bot, "_dev_api_mgr", None)
        if mgr is None:
            mgr = DeveloperAPIManager(getattr(self.bot, "db", None))
            self.bot._dev_api_mgr = mgr  # type: ignore[attr-defined]
        return mgr

    @require_auth
    async def handle_owner_api_keys_list(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response({"keys": await self._get_dev_api_mgr().list_keys()})

    @require_auth
    @require_csrf
    async def handle_owner_api_keys_create(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        if not name:
            return web.json_response({"error": "BadRequest", "message": "Key name is required"}, status=400)
        scopes = payload.get("scopes", ["server:read"])
        guild_id = payload.get("guild_id")
        res = await self._get_dev_api_mgr().create_key(name, [str(s) for s in scopes], str(session.user_id), guild_id=str(guild_id) if guild_id else None)
        return web.json_response(res)

    @require_auth
    @require_csrf
    async def handle_owner_api_keys_revoke(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        key_id = request.match_info.get("key_id", "")
        await self._get_dev_api_mgr().revoke_key(key_id)
        return web.json_response({"status": "revoked", "id": key_id})

    async def handle_v1_server_info(self, request: web.Request) -> web.Response:
        auth_hdr = request.headers.get("Authorization", "")
        token = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else ""
        key_info = await self._get_dev_api_mgr().authenticate_bearer(token)
        if not key_info:
            return web.json_response({"error": "Unauthorized", "message": "Invalid or revoked API key"}, status=401)
        guild_id = request.match_info.get("guild_id", "")
        if key_info.get("guild_id") and str(key_info["guild_id"]) != guild_id:
            return web.json_response({"error": "Forbidden", "message": "API key is not scoped to this guild"}, status=403)
        if "server:read" not in key_info.get("scopes", []):
            return web.json_response({"error": "Forbidden", "message": "Missing server:read scope"}, status=403)
        guild = self.bot.get_guild(int(guild_id)) if guild_id.isdigit() and hasattr(self.bot, "get_guild") else None
        if guild is None:
            return web.json_response({"error": "NotFound", "message": "Guild not found"}, status=404)
        return web.json_response({
            "id": str(guild.id),
            "name": guild.name,
            "member_count": guild.member_count,
            "channel_count": len(guild.channels),
            "role_count": len(guild.roles),
        })

    def _get_licensing_mgr(self):
        from bot.services.licensing import LicensingManager
        mgr = getattr(self.bot, "_licensing_mgr", None)
        if mgr is None:
            mgr = LicensingManager(getattr(self.bot, "db", None))
            self.bot._licensing_mgr = mgr  # type: ignore[attr-defined]
        return mgr

    @require_auth
    async def handle_owner_licensing_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response(await self._get_licensing_mgr().get_overview())

    @require_auth
    @require_csrf
    async def handle_owner_licensing_grant(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        guild_id = str(payload.get("guild_id", "")).strip()
        plan_id = str(payload.get("plan_id", "premium")).strip()
        days = payload.get("days")
        if not guild_id.isdigit():
            return web.json_response({"error": "BadRequest", "message": "guild_id must be numeric"}, status=400)
        try:
            res = await self._get_licensing_mgr().grant_plan(guild_id, plan_id, str(session.user_id), days=int(days) if days else None)
            return web.json_response({"status": "granted", **res})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_licensing_create_license(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        plan_id = str(payload.get("plan_id", "premium")).strip()
        guild_id = payload.get("guild_id")
        days = payload.get("days")
        res = await self._get_licensing_mgr().create_license(plan_id, str(session.user_id), guild_id=str(guild_id) if guild_id else None, days=int(days) if days else None)
        return web.json_response(res)

    @require_auth
    async def handle_guild_workflows_list(self, request: web.Request) -> web.Response:
        guild_id = request.match_info.get("guild_id", "")
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        db = getattr(self.bot, "db", None)
        if db is None:
            return web.json_response({"workflows": []})
        await db.execute(
            "CREATE TABLE IF NOT EXISTS guild_workflows (id TEXT PRIMARY KEY, guild_id TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, nodes_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        rows = await db.fetchall("SELECT id, name, enabled, nodes_json, updated_at FROM guild_workflows WHERE guild_id = ? ORDER BY updated_at DESC", (guild_id,))
        import json
        return web.json_response({"workflows": [{**dict(r), "enabled": bool(r["enabled"]), "nodes": json.loads(r["nodes_json"])} for r in rows]})

    @require_auth
    @require_csrf
    async def handle_guild_workflows_save(self, request: web.Request) -> web.Response:
        guild_id = request.match_info.get("guild_id", "")
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        nodes = payload.get("nodes", [])
        if not name or not isinstance(nodes, list):
            return web.json_response({"error": "BadRequest", "message": "name and nodes list are required"}, status=400)
        import json, secrets
        from datetime import datetime, timezone
        wf_id = str(payload.get("id") or secrets.token_hex(6))
        enabled = 1 if payload.get("enabled", True) else 0
        now = datetime.now(timezone.utc).isoformat()
        db = getattr(self.bot, "db", None)
        if db is not None:
            await db.execute(
                "CREATE TABLE IF NOT EXISTS guild_workflows (id TEXT PRIMARY KEY, guild_id TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, nodes_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            await db.execute(
                "INSERT INTO guild_workflows (id, guild_id, name, enabled, nodes_json, updated_at) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET name = excluded.name, enabled = excluded.enabled, nodes_json = excluded.nodes_json, updated_at = excluded.updated_at",
                (wf_id, guild_id, name[:80], enabled, json.dumps(nodes), now),
            )
        return web.json_response({"status": "saved", "id": wf_id, "name": name, "enabled": bool(enabled)})

    @require_auth
    @require_csrf
    async def handle_owner_staff_member_status(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        discord_id = request.match_info.get("discord_id", "")
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        status_val = str(payload.get("status", "")).strip()
        try:
            await self._get_staff_manager().update_member_status(discord_id, status_val, str(session.user_id))
            return web.json_response({"status": "updated"})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_console(self, request: web.Request) -> web.Response:
        """Execute an allowlisted Owner Power Console command (no shell/eval/raw SQL)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        raw_cmd = str(payload.get("command", "")).strip()
        if not raw_cmd:
            return web.json_response({"error": "BadRequest", "message": "Command is required"}, status=400)

        from datetime import datetime, timezone
        ts = datetime.now(timezone.utc).isoformat()
        parts = raw_cmd.split()
        cmd_lower = raw_cmd.lower()

        output = ""
        if cmd_lower == "bot status":
            output = (
                f"Gateway: {'Connected' if getattr(self.bot, 'is_ready', lambda: False)() else 'Disconnected'} | "
                f"Latency: {round(float(getattr(self.bot, 'latency', 0.0)) * 1000)}ms | "
                f"Guilds: {len(getattr(self.bot, 'guilds', []) or [])} | "
                f"Cogs: {len(getattr(self.bot, 'cogs', {}) or {})}"
            )
        elif cmd_lower == "bot presence":
            output = f"Platform: {getattr(self.bot, 'presence_platform', 'desktop')} | Sync: {getattr(self.bot, '_presence_sync_state', 'unknown')}"
        elif cmd_lower == "database health":
            db = getattr(self.bot, "db", None)
            output = "SQLite DB: Connected (WAL)" if db is not None else "SQLite DB: Unavailable"
        elif cmd_lower == "vault verify":
            import os
            has_key = bool(os.getenv("VAULT_ENCRYPTION_KEY"))
            output = f"Vault Encryption Key: {'Configured' if has_key else 'Missing'}"
        elif cmd_lower == "security status":
            output = f"Maintenance Mode: {bool(getattr(self.bot, 'maintenance_mode', False))} | Owner IDs: {len(getattr(self.bot, 'owner_ids', []) or [])}"
        elif cmd_lower == "system diagnostics":
            import psutil, os
            proc = psutil.Process(os.getpid())
            output = f"PID: {os.getpid()} | CPU: {proc.cpu_percent(interval=0.05)}% | RSS: {round(proc.memory_info().rss / (1024 * 1024), 1)} MB"
        elif len(parts) == 3 and parts[0].lower() == "server" and parts[1].lower() == "inspect" and parts[2].isdigit():
            g = self.bot.get_guild(int(parts[2])) if hasattr(self.bot, "get_guild") else None
            output = f"Guild {g.name} ({g.id}) | Members: {g.member_count}" if g else f"Guild {parts[2]} not found."
        else:
            return web.json_response(
                {"error": "ForbiddenCommand", "message": f"Command '{raw_cmd}' is not in the allowlist."},
                status=400,
            )

        logger.info("Owner console executed by %s: %s", session.user_id, raw_cmd)
        return web.json_response({"status": "ok", "command": raw_cmd, "output": output, "timestamp": ts})

    @require_auth
    async def handle_owner_commands_registry(self, request: web.Request) -> web.Response:
        """List registered bot commands and their enabled state."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        cmds = [
            {"name": c.name, "cog": c.cog_name or "Core", "enabled": bool(getattr(c, "enabled", True))}
            for c in getattr(self.bot, "commands", [])
        ]
        cmds.sort(key=lambda x: x["name"])
        return web.json_response({"commands": cmds})

    @require_auth
    @require_csrf
    async def handle_owner_command_toggle(self, request: web.Request) -> web.Response:
        """Enable or disable a registered bot command."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", not cmd.enabled))
        cmd.enabled = enabled
        return web.json_response({"status": "updated", "name": cmd.name, "enabled": cmd.enabled})

    def _get_command_registry(self):
        from bot.services.command_registry import CommandNamingRegistry
        reg = getattr(self.bot, "_command_naming_registry", None)
        if reg is None:
            reg = CommandNamingRegistry(getattr(self.bot, "db", None))
            self.bot._command_naming_registry = reg  # type: ignore[attr-defined]
        return reg

    @require_auth
    @require_csrf
    async def handle_owner_command_rename(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        new_name = str(payload.get("new_name", "")).strip()
        try:
            res = await self._get_command_registry().set_rename(cmd.qualified_name, cmd.name, new_name)
            return web.json_response({"status": "renamed", **res})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_command_aliases(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        aliases = payload.get("aliases", [])
        if not isinstance(aliases, list):
            return web.json_response({"error": "BadRequest", "message": "aliases must be a list"}, status=400)
        try:
            saved = await self._get_command_registry().update_aliases(cmd.qualified_name, cmd.name, [str(a) for a in aliases])
            cmd.aliases = saved
            return web.json_response({"status": "updated", "name": cmd.name, "aliases": saved})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_emergency_lockdown(self, request: web.Request) -> web.Response:
        """Activate or deactivate global emergency lockdown (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", not getattr(self.bot, "_emergency_lockdown", False)))
        self.bot._emergency_lockdown = enabled  # type: ignore[attr-defined]
        self.bot.maintenance_mode = enabled  # type: ignore[attr-defined]
        logger.warning("EMERGENCY LOCKDOWN %s by owner %s", "ACTIVATED" if enabled else "DEACTIVATED", session.user_id)
        return web.json_response({"status": "updated", "emergency_lockdown": enabled, "maintenance_mode": enabled})

    def _get_repo_scanner(self):
        from bot.services.repo_intelligence import RepoIntelligenceScanner
        scanner = getattr(self.bot, "_repo_scanner", None)
        if scanner is None:
            scanner = RepoIntelligenceScanner()
            self.bot._repo_scanner = scanner  # type: ignore[attr-defined]
        return scanner

    @require_auth
    async def handle_owner_repo_intel_scan(self, request: web.Request) -> web.Response:
        """Run a read-only static AST + runtime repository scan (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        report = self._get_repo_scanner().scan(self.bot)
        return web.json_response(report)

    @require_auth
    @require_csrf
    async def handle_owner_repo_intel_decision(self, request: web.Request) -> web.Response:
        """Record owner decision (approved/rejected/saved) for a recommended command."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        decision = str(payload.get("decision", "")).strip().lower()
        if not name or decision not in ("approved", "rejected", "saved"):
            return web.json_response({"error": "BadRequest", "message": "Invalid name or decision"}, status=400)
        self._get_repo_scanner().set_decision(name, decision)
        return web.json_response({"status": "updated", "name": name, "decision": decision})

    def _get_ai_router(self):
        from bot.services.ai.router import MultiModelAIRouter
        router = getattr(self.bot, "_ai_router", None)
        if router is None:
            router = MultiModelAIRouter(getattr(self.bot, "db", None))
            self.bot._ai_router = router  # type: ignore[attr-defined]
        return router

    @require_auth
    async def handle_owner_ai_router(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response(await self._get_ai_router().get_overview())

    @require_auth
    @require_csrf
    async def handle_owner_ai_router_toggle(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        model_id = request.match_info.get("model_id", "").strip()
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", True))
        await self._get_ai_router().set_model_enabled(model_id, enabled)
        return web.json_response({"status": "updated", "model_id": model_id, "enabled": enabled})

    def _get_analytics_engine(self):
        from bot.services.analytics_engine import AnalyticsEngine
        eng = getattr(self.bot, "_analytics_engine", None)
        if eng is None:
            eng = AnalyticsEngine(getattr(self.bot, "db", None))
            self.bot._analytics_engine = eng  # type: ignore[attr-defined]
        return eng

    @require_auth
    async def handle_owner_analytics_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            days = int(request.query.get("days", "7"))
        except ValueError:
            days = 7
        return web.json_response(await self._get_analytics_engine().get_overview(days=days))

    @require_auth
    async def handle_owner_analytics_export(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        fmt = request.query.get("format", "json").lower().strip()
        try:
            days = int(request.query.get("days", "7"))
        except ValueError:
            days = 7
        eng = self._get_analytics_engine()
        if fmt == "csv":
            csv_text = await eng.export_csv(days=days)
            return web.Response(
                text=csv_text,
                content_type="text/csv",
                headers={"Content-Disposition": 'attachment; filename="krovex-analytics.csv"'},
            )
        return web.json_response(await eng.get_overview(days=days))

    def _get_dev_api_mgr(self):
        from bot.services.developer_api import DeveloperAPIManager
        mgr = getattr(self.bot, "_dev_api_mgr", None)
        if mgr is None:
            mgr = DeveloperAPIManager(getattr(self.bot, "db", None))
            self.bot._dev_api_mgr = mgr  # type: ignore[attr-defined]
        return mgr

    @require_auth
    async def handle_owner_api_keys_list(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response({"keys": await self._get_dev_api_mgr().list_keys()})

    @require_auth
    @require_csrf
    async def handle_owner_api_keys_create(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        if not name:
            return web.json_response({"error": "BadRequest", "message": "Key name is required"}, status=400)
        scopes = payload.get("scopes", ["server:read"])
        guild_id = payload.get("guild_id")
        res = await self._get_dev_api_mgr().create_key(name, [str(s) for s in scopes], str(session.user_id), guild_id=str(guild_id) if guild_id else None)
        return web.json_response(res)

    @require_auth
    @require_csrf
    async def handle_owner_api_keys_revoke(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        key_id = request.match_info.get("key_id", "")
        await self._get_dev_api_mgr().revoke_key(key_id)
        return web.json_response({"status": "revoked", "id": key_id})

    async def handle_v1_server_info(self, request: web.Request) -> web.Response:
        auth_hdr = request.headers.get("Authorization", "")
        token = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else ""
        key_info = await self._get_dev_api_mgr().authenticate_bearer(token)
        if not key_info:
            return web.json_response({"error": "Unauthorized", "message": "Invalid or revoked API key"}, status=401)
        guild_id = request.match_info.get("guild_id", "")
        if key_info.get("guild_id") and str(key_info["guild_id"]) != guild_id:
            return web.json_response({"error": "Forbidden", "message": "API key is not scoped to this guild"}, status=403)
        if "server:read" not in key_info.get("scopes", []):
            return web.json_response({"error": "Forbidden", "message": "Missing server:read scope"}, status=403)
        guild = self.bot.get_guild(int(guild_id)) if guild_id.isdigit() and hasattr(self.bot, "get_guild") else None
        if guild is None:
            return web.json_response({"error": "NotFound", "message": "Guild not found"}, status=404)
        return web.json_response({
            "id": str(guild.id),
            "name": guild.name,
            "member_count": guild.member_count,
            "channel_count": len(guild.channels),
            "role_count": len(guild.roles),
        })

    def _get_licensing_mgr(self):
        from bot.services.licensing import LicensingManager
        mgr = getattr(self.bot, "_licensing_mgr", None)
        if mgr is None:
            mgr = LicensingManager(getattr(self.bot, "db", None))
            self.bot._licensing_mgr = mgr  # type: ignore[attr-defined]
        return mgr

    @require_auth
    async def handle_owner_licensing_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response(await self._get_licensing_mgr().get_overview())

    @require_auth
    @require_csrf
    async def handle_owner_licensing_grant(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        guild_id = str(payload.get("guild_id", "")).strip()
        plan_id = str(payload.get("plan_id", "premium")).strip()
        days = payload.get("days")
        if not guild_id.isdigit():
            return web.json_response({"error": "BadRequest", "message": "guild_id must be numeric"}, status=400)
        try:
            res = await self._get_licensing_mgr().grant_plan(guild_id, plan_id, str(session.user_id), days=int(days) if days else None)
            return web.json_response({"status": "granted", **res})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_licensing_create_license(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        plan_id = str(payload.get("plan_id", "premium")).strip()
        guild_id = payload.get("guild_id")
        days = payload.get("days")
        res = await self._get_licensing_mgr().create_license(plan_id, str(session.user_id), guild_id=str(guild_id) if guild_id else None, days=int(days) if days else None)
        return web.json_response(res)

    @require_auth
    async def handle_guild_workflows_list(self, request: web.Request) -> web.Response:
        guild_id = request.match_info.get("guild_id", "")
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        db = getattr(self.bot, "db", None)
        if db is None:
            return web.json_response({"workflows": []})
        await db.execute(
            "CREATE TABLE IF NOT EXISTS guild_workflows (id TEXT PRIMARY KEY, guild_id TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, nodes_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        rows = await db.fetchall("SELECT id, name, enabled, nodes_json, updated_at FROM guild_workflows WHERE guild_id = ? ORDER BY updated_at DESC", (guild_id,))
        import json
        return web.json_response({"workflows": [{**dict(r), "enabled": bool(r["enabled"]), "nodes": json.loads(r["nodes_json"])} for r in rows]})

    @require_auth
    @require_csrf
    async def handle_guild_workflows_save(self, request: web.Request) -> web.Response:
        guild_id = request.match_info.get("guild_id", "")
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        nodes = payload.get("nodes", [])
        if not name or not isinstance(nodes, list):
            return web.json_response({"error": "BadRequest", "message": "name and nodes list are required"}, status=400)
        import json, secrets
        from datetime import datetime, timezone
        wf_id = str(payload.get("id") or secrets.token_hex(6))
        enabled = 1 if payload.get("enabled", True) else 0
        now = datetime.now(timezone.utc).isoformat()
        db = getattr(self.bot, "db", None)
        if db is not None:
            await db.execute(
                "CREATE TABLE IF NOT EXISTS guild_workflows (id TEXT PRIMARY KEY, guild_id TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, nodes_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            await db.execute(
                "INSERT INTO guild_workflows (id, guild_id, name, enabled, nodes_json, updated_at) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET name = excluded.name, enabled = excluded.enabled, nodes_json = excluded.nodes_json, updated_at = excluded.updated_at",
                (wf_id, guild_id, name[:80], enabled, json.dumps(nodes), now),
            )
        return web.json_response({"status": "saved", "id": wf_id, "name": name, "enabled": bool(enabled)})

    @require_auth
    @require_csrf
    async def handle_owner_staff_member_remove(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        discord_id = request.match_info.get("discord_id", "")
        try:
            await self._get_staff_manager().remove_member(discord_id, str(session.user_id))
            return web.json_response({"status": "removed"})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_console(self, request: web.Request) -> web.Response:
        """Execute an allowlisted Owner Power Console command (no shell/eval/raw SQL)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        raw_cmd = str(payload.get("command", "")).strip()
        if not raw_cmd:
            return web.json_response({"error": "BadRequest", "message": "Command is required"}, status=400)

        from datetime import datetime, timezone
        ts = datetime.now(timezone.utc).isoformat()
        parts = raw_cmd.split()
        cmd_lower = raw_cmd.lower()

        output = ""
        if cmd_lower == "bot status":
            output = (
                f"Gateway: {'Connected' if getattr(self.bot, 'is_ready', lambda: False)() else 'Disconnected'} | "
                f"Latency: {round(float(getattr(self.bot, 'latency', 0.0)) * 1000)}ms | "
                f"Guilds: {len(getattr(self.bot, 'guilds', []) or [])} | "
                f"Cogs: {len(getattr(self.bot, 'cogs', {}) or {})}"
            )
        elif cmd_lower == "bot presence":
            output = f"Platform: {getattr(self.bot, 'presence_platform', 'desktop')} | Sync: {getattr(self.bot, '_presence_sync_state', 'unknown')}"
        elif cmd_lower == "database health":
            db = getattr(self.bot, "db", None)
            output = "SQLite DB: Connected (WAL)" if db is not None else "SQLite DB: Unavailable"
        elif cmd_lower == "vault verify":
            import os
            has_key = bool(os.getenv("VAULT_ENCRYPTION_KEY"))
            output = f"Vault Encryption Key: {'Configured' if has_key else 'Missing'}"
        elif cmd_lower == "security status":
            output = f"Maintenance Mode: {bool(getattr(self.bot, 'maintenance_mode', False))} | Owner IDs: {len(getattr(self.bot, 'owner_ids', []) or [])}"
        elif cmd_lower == "system diagnostics":
            import psutil, os
            proc = psutil.Process(os.getpid())
            output = f"PID: {os.getpid()} | CPU: {proc.cpu_percent(interval=0.05)}% | RSS: {round(proc.memory_info().rss / (1024 * 1024), 1)} MB"
        elif len(parts) == 3 and parts[0].lower() == "server" and parts[1].lower() == "inspect" and parts[2].isdigit():
            g = self.bot.get_guild(int(parts[2])) if hasattr(self.bot, "get_guild") else None
            output = f"Guild {g.name} ({g.id}) | Members: {g.member_count}" if g else f"Guild {parts[2]} not found."
        else:
            return web.json_response(
                {"error": "ForbiddenCommand", "message": f"Command '{raw_cmd}' is not in the allowlist."},
                status=400,
            )

        logger.info("Owner console executed by %s: %s", session.user_id, raw_cmd)
        return web.json_response({"status": "ok", "command": raw_cmd, "output": output, "timestamp": ts})

    @require_auth
    async def handle_owner_commands_registry(self, request: web.Request) -> web.Response:
        """List registered bot commands and their enabled state."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        cmds = [
            {"name": c.name, "cog": c.cog_name or "Core", "enabled": bool(getattr(c, "enabled", True))}
            for c in getattr(self.bot, "commands", [])
        ]
        cmds.sort(key=lambda x: x["name"])
        return web.json_response({"commands": cmds})

    @require_auth
    @require_csrf
    async def handle_owner_command_toggle(self, request: web.Request) -> web.Response:
        """Enable or disable a registered bot command."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", not cmd.enabled))
        cmd.enabled = enabled
        return web.json_response({"status": "updated", "name": cmd.name, "enabled": cmd.enabled})

    def _get_command_registry(self):
        from bot.services.command_registry import CommandNamingRegistry
        reg = getattr(self.bot, "_command_naming_registry", None)
        if reg is None:
            reg = CommandNamingRegistry(getattr(self.bot, "db", None))
            self.bot._command_naming_registry = reg  # type: ignore[attr-defined]
        return reg

    @require_auth
    @require_csrf
    async def handle_owner_command_rename(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        new_name = str(payload.get("new_name", "")).strip()
        try:
            res = await self._get_command_registry().set_rename(cmd.qualified_name, cmd.name, new_name)
            return web.json_response({"status": "renamed", **res})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_command_aliases(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        name = request.match_info.get("name", "").strip()
        cmd = self.bot.get_command(name) if hasattr(self.bot, "get_command") else None
        if cmd is None:
            return web.json_response({"error": "NotFound", "message": f"Command '{name}' not found"}, status=404)
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        aliases = payload.get("aliases", [])
        if not isinstance(aliases, list):
            return web.json_response({"error": "BadRequest", "message": "aliases must be a list"}, status=400)
        try:
            saved = await self._get_command_registry().update_aliases(cmd.qualified_name, cmd.name, [str(a) for a in aliases])
            cmd.aliases = saved
            return web.json_response({"status": "updated", "name": cmd.name, "aliases": saved})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_emergency_lockdown(self, request: web.Request) -> web.Response:
        """Activate or deactivate global emergency lockdown (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", not getattr(self.bot, "_emergency_lockdown", False)))
        self.bot._emergency_lockdown = enabled  # type: ignore[attr-defined]
        self.bot.maintenance_mode = enabled  # type: ignore[attr-defined]
        logger.warning("EMERGENCY LOCKDOWN %s by owner %s", "ACTIVATED" if enabled else "DEACTIVATED", session.user_id)
        return web.json_response({"status": "updated", "emergency_lockdown": enabled, "maintenance_mode": enabled})

    def _get_repo_scanner(self):
        from bot.services.repo_intelligence import RepoIntelligenceScanner
        scanner = getattr(self.bot, "_repo_scanner", None)
        if scanner is None:
            scanner = RepoIntelligenceScanner()
            self.bot._repo_scanner = scanner  # type: ignore[attr-defined]
        return scanner

    @require_auth
    async def handle_owner_repo_intel_scan(self, request: web.Request) -> web.Response:
        """Run a read-only static AST + runtime repository scan (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        report = self._get_repo_scanner().scan(self.bot)
        return web.json_response(report)

    @require_auth
    @require_csrf
    async def handle_owner_repo_intel_decision(self, request: web.Request) -> web.Response:
        """Record owner decision (approved/rejected/saved) for a recommended command."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        decision = str(payload.get("decision", "")).strip().lower()
        if not name or decision not in ("approved", "rejected", "saved"):
            return web.json_response({"error": "BadRequest", "message": "Invalid name or decision"}, status=400)
        self._get_repo_scanner().set_decision(name, decision)
        return web.json_response({"status": "updated", "name": name, "decision": decision})

    def _get_ai_router(self):
        from bot.services.ai.router import MultiModelAIRouter
        router = getattr(self.bot, "_ai_router", None)
        if router is None:
            router = MultiModelAIRouter(getattr(self.bot, "db", None))
            self.bot._ai_router = router  # type: ignore[attr-defined]
        return router

    @require_auth
    async def handle_owner_ai_router(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response(await self._get_ai_router().get_overview())

    @require_auth
    @require_csrf
    async def handle_owner_ai_router_toggle(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        model_id = request.match_info.get("model_id", "").strip()
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        enabled = bool(payload.get("enabled", True))
        await self._get_ai_router().set_model_enabled(model_id, enabled)
        return web.json_response({"status": "updated", "model_id": model_id, "enabled": enabled})

    def _get_analytics_engine(self):
        from bot.services.analytics_engine import AnalyticsEngine
        eng = getattr(self.bot, "_analytics_engine", None)
        if eng is None:
            eng = AnalyticsEngine(getattr(self.bot, "db", None))
            self.bot._analytics_engine = eng  # type: ignore[attr-defined]
        return eng

    @require_auth
    async def handle_owner_analytics_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        try:
            days = int(request.query.get("days", "7"))
        except ValueError:
            days = 7
        return web.json_response(await self._get_analytics_engine().get_overview(days=days))

    @require_auth
    async def handle_owner_analytics_export(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        fmt = request.query.get("format", "json").lower().strip()
        try:
            days = int(request.query.get("days", "7"))
        except ValueError:
            days = 7
        eng = self._get_analytics_engine()
        if fmt == "csv":
            csv_text = await eng.export_csv(days=days)
            return web.Response(
                text=csv_text,
                content_type="text/csv",
                headers={"Content-Disposition": 'attachment; filename="krovex-analytics.csv"'},
            )
        return web.json_response(await eng.get_overview(days=days))

    def _get_dev_api_mgr(self):
        from bot.services.developer_api import DeveloperAPIManager
        mgr = getattr(self.bot, "_dev_api_mgr", None)
        if mgr is None:
            mgr = DeveloperAPIManager(getattr(self.bot, "db", None))
            self.bot._dev_api_mgr = mgr  # type: ignore[attr-defined]
        return mgr

    @require_auth
    async def handle_owner_api_keys_list(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response({"keys": await self._get_dev_api_mgr().list_keys()})

    @require_auth
    @require_csrf
    async def handle_owner_api_keys_create(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        if not name:
            return web.json_response({"error": "BadRequest", "message": "Key name is required"}, status=400)
        scopes = payload.get("scopes", ["server:read"])
        guild_id = payload.get("guild_id")
        res = await self._get_dev_api_mgr().create_key(name, [str(s) for s in scopes], str(session.user_id), guild_id=str(guild_id) if guild_id else None)
        return web.json_response(res)

    @require_auth
    @require_csrf
    async def handle_owner_api_keys_revoke(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        key_id = request.match_info.get("key_id", "")
        await self._get_dev_api_mgr().revoke_key(key_id)
        return web.json_response({"status": "revoked", "id": key_id})

    async def handle_v1_server_info(self, request: web.Request) -> web.Response:
        auth_hdr = request.headers.get("Authorization", "")
        token = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else ""
        key_info = await self._get_dev_api_mgr().authenticate_bearer(token)
        if not key_info:
            return web.json_response({"error": "Unauthorized", "message": "Invalid or revoked API key"}, status=401)
        guild_id = request.match_info.get("guild_id", "")
        if key_info.get("guild_id") and str(key_info["guild_id"]) != guild_id:
            return web.json_response({"error": "Forbidden", "message": "API key is not scoped to this guild"}, status=403)
        if "server:read" not in key_info.get("scopes", []):
            return web.json_response({"error": "Forbidden", "message": "Missing server:read scope"}, status=403)
        guild = self.bot.get_guild(int(guild_id)) if guild_id.isdigit() and hasattr(self.bot, "get_guild") else None
        if guild is None:
            return web.json_response({"error": "NotFound", "message": "Guild not found"}, status=404)
        return web.json_response({
            "id": str(guild.id),
            "name": guild.name,
            "member_count": guild.member_count,
            "channel_count": len(guild.channels),
            "role_count": len(guild.roles),
        })

    def _get_licensing_mgr(self):
        from bot.services.licensing import LicensingManager
        mgr = getattr(self.bot, "_licensing_mgr", None)
        if mgr is None:
            mgr = LicensingManager(getattr(self.bot, "db", None))
            self.bot._licensing_mgr = mgr  # type: ignore[attr-defined]
        return mgr

    @require_auth
    async def handle_owner_licensing_overview(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        return web.json_response(await self._get_licensing_mgr().get_overview())

    @require_auth
    @require_csrf
    async def handle_owner_licensing_grant(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        guild_id = str(payload.get("guild_id", "")).strip()
        plan_id = str(payload.get("plan_id", "premium")).strip()
        days = payload.get("days")
        if not guild_id.isdigit():
            return web.json_response({"error": "BadRequest", "message": "guild_id must be numeric"}, status=400)
        try:
            res = await self._get_licensing_mgr().grant_plan(guild_id, plan_id, str(session.user_id), days=int(days) if days else None)
            return web.json_response({"status": "granted", **res})
        except ValueError as exc:
            return web.json_response({"error": "BadRequest", "message": str(exc)}, status=400)

    @require_auth
    @require_csrf
    async def handle_owner_licensing_create_license(self, request: web.Request) -> web.Response:
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        session: Session = request[SESSION_KEY]  # type: ignore
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        plan_id = str(payload.get("plan_id", "premium")).strip()
        guild_id = payload.get("guild_id")
        days = payload.get("days")
        res = await self._get_licensing_mgr().create_license(plan_id, str(session.user_id), guild_id=str(guild_id) if guild_id else None, days=int(days) if days else None)
        return web.json_response(res)

    @require_auth
    async def handle_guild_workflows_list(self, request: web.Request) -> web.Response:
        guild_id = request.match_info.get("guild_id", "")
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        db = getattr(self.bot, "db", None)
        if db is None:
            return web.json_response({"workflows": []})
        await db.execute(
            "CREATE TABLE IF NOT EXISTS guild_workflows (id TEXT PRIMARY KEY, guild_id TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, nodes_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        rows = await db.fetchall("SELECT id, name, enabled, nodes_json, updated_at FROM guild_workflows WHERE guild_id = ? ORDER BY updated_at DESC", (guild_id,))
        import json
        return web.json_response({"workflows": [{**dict(r), "enabled": bool(r["enabled"]), "nodes": json.loads(r["nodes_json"])} for r in rows]})

    @require_auth
    @require_csrf
    async def handle_guild_workflows_save(self, request: web.Request) -> web.Response:
        guild_id = request.match_info.get("guild_id", "")
        err = await self._authorize_guild_request(request, guild_id)
        if err is not None:
            return err
        try:
            payload = await request.json()
        except Exception:
            payload = {}
        name = str(payload.get("name", "")).strip()
        nodes = payload.get("nodes", [])
        if not name or not isinstance(nodes, list):
            return web.json_response({"error": "BadRequest", "message": "name and nodes list are required"}, status=400)
        import json, secrets
        from datetime import datetime, timezone
        wf_id = str(payload.get("id") or secrets.token_hex(6))
        enabled = 1 if payload.get("enabled", True) else 0
        now = datetime.now(timezone.utc).isoformat()
        db = getattr(self.bot, "db", None)
        if db is not None:
            await db.execute(
                "CREATE TABLE IF NOT EXISTS guild_workflows (id TEXT PRIMARY KEY, guild_id TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1, nodes_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            await db.execute(
                "INSERT INTO guild_workflows (id, guild_id, name, enabled, nodes_json, updated_at) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET name = excluded.name, enabled = excluded.enabled, nodes_json = excluded.nodes_json, updated_at = excluded.updated_at",
                (wf_id, guild_id, name[:80], enabled, json.dumps(nodes), now),
            )
        return web.json_response({"status": "saved", "id": wf_id, "name": name, "enabled": bool(enabled)})

    async def handle_security_dashboard_page(self, request: web.Request) -> web.Response:
        """Serve the built-in bot dashboard (owner-only) with secure session/CSRF handling."""
        html = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>KROVEX Bot Dashboard</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
  :root { --bg:#F5F7FB; --card:#FFFFFF; --line:#E3E7EF; --text:#172033; --muted:#5B6475; --violet:#6D5CE7; --violet2:#4F46E5; --ok:#16A34A; --err:#DC2626; }
  *{box-sizing:border-box} body{margin:0;font-family:"Plus Jakarta Sans",system-ui,sans-serif;background:linear-gradient(180deg,#F7F8FC 0%,#F2F4FA 100%);color:var(--text);font-size:16px;line-height:1.5;overflow-x:hidden}
  body::before{content:"";position:fixed;inset:-10%;background:radial-gradient(circle at 15% 20%, rgba(109,92,231,.14), transparent 28%), radial-gradient(circle at 85% 15%, rgba(79,70,229,.10), transparent 24%);pointer-events:none;animation:bgFloat 10s ease-in-out infinite alternate}
  @keyframes bgFloat{from{transform:translateY(0px)}to{transform:translateY(18px)}}
  @keyframes fadeUp{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:translateY(0)}}
  @keyframes pulseDot{0%,100%{transform:scale(1);opacity:.7}50%{transform:scale(1.35);opacity:1}}
  @keyframes shimmer{0%{background-position:200% 0}100%{background-position:-200% 0}}
  @keyframes pop{0%{transform:scale(.96);opacity:.5}100%{transform:scale(1);opacity:1}}
  .wrap{max-width:1180px;margin:0 auto;padding:28px 24px;position:relative}
  .hdr{display:flex;justify-content:space-between;gap:16px;align-items:center;margin-bottom:20px;flex-wrap:wrap;animation:fadeUp .45s ease both}
  .brand{font-size:1.7rem;font-weight:800;letter-spacing:-.02em}.sub{color:var(--muted);font-size:1rem;margin-top:4px}
  .row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
  .card{background:rgba(255,255,255,.58);border:1px solid rgba(255,255,255,.76);border-radius:22px;padding:20px;box-shadow:0 14px 40px rgba(23,32,51,.08),inset 0 1px 0 rgba(255,255,255,.88);backdrop-filter:blur(22px) saturate(180%);-webkit-backdrop-filter:blur(22px) saturate(180%);animation:fadeUp .5s ease both;transition:transform .2s ease, box-shadow .2s ease}
  .card:hover{transform:translateY(-2px);box-shadow:0 18px 44px rgba(109,92,231,.12),inset 0 1px 0 rgba(255,255,255,.92)}
  .grid .card:nth-child(1){animation-delay:.05s}.grid .card:nth-child(2){animation-delay:.1s}.grid .card:nth-child(3){animation-delay:.15s}.grid .card:nth-child(4){animation-delay:.2s}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}
  .btn{appearance:none;border:1px solid rgba(255,255,255,.75);background:rgba(255,255,255,.52);backdrop-filter:blur(16px) saturate(160%);-webkit-backdrop-filter:blur(16px) saturate(160%);color:var(--text);padding:11px 16px;border-radius:14px;font:inherit;font-size:.96rem;font-weight:700;cursor:pointer;box-shadow:inset 0 1px 0 rgba(255,255,255,.85),0 6px 18px rgba(23,32,51,.05);transition:all .18s ease}
  .btn:hover{border-color:rgba(167,139,250,.75);background:rgba(255,255,255,.72);transform:translateY(-1px);box-shadow:inset 0 1px 0 rgba(255,255,255,.95),0 10px 24px rgba(109,92,231,.14)}
  .btn:active{transform:translateY(0)}
  .btn.primary{background:linear-gradient(135deg,rgba(109,92,231,.92),rgba(124,106,230,.88));border-color:rgba(255,255,255,.35);color:#fff;box-shadow:inset 0 1px 0 rgba(255,255,255,.35),0 8px 22px rgba(109,92,231,.25)}
  .btn.danger{background:rgba(254,242,242,.72);border-color:rgba(254,202,202,.85);color:#B91C1C}
  .btn:disabled{opacity:.6;cursor:not-allowed;transform:none}
  select,input{background:rgba(255,255,255,.58);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);color:var(--text);border:1px solid rgba(255,255,255,.75);border-radius:14px;padding:11px 12px;font:inherit;font-size:.95rem;min-width:240px;box-shadow:inset 0 1px 0 rgba(255,255,255,.85);transition:border-color .18s ease, box-shadow .18s ease}
  select:focus,input:focus{outline:none;border-color:#A78BFA;box-shadow:0 0 0 4px rgba(109,92,231,.14)}
  .pill{display:inline-flex;align-items:center;gap:8px;padding:7px 14px;border-radius:999px;background:rgba(241,238,255,.68);backdrop-filter:blur(14px);border:1px solid rgba(255,255,255,.7);box-shadow:inset 0 1px 0 rgba(255,255,255,.8);color:#4C3BCF;font-size:.86rem;font-weight:700}
  .pill::before{content:"";width:8px;height:8px;border-radius:999px;background:#8B7CF0;animation:pulseDot 1.8s ease-in-out infinite}
  .muted{color:var(--muted)} .ok{color:var(--ok)} .err{color:var(--err)}
  pre{margin:0;white-space:pre-wrap;word-break:break-word;font-size:.92rem;line-height:1.6;font-family:ui-monospace,SFMono-Regular,monospace}
  h3{margin:0 0 10px;font-size:1.05rem} .mt{margin-top:16px}
  .notice{padding:12px 14px;border-radius:12px;margin:12px 0;font-size:.96rem;animation:pop .2s ease}
  .notice.err{background:#FEF2F2;border:1px solid #FECACA;color:#991B1B}
  .notice.ok{background:#F0FDF4;border:1px solid #BBF7D0;color:#166534}
  .stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-top:14px}
  .stat{padding:14px;border:1px solid var(--line);border-radius:14px;background:#FCFCFF;transition:transform .18s ease}
  .stat:hover{transform:translateY(-2px)}
  .stat .k{font-size:.8rem;color:var(--muted);font-weight:700;text-transform:uppercase;letter-spacing:.04em}
  .stat .v{font-size:1.7rem;font-weight:800;margin-top:4px}
  .loading{background:linear-gradient(90deg,#f3f4f8 25%,#eceef6 37%,#f3f4f8 63%);background-size:400% 100%;animation:shimmer 1.2s infinite;border-radius:8px;color:transparent}
</style>
</head>
<body>
  <div class="wrap">
    <div class="hdr">
      <div>
        <div class="brand">KROVEX Bot Dashboard</div>
        <div class="sub">Built-in owner dashboard (served by the bot). Secure login, live security status, lockdown controls.</div>
      </div>
      <div class="row">
        <span class="pill" id="userPill">Not signed in</span>
        <a class="btn primary" id="loginBtn" href="/login?redirect=/dashboard/security">Sign in with Discord</a>
        <button class="btn" id="logoutBtn" onclick="logout()" style="display:none">Sign out</button>
      </div>
    </div>

    <div id="msg"></div>

    <div class="card">
      <div class="row" style="justify-content:space-between">
        <div class="row">
          <label for="guildSel"><strong>Server</strong></label>
          <select id="guildSel"><option value="">Select an owned server...</option></select>
          <button class="btn" onclick="loadGuilds()">Reload servers</button>
          <button class="btn primary" onclick="loadSec()">Refresh</button>
        </div>
        <div class="row">
          <button class="btn danger" onclick="doLockdown('lock')">Lockdown</button>
          <button class="btn" onclick="doLockdown('unlock')">Unlockdown</button>
          <span class="muted" id="refresh"><span style="display:inline-block;width:8px;height:8px;border-radius:999px;background:#22C55E;margin-right:6px;vertical-align:middle;animation:pulseDot 1.6s infinite"></span>Live refresh: 10s</span>
        </div>
      </div>
      <div class="stats">
        <div class="stat"><div class="k">Active modules</div><div class="v" id="statModules">-</div></div>
        <div class="stat"><div class="k">Open incidents</div><div class="v" id="statIncidents">-</div></div>
        <div class="stat"><div class="k">Log channel</div><div class="v" id="statLog" style="font-size:1rem">-</div></div>
        <div class="stat"><div class="k">Session</div><div class="v" id="statSession" style="font-size:1rem">-</div></div>
      </div>
    </div>

    <div class="grid mt">
      <div class="card">
        <h3>Protection Controls</h3>
        <div class="muted" style="margin-bottom:10px;font-size:.92rem">Toggle core protections and save (owner-only, CSRF protected).</div>
        <div id="toggles" style="display:grid;gap:10px"></div>
        <div class="row" style="margin-top:12px">
          <label class="muted" for="respLevel"><strong>Response level</strong></label>
          <select id="respLevel" style="min-width:160px">
            <option value="0">0 - Monitor</option>
            <option value="1">1 - Alert</option>
            <option value="2">2 - Contain</option>
            <option value="3">3 - Enforce</option>
            <option value="4">4 - Lockdown</option>
          </select>
          <button class="btn primary" onclick="saveSettings()">Save settings</button>
        </div>
      </div>
      <div class="card"><h3>Protection Settings (raw)</h3><pre id="status">Sign in and select a server.</pre></div>
      <div class="card"><h3>Recent Incidents</h3><pre id="incidents">-</pre></div>
      <div class="card"><h3>AutoMod Violations</h3><pre id="automod">-</pre></div>
      <div class="card"><h3>Moderation Cases</h3><pre id="cases">-</pre></div>
    </div>
    <div class="card" style="margin-top:16px">
      <div class="row" style="justify-content:space-between;margin-bottom:10px">
        <h3 style="margin:0">Server Template Export &amp; Snapshot Restore</h3>
        <div class="row">
          <button class="btn" onclick="captureTemplate()">📸 Capture Template</button>
          <button class="btn" onclick="exportTemplate()">⬇️ Export JSON</button>
          <button class="btn primary" onclick="restoreTemplate()">♻️ Restore Latest</button>
        </div>
      </div>
      <div id="templateInfo" class="muted">Loading latest server snapshot...</div>
    </div>
    <div class="card" style="margin-top:16px">
      <div class="row" style="justify-content:space-between;margin-bottom:10px">
        <h3 style="margin:0">Live Audit Logs &amp; Delivery Outbox</h3>
        <div class="row">
          <input id="logFilter" placeholder="Filter event (e.g. voice_mute, ban)" style="min-width:210px"/>
          <button class="btn" onclick="loadLogs()">Filter / Refresh</button>
          <button class="btn" id="muteLogsBtn" onclick="toggleSilentLogs()">Mute Log Notifications</button>
          <button class="btn primary" onclick="retryDeadLetters()">Retry Dead-Letters</button>
        </div>
      </div>
      <div id="outboxStats" class="muted" style="margin-bottom:10px">Outbox: -</div>
      <pre id="auditLogs">-</pre>
    </div>
  </div>
<script>
const SKEY='krovex_session_token';
let csrfToken=null;
function getToken(){ try{ return localStorage.getItem(SKEY); }catch(e){ return null; } }
function setToken(t){ try{ if(t) localStorage.setItem(SKEY,t); else localStorage.removeItem(SKEY);}catch(e){} }
function msg(text, kind='err'){ const el=document.getElementById('msg'); el.innerHTML = text ? `<div class="notice ${kind}">${escapeHtml(text)}</div>` : ''; }
function escapeHtml(s){ return String(s).replace(/[&<>"']/g, c=>({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c])); }
async function api(path, opts={}){
  const headers = Object.assign({'Content-Type':'application/json'}, opts.headers||{});
  const t = getToken(); if(t) headers['Authorization']='Bearer '+t;
  const method = (opts.method||'GET').toUpperCase();
  if(!['GET','HEAD','OPTIONS'].includes(method) && !headers['X-CSRF-Token']){
    if(!csrfToken) await fetchMe(true);
    if(csrfToken) headers['X-CSRF-Token']=csrfToken;
  }
  let r = await fetch(path, { ...opts, headers, credentials:'include' });
  let body = null; try{ body = await r.json(); }catch(e){}
  if(r.status===403 && body && /csrf/i.test(String(body.message||'')) && !opts._retried && !['GET','HEAD','OPTIONS'].includes(method)){
    await fetchMe(true);
    if(csrfToken){ headers['X-CSRF-Token']=csrfToken; return api(path, {...opts, headers, _retried:true}); }
  }
  if(r.status===401){ setToken(null); csrfToken=null; updateSessionUI(null); }
  return {ok:r.ok, status:r.status, body};
}
async function fetchMe(quiet){
  const r = await api('/api/auth/me', {method:'GET'});
  if(r.ok && r.body && r.body.user){ csrfToken = r.body.user.csrf_token || null; updateSessionUI(r.body.user); return r.body.user; }
  csrfToken=null; if(!quiet) updateSessionUI(null); return null;
}
function updateSessionUI(user){
  const pill=document.getElementById('userPill'); const login=document.getElementById('loginBtn'); const out=document.getElementById('logoutBtn');
  if(user){ pill.textContent = 'Signed in as ' + (user.username||'owner'); pill.style.background='#ECFDF5'; pill.style.color='#166534'; login.style.display='none'; out.style.display='inline-flex'; document.getElementById('statSession').textContent='Active'; }
  else { pill.textContent='Not signed in'; pill.style.background='#F1EEFF'; pill.style.color='#4C3BCF'; login.style.display='inline-flex'; out.style.display='none'; document.getElementById('statSession').textContent='Signed out'; }
}
async function handleHash(){
  const h = location.hash || '';
  const mH = h.match(/(?:^#|[&#])handoff=([^&]+)/);
  const mS = h.match(/(?:^#|[&#])session=([^&]+)/);
  if(mH || mS){
    history.replaceState(null,'',location.pathname+location.search);
  }
  if(mH){
    const code = decodeURIComponent(mH[1]);
    const r = await fetch('/api/auth/session/exchange', {method:'POST', credentials:'include', headers:{'Content-Type':'application/json'}, body: JSON.stringify({code})});
    const body = await r.json().catch(()=>null);
    if(r.ok && body && body.session_token){ setToken(body.session_token); msg('Signed in successfully.', 'ok'); return true; }
    if(mS){ setToken(decodeURIComponent(mS[1])); return true; }
    msg((body && body.message) || 'Sign-in could not be completed. Please try again.');
    return false;
  }
  if(mS){ setToken(decodeURIComponent(mS[1])); return true; }
  return false;
}
async function loadGuilds(){
  const me = await fetchMe(true);
  if(!me){ msg('Sign in to load your owner servers.'); return; }
  const r = await api('/api/auth/guilds');
  if(!r.ok){ msg((r.body&&r.body.message)||'Could not load servers.'); return; }
  const guilds = ((r.body&&r.body.guilds)||[]).filter(g=>g.owner);
  const sel = document.getElementById('guildSel');
  const cur = sel.value;
  sel.innerHTML = '<option value="">Select an owned server...</option>' + guilds.map(g=>`<option value="${g.id}">${escapeHtml(g.name||g.id)} (${g.id})</option>`).join('');
  if(cur && guilds.some(g=>String(g.id)===String(cur))) sel.value = cur;
  if(!guilds.length) msg('No owned servers found. The dashboard is owner-only and the bot must be in the server.', 'err');
  else msg('', 'ok');
}
function gid(){ return document.getElementById('guildSel').value.trim(); }
const TOGGLES = [
  ['anti_nuke','Anti-Nuke'],['anti_raid','Anti-Raid'],['anti_spam','Anti-Spam'],['anti_phishing','Anti-Phishing'],['anti_bot','Anti-Bot'],['anti_webhook','Anti-Webhook'],['auto_lockdown_enabled','Auto-Lockdown']
];
function renderToggles(settings){
  const wrap=document.getElementById('toggles');
  wrap.innerHTML = TOGGLES.map(([k,label])=>{
    const on = !!(settings||{})[k];
    return `<label style="display:flex;justify-content:space-between;gap:12px;align-items:center;padding:10px 12px;border:1px solid #E7EAF2;border-radius:12px;background:#FBFCFF">
      <span style="font-weight:600">${label}</span>
      <input type="checkbox" data-key="${k}" ${on?'checked':''} style="width:20px;height:20px;min-width:20px;accent-color:#6D5CE7;cursor:pointer">
    </label>`;
  }).join('');
  document.getElementById('respLevel').value = String((settings&&settings.response_level) ?? 3);
}
async function loadSec(){
  const g = gid(); if(!g){ return; }
  document.getElementById('status').classList.add('loading');
  const r = await api('/api/guilds/'+encodeURIComponent(g)+'/security');
  document.getElementById('status').classList.remove('loading');
  if(!r.ok){ msg((r.body&&r.body.message)||('Error loading security data ('+r.status+')')); if(r.status===401) msg('Session expired. Please sign in again.'); return; }
  const d = r.body || {};
  msg('', 'ok');
  document.getElementById('status').textContent = JSON.stringify(d.settings||{}, null, 2);
  document.getElementById('status').style.animation='pop .2s ease';
  document.getElementById('incidents').textContent = JSON.stringify((d.incidents||[]).slice(0,8), null, 2);
  document.getElementById('automod').textContent = JSON.stringify((d.automod_violations||[]).slice(0,8), null, 2);
  document.getElementById('cases').textContent = JSON.stringify((d.moderation_cases||[]).slice(0,8), null, 2);
  const settings = d.settings||{};
  renderToggles(settings);
  const modKeys=['anti_nuke','anti_raid','anti_spam','anti_phishing','anti_bot','anti_webhook'];
  const active = modKeys.filter(k=>!!settings[k]).length;
  const open = (d.incidents||[]).filter(i=>i.status!=='closed').length;
  document.getElementById('statModules').textContent = active + ' / ' + modKeys.length;
  document.getElementById('statIncidents').textContent = String(open);
  document.getElementById('statLog').textContent = settings.log_channel_id ? String(settings.log_channel_id) : 'Not set';
}
async function saveSettings(){
  const g = gid(); if(!g){ msg('Select a server first.'); return; }
  const payload = {};
  document.querySelectorAll('#toggles [data-key]').forEach(el=>{ payload[el.dataset.key] = !!el.checked; });
  payload.response_level = Number(document.getElementById('respLevel').value || 3);
  const r = await api('/api/guilds/'+encodeURIComponent(g)+'/security/settings', {method:'POST', body: JSON.stringify(payload)});
  if(!r.ok){ msg((r.body&&r.body.message)||('Failed to save settings ('+r.status+')')); return; }
  msg('Settings saved.', 'ok');
  await loadSec();
}
async function doLockdown(action){
  const g = gid(); if(!g){ msg('Select a server first.'); return; }
  if(!confirm((action==='lock'?'Enable':'Disable') + ' lockdown for this server?')) return;
  const r = await api('/api/guilds/'+encodeURIComponent(g)+'/security/lockdown', {method:'POST', body: JSON.stringify({action})});
  if(!r.ok){ msg((r.body&&r.body.message)||('Lockdown failed ('+r.status+')')); return; }
  msg((action==='lock'?'Lockdown enabled.':'Lockdown lifted.') + ' Channels updated: ' + ((r.body&&r.body.channels_updated) ?? 0), 'ok');
  await loadSec();
}
async function logout(){
  if(!confirm('Sign out of KROVEX dashboard?')) return;
  await api('/logout', {method:'POST'});
  setToken(null); csrfToken=null; updateSessionUI(null); msg('Signed out.', 'ok');
}
(async function init(){
  await handleHash();
  await fetchMe(true);
  await loadGuilds();
  const sel=document.getElementById('guildSel');
  sel.addEventListener('change', ()=>{ loadSec(); loadLogs(); loadTemplates(); });
  setInterval(()=>{ if(gid()){ loadSec(); loadLogs(); } }, 10000);
})();
async function loadTemplates(){
  const id = gid(); if(!id) return;
  const r = await api(`/api/guilds/${id}/security/snapshots`);
  if(!r.ok || !r.body) return;
  const snaps = r.body.snapshots || [];
  const el = document.getElementById('templateInfo');
  if(!el) return;
  if(!snaps.length){ el.textContent = 'No snapshots captured yet. Click 📸 Capture Template to create one.'; return; }
  const s = snaps[0];
  el.textContent = `Latest Snapshot #${s.id} • SHA-256: ${String(s.sha256||'').slice(0,12)}... • Captured: ${s.created_at||''}`;
}
async function captureTemplate(){
  const id = gid(); if(!id) return;
  const r = await api(`/api/guilds/${id}/security/snapshots`, {method:'POST', body:'{}'});
  if(r.ok){ msg(`Captured template (${r.body.roles||0} roles, ${r.body.channels||0} channels).`, 'ok'); await loadTemplates(); }
  else msg((r.body&&r.body.message)||'Capture failed.');
}
function exportTemplate(){
  const id = gid(); if(!id) return;
  window.open(`/api/guilds/${id}/security/snapshots/export`, '_blank');
}
async function restoreTemplate(){
  const id = gid(); if(!id) return;
  if(!confirm('Restore missing roles/channels from the latest snapshot?')) return;
  const r = await api(`/api/guilds/${id}/security/snapshots/restore`, {method:'POST', body:'{}'});
  if(r.ok){ msg('Server template restore completed.', 'ok'); await loadTemplates(); }
  else msg((r.body&&r.body.message)||'Restore failed.');
}
let currentSilentLogs = false;
async function loadLogs(){
  const id = gid(); if(!id) return;
  const ev = encodeURIComponent((document.getElementById('logFilter')?.value||'').trim());
  const r = await api(`/api/guilds/${id}/logs?limit=20${ev ? '&event_type='+ev : ''}`);
  if(!r.ok || !r.body) return;
  const c = r.body.outbox_counts || {};
  const h = r.body.delivery_health || {};
  currentSilentLogs = !!r.body.silent_notifications;
  const mb = document.getElementById('muteLogsBtn');
  if(mb) mb.textContent = currentSilentLogs ? 'Unmute Log Notifications' : 'Mute Log Notifications';
  document.getElementById('outboxStats').textContent =
    `Pending: ${c.pending||0} | Delivered: ${c.sent||0} | Dead-letter: ${c.dead||0} | Silent: ${currentSilentLogs ? 'ON' : 'OFF'} | Last OK: ${h.last_delivered_at || 'None'}`;
  const logs = r.body.recent_logs || [];
  document.getElementById('auditLogs').textContent = logs.length
    ? logs.map(l => `[${l.created_at||''}] ${l.event_type}: ${l.details||''}`).join('\n')
    : 'No recent audit logs.';
}
async function toggleSilentLogs(){
  const id = gid(); if(!id) return;
  const r = await api(`/api/guilds/${id}/logs/settings`, {method:'POST', body: JSON.stringify({silent_notifications: !currentSilentLogs})});
  if(r.ok){ msg('Updated log notification mode.', 'ok'); await loadLogs(); }
  else msg((r.body&&r.body.message)||'Failed to update log settings.');
}
async function retryDeadLetters(){
  const id = gid(); if(!id) return;
  const r = await api(`/api/guilds/${id}/logs/outbox/retry`, {method:'POST', body: '{}'});
  if(r.ok){ msg(`Requeued ${(r.body&&r.body.requeued)||0} dead-letter delivery(s).`, 'ok'); await loadLogs(); }
  else msg((r.body&&r.body.message)||'Failed to retry dead-letters.');
}
</script>
</body>
</html>"""
        return web.Response(text=html, content_type="text/html")

    # =========================================================================
    # COOKIE MANAGEMENT & LIFECYCLE
    # =========================================================================

    def _set_session_cookie(self, response: web.StreamResponse, session_id: str) -> None:
        """Set secure, HttpOnly, SameSite session cookie."""
        is_https = (
            os.getenv("DASHBOARD_REDIRECT_URI", "").strip().startswith("https://")
            or os.getenv("DASHBOARD_FRONTEND_URL", "").strip().startswith("https://")
            or os.getenv("RENDER", "").lower() == "true"
        )
        secure_cookie = (
            bool(getattr(getattr(self.bot, "config", None), "is_production", False))
            or is_https
        )
        samesite_policy = "None" if secure_cookie else "Lax"
        response.set_cookie(
            name=SESSION_COOKIE_NAME,
            value=session_id,
            max_age=86400,
            httponly=True,
            samesite=samesite_policy,
            secure=secure_cookie,
            path="/",
        )

    def _oauth_state_cipher(self) -> Fernet:
        """Derive a stable encryption key from the Discord client secret."""
        secret = self.oauth_client.client_secret
        if not secret:
            raise ValueError("Discord OAuth client secret is not configured.")
        key_material = hashlib.sha256(
            b"krovex-oauth-state:" + secret.encode("utf-8")
        ).digest()
        return Fernet(base64.urlsafe_b64encode(key_material))

    def _encode_oauth_state(self, state: str, verifier: str, redirect_after: str) -> str:
        payload = json.dumps(
            {
                "state": state,
                "verifier": verifier,
                "redirect_after": redirect_after,
                "expires_at": time.time() + 600,
            },
            separators=(",", ":"),
        ).encode("utf-8")
        return self._oauth_state_cipher().encrypt(payload).decode("ascii")

    def _decode_oauth_state(
        self, cookie_value: Optional[str], state: str
    ) -> Optional[OAuthStateData]:
        if not cookie_value:
            return None
        try:
            payload = self._oauth_state_cipher().decrypt(cookie_value.encode("ascii"), ttl=600)
            data = json.loads(payload)
            if (
                not isinstance(data, dict)
                or not secrets.compare_digest(str(data.get("state", "")), state)
                or float(data.get("expires_at", 0)) < time.time()
                or not isinstance(data.get("verifier"), str)
                or not isinstance(data.get("redirect_after"), str)
            ):
                return None
            return OAuthStateData(
                state=state,
                code_verifier=data["verifier"],
                redirect_after=data["redirect_after"],
                expires_at=float(data["expires_at"]),
            )
        except (InvalidToken, UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
            return None

    def _set_oauth_state_cookie(self, response: web.StreamResponse, value: str) -> None:
        secure_cookie = (
            self.bot.config.is_production
            if hasattr(self.bot, "config") and hasattr(self.bot.config, "is_production")
            else False
        )
        response.set_cookie(
            name=OAUTH_STATE_COOKIE_NAME,
            value=value,
            max_age=600,
            httponly=True,
            samesite="Lax",
            secure=secure_cookie,
            path="/callback",
        )

    @staticmethod
    def _clear_oauth_state_cookie(response: web.StreamResponse) -> None:
        response.del_cookie(name=OAUTH_STATE_COOKIE_NAME, path="/callback")

    def _clear_session_cookie(self, response: web.StreamResponse) -> None:
        """Explicitly expire session cookie."""
        response.del_cookie(
            name=SESSION_COOKIE_NAME,
            path="/",
        )

    async def start(self) -> bool:
        """Start aiohttp AppRunner and TCPSite listener."""
        if self._running:
            logger.info("Dashboard web server is already running.")
            return True

        try:
            self._runner = web.AppRunner(self.app, access_log=None)
            await self._runner.setup()
            self._site = web.TCPSite(self._runner, host=self.host, port=self.port)
            await self._site.start()
            self._running = True
            logger.info("KROVEX Dashboard web server started on http://%s:%d", self.host, self.port)
            return True
        except OSError as os_err:
            logger.error(
                "Could not bind dashboard web server to %s:%d: %s. Port may be occupied.",
                self.host,
                self.port,
                os_err,
            )
            if self._runner:
                await self._runner.cleanup()
                self._runner = None
            self._running = False
            return False
        except Exception as err:
            logger.error("Unexpected error starting dashboard web server: %s", err, exc_info=True)
            if self._runner:
                await self._runner.cleanup()
                self._runner = None
            self._running = False
            return False

    async def stop(self) -> None:
        """Gracefully terminate HTTP listener and runner resources."""
        if not self._running:
            return

        logger.info("Stopping KROVEX Dashboard web server...")
        if self._site:
            try:
                await self._site.stop()
            except Exception as e:
                logger.warning("Error stopping TCPSite: %s", e)
            self._site = None

        if self._runner:
            try:
                await self._runner.cleanup()
            except Exception as e:
                logger.warning("Error cleaning up AppRunner: %s", e)
            self._runner = None

        self._running = False
        logger.info("KROVEX Dashboard web server stopped.")

    # =========================================================================
    # PHASE 9: OWNER & GUILD COMMAND CENTER EXPANSION ENDPOINTS
    # =========================================================================

    @require_auth
    async def handle_guild_workflows(self, request: web.Request) -> web.Response:
        """Return guild workflow definitions and recent executions."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        repo = getattr(self.bot, "workflow_repo", None)
        if not repo:
            return web.json_response({"workflows": [], "executions": []})
        workflows = await repo.list_workflows(guild_id)
        executions = await repo.list_executions(guild_id, limit=25)
        return web.json_response({"workflows": workflows, "executions": executions})

    @require_auth
    @require_csrf
    async def handle_guild_workflow_toggle(self, request: web.Request) -> web.Response:
        """Enable or disable a guild workflow with CSRF and guild authorization."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        try:
            workflow_id = int(request.match_info["workflow_id"])
            body = await request.json()
        except Exception:
            return web.json_response({"error": "BadRequest", "message": "Invalid workflow ID or JSON body"}, status=400)
        enabled = bool(body.get("enabled", True))
        repo = getattr(self.bot, "workflow_repo", None)
        if not repo or not await repo.set_workflow_enabled(guild_id, workflow_id, enabled):
            return web.json_response({"error": "NotFound", "message": "Workflow not found"}, status=404)
        return web.json_response({"status": "ok", "workflow_id": workflow_id, "enabled": enabled})

    @require_auth
    async def handle_guild_modcases(self, request: web.Request) -> web.Response:
        """Return recent moderation cases, modmail inbox summary, and staff workload."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        repo = getattr(self.bot, "mod_repo", None)
        if not repo:
            return web.json_response({"cases": [], "modmail": [], "workload": {}})
        cases = await repo.list_recent_cases(guild_id, limit=25) if hasattr(repo, "list_recent_cases") else []
        modmail = await repo.list_modmail_threads(guild_id, status="all", limit=20) if hasattr(repo, "list_modmail_threads") else []
        workload = await repo.get_staff_workload_stats(guild_id) if hasattr(repo, "get_staff_workload_stats") else {}
        return web.json_response({"cases": cases, "modmail": modmail, "workload": workload})

    @require_auth
    async def handle_guild_soul(self, request: web.Request) -> web.Response:
        """Return guild SOUL AI configuration, usage summary, and knowledge count."""
        guild_id, err_resp = await self._authorize_guild_request(request)
        if err_resp is not None or guild_id is None:
            return err_resp  # type: ignore
        db = getattr(self.bot, "db_manager", None)
        if not db:
            return web.json_response({"config": {}, "usage": {"guild_used": 0}, "knowledge_count": 0})
        from bot.services.ai.evolution import SoulKnowledgeService, SoulPersonaService, SoulQuotaService
        cfg = await SoulPersonaService(db).get_guild_config(guild_id)
        usage = await SoulQuotaService(db).get_usage_summary(guild_id)
        kb_entries = await SoulKnowledgeService(db).list_entries(guild_id, limit=50)
        return web.json_response({
            "config": {
                "enabled": bool(cfg.get("enabled", 1)),
                "personality_style": cfg.get("personality_style", "tanglish_bro"),
                "daily_quota_limit": cfg.get("daily_quota_limit", 500),
                "user_daily_limit": cfg.get("user_daily_limit", 40),
                "cooldown_seconds": cfg.get("cooldown_seconds", 3.0),
            },
            "usage": usage,
            "knowledge_count": len(kb_entries),
        })

    @require_auth
    async def handle_owner_platform_overview(self, request: web.Request) -> web.Response:
        """Return platform-wide EventBus, ModuleRegistry, TaskRegistry, and DB status (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        reg = getattr(self.bot, "module_registry", None)
        modules = [
            {
                "name": m.name,
                "version": m.version,
                "enabled": m.enabled,
                "health_status": m.health_status,
                "dependencies": m.dependencies,
            }
            for m in (reg.list_modules() if reg else [])
        ]
        bus = getattr(self.bot, "event_bus", None)
        tasks = getattr(self.bot, "task_registry", None)
        db = getattr(self.bot, "db_manager", None)
        return web.json_response({
            "modules": modules,
            "event_bus": bus.get_metrics() if bus and hasattr(bus, "get_metrics") else {},
            "tasks": tasks.list_tasks() if tasks and hasattr(tasks, "list_tasks") else [],
            "db_connected": bool(db and getattr(db, "is_connected", False)),
            "guilds": len(getattr(self.bot, "guilds", []) or []),
        })

    @require_auth
    @require_csrf
    async def handle_owner_module_toggle(self, request: web.Request) -> web.Response:
        """Toggle an allowlisted built-in module from the Owner Command Center (bot owner only)."""
        err = await self._authorize_bot_owner_request(request)
        if err is not None:
            return err
        module_name = request.match_info["module_name"].strip().lower()
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "BadRequest", "message": "Invalid JSON body"}, status=400)
        enabled = bool(body.get("enabled", True))
        if module_name == "core" and not enabled:
            return web.json_response({"error": "ProtectedModule", "message": "Core module cannot be disabled"}, status=400)
        reg = getattr(self.bot, "module_registry", None)
        if not reg:
            return web.json_response({"error": "ServiceUnavailable", "message": "Module registry unavailable"}, status=503)
        ok, msg = await reg.set_enabled(module_name, enabled)
        if not ok:
            return web.json_response({"error": "ModuleToggleFailed", "message": msg}, status=400)
        return web.json_response({"status": "ok", "module": module_name, "enabled": enabled, "message": msg})
