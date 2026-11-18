"""用当前客户端引擎和本地响应测试 Hook，不调用外部模型。"""
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BINARY = os.environ.get("CODEX_CLI_PATH") or shutil.which("codex")


class Client:
    def __init__(self, home):
        if not BINARY:
            raise RuntimeError("Set CODEX_CLI_PATH or put codex on PATH before native acceptance")
        env = os.environ.copy()
        env["CODEX_HOME"] = str(home)
        self.process = subprocess.Popen([BINARY, "app-server", "--stdio"], env=env,
            cwd=home, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
        self.events = queue.Queue()
        self.log = []
        self.errors = []
        def read():
            for line in self.process.stdout:
                self.events.put(json.loads(line))
        def errors():
            for line in self.process.stderr:
                self.errors.append(line)
        threading.Thread(target=read, daemon=True).start()
        threading.Thread(target=errors, daemon=True).start()
        self.rpc("initialize", {"clientInfo": {"name": "lifecycle-native-test", "version": "1"},
                               "capabilities": {"experimentalApi": True}})
        self.send({"method": "initialized"})

    def send(self, value):
        self.process.stdin.write(json.dumps(value) + "\n")
        self.process.stdin.flush()

    def receive(self, timeout=30):
        value = self.events.get(timeout=timeout)
        self.log.append(value)
        return value

    def rpc(self, method, params):
        request_id = len(self.log) + 1
        self.send({"id": request_id, "method": method, "params": params})
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            value = self.receive(max(0.01, deadline-time.monotonic()))
            if value.get("id") == request_id:
                if "error" in value:
                    raise RuntimeError(value["error"])
                return value["result"]
        raise TimeoutError(method)

    def close(self):
        self.process.terminate()
        self.process.wait(timeout=10)


SCRIPT = Path(__file__).parents[3] / "hooks/codex_skill_lifecycle.py"


def run(output, repeats=5):
    output.mkdir(parents=True, exist_ok=True)
    requests = []
    rounds = []
    current = {}
    modes = ["normal", "recover", "failure", "receipt", "drafted", "interrupt", "no_prompt", "no_prompt_tool"]
    request_started = threading.Event()
    response_release = threading.Event()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            current["requests"] += 1
            request_started.set()
            records = [json.loads(line) for line in state_queue.read_text().splitlines()] if state_queue.exists() else []
            item = records[-1] if records else None
            mode = current["mode"]
            if mode == "interrupt":
                response_release.wait(5)
            input_text = json.dumps(body.get("input", []), ensure_ascii=False)
            if mode == "no_prompt_tool" and current["requests"] == 1:
                tool = next(t["name"] for t in body["tools"] if t.get("name") in {"exec_command", "shell_command"})
                message = {"type": "function_call", "id": "fc_test", "call_id": "call_test",
                           "name": tool, "arguments": json.dumps({"cmd" if tool == "exec_command" else "command": "true"})}
            else:
                message = None
            if mode == "no_prompt_tool" and current["requests"] == 2:
                assert item["source_event"] == "PreToolUse" and item["review_id"] in input_text, input_text
            should_settle = mode in {"normal", "receipt", "drafted"} or mode in {"recover", "no_prompt", "no_prompt_tool"} and current["requests"] > 1
            receipt = ""
            if should_settle:
                if item.get("receipt"):
                    receipt = item["receipt"]
                else:
                    env = dict(os.environ, CODEX_HOME=str(home))
                    draft = root / "draft.md"
                    draft.write_text("隔离验收草稿")
                    result = subprocess.run([sys.executable, str(SCRIPT), "settle", "--review-id", item["review_id"],
                        "--status", "drafted" if mode == "drafted" else "nothing_to_save",
                        "--reason", "隔离验收的草稿回执" if mode == "drafted" else "本轮为隔离触发验收，没有新方法",
                        "--evidence", str(draft) if mode == "drafted" else item["session_id"] + "/" + item["turn_id"]],
                        env=env, capture_output=True, text=True, check=True)
                    receipt = json.loads(result.stdout)["receipt"]
            text = "测试已完成。"
            if receipt and mode == "drafted" and current["requests"] > 1:
                text += receipt
            message = message or {"type": "message", "id": "msg_test", "role": "assistant", "phase": "final_answer",
                       "content": [{"type": "output_text", "text": text, "annotations": []}]}
            events = [("response.created", {"response": {"id": "resp_test", "status": "in_progress"}}),
                      ("response.output_item.done", {"output_index": 0, "item": message}),
                      ("response.completed", {"response": {"id": "resp_test", "status": "completed",
                       "output": [message], "usage": {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}}})]
            data = "".join("event: " + name + "\ndata: " + json.dumps(dict(type=name, **value)) + "\n\n"
                           for name, value in events).encode()
            requests.append({"mode": mode, "request": current["requests"], "input_count": len(body.get("input", []))})
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(prefix="lifecycle-acceptance-") as temp:
        root = Path(temp)
        home = root / "home"
        home.mkdir()
        cwd = root / "workspace"
        cwd.mkdir()
        state_queue = home / "skill-lifecycle/review-queue.jsonl"
        capture = root / "capture.py"
        captured = root / "hook-events.jsonl"
        capture.write_text('''import json,sys,subprocess
from pathlib import Path
e=json.load(sys.stdin)
r=subprocess.run([sys.executable,sys.argv[1],sys.argv[2]],input=json.dumps(e),text=True,capture_output=True)
with Path(sys.argv[3]).open("a") as f:f.write(json.dumps({"event":e,"result":json.loads(r.stdout) if r.returncode==0 else r.stderr})+"\\n")
print(r.stdout,end="")
sys.exit(r.returncode)
''')
        def hooks(include_prompt=True):
            events = {"Stop": "stop", "SessionEnd": "record", "Interrupt": "record", "PreToolUse": "pre-tool"}
            if include_prompt:
                events["UserPromptSubmit"] = "prompt"
            return {"hooks": {event: [{"hooks": [{"type": "command",
                "command": f"{sys.executable} {capture} {SCRIPT} {action} {captured}", "timeout": 10}]}]
                for event, action in events.items()}}
        (home / "hooks.json").write_text(json.dumps(hooks()))
        config = ('model = "lifecycle-test"\nmodel_provider = "lifecycle_test"\n'
                  '[features]\nplugin_hooks = true\n'
                  '[model_providers.lifecycle_test]\nname = "Local test"\n'
                  f'base_url = "http://127.0.0.1:{server.server_port}/v1"\n'
                  'wire_api = "responses"\nrequires_openai_auth = false\n')
        (home / "config.toml").write_text(config)
        client = Client(home)
        listed = client.rpc("hooks/list", {"cwds": [str(cwd)]})
        client.close()
        for entry in listed["data"]:
            for hook in entry["hooks"]:
                config += '\n[hooks.state.' + json.dumps(hook["key"]) + ']\ntrusted_hash = ' + json.dumps(hook["currentHash"]) + '\n'
        (home / "config.toml").write_text(config)
        client = Client(home)
        try:
            for mode in modes:
                # 同一聊天连续多轮，确认上一轮成功不能掩盖下一轮遗漏。
                if mode == "no_prompt":
                    (home / "hooks.json").write_text(json.dumps(hooks(False)))
                thread = client.rpc("thread/start", {"cwd": str(cwd), "approvalPolicy": "never",
                    "sandbox": "danger-full-access", "baseInstructions": "这是隔离的Hook测试。"})["thread"]["id"]
                for n in range(repeats):
                    current.update(mode=mode, requests=0)
                    request_started.clear()
                    response_release.clear()
                    start = len(client.log)
                    response = client.rpc("turn/start", {"threadId": thread,
                        "input": [{"type": "text", "text": f"测试 {mode} {n}", "text_elements": []}]})
                    turn = response["turn"]["id"]
                    if mode == "interrupt":
                        assert request_started.wait(10), "local response request did not start"
                        client.rpc("turn/interrupt", {"threadId": thread, "turnId": turn})
                        response_release.set()
                    deadline = time.monotonic() + 30
                    while time.monotonic() < deadline:
                        value = next((v for v in client.log[start:] if v.get("method") == "turn/completed"
                            and v["params"]["threadId"] == thread and v["params"]["turn"]["id"] == turn), None)
                        if value:
                            assert value["params"]["turn"]["status"] == ("interrupted" if mode == "interrupt" else "completed"), value
                            break
                        client.receive(max(0.01, deadline-time.monotonic()))
                    else:
                        raise TimeoutError(mode)
                    records = [json.loads(line) for line in state_queue.read_text().splitlines()]
                    item = next(x for x in records if x["session_id"] == thread and x["turn_id"] == turn)
                    native = [json.loads(line) for line in captured.read_text().splitlines()]
                    stops = [x for x in native if x["event"].get("turn_id") == turn and x["event"]["hook_event_name"] == "Stop"]
                    blocks = sum(x["result"].get("decision") == "block" for x in stops)
                    expected = 1 if mode in {"normal", "interrupt", "receipt"} else 2
                    assert current["requests"] == expected, (mode, current, stops)
                    expected_stops = 0 if mode == "interrupt" else expected
                    retries = int(mode in {"recover", "failure", "drafted", "no_prompt"})
                    if mode == "no_prompt_tool":
                        expected_stops = 1
                    assert len(stops) == expected_stops and blocks == retries, (mode, stops)
                    assert item["status"] == ("failed" if mode in {"failure", "interrupt"} else
                                              "drafted" if mode == "drafted" else "nothing_to_save"), item
                    if mode not in {"failure", "interrupt"}:
                        assert item.get("receipt_verified_at"), item
                    if mode in {"normal", "receipt", "no_prompt_tool"}:
                        assert "复盘：" not in json.dumps(client.log[start:], ensure_ascii=False), "nothing_to_save leaked into output"
                    prompts = [v["params"]["item"] for v in client.log[start:] if v.get("method") == "item/completed"
                               and v["params"]["item"]["type"] == "hookPrompt"]
                    assert len(prompts) == retries, (mode, prompts)
                    for message in prompts:
                        exposed = json.dumps(message, ensure_ascii=False)
                        assert "settle" not in exposed and item["review_id"] not in exposed and str(SCRIPT) not in exposed, message
                    rounds.append({"mode": mode, "iteration": n, "session_id": thread, "turn_id": turn,
                        "requests": current["requests"], "stop_count": len(stops), "block_count": blocks,
                        "status": item["status"], "passed": True})
        finally:
            client.close()
            (output / "protocol-events.json").write_text(json.dumps(client.log, ensure_ascii=False, indent=2))
            (output / "stderr.txt").write_text("".join(client.errors))
            (output / "hook-events.jsonl").write_text(captured.read_text() if captured.exists() else "")
            (output / "review-queue.jsonl").write_text(state_queue.read_text() if state_queue.exists() else "")
            (output / "rounds.json").write_text(json.dumps(rounds, ensure_ascii=False, indent=2))
    server.shutdown()
    print(json.dumps({"passed": len(rounds), "expected": repeats*len(modes), "per_scenario": repeats, "output": str(output)}))


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 5)


