# Advanced Examples: Python Professional

> Extended working examples for [`SKILL.md`](SKILL.md) — companion to [`examples.md`](examples.md).

## Example 4: Complete MCP Server

### Low-Level API

```python
# mcp_server.py
import json
import httpx
from mcp.server.lowlevel import Server
from mcp.types import CallToolResult, Resource, TextContent, Tool

server = Server("weather-mcp-server")

DEFAULT_LOCATION = "Moscow"

async def fetch_weather(location: str, units: str = "metric") -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            "https://api.weather.example/v1/current",
            params={"q": location, "units": units},
        )
        resp.raise_for_status()
        return resp.json()

@server.list_resources()
async def list_resources():
    return [
        Resource(
            uri="weather://current",
            name="Current Weather",
            description="Real-time weather data",
            mimeType="application/json"
        )
    ]

@server.read_resource()
async def read_resource(uri):
    if uri == "weather://current":
        weather = await fetch_weather(DEFAULT_LOCATION)
        return json.dumps(weather)
    raise ValueError(f"Unknown resource: {uri}")

@server.list_tools()
async def list_tools():
    return [
        Tool(
            name="get_weather",
            description="Get current weather for a location",
            inputSchema={
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "City name or coordinates"
                    },
                    "units": {
                        "type": "string",
                        "enum": ["metric", "imperial"],
                        "default": "metric"
                    }
                },
                "required": ["location"]
            }
        )
    ]

@server.call_tool()
async def call_tool(name: str, arguments: dict) -> CallToolResult:
    if name != "get_weather":
        return CallToolResult(
            content=[TextContent(type="text", text=f"Unknown tool: {name}")],
            isError=True,
        )
    try:
        weather = await fetch_weather(
            arguments["location"],
            arguments.get("units", "metric")
        )
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps(weather, indent=2))]
        )
    except httpx.HTTPError as exc:
        return CallToolResult(
            content=[TextContent(type="text", text=f"Weather lookup failed: {exc}")],
            isError=True,
        )
```

### High-Level API (Production)

```python
# mcp_server_fast.py
from mcp.server.fastmcp import FastMCP
import httpx

mcp = FastMCP("weather-server")

@mcp.tool()
async def get_weather(location: str, units: str = "metric") -> dict:
    """Get current weather for a location.
    
    Args:
        location: City name or coordinates
        units: Temperature units (metric/imperial)
    """
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            "https://api.weather.example/v1/current",
            params={"q": location, "units": units},
        )
        resp.raise_for_status()
        return resp.json()

@mcp.resource("weather://current")
async def current_weather() -> dict:
    """Current weather for default location."""
    return await get_weather("Moscow")
```

## Example 5: MCP Client

```python
# client.py
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    server_params = StdioServerParameters(
        command="python",
        args=["mcp_server.py"]
    )
    
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            # Initialize connection
            await session.initialize()

            # List available tools
            tools = await session.list_tools()
            print(f"Available tools: {[t.name for t in tools.tools]}")

            # Call a tool
            result = await session.call_tool(
                "get_weather",
                {"location": "Moscow", "units": "metric"}
            )
            print(f"Weather: {result.content[0].text}")

            # Read a resource
            resource = await session.read_resource("weather://current")
            print(f"Current: {resource.contents[0].text}")
```

## Example 6: Pydantic v2 Patterns

### Basic Model

```python
from pydantic import BaseModel, field_validator

class User(BaseModel):
    email: str
    name: str
    age: int | None = None

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        if "@" not in v:
            raise ValueError("Invalid email")
        return v.lower()

# Usage
user = User(email="TEST@EXAMPLE.COM", name="John")
print(user.email)  # test@example.com
```

### Advanced Configuration

```python
from pydantic import BaseModel, ConfigDict, field_serializer

class Product(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
        validate_assignment=True,
    )
    
    name: str
    tags: list[str] = []
    price: float

    @field_serializer("price")
    def format_price(self, price: float) -> str:
        return f"${price:.2f}"

# Usage
product = Product(name="  Widget  ", tags=["SALE", "new"], price=19.99)
print(product.name)  # "Widget"
print(product.model_dump())  # {'name': 'Widget', 'tags': ['SALE', 'new'], 'price': '$19.99'}
```

## Additional Resources

- **Core patterns:** See [`SKILL.md`](SKILL.md) for essential patterns
- **Basic examples:** See [`examples.md`](examples.md) for the core working examples
- **Advanced techniques:** See [`advanced.md`](advanced.md) for deep dives and edge cases
