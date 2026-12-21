import os, requests
K = os.environ["COMPOSIO_API_KEY"].strip()
print("largo", len(K), "inicio", K[:3], "espacios/saltos internos:", any(c.isspace() for c in K))
init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "diag", "version": "1"}}}
acc = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
for url in ("https://connect.composio.dev/mcp", "https://connect.composio.dev/mcp/"):
    for h in ({"x-consumer-api-key": K}, {"x-api-key": K}, {"Authorization": "Bearer " + K}):
        try:
            r = requests.post(url, json=init, headers={**acc, **h}, timeout=30, allow_redirects=False)
            print(url, list(h)[0], r.status_code, r.text[:160].replace(K, "***"))
        except Exception as e:
            print(url, list(h)[0], "ERR", e)
for h in ("x-api-key", "x-user-api-key", "x-consumer-api-key"):
    r = requests.get("https://backend.composio.dev/api/v3.1/connected_accounts", headers={h: K}, params={"limit": 1}, timeout=30)
    print("rest", h, r.status_code, r.text[:120].replace(K, "***"))
