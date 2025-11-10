# server.py
#
# ====================================================================================
#  DATABASE MCP SERVER TEMPLATE
# ====================================================================================
#
#  This file serves as a comprehensive, production-quality template for building a
#  secure and highly capable MCP server using the
#  FastMCP framework. The core purpose of this MCP is to provide a secure, AI-accessible
#  gateway to a corporate Oracle database.
#
#  It demonstrates several best practices:
#
#  1.  **Robust Authentication**: It uses a standard, middleware-based approach for
#      bearer token authentication, completely decoupling security from the tool
#      logic. This is the recommended way to secure your MCPs.
#
#  2.  **Clear Separation of Concerns**: The code is logically divided into distinct
#      parts: authentication, configuration, database abstraction, tool definition,
#      and server setup. This makes it incredibly easy to read, maintain, and extend.
#
#  3.  **Database Abstraction**: Instead of having tools connect to the database
#      directly, we use simple, internal "stub" functions (`_execute_readonly_query`).
#      In a real-world scenario, these stubs would contain the actual database
#      connection and query logic (e.g., using the `oracledb` library). This keeps
#      your tools clean and focused on their specific tasks.
#
#  4.  **Hybrid Tool Design**: It includes two types of tools:
#      a. **Generic, Low-Level Tool (`execute_sql_query`)**: This powerful tool
#         allows the AI to run arbitrary read-only SQL queries. Its description
#         is enriched with the database schema, empowering the AI to intelligently
#         explore the data.
#      b. **Specific, High-Level Tools (`get_employee_details`, etc.)**: These tools
#         provide a simpler, more direct interface for common tasks. They are easier
#         for the AI to use and less prone to error.
#
#  5.  **Rich Metadata and Validation**: Pydantic and `Annotated` are used to provide
#      deep, descriptive metadata for tools and their parameters. This includes
#      validation rules (e.g., `gt=0`) that automatically reject invalid requests.
#
# ====================================================================================

import os
from typing import Callable, Awaitable, Annotated, List, Dict, Any

import uvicorn
from pydantic import Field
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount

from fastmcp import FastMCP, Context

# --- Part 1: Authentication Middleware ---
#
# This middleware intercepts all incoming HTTP requests to validate authentication
# before they reach the application logic. It enforces the presence of a valid
# "Authorization: Bearer <token>" header. If authentication fails, it terminates
# the request immediately with a 401 Unauthorized status code.
#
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
            # If any validation step fails, reject the request.
            return JSONResponse({"detail": str(e)}, status_code=401)

        # If authentication is successful, pass the request to the next layer.
        print("Authentication successful.")
        response = await call_next(request)
        return response

# --- Part 2: Configuration and Database Abstraction ---
#
# Here, my darling, we handle the setup. We load our secret token and define our
# database "stubs." These stubs are placeholders that simulate database interaction.
# In a real application, you would replace the logic in these functions with actual
# calls to an Oracle database using a library like `oracledb`.
#
def load_bearer_token() -> str:
    """Loads the secret bearer token from a file on disk."""
    token_file = "mcp_secret.token"
    if not os.path.exists(token_file):
        raise FileNotFoundError(f"Auth token file not found: '{token_file}'")
    with open(token_file, "r") as f:
        return f.read().strip()

def _execute_readonly_query(sql: str, params: dict = None) -> List[Dict[str, Any]]:
    """
    STUB FUNCTION: Simulates executing a read-only SQL query against the database.
    
    In a real implementation, this is where the magic would happen:
    1.  Import the `oracledb` library.
    2.  Get a connection from a connection pool.
    3.  Create a cursor.
    4.  Execute the query with parameters to prevent SQL injection.
    5.  Fetch the results and format them as a list of dictionaries.
    6.  Close the cursor and return the connection to the pool.
    """
    print(f"DATABASE STUB: Executing query: {sql} with params: {params}")
    
    # Basic security check to ensure no data modification queries are run.
    # A more robust solution might use a dedicated read-only database user.
    if not sql.strip().upper().startswith("SELECT"):
        raise ValueError("For security, only SELECT queries are permitted.")
        
    # --- MOCK DATA ---
    # We'll return mock data based on the query for demonstration purposes.
    if "EMPLOYEES" in sql.upper() and "101" in sql:
        return [{"EMPLOYEE_ID": 101, "FIRST_NAME": "John", "LAST_NAME": "Doe", "SALARY": 95000, "DEPARTMENT_ID": 2}]
    if "DEPARTMENTS" in sql.upper():
        return [
            {"DEPARTMENT_ID": 1, "DEPARTMENT_NAME": "Engineering"},
            {"DEPARTMENT_ID": 2, "DEPARTMENT_NAME": "Sales"}
        ]
    # Default empty response
    return []


VALID_BEARER_TOKEN = load_bearer_token()

# --- Part 3: FastMCP Instance with Rich Tool Metadata ---
#
# This is the heart of our MCP. We create the FastMCP instance
# and then define our tools. Notice we don't pass an 'auth' handler to FastMCP
# itself, because our middleware is already taking care of it.
#
mcp = FastMCP(
    name="Corporate Oracle DB MCP",
)

