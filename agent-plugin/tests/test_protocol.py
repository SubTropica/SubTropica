"""Protocol tests of the MCP server with a scripted client (no Mathematica, a few seconds).

Run:  python3 tests/test_protocol.py        Exit code: the number of failed checks.
"""

import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(os.path.dirname(HERE), "skills", "subtropica", "scripts", "mcp_server.py")
FAILED = 0
META = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}


def check(name, condition, detail=""):
    global FAILED
    print("%s  %s%s" % ("PASS" if condition else "FAIL", name, ("   [" + str(detail)[:300] + "]") if detail and not condition else ""))
    FAILED += 0 if condition else 1


def exchange(lines):
    """Send the lines to a fresh server, close its input, and return the parsed output lines."""
    env = dict(os.environ, SUBTROPICA_AGENT_HOME=tempfile.mkdtemp(prefix="st-agent-proto-"))
    data = b"".join((line if isinstance(line, bytes) else json.dumps(line).encode()) + b"\n" for line in lines)
    done = subprocess.run([sys.executable, SERVER], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=60)
    out = done.stdout.decode("utf-8")
    parsed = []
    for line in out.splitlines():
        parsed.append(json.loads(line))  # every line of stdout must be JSON
    return parsed, done


def by_id(messages):
    return {message.get("id"): message for message in messages}


