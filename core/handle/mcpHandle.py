import json
import asyncio
from concurrent.futures import Future
from core.utils.util import get_vision_url, sanitize_tool_name
from core.utils.auth import AuthToken

TAG = __name__


class MCPClient:
    """MCPClient，for managementMCPstatus and tools"""

    def __init__(self):
        self.tools = {}  # sanitized_name -> tool_data
        self.name_mapping = {}
        self.ready = False
        self.call_results = {}  # To store Futures for tool call responses
        self.next_id = 1
        self.lock = asyncio.Lock()
        self._cached_available_tools = None  # Cache for get_available_tools

    def has_tool(self, name: str) -> bool:
        return name in self.tools

    def get_available_tools(self) -> list:
        # Check if the cache is valid
        if self._cached_available_tools is not None:
            return self._cached_available_tools

        # If cache is not valid, regenerate the list
        result = []
        for tool_name, tool_data in self.tools.items():
            function_def = {
                "name": tool_name,
                "description": tool_data["description"],
                "parameters": {
                    "type": tool_data["inputSchema"].get("type", "object"),
                    "properties": tool_data["inputSchema"].get("properties", {}),
                    "required": tool_data["inputSchema"].get("required", []),
                },
            }
            result.append({"type": "function", "function": function_def})

        self._cached_available_tools = result  # Store the generated list in cache
        return result

    async def is_ready(self) -> bool:
        async with self.lock:
            return self.ready

    async def set_ready(self, status: bool):
        async with self.lock:
            self.ready = status

    async def add_tool(self, tool_data: dict):
        async with self.lock:
            sanitized_name = sanitize_tool_name(tool_data["name"])
            self.tools[sanitized_name] = tool_data
            self.name_mapping[sanitized_name] = tool_data["name"]
            self._cached_available_tools = (
                None  # Invalidate the cache when a tool is added
            )

    async def get_next_id(self) -> int:
        async with self.lock:
            current_id = self.next_id
            self.next_id += 1
            return current_id

    async def register_call_result_future(self, id: int, future: Future):
        async with self.lock:
            self.call_results[id] = future

    async def resolve_call_result(self, id: int, result: any):
        async with self.lock:
            if id in self.call_results:
                future = self.call_results.pop(id)
                if not future.done():
                    future.set_result(result)

    async def reject_call_result(self, id: int, exception: Exception):
        async with self.lock:
            if id in self.call_results:
                future = self.call_results.pop(id)
                if not future.done():
                    future.set_exception(exception)

    async def cleanup_call_result(self, id: int):
        async with self.lock:
            if id in self.call_results:
                self.call_results.pop(id)


async def send_mcp_message(conn, payload: dict):
    """Helper to send MCP messages, encapsulating common logic."""
    if not conn.features.get("mcp"):
        conn.logger.bind(tag=TAG).warning("The client does not supportMCP，Unable to sendMCPinformation")
        return

    message = json.dumps({"type": "mcp", "payload": payload})

    try:
        await conn.websocket.send(message)
        conn.logger.bind(tag=TAG).info(f"Sent successfullyMCPinformation: {message}")
    except Exception as e:
        conn.logger.bind(tag=TAG).error(f"sendMCPMessage failed: {e}")