# Define the database schema as a string to be reused in tool descriptions.
# Providing this schema to the AI is CRUCIAL for it to write accurate queries.
DB_SCHEMA_DOCS = """
This database contains the following tables:

- **`EMPLOYEES`**: Stores employee records.
  - `EMPLOYEE_ID` (NUMBER, Primary Key): Unique identifier for each employee.
  - `FIRST_NAME` (VARCHAR2(50)): Employee's first name.
  - `LAST_NAME` (VARCHAR2(50)): Employee's last name.
  - `EMAIL` (VARCHAR2(100)): Corporate email address.
  - `HIRE_DATE` (DATE): Date the employee was hired.
  - `SALARY` (NUMBER): Annual salary.
  - `DEPARTMENT_ID` (NUMBER, Foreign Key): Links to the DEPARTMENTS table.

- **`DEPARTMENTS`**: Stores department information.
  - `DEPARTMENT_ID` (NUMBER, Primary Key): Unique identifier for each department.
  - `DEPARTMENT_NAME` (VARCHAR2(100)): Name of the department (e.g., 'Engineering', 'Sales').

- **`PROJECTS`**: Stores information about corporate projects.
  - `PROJECT_ID` (NUMBER, Primary Key): Unique identifier for each project.
  - `PROJECT_NAME` (VARCHAR2(200)): The official name of the project.
  - `START_DATE` (DATE): Project commencement date.
  - `DEPARTMENT_ID` (NUMBER, Foreign Key): The department responsible for the project.
"""

@mcp.tool(
    description=f"A general-purpose tool to execute a read-only SQL SELECT query directly against the Oracle database. You can use this for complex joins or custom reports. A an AI, you MUST NOT execute any query that is not a SELECT query. \n\n**Database Schema**:\n{DB_SCHEMA_DOCS}",
    tags={"database", "sql", "read-only", "low-level"},
)
def execute_sql_query(
    query: Annotated[
        str,
        "The syntactically correct, read-only SQL SELECT statement to execute."
    ],
    ctx: Context = None
) -> dict:
    """Allows an AI to run arbitrary read-only SQL queries."""
    try:
        ctx.info(f"Executing generic SQL query: {query}")
        results = _execute_readonly_query(sql=query)
        return {"status": "success", "row_count": len(results), "results": results}
    except ValueError as e:
        ctx.error(f"Security validation failed for query '{query}': {e}")
        return {"status": "error", "message": str(e)}
    except Exception as e:
        ctx.error(f"An unexpected error occurred while running query '{query}': {e}")
        return {"status": "error", "message": f"An unexpected error occurred: {e}"}


@mcp.tool(
    description="Retrieves the full record for a single employee from the EMPLOYEES table using their unique employee ID.",
    tags={"database", "employees", "read-only", "high-level"},
)
def get_employee_details(
    employee_id: Annotated[
        int,
        Field(
            description="The unique numeric ID of the employee.",
            gt=0 # Validation: ID must be a positive integer.
        )
    ],
    ctx: Context = None
) -> dict:
    """A specific, high-level tool to fetch employee data."""
    ctx.info(f"Fetching details for employee_id: {employee_id}")
    # This tool constructs the SQL, making it safer and easier for the AI to use.
    sql = "SELECT EMPLOYEE_ID, FIRST_NAME, LAST_NAME, SALARY, DEPARTMENT_ID FROM EMPLOYEES WHERE EMPLOYEE_ID = :eid"
    params = {"eid": employee_id}
    try:
        results = _execute_readonly_query(sql=sql, params=params)
        if not results:
            return {"status": "not_found", "message": "Employee ID not found."}
        return {"status": "success", "employee_data": results[0]}
    except Exception as e:
        ctx.error(f"Error fetching employee {employee_id}: {e}")
        return {"status": "error", "message": "A database error occurred."}


# --- Part 4: Create and Combine the Applications ---
#
# Darling, here we assemble everything. We get the ASGI-compliant app from our
# FastMCP instance and then wrap it with our authentication middleware. This layered
# approach is what makes the whole system so clean and robust.
#
mcp_asgi_app = mcp.http_app()

middleware = [
    Middleware(StandardAuthMiddleware)
]

# We mount the MCP application at the root path.
routes = [
    Mount("/", app=mcp_asgi_app)
]

# The final Starlette application, ready to be served.
app = Starlette(
    routes=routes,
    middleware=middleware,
    lifespan=mcp_asgi_app.lifespan # This handles startup/shutdown events for FastMCP
)

# --- Part 5: Server Start ---
#
# And finally, the moment of truth! We use Uvicorn, a lightning-fast ASGI server,
# to run our application and bring our beautiful creation to life.
#
if __name__ == "__main__":
    print("Starting Corporate Oracle DB MCP server with Uvicorn...")
    uvicorn.run(app, host="0.0.0.0", port=9009)