def main():
    # ---- clients up to 2025-11-25: the initialize handshake
    messages, done = exchange([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        {"jsonrpc": "2.0", "id": "three", "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "jobs", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "integrate_status", "arguments": {"job": "../../etc"}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "no_such_tool", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 7, "method": "resources/list"},
        {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 4}},
        {"jsonrpc": "2.0", "method": "notifications/unknown"},
        b"{not json",
        [{"jsonrpc": "2.0", "id": 8, "method": "ping"}],
        {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "jobs", "arguments": {"bogus": 1}}},
        {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "integrate_start", "arguments": {"form": "graph", "edges": [[1, 2, "Run[1]"]], "nodes": []}}},
    ])
    replies = by_id(messages)
    check("server exits cleanly when its input closes", done.returncode == 0, done.stderr.decode()[-300:])
    check("initialize echoes a supported revision", replies[1]["result"]["protocolVersion"] == "2025-06-18" and "tools" in replies[1]["result"]["capabilities"], replies.get(1))
    check("initialize names the server", replies[1]["result"]["serverInfo"]["name"] == "subtropica")
    check("legacy results carry no resultType", "resultType" not in replies[1]["result"] and "resultType" not in replies[2]["result"])
    check("ping gets an empty result", replies[2]["result"] == {})
    tools = replies["three"]["result"]["tools"]
    check("a string id is echoed and nine tools are listed", len(tools) == 9, [tool["name"] for tool in tools])
    check("every tool has an object schema that forbids other properties",
          all(tool["inputSchema"]["type"] == "object" and tool["inputSchema"]["additionalProperties"] is False for tool in tools))
    payload = json.loads(replies[4]["result"]["content"][0]["text"])
    check("a tool call returns text content with JSON", replies[4]["result"]["isError"] is False and payload.get("jobs") == [], replies.get(4))
    refused = replies[5]["result"]
    check("a refused request is a result with isError", refused["isError"] is True and json.loads(refused["content"][0]["text"])["error"] == "bad_job", refused)
    check("an unknown tool is error -32602", replies[6]["error"]["code"] == -32602, replies.get(6))
    check("an unknown method is error -32601", replies[7]["error"]["code"] == -32601, replies.get(7))
    check("unreadable input is error -32700 and a batch is -32600",
          sorted(message["error"]["code"] for message in messages if message.get("id") is None) == [-32700, -32600], messages)
    # nine requests with an id, one parse error and one refused batch: the two notifications,
    # the cancellation and the request inside the batch get no response of their own
    check("notifications get no response", len(messages) == 11, len(messages))
    check("an unknown argument is a tool failure, not a crash", replies[9]["result"]["isError"] is True, replies.get(9))
    hostile = json.loads(replies[10]["result"]["content"][0]["text"])
    check("a hostile mass label is refused before any process starts", replies[10]["result"]["isError"] is True and hostile["error"] == "bad_label", hostile)
    check("an unsupported legacy revision gets the newest legacy one",
          by_id(exchange([{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}}])[0])[1]["result"]["protocolVersion"] == "2025-11-25")

    # ---- clients of 2026-07-28: no handshake, the version in every request
    messages, done = exchange([
        {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": META}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"_meta": META}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "jobs", "arguments": {}, "_meta": META}},
        {"jsonrpc": "2.0", "id": 4, "method": "server/discover", "params": {"_meta": dict(META, **{"io.modelcontextprotocol/protocolVersion": "2030-01-01"})}},
        {"jsonrpc": "2.0", "id": 5, "method": "server/discover", "params": {}},
    ])
    replies = by_id(messages)
    discover = replies[1]["result"]
    check("server/discover lists the revision, capabilities, ttl and cache scope",
          discover["supportedVersions"] == ["2026-07-28"] and "tools" in discover["capabilities"] and isinstance(discover["ttlMs"], int)
          and discover["cacheScope"] in ("public", "private") and discover["resultType"] == "complete", discover)
    check("modern results name the server in _meta", discover["_meta"]["io.modelcontextprotocol/serverInfo"]["name"] == "subtropica")
    listing = replies[2]["result"]
    check("modern tools/list has resultType, ttlMs and cacheScope", listing["resultType"] == "complete" and "ttlMs" in listing and "cacheScope" in listing and len(listing["tools"]) == 9)
    check("modern tools/call has resultType", replies[3]["result"]["resultType"] == "complete" and replies[3]["result"]["isError"] is False)
    unsupported = replies[4]["error"]
    check("an unsupported revision is error -32022 with the supported list",
          unsupported["code"] == -32022 and unsupported["data"] == {"supported": ["2026-07-28"], "requested": "2030-01-01"}, unsupported)
    check("server/discover without a version is error -32602", replies[5]["error"]["code"] == -32602, replies.get(5))

    # ---- slow calls do not keep a quick call waiting, and a queue of slow calls is bounded
    import io
    import threading
    import time
    sys.path.insert(0, os.path.dirname(SERVER))
    import mcp_server

    class Pipe(io.RawIOBase):
        def __init__(self):
            self.lines, self.lock = [], threading.Lock()

        def write(self, data):
            with self.lock:
                self.lines.append((time.time(), json.loads(data.decode())))
            return len(data)

        def flush(self):
            pass

    def slow_call(name, arguments):
        if name == "doctor":
            time.sleep(1.5)
        return {"ok": True, "tool": name}

    out = Pipe()
    server = mcp_server.Server(io.BytesIO(b""), out, call=slow_call)
    began = time.time()
    for number in range(30):
        server.handle({"jsonrpc": "2.0", "id": number, "method": "tools/call", "params": {"name": "doctor", "arguments": {}}})
    server.handle({"jsonrpc": "2.0", "id": "quick", "method": "tools/call", "params": {"name": "integrate_status", "arguments": {"job": "0" * 32}}})
    time.sleep(0.6)
    with out.lock:
        early = {message.get("id"): when - began for when, message in out.lines}
        busy = [message for _, message in out.lines if "busy" in json.dumps(message)]
    check("a quick tool answers while four slow calls run", "quick" in early and early["quick"] < 0.5, early.get("quick"))
    check("slow calls beyond the queue limit are refused as busy", len(busy) >= 30 - 4 - mcp_server.MAX_WAITING, len(busy))
    server.handle({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 12}})
    for pool in (server.pool, server.quick):
        pool.shutdown(wait=True)
    with out.lock:
        answered = {message.get("id") for _, message in out.lines}
    check("a queued call that the client cancels gets no answer", 12 not in answered, sorted(str(i) for i in answered))

    # ---- the requests that Claude Code 2.1.358 sent to this server (recorded 2026-12-28)
    fixture = os.path.join(HERE, "fixture_claude_code_2.1.358.jsonl")
    lines = [line.rstrip(b"\n") for line in open(fixture, "rb") if line.strip()]
    messages, done = exchange(lines)
    methods = [json.loads(line).get("method") for line in lines]
    check("the recorded requests of Claude Code are a discover probe, a tool list and a tool call",
          methods == ["server/discover", "tools/list", "tools/call"], methods)
    check("the server answers each recorded request with a result", len(messages) == 3 and all("result" in message for message in messages), messages)
    check("the recorded tool call succeeds", messages[-1]["result"].get("isError") is False and messages[-1]["result"].get("resultType") == "complete")

    # ---- malformed messages that once ended the server or drew an answer to a notification
    started = time.time()
    messages, done = exchange([
        b'{"jsonrpc":"1.0","id":NaN}',
        {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": [1]}},
        b'{"jsonrpc":"2.0","id":21,"method":"ping","method":"tools/list"}',
        b'{"jsonrpc":"2.0","id":' + b"9" * 500000 + b',"method":"ping"}',
        {"jsonrpc": "2.0", "id": 22, "method": "ping"},
    ])
    replies = by_id(messages)
    check("the server survives an id that is not a number, and answers what follows", done.returncode == 0 and 22 in replies and "result" in replies[22],
          (done.returncode, done.stderr.decode()[-200:]))
    check("a cancellation with a list as its request id draws no answer", len(messages) == 4, [m.get("id") for m in messages])
    check("a message with a key twice, and one with an integer of 500,000 digits, are parse errors",
          sum(1 for m in messages if m.get("error", {}).get("code") == -32700) == 3 and 21 not in replies, messages)
    check("all of it within 20 s", time.time() - started < 20, time.time() - started)
    listed = by_id(exchange([{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}])[0])[1]["result"]["tools"]
    hints = {tool["name"]: tool.get("annotations", {}).get("readOnlyHint") for tool in listed}
    check("only tools that read files call themselves read-only",
          {name for name, hint in hints.items() if hint} == {"library_search", "integrate_result"}, hints)

    print("failed checks: %d" % FAILED)
    return FAILED


if __name__ == "__main__":
    sys.exit(main())
