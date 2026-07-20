import json
import asyncio
from plugins_func.register import (
    FunctionItem,
    register_device_function,
    ActionResponse,
    Action,
    ToolType,
)

TAG = __name__


def wrap_async_function(async_func):
    """Wrapping an asynchronous function into a synchronous function"""

    def wrapper(*args, **kwargs):
        try:
            # Get connection object（first parameter）
            conn = args[0]
            if not hasattr(conn, "loop"):
                conn.logger.bind(tag=TAG).error("ConnectionObject does not existloopproperty")
                return ActionResponse(
                    Action.ERROR,
                    "ConnectionObject does not existloopproperty",
                    "An error occurred while performing the operation: ConnectionObject does not existloopproperty",
                )

            # useconnevent loop in object
            loop = conn.loop
            # existconnRun an asynchronous function in the event loop
            future = asyncio.run_coroutine_threadsafe(async_func(*args, **kwargs), loop)
            # Wait for results to return
            return future.result()
        except Exception as e:
            conn.logger.bind(tag=TAG).error(f"Error while running async function: {e}")
            return ActionResponse(Action.ERROR, str(e), f"An error occurred while performing the operation: {e}")

    return wrapper


def create_iot_function(device_name, method_name, method_info):
    """
    according toIOTDevice description generates common control functions
    """

    async def iot_control_function(
        conn, response_success=None, response_failure=None, **params
    ):
        try:
            # Set default response message
            if not response_success:
                response_success = "Operation successful"
            if not response_failure:
                response_failure = "Operation failed"

            # Print response parameters
            conn.logger.bind(tag=TAG).debug(
                f"Control the response parameters received by the function: success='{response_success}', failure='{response_failure}'"
            )

            # Send control command
            await send_iot_conn(conn, device_name, method_name, params)
            # Wait a short time for the status to update
            await asyncio.sleep(0.1)

            # Generate result information
            result = f"{device_name}of{method_name}Operation executed successfully"

            # Handle possible placeholders in response
            response = response_success
            # replace{value}placeholder
            for param_name, param_value in params.items():
                # First try to replace the parameter value directly
                if "{" + param_name + "}" in response:
                    response = response.replace(
                        "{" + param_name + "}", str(param_value)
                    )

                # if there is{value}placeholder，Replace with relevant parameters
                if "{value}" in response:
                    response = response.replace("{value}", str(param_value))
                    break

            return ActionResponse(Action.RESPONSE, result, response)
        except Exception as e:
            conn.logger.bind(tag=TAG).error(
                f"implement{device_name}of{method_name}Operation failed: {e}"
            )

            # Use the failure response provided by the large model when the operation fails
            response = response_failure

            return ActionResponse(Action.ERROR, str(e), response)

    return wrap_async_function(iot_control_function)


def create_iot_query_function(device_name, prop_name, prop_info):
    """
    according toIOTDevice attribute creation query function
    """

    async def iot_query_function(conn, response_success=None, response_failure=None):
        try:
            # Print response parameters
            conn.logger.bind(tag=TAG).info(
                f"Response parameters received by query function: success='{response_success}', failure='{response_failure}'"
            )

            value = await get_iot_status(conn, device_name, prop_name)

            # Query successful，Generate results
            if value is not None:
                # Use the successful response provided by the large model，and replace the placeholders in it
                response = response_success.replace("{value}", str(value))

                return ActionResponse(Action.RESPONSE, str(value), response)
            else:
                # Query failed，Use the failure response provided by the large model
                response = response_failure

                return ActionResponse(Action.ERROR, f"property{prop_name}does not exist", response)
        except Exception as e:
            conn.logger.bind(tag=TAG).error(
                f"Query{device_name}of{prop_name}error: {e}"
            )

            # Use the failure response provided by the large model when a query fails
            response = response_failure

            return ActionResponse(Action.ERROR, str(e), response)

    return wrap_async_function(iot_query_function)


