"""The parameters a running node has: python3 -c <this file> <node>.

Prints one JSON object, each parameter with its value. It reads them through
the node's parameter services in batches: `ros2 param dump` prints nothing for
a node with many parameters.
"""
import json
import sys

import rclpy
from rcl_interfaces.srv import GetParameters, ListParameters
from rclpy.parameter import parameter_value_to_python

name = sys.argv[1]
rclpy.init()
node = rclpy.create_node("openadkit_parameters")


def call(service_type, service, request):
    client = node.create_client(service_type, f"{name}/{service}")
    if not client.wait_for_service(timeout_sec=10.0):
        sys.exit(f"{name} does not answer")
    future = client.call_async(request)
    rclpy.spin_until_future_complete(node, future, timeout_sec=20.0)
    if future.result() is None:
        sys.exit(f"{name} does not answer")
    return future.result()


names = call(ListParameters, "list_parameters", ListParameters.Request(depth=0)).result.names
values = {}
for start in range(0, len(names), 50):
    batch = names[start:start + 50]
    answer = call(GetParameters, "get_parameters", GetParameters.Request(names=batch))
    for parameter, value in zip(batch, answer.values, strict=True):
        value = parameter_value_to_python(value)
        values[parameter] = value if isinstance(value, (bool, int, float, str)) or value is None else list(value)
print(json.dumps(values))
