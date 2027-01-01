
import os
import tomllib
from pathlib import Path

from supabase import create_client
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("ClosePilot")

# Load credentials from Render environment variables.
# If not available, use local secrets for Claude Desktop.
SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    secrets_file = Path(__file__).parent / ".streamlit" / "secrets.toml"
    with open(secrets_file, "rb") as file:
        secrets = tomllib.load(file)
    SUPABASE_URL = secrets["SUPABASE_URL"]
    SUPABASE_KEY = secrets["SUPABASE_KEY"]

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)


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

    result = supabase.table("exceptions").insert(record).execute()

    if not result.data:
        return "Could not create exception."

    created = result.data[0]

    supabase.table("activity").insert({
        "exception_id": created["id"],
        "action": "Created",
        "details": f"Created exception: {title}"
    }).execute()

    return f"Created successfully. Exception ID: {created['id']}"


@mcp.tool()
def list_exceptions(limit: int = 50) -> str:
    """List recent finance exceptions."""

    result = (
        supabase.table("exceptions")
        .select("*")
        .order("id", desc=True)
        .limit(min(max(limit, 1), 100))
        .execute()
    )

    return str(result.data)


@mcp.tool()
def update_exception_status(exception_id: int, status: str) -> str:
    """Update an exception status."""

    allowed = ["Pending", "In Progress", "Resolved"]

    if status not in allowed:
        return "Invalid status. Choose Pending, In Progress, or Resolved."

    result = (
        supabase.table("exceptions")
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

    return f"Exception {exception_id} updated to {status}."


@mcp.tool()
def list_activity(limit: int = 50) -> str:
    """Show recent ClosePilot activity."""

    result = (
        supabase.table("activity")
        .select("*")
        .order("id", desc=True)
        .limit(min(max(limit, 1), 100))
        .execute()
    )

    return str(result.data)


if __name__ == "__main__":
    if os.environ.get("MCP_TRANSPORT") == "http":
        import uvicorn
        from starlette.middleware.base import BaseHTTPMiddleware
        from starlette.responses import JSONResponse

        token = os.environ.get("MCP_AUTH_TOKEN")
        if not token:
            raise RuntimeError("MCP_AUTH_TOKEN environment variable is required.")

        class TokenMiddleware(BaseHTTPMiddleware):
            async def dispatch(self, request, call_next):
                if request.headers.get("authorization") != f"Bearer {token}":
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
            port=int(os.environ.get("PORT", "8000"))
        )
    else:
        mcp.run()