async def handle_mcp_message(conn, mcp_client: MCPClient, payload: dict):
    """deal withMCPinformation,including initialization、Tool list and tool call response, etc."""
    conn.logger.bind(tag=TAG).info(f"deal withMCPinformation: {payload}")

    if not isinstance(payload, dict):
        conn.logger.bind(tag=TAG).error("MCPMessage missingpayloadField or format error")
        return

    # Handle result
    if "result" in payload:
        result = payload["result"]
        msg_id = int(payload.get("id", 0))

        # Check for tool call response first
        if msg_id in mcp_client.call_results:
            conn.logger.bind(tag=TAG).debug(
                f"Receive tool call response，ID: {msg_id}, result: {result}"
            )
            await mcp_client.resolve_call_result(msg_id, result)
            return

        if msg_id == 1:  # mcpInitializeID
            conn.logger.bind(tag=TAG).debug("receiveMCPinitialization response")
            server_info = result.get("serverInfo")
            if isinstance(server_info, dict):
                name = server_info.get("name")
                version = server_info.get("version")
                conn.logger.bind(tag=TAG).info(
                    f"clientMCPServer information: name={name}, version={version}"
                )
            return

        elif msg_id == 2:  # mcpToolsListID
            conn.logger.bind(tag=TAG).debug("receiveMCPTool list response")
            if isinstance(result, dict) and "tools" in result:
                tools_data = result["tools"]
                if not isinstance(tools_data, list):
                    conn.logger.bind(tag=TAG).error("Tool list format error")
                    return

                conn.logger.bind(tag=TAG).info(
                    f"Number of tools supported by the client device: {len(tools_data)}"
                )

                for i, tool in enumerate(tools_data):
                    if not isinstance(tool, dict):
                        continue

                    name = tool.get("name", "")
                    description = tool.get("description", "")
                    input_schema = {"type": "object", "properties": {}, "required": []}

                    if "inputSchema" in tool and isinstance(tool["inputSchema"], dict):
                        schema = tool["inputSchema"]
                        input_schema["type"] = schema.get("type", "object")
                        input_schema["properties"] = schema.get("properties", {})
                        input_schema["required"] = [
                            s for s in schema.get("required", []) if isinstance(s, str)
                        ]

                    new_tool = {
                        "name": name,
                        "description": description,
                        "inputSchema": input_schema,
                    }
                    await mcp_client.add_tool(new_tool)
                    conn.logger.bind(tag=TAG).debug(f"client tools #{i+1}: {name}")

                # Replace tool name in all tool descriptions
                for tool_data in mcp_client.tools.values():
                    if "description" in tool_data:
                        description = tool_data["description"]
                        # Iterate through all tool names to replace
                        for (
                            sanitized_name,
                            original_name,
                        ) in mcp_client.name_mapping.items():
                            description = description.replace(
                                original_name, sanitized_name
                            )
                        tool_data["description"] = description

                next_cursor = result.get("nextCursor", "")
                if next_cursor:
                    conn.logger.bind(tag=TAG).info(
                        f"There are more tools，nextCursor: {next_cursor}"
                    )
                    await send_mcp_tools_list_continue_request(conn, next_cursor)
                else:
                    await mcp_client.set_ready(True)
                    conn.logger.bind(tag=TAG).info("All tools acquired，MCPClient is ready")
            return

    # Handle method calls (requests from the client)
    elif "method" in payload:
        method = payload["method"]
        conn.logger.bind(tag=TAG).info(f"receiveMCPclient request: {method}")

    elif "error" in payload:
        error_data = payload["error"]
        error_msg = error_data.get("message", "Unknown error")
        conn.logger.bind(tag=TAG).error(f"receiveMCPerror response: {error_msg}")

        msg_id = int(payload.get("id", 0))
        if msg_id in mcp_client.call_results:
            await mcp_client.reject_call_result(
                msg_id, Exception(f"MCPmistake: {error_msg}")
            )


# --- Outgoing MCP Messages ---


async def send_mcp_initialize_message(conn):
    """sendMCPinitialization message"""

    vision_url = get_vision_url(conn.config)

    # Key generationtoken
    auth = AuthToken(conn.config["server"]["auth_key"])
    token = auth.generate_token(conn.headers.get("device-id"))

    vision = {
        "url": vision_url,
        "token": token,
    }

    payload = {
        "jsonrpc": "2.0",
        "id": 1,  # mcpInitializeID
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "roots": {"listChanged": True},
                "sampling": {},
                "vision": vision,
            },
            "clientInfo": {
                "name": "XiaozhiClient",
                "version": "1.0.0",
            },
        },
    }
    conn.logger.bind(tag=TAG).info("sendMCPinitialization message")
    await send_mcp_message(conn, payload)


async def send_mcp_tools_list_request(conn):
    """sendMCPTool list request"""
    payload = {
        "jsonrpc": "2.0",
        "id": 2,  # mcpToolsListID
        "method": "tools/list",
    }
    conn.logger.bind(tag=TAG).debug("sendMCPTool list request")
    await send_mcp_message(conn, payload)


