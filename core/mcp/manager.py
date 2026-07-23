"""MCP service manager"""

import asyncio
import os, json
from typing import Dict, Any, List
from .MCPClient import MCPClient
from plugins_func.register import register_function, ToolType
from config.config_loader import get_project_dir

TAG = __name__


class MCPManager:
    """Centralized manager for multiple MCP services"""

    def __init__(self, conn) -> None:
        """
        Initialize the MCP manager
        """
        self.conn = conn
        self.config_path = get_project_dir() + "data/.mcp_server_settings.json"
        if os.path.exists(self.config_path) == False:
            self.config_path = ""
            self.conn.logger.bind(tag=TAG).warning(
                f"Please check the MCP service config file: data/.mcp_server_settings.json"
            )
        self.client: Dict[str, MCPClient] = {}
        self.tools = []

    def load_config(self) -> Dict[str, Any]:
        """Load the MCP service config
        Returns:
            Dict[str, Any]: the service config dict
        """
        if len(self.config_path) == 0:
            return {}

        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
            return config.get("mcpServers", {})
        except Exception as e:
            self.conn.logger.bind(tag=TAG).error(
                f"Error loading MCP config from {self.config_path}: {e}"
            )
            return {}

    async def initialize_servers(self) -> None:
        """Initialize all MCP services"""
        config = self.load_config()
        for name, srv_config in config.items():
            if not srv_config.get("command") and not srv_config.get("url"):
                self.conn.logger.bind(tag=TAG).warning(
                    f"Skipping server {name}: neither command nor url specified"
                )
                continue

            try:
                client = MCPClient(srv_config)
                await client.initialize()
                self.client[name] = client
                self.conn.logger.bind(tag=TAG).info(f"Initialized MCP client: {name}")
                client_tools = client.get_available_tools()
                self.tools.extend(client_tools)
                for tool in client_tools:
                    func_name = "mcp_" + tool["function"]["name"]
                    register_function(func_name, tool, ToolType.MCP_CLIENT)(
                        self.execute_tool
                    )
                    self.conn.func_handler.function_registry.register_function(
                        func_name
                    )

            except Exception as e:
                self.conn.logger.bind(tag=TAG).error(
                    f"Failed to initialize MCP server {name}: {e}"
                )
        self.conn.func_handler.upload_functions_desc()

    def get_all_tools(self) -> List[Dict[str, Any]]:
        """Get the function definitions for all services' tools
        Returns:
            List[Dict[str, Any]]: list of function definitions for all tools
        """
        return self.tools

    def is_mcp_tool(self, tool_name: str) -> bool:
        """Check whether this is an MCP tool
        Args:
            tool_name: the tool name
        Returns:
            bool: whether it is an MCP tool
        """
        for tool in self.tools:
            if (
                tool.get("function") != None
                and tool["function"].get("name") == tool_name
            ):
                return True
        return False

    async def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        """Execute a tool call, retrying the connection on failure
        Args:
            tool_name: the tool name
            arguments: the tool arguments
        Returns:
            Any: the tool execution result
        Raises:
            ValueError: raised when the tool is not found
        """
        self.conn.logger.bind(tag=TAG).info(
            f"Executing tool {tool_name} with arguments: {arguments}"
        )

        max_retries = 3  # maximum retry count
        retry_interval = 2  # retry interval (seconds)

        # Find the matching client
        client_name = None
        target_client = None
        for name, client in self.client.items():
            if client.has_tool(tool_name):
                client_name = name
                target_client = client
                break
        
        if not target_client:
            raise ValueError(f"Tool {tool_name} not found in any MCP server")
        
        # Tool call with retry logic
        for attempt in range(max_retries):
            try:
                return await target_client.call_tool(tool_name, arguments)
            except Exception as e:
                # Raise the exception directly if the last attempt fails
                if attempt == max_retries - 1:
                    raise

                self.conn.logger.bind(tag=TAG).warning(
                    f"Failed to execute tool {tool_name} (attempt {attempt+1}/{max_retries}): {e}"
                )

                # Attempt to reconnect
                self.conn.logger.bind(tag=TAG).info(
                    f"Attempting to reconnect MCP client {client_name} before retrying"
                )
                try:
                    # Close the old connection
                    await target_client.cleanup()

                    # Reinitialize the client
                    config = self.load_config()
                    if client_name in config:
                        client = MCPClient(config[client_name])
                        await client.initialize()
                        self.client[client_name] = client
                        target_client = client
                        self.conn.logger.bind(tag=TAG).info(
                            f"Successfully reconnected MCP client: {client_name}"
                        )
                    else:
                        self.conn.logger.bind(tag=TAG).error(
                            f"Cannot reconnect MCP client {client_name}: config not found"
                        )
                except Exception as reconnect_error:
                    self.conn.logger.bind(tag=TAG).error(
                        f"Failed to reconnect MCP client {client_name}: {reconnect_error}"
                    )

                # Wait a bit before retrying
                await asyncio.sleep(retry_interval)

    async def cleanup_all(self) -> None:
        """Close all MCPClients in turn, without letting an exception interrupt the overall flow."""
        for name, client in list(self.client.items()):
            try:
                await asyncio.wait_for(client.cleanup(), timeout=20)
                self.conn.logger.bind(tag=TAG).info(f"MCP client closed: {name}")
            except (asyncio.TimeoutError, Exception) as e:
                self.conn.logger.bind(tag=TAG).error(
                    f"Error closing MCP client {name}: {e}"
                )
        self.client.clear()
