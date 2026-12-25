import io
import json
import sys
import unittest
from unittest.mock import Mock, patch

import rpc_probe


def reply(number="0x2a"):
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"number": number}})


class RpcProbeTests(unittest.TestCase):
    def test_decode(self):
        self.assertEqual(rpc_probe.decode_height(reply()), 42)

    def test_invalid_responses(self):
        for raw in ("{}", "not json", reply("42"), reply("0x-1"),
                    json.dumps({"jsonrpc": "2.0", "id": 2, "result": {"number": "0x1"}}),
                    json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": -32601}})):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                rpc_probe.decode_height(raw)

    def test_http(self):
        with patch("rpc_probe.urllib.request.urlopen", return_value=io.BytesIO(reply().encode())) as call:
            result = rpc_probe.probe("https://example.invalid", 3)
            self.assertTrue(result["ok"])
            self.assertEqual(result["height"], 42)
            self.assertEqual(call.call_args.kwargs["timeout"], 3)
            self.assertEqual(json.loads(call.call_args.args[0].data)["method"], "chain_getHeader")

    def test_ws(self):
        conn = Mock()
        conn.recv.return_value = reply()
        module = Mock()
        module.create_connection.return_value = conn
        with patch.dict(sys.modules, {"websocket": module}):
            self.assertEqual(rpc_probe.probe("wss://example.invalid")["height"], 42)
        conn.close.assert_called_once_with(timeout=0)

    def test_ws_timeout_closes_connection(self):
        conn = Mock()
        conn.recv.side_effect = TimeoutError("secret endpoint")
        module = Mock()
        module.create_connection.return_value = conn
        with patch.dict(sys.modules, {"websocket": module}):
            result = rpc_probe.probe("wss://example.invalid")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "TimeoutError")
        conn.close.assert_called_once_with(timeout=0)

    def test_classification(self):
        a = {"ok": True, "height": 42}
        self.assertEqual(rpc_probe.classify(a, a), "no_observed_progress")
        self.assertEqual(rpc_probe.classify(a, {"ok": True, "height": 43}), "progressing")
        self.assertEqual(rpc_probe.classify(a, {"ok": True, "height": 41}), "height_regressed")
        self.assertEqual(rpc_probe.classify(a, {"ok": False}), "rpc_unreachable_or_invalid")