async def send_mcp_tools_list_continue_request(conn, cursor: str):
    """Send withcursorofMCPTool list request"""
    payload = {
        "jsonrpc": "2.0",
        "id": 2,  # mcpToolsListID (same ID for continuation)
        "method": "tools/list",
        "params": {"cursor": cursor},
    }
    conn.logger.bind(tag=TAG).info(f"sending tapecursorofMCPTool list request: {cursor}")
    await send_mcp_message(conn, payload)


async def call_mcp_tool(
    conn, mcp_client: MCPClient, tool_name: str, args: str = "{}", timeout: int = 30
):
    """
    Call the specified tool，and wait for response
    """
    if not await mcp_client.is_ready():
        raise RuntimeError("MCPThe client is not ready yet")

    if not mcp_client.has_tool(tool_name):
        raise ValueError(f"tool {tool_name} does not exist")

    tool_call_id = await mcp_client.get_next_id()
    result_future = asyncio.Future()
    await mcp_client.register_call_result_future(tool_call_id, result_future)

    # Processing parameters
    try:
        if isinstance(args, str):
            # Make sure the string is validJSON
            if not args.strip():
                arguments = {}
            else:
                try:
                    # Try to parse directly
                    arguments = json.loads(args)
                except json.JSONDecodeError:
                    # If parsing fails，Try merging multipleJSONobject
                    try:
                        # Use regular expression to match allJSONobject
                        import re

                        json_objects = re.findall(r"\{[^{}]*\}", args)
                        if len(json_objects) > 1:
                            # merge allJSONobject
                            merged_dict = {}
                            for json_str in json_objects:
                                try:
                                    obj = json.loads(json_str)
                                    if isinstance(obj, dict):
                                        merged_dict.update(obj)
                                except json.JSONDecodeError:
                                    continue
                            if merged_dict:
                                arguments = merged_dict
                            else:
                                raise ValueError(f"Unable to parse any validJSONobject: {args}")
                        else:
                            raise ValueError(f"parameterJSONParsing failed: {args}")
                    except Exception as e:
                        conn.logger.bind(tag=TAG).error(
                            f"parameterJSONParsing failed: {str(e)}, original parameters: {args}"
                        )
                        raise ValueError(f"parameterJSONParsing failed: {str(e)}")
        elif isinstance(args, dict):
            arguments = args
        else:
            raise ValueError(f"Parameter type error，Expecting string or dictionary，actual type: {type(args)}")

        # Make sure the parameter is a dictionary type
        if not isinstance(arguments, dict):
            raise ValueError(f"Parameter must be of dictionary type，actual type: {type(arguments)}")

    except Exception as e:
        if not isinstance(e, ValueError):
            raise ValueError(f"Parameter processing failed: {str(e)}")
        raise e

    actual_name = mcp_client.name_mapping.get(tool_name, tool_name)
    payload = {
        "jsonrpc": "2.0",
        "id": tool_call_id,
        "method": "tools/call",
        "params": {"name": actual_name, "arguments": arguments},
    }

    conn.logger.bind(tag=TAG).info(
        f"Send clientmcpTool call request: {actual_name}，parameter: {args}"
    )
    await send_mcp_message(conn, payload)

    try:
        # Wait for response or timeout
        raw_result = await asyncio.wait_for(result_future, timeout=timeout)
        conn.logger.bind(tag=TAG).info(
            f"clientmcpTool call {actual_name} success，original result: {raw_result}"
        )

        if isinstance(raw_result, dict):
            if raw_result.get("isError") is True:
                error_msg = raw_result.get(
                    "error", "Tool call returns error，But no specific error message is provided"
                )
                raise RuntimeError(f"Tool call error: {error_msg}")

            content = raw_result.get("content")
            if isinstance(content, list) and len(content) > 0:
                if isinstance(content[0], dict) and "text" in content[0]:
                    # Return text content directly，Not carried outJSONparse
                    return content[0]["text"]
        # If the result is not in the expected format，convert it to string
        return str(raw_result)
    except asyncio.TimeoutError:
        await mcp_client.cleanup_call_result(tool_call_id)
        raise TimeoutError("Tool call request timeout")
    except Exception as e:
        await mcp_client.cleanup_call_result(tool_call_id)
        raise e