class IotDescriptor:
    """
    A class to represent an IoT descriptor.
    """

    def __init__(self, name, description, properties, methods):
        self.name = name
        self.description = description
        self.properties = []
        self.methods = []

        # Create properties based on description
        if properties is not None:
            for key, value in properties.items():
                property_item = {}
                property_item["name"] = key
                property_item["description"] = value["description"]
                if value["type"] == "number":
                    property_item["value"] = 0
                elif value["type"] == "boolean":
                    property_item["value"] = False
                else:
                    property_item["value"] = ""
                self.properties.append(property_item)

        # Create method according to description
        if methods is not None:
            for key, value in methods.items():
                method = {}
                method["description"] = value["description"]
                method["name"] = key
                # Check if method has parameters
                if "parameters" in value:
                    method["parameters"] = {}
                    for k, v in value["parameters"].items():
                        method["parameters"][k] = {
                            "description": v["description"],
                            "type": v["type"],
                        }
                self.methods.append(method)


def register_device_type(descriptor, device_type_registry):
    """Register device types and their capabilities"""
    device_name = descriptor["name"]
    type_id = device_type_registry.generate_device_type_id(descriptor)

    # If the type is registered，Direct return typeID
    if type_id in device_type_registry.type_functions:
        return type_id

    functions = {}

    # Create query functions for each attribute
    for prop_name, prop_info in descriptor["properties"].items():
        func_name = f"get_{device_name.lower()}_{prop_name.lower()}"
        func_desc = {
            "type": "function",
            "function": {
                "name": func_name,
                "description": f"Query{descriptor['description']}of{prop_info['description']}",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "response_success": {
                            "type": "string",
                            "description": f"Friendly reply when query is successful，Must use{{value}}As a placeholder to represent the query value",
                        },
                        "response_failure": {
                            "type": "string",
                            "description": f"Friendly reply when query fails，For example：'Unable to obtain{device_name}of{prop_info['description']}'",
                        },
                    },
                    "required": ["response_success", "response_failure"],
                },
            },
        }
        query_func = create_iot_query_function(device_name, prop_name, prop_info)
        decorated_func = register_device_function(
            func_name, func_desc, ToolType.IOT_CTL
        )(query_func)
        functions[func_name] = FunctionItem(
            func_name, func_desc, decorated_func, ToolType.IOT_CTL
        )

    # Create control functions for each method
    for method_name, method_info in descriptor["methods"].items():
        func_name = f"{device_name.lower()}_{method_name.lower()}"

        # Create parameter dictionary，Add original parameters
        parameters = {}
        required_params = []

        # If the method has parameters，Then add parameter information
        if "parameters" in method_info:
            parameters = {
                param_name: {
                    "type": param_info["type"],
                    "description": param_info["description"],
                }
                for param_name, param_info in method_info["parameters"].items()
            }
            required_params = list(method_info["parameters"].keys())

        # Add response parameters
        parameters.update(
            {
                "response_success": {
                    "type": "string",
                    "description": "Friendly reply when operation is successful,About the operating results of this device，Use device names as much as possibledescriptionname in",
                },
                "response_failure": {
                    "type": "string",
                    "description": "Friendly reply when operation fails,About the operating results of this device，Use device names as much as possibledescriptionname in",
                },
            }
        )

        # Build a list of required parameters（Original parameters + response parameters）
        required_params.extend(["response_success", "response_failure"])

        func_desc = {
            "type": "function",
            "function": {
                "name": func_name,
                "description": f"{descriptor['description']} - {method_info['description']}",
                "parameters": {
                    "type": "object",
                    "properties": parameters,
                    "required": required_params,
                },
            },
        }
        control_func = create_iot_function(device_name, method_name, method_info)
        decorated_func = register_device_function(
            func_name, func_desc, ToolType.IOT_CTL
        )(control_func)
        functions[func_name] = FunctionItem(
            func_name, func_desc, decorated_func, ToolType.IOT_CTL
        )

    device_type_registry.register_device_type(type_id, functions)
    return type_id


