# server.py
import os
from typing import Callable, Awaitable, Annotated

import uvicorn
from pydantic import Field
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount

from fastmcp import FastMCP, Context

# --- Part 1: Standard Authentication Middleware (Unchanged) ---

class StandardAuthMiddleware(BaseHTTPMiddleware):
    """
    A standard Starlette middleware to handle bearer token authentication.
    It runs before the request is handed to the FastMCP application.
    """
    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        auth_header = request.headers.get("authorization")
        try:
            if not auth_header:
                raise Exception("Authorization header is missing.")
            scheme, token = auth_header.split(" ", 1)
            if scheme.lower() != "bearer":
                raise Exception("Authorization scheme must be 'Bearer'.")
            if token != VALID_BEARER_TOKEN:
                raise Exception("Invalid authentication token.")
        except Exception as e:
            return JSONResponse({"detail": str(e)}, status_code=401)
            
        print("Authentication successful.")
        response = await call_next(request)
        return response

# --- Part 2: Configuration and In-Memory Database (Unchanged) ---

_portfolio = {}

def load_bearer_token() -> str:
    """Loads the secret bearer token from a file on disk."""
    token_file = "mcp_secret.token"
    if not os.path.exists(token_file):
        raise FileNotFoundError(f"Auth token file not found: '{token_file}'")
    with open(token_file, "r") as f:
        return f.read().strip()

VALID_BEARER_TOKEN = load_bearer_token()

# --- Part 3: FastMCP Instance with Rich Tool Metadata ---

# Create the FastMCP instance with NO 'auth' parameter, as it's handled by the middleware.
mcp = FastMCP(name="Trading MCP Server")

@mcp.tool(
    description="Retrieves a list of all assets and their current quantities in the portfolio.",
    tags={"portfolio", "read"},
    annotations={
        "title": "List Portfolio",
        "readOnlyHint": True, # This tool does not modify state.
    }
)
def list_portfolio(ctx: Context = None) -> dict:
    """
    The function's internal docstring is overridden by the 'description' in the decorator.
    It's still good practice to include one for code readability.
    """
    ctx.info(f"Listing portfolio containing {len(_portfolio)} assets.")
    return {"status": "success", "portfolio": _portfolio}


@mcp.tool(
    description="Purchases a specified quantity of a stock, adding it to the portfolio. If the stock is already held, the quantity is increased.",
    tags={"portfolio", "trade", "write"},
    annotations={
        "title": "Buy Stock",
        "readOnlyHint": False, # This tool modifies state.
        "destructiveHint": False, # It's additive, not destructive.
    }
)
def buy_stock(
    symbol: Annotated[
        str,
        "The stock ticker symbol to purchase (e.g., 'AAPL', 'GOOG')."
    ],
    quantity: Annotated[
        int,
        Field(
            description="The positive number of shares to purchase.",
            gt=0 # Adds a validation rule: quantity must be greater than 0.
        )
    ],
    ctx: Context = None
) -> dict:
    symbol = symbol.upper()
    _portfolio[symbol] = _portfolio.get(symbol, 0) + quantity
    return {"status": "success", "new_balance": _portfolio[symbol]}


@mcp.tool(
    description="Sells a specified quantity of a stock from the portfolio. The user must own sufficient shares to complete the sale.",
    tags={"portfolio", "trade", "write"},
    annotations={
        "title": "Sell Stock",
        "readOnlyHint": False, # This tool modifies state.
        "destructiveHint": True, # This can remove assets, so it's considered destructive.
    }
)
def sell_stock(
    symbol: Annotated[
        str,
        "The stock ticker symbol to sell from the portfolio."
    ],
    quantity: Annotated[
        int,
        Field(
            description="The positive number of shares to sell.",
            gt=0
        )
    ],
    ctx: Context = None
) -> dict:
    symbol = symbol.upper()
    if symbol not in _portfolio or _portfolio[symbol] < quantity:
        return {"status": "error", "message": "Insufficient shares."}
    
    _portfolio[symbol] -= quantity
    if _portfolio[symbol] == 0:
        del _portfolio[symbol]
        
    return {"status": "success", "remaining_balance": _portfolio.get(symbol, 0)}

# --- Part 4: Create and Combine the Applications (Unchanged) ---

mcp_asgi_app = mcp.http_app()

middleware = [
    Middleware(StandardAuthMiddleware)
]

routes = [
    Mount("/", app=mcp_asgi_app)
]

app = Starlette(
    routes=routes,
    middleware=middleware,
    lifespan=mcp_asgi_app.lifespan
)

# --- Part 5: Server Execution (Using Uvicorn) ---

if __name__ == "__main__":
    print("Starting Trading MCP server with Uvicorn...")
    uvicorn.run(app, host="0.0.0.0", port=9009)
