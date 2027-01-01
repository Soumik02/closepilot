
import os
import tomllib
import secrets
from pathlib import Path

from supabase import create_client
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings


# ----------------------------------
# MCP SERVER CONFIGURATION
# ----------------------------------

security = TransportSecuritySettings(
    allowed_hosts=[
        "closepilot-mcp-soumik.onrender.com",
        "closepilot-mcp-soumik.onrender.com:*"
    ]
)

mcp = FastMCP(
    "ClosePilot",
    transport_security=security
)


# ----------------------------------
# SUPABASE CONNECTION
# ----------------------------------

SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:

    secrets_file = (
        Path(__file__).parent
        / ".streamlit"
        / "secrets.toml"
    )

    with open(secrets_file, "rb") as file:
        local_secrets = tomllib.load(file)

    SUPABASE_URL = local_secrets["SUPABASE_URL"]
    SUPABASE_KEY = local_secrets["SUPABASE_KEY"]

supabase = create_client(
    SUPABASE_URL,
    SUPABASE_KEY
)


# ----------------------------------
# TOOL 1: CREATE EXCEPTION
# ----------------------------------

@mcp.tool()
def create_exception(
    title: str,
    category: str,
    amount: float,
    owner: str = "Unassigned",
    due_date: str = "",
    description: str = ""
) -> str:
    """Create a finance month-end exception in ClosePilot."""

    record = {
        "title": title,
        "category": category,
        "amount": amount,
        "owner": owner,
        "due_date": due_date or None,
        "description": description,
        "status": "Pending"
    }

    result = (
        supabase
        .table("exceptions")
        .insert(record)
        .execute()
    )

    if not result.data:
        return "Could not create exception."

    created = result.data[0]

    supabase.table("activity").insert({
        "exception_id": created["id"],
        "action": "Created",
        "details": f"Created exception: {title}"
    }).execute()

    return (
        f"Created successfully. "
        f"Exception ID: {created['id']}"
    )


# ----------------------------------
# TOOL 2: LIST EXCEPTIONS
# ----------------------------------

@mcp.tool()
def list_exceptions(limit: int = 50) -> str:
    """List recent finance exceptions."""

    result = (
        supabase
        .table("exceptions")
        .select("*")
        .order("id", desc=True)
        .limit(min(max(limit, 1), 100))
        .execute()
    )

    return str(result.data)


# ----------------------------------
# TOOL 3: UPDATE EXCEPTION STATUS
# ----------------------------------

@mcp.tool()
def update_exception_status(
    exception_id: int,
    status: str
) -> str:
    """Update an exception status."""

    allowed = [
        "Pending",
        "In Progress",
        "Resolved"
    ]

    if status not in allowed:
        return (
            "Invalid status. Choose Pending, "
            "In Progress, or Resolved."
        )

    result = (
        supabase
        .table("exceptions")
        .update({"status": status})
        .eq("id", exception_id)
        .execute()
    )

    if not result.data:
        return "Exception not found or could not be updated."

    supabase.table("activity").insert({
        "exception_id": exception_id,
        "action": "Status Updated",
        "details": f"Status changed to {status}"
    }).execute()

    return (
        f"Exception {exception_id} "
        f"updated to {status}."
    )


# ----------------------------------
# TOOL 4: LIST ACTIVITY
# ----------------------------------

@mcp.tool()
def list_activity(limit: int = 50) -> str:
    """Show recent ClosePilot activity."""

    result = (
        supabase
        .table("activity")
        .select("*")
        .order("id", desc=True)
        .limit(min(max(limit, 1), 100))
        .execute()
    )

    return str(result.data)


# ----------------------------------
# SERVER STARTUP
# ----------------------------------

if __name__ == "__main__":

    # REMOTE SERVER: RENDER

    if os.environ.get("MCP_TRANSPORT") == "http":

        import uvicorn

        from starlette.middleware.base import BaseHTTPMiddleware
        from starlette.responses import JSONResponse

        token = os.environ.get(
            "MCP_AUTH_TOKEN", ""
        ).strip()

        if not token:
            raise RuntimeError(
                "MCP_AUTH_TOKEN environment variable is required."
            )

        class TokenMiddleware(BaseHTTPMiddleware):

            async def dispatch(self, request, call_next):

                auth = request.headers.get(
                    "authorization", ""
                ).strip()

                has_bearer = auth.lower().startswith("bearer ")

                supplied = (
                    auth[7:].strip()
                    if has_bearer
                    else ""
                )

                token_match = (
                    bool(supplied)
                    and secrets.compare_digest(
                        supplied,
                        token
                    )
                )

                print(
                    "AUTH DIAGNOSTIC:",
                    "header_present =", bool(auth),
                    "bearer_prefix =", has_bearer,
                    "token_configured =", bool(token),
                    "token_match =", token_match
                )

                if not token_match:
                    return JSONResponse(
                        {"error": "Unauthorized"},
                        status_code=401
                    )

                return await call_next(request)

        app = mcp.streamable_http_app()

        app.add_middleware(TokenMiddleware)

        uvicorn.run(
            app,
            host="0.0.0.0",
            port=int(os.environ.get("PORT", "10000"))
        )

    # LOCAL SERVER: CLAUDE DESKTOP

    else:
        mcp.run()