# Search for accepting push from front-end devicesiotdescribe
async def handleIotDescriptors(conn, descriptors):
    wait_max_time = 5
    while conn.func_handler is None or not conn.func_handler.finish_init:
        await asyncio.sleep(1)
        wait_max_time -= 1
        if wait_max_time <= 0:
            conn.logger.bind(tag=TAG).debug("No connection objectfunc_handler")
            return
    """Processing IoT descriptions"""
    functions_changed = False

    for descriptor in descriptors:
        # ifdescriptorNopropertiesandmethods，then skip directly
        if "properties" not in descriptor and "methods" not in descriptor:
            continue

        # handling missingpropertiessituation
        if "properties" not in descriptor:
            descriptor["properties"] = {}
            # frommethodsExtract all parameters fromproperties
            if "methods" in descriptor:
                for method_name, method_info in descriptor["methods"].items():
                    if "parameters" in method_info:
                        for param_name, param_info in method_info["parameters"].items():
                            # Convert parameter information into attribute information
                            descriptor["properties"][param_name] = {
                                "description": param_info["description"],
                                "type": param_info["type"],
                            }

        # createIOTdevice descriptor
        iot_descriptor = IotDescriptor(
            descriptor["name"],
            descriptor["description"],
            descriptor["properties"],
            descriptor["methods"],
        )
        conn.iot_descriptors[descriptor["name"]] = iot_descriptor

        if conn.load_function_plugin:
            # Register or get device type
            device_type_registry = conn.func_handler.device_type_registry
            type_id = register_device_type(descriptor, device_type_registry)
            device_functions = device_type_registry.get_device_functions(type_id)

            # Register device functions at the connection level
            if hasattr(conn, "func_handler"):
                for func_name, func_item in device_functions.items():
                    conn.func_handler.function_registry.register_function(
                        func_name, func_item
                    )
                    conn.logger.bind(tag=TAG).info(
                        f"registerIOTfunction tofunction handler: {func_name}"
                    )
                    functions_changed = True

    # If a new function is registered，renewfunctionDescription list
    if functions_changed and hasattr(conn, "func_handler"):
        conn.func_handler.upload_functions_desc()

        func_names = conn.func_handler.current_support_functions()
        conn.logger.bind(tag=TAG).info(f"Device type: {type_id}")
        conn.logger.bind(tag=TAG).info(
            f"renewfunctionDescription list complete，Currently supported functions: {func_names}"
        )


async def handleIotStatus(conn, states):
    """Handle IoT status"""
    for state in states:
        for key, value in conn.iot_descriptors.items():
            if key == state["name"]:
                for property_item in value.properties:
                    for k, v in state["state"].items():
                        if property_item["name"] == k:
                            if type(v) != type(property_item["value"]):
                                conn.logger.bind(tag=TAG).error(
                                    f"property{property_item['name']}The value type does not match"
                                )
                                break
                            else:
                                property_item["value"] = v
                                conn.logger.bind(tag=TAG).info(
                                    f"IoT status update: {key} , {property_item['name']} = {v}"
                                )
                            break
                break


async def get_iot_status(conn, name, property_name):
    """Get IoT status"""
    for key, value in conn.iot_descriptors.items():
        if key == name:
            for property_item in value.properties:
                if property_item["name"] == property_name:
                    return property_item["value"]
    conn.logger.bind(tag=TAG).warning(f"Device not found {name} properties {property_name}")
    return None


async def set_iot_status(conn, name, property_name, value):
    """Set IoT status"""
    for key, iot_descriptor in conn.iot_descriptors.items():
        if key == name:
            for property_item in iot_descriptor.properties:
                if property_item["name"] == property_name:
                    if type(value) != type(property_item["value"]):
                        conn.logger.bind(tag=TAG).error(
                            f"property{property_item['name']}The value type does not match"
                        )
                        return
                    property_item["value"] = value
                    conn.logger.bind(tag=TAG).info(
                        f"IoT status update: {name} , {property_name} = {value}"
                    )
                    return
    conn.logger.bind(tag=TAG).warning(f"Device not found {name} properties {property_name}")


async def send_iot_conn(conn, name, method_name, parameters):
    """Send IoT commands"""
    for key, value in conn.iot_descriptors.items():
        if key == name:
            # Device found
            for method in value.methods:
                # found a way
                if method["name"] == method_name:
                    # Build command object
                    command = {
                        "name": name,
                        "method": method_name,
                    }

                    # Only added if the parameter is not emptyparametersField
                    if parameters:
                        command["parameters"] = parameters
                    send_message = json.dumps({"type": "iot", "commands": [command]})
                    await conn.websocket.send(send_message)
                    conn.logger.bind(tag=TAG).info(f"Send IoT commands: {send_message}")
                    return
    conn.logger.bind(tag=TAG).error(f"No method found{method_name}")
