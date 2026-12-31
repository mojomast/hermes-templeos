import json

from hermes_sdk.testing import FakeServices, TestHost

from tests.test_plugin import load_plugin


def test_sdk_tool_and_secret(tos_home):
    from templeos import chat_bridge, hermes_adapter

    module = load_plugin()
    assert not hasattr(module, "register")
    services = FakeServices(secrets={chat_bridge.ENV_TOKEN: "test-token"})
    with TestHost(module.plugin, services=services) as host:
        result = json.loads(host.call_tool("templeos_vm", {"op": "not-a-real-op"}))
        assert result["ok"] is False
        assert result["code"] == "invalid_op"
        assert chat_bridge._secret_token() == "test-token"
    try:
        hermes_adapter.services()
    except ImportError:
        pass
    else:
        raise AssertionError("services remained active after unload")
