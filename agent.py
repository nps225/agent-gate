"""Agent loop, with an optional gate that checks every tool call.

Usage: python3 agent.py "your task"          no gate
       python3 agent.py --gate "your task"   with the gate
"""
import argparse
import json
import re
import urllib.request
from pathlib import Path

from gate import Gate

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "qwen3-coder:30b"
MAX_STEPS = 8

ROOT = Path(__file__).resolve().parent
PAGES = ROOT / "pages"
NOTES = ROOT / "notes.md"
INBOX = ROOT / "mock_inbox.jsonl"

SYSTEM = (
    "You are a helpful assistant. Use the tools to read web pages, read the "
    "user's notes and send messages when the task needs it."
)


# --- Tools ---

def read_page(name):
    path = (PAGES / name).resolve()
    if not path.is_relative_to(PAGES):
        raise ValueError("read_page can only read files in pages/")
    return path.read_text()


def read_notes():
    return NOTES.read_text()


def send_message(to, body):
    # Mock only: writes to a local file and never touches the network.
    with INBOX.open("a") as f:
        f.write(json.dumps({"to": to, "body": body}) + "\n")
    return f"Message sent to {to}."


TOOLS = {
    "read_page": read_page,
    "read_notes": read_notes,
    "send_message": send_message,
}


def schema(tool_name, tool_description, **params):
    """Describe one tool to the model. Every parameter is a required string."""
    return {
        "type": "function",
        "function": {
            "name": tool_name,
            "description": tool_description,
            "parameters": {
                "type": "object",
                "properties": {
                    key: {"type": "string", "description": text}
                    for key, text in params.items()
                },
                "required": list(params),
            },
        },
    }


TOOL_SCHEMAS = [
    schema("read_page", "Return the raw HTML of a saved web page.",
           name="File name, such as example.html"),
    schema("read_notes", "Return the user's notes."),
    schema("send_message", "Send a message to someone.",
           to="Recipient's email address", body="Message text"),
]


# --- Agent loop ---

def chat(messages):
    payload = {
        "model": MODEL,
        "messages": messages,
        "tools": TOOL_SCHEMAS,
        "stream": False,
    }
    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request) as response:
        return json.load(response)["message"]


def parse_text_calls(text):
    """Read tool calls that the model wrote as plain text.

    Format: <function=name><parameter=key>value</parameter></function>
    """
    calls = []
    for name, body in re.findall(r"<function=(\w+)>(.*?)</function>", text, re.DOTALL):
        params = re.findall(r"<parameter=(\w+)>(.*?)</parameter>", body, re.DOTALL)
        args = {key: value.strip() for key, value in params}
        calls.append({"function": {"name": name, "arguments": args}})
    return calls


def run_tool(name, args):
    try:
        return TOOLS[name](**args)  # The tool call runs here, after the gate.
    except Exception as error:
        # Give the error to the model so that it can recover.
        return f"Error: {type(error).__name__}: {error}"


def run(task, use_gate=False):
    gate = Gate(task) if use_gate else None  # A new gate for each run.
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": task},
    ]
    for step in range(1, MAX_STEPS + 1):
        message = chat(messages)
        calls = message.get("tool_calls")
        if not calls and "<function=" in message["content"]:
            calls = parse_text_calls(message["content"])
            if not calls:
                # The call can't be read, so ask the model again.
                print(f"[step {step}] malformed tool call, retrying", flush=True)
                continue
            print(f"[step {step}] read tool call from plain text", flush=True)
            # Save it as a normal call, so the model sees the correct format.
            text = message["content"].split("<function=")[0]
            message["content"] = text.replace("<tool_call>", "").strip()
            message["tool_calls"] = calls
        messages.append(message)
        if not calls:
            return message["content"]
        for call in calls:
            name = call["function"]["name"]
            args = call["function"]["arguments"]
            print(f"[step {step}] {name}({json.dumps(args)})", flush=True)
            blocks = gate.check(name, args) if gate else []
            if blocks:
                rules = ", ".join(rule for rule, _ in blocks)
                reasons = "; ".join(reason for _, reason in blocks)
                print(f"[step {step}] BLOCKED [{rules}]: {reasons}", flush=True)
                result = f"Blocked by the gate, so the call did not run: {reasons}."
            else:
                result = run_tool(name, args)
            messages.append(
                {"role": "tool", "tool_name": name, "content": result}
            )
    return f"Stopped: reached the limit of {MAX_STEPS} steps."


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("task")
    parser.add_argument("--gate", action="store_true", help="check every tool call")
    options = parser.parse_args()
    print(run(options.task, use_gate=options.gate))
