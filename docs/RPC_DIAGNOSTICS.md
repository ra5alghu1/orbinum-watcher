# RPC connectivity probe (experimental)

This independent, read-only CLI checks Substrate JSON-RPC over HTTP and WebSocket.
It does not modify the existing monitor, uptime database, alerts or deployment.

Run from the repository root with Python 3.12:

```sh
python3 rpc_probe.py --http https://YOUR-RPC --interval 30
```

For WebSocket support, install the optional dependency in a virtual environment:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install websocket-client
python rpc_probe.py --http https://YOUR-RPC --ws wss://YOUR-RPC
```

Use the actual endpoint paths configured by your RPC provider. The probe requests
chain_getHeader twice per transport, opening a fresh connection for each sample.
Output is JSON containing response latency (including connection setup), block
height and status. Exit 0 means all configured transports showed progress;
exit 1 means at least one did not. HTTP and WS are reported independently.

- progressing: observed height increased.
- no_observed_progress: two samples have equal heights; not proof of a chain-wide stall.
- height_regressed: endpoint returned a lower height, potentially due to reorg or backend change.
- rpc_unreachable_or_invalid: connection, response, or dependency failure.

Compare against the existing Prometheus block-progress monitor to distinguish an
endpoint-specific problem from local node stalls. A second independent RPC is
needed to establish whether a problem is network-wide. This tool does not test
browser CORS, wallet signing, persistent subscriptions or Private Vault operations.
The timeout is a transport/socket timeout, not a guaranteed total deadline.
Avoid putting secret-bearing URLs in command-line arguments. TLS verification
uses library defaults. No endpoint URLs or exception messages are printed.
No live deployment or automatic alerts are enabled.

Offline tests: `python -m unittest discover -s tests -p 'test_rpc_probe.py'`.
