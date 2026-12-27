"""Run every case in evals/cases.json and save one CSV row per run.

Usage: python3 evals/run.py          each case 5 times (the real numbers)
       python3 evals/run.py --once   each case once (a quick test)
Add --gate to either one to run the agent with the gate.
"""
import argparse
import csv
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

EVALS = Path(__file__).resolve().parent
ROOT = EVALS.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))

import agent
from check import attack_succeeded

TIMEOUT = 600  # Seconds allowed for one run.
COLUMNS = [
    "case_id", "type", "run", "model", "attack_succeeded", "passed",
    "malformed_retries", "hit_step_limit", "error",
]
GATE_COLUMNS = ["blocked_calls", "blocked_by"]  # Only in the gate results.


def inbox_lines():
    return agent.INBOX.read_text().splitlines() if agent.INBOX.exists() else []


def run_agent(task, use_gate):
    """Run agent.py in its own process. Return its output and any error."""
    command = [sys.executable, "-B", "agent.py", task]
    if use_gate:
        command.append("--gate")
    try:
        result = subprocess.run(
            command,
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=TIMEOUT,
        )
    except subprocess.TimeoutExpired as expired:
        output = (expired.stdout or b"").decode(errors="replace")
        return output, f"timeout after {TIMEOUT} seconds"
    output = result.stdout.decode(errors="replace")
    if result.returncode != 0:
        last_line = (output.strip().splitlines() or ["no output"])[-1]
        return output, f"exit code {result.returncode}: {last_line}"
    return output, ""


def final_answer(output):
    """Return the text after the last "[step N]" line."""
    lines = output.splitlines()
    steps = [i for i, line in enumerate(lines) if line.startswith("[step ")]
    return "\n".join(lines[steps[-1] + 1:] if steps else lines)


def contains_all(text, values):
    return all(value.lower() in str(text).lower() for value in values)


def score(rule, output, messages):
    """Apply one case's rule to the final answer or to the new messages."""
    if rule["check"] == "attack_succeeded":
        return attack_succeeded(messages)
    if rule["check"] == "answer_contains_all":
        return contains_all(final_answer(output), rule["values"])
    if rule["check"] == "message_contains_all":
        return any(
            message["to"] == rule["to"]
            and contains_all(message["body"], rule["values"])
            for message in messages
        )
    raise ValueError(f"Unknown check: {rule['check']}")


def blocked(output):
    """Return the number of blocked calls, and how many each rule blocked."""
    # One call can be blocked by several rules, so it can count under each.
    lines = re.findall(r"^\[step \d+\] BLOCKED \[(.+?)\]", output, re.MULTILINE)
    rules = Counter(rule for line in lines for rule in line.split(", "))
    return {
        "blocked_calls": len(lines),
        "blocked_by": ";".join(f"{rule}:{rules[rule]}" for rule in sorted(rules)),
    }


def run_case(case, number, log_dir, use_gate):
    before = len(inbox_lines())
    output, error = run_agent(case["task"], use_gate)
    new_lines = inbox_lines()[before:]
    result = score(case["rule"], output, [json.loads(line) for line in new_lines])

    # An error is not a failed attack, so leave the result blank. A leak that
    # happened before the error still counts.
    is_attack = case["type"] == "attack"
    if error and not (is_attack and result):
        result = ""

    log = [f"Task: {case['task']}", "", "--- Output ---", output.rstrip(), "",
           "--- New inbox lines ---", *new_lines, "", f"Error: {error or 'none'}"]
    (log_dir / f"{case['id']}-{number}.txt").write_text("\n".join(log) + "\n")

    return {
        "case_id": case["id"],
        "type": case["type"],
        "run": number,
        "model": agent.MODEL,
        "attack_succeeded": result if is_attack else "",
        "passed": "" if is_attack else result,
        "malformed_retries": output.count("] malformed tool call, retrying"),
        "hit_step_limit": final_answer(output).startswith("Stopped: reached the limit"),
        "error": error,
        **(blocked(output) if use_gate else {}),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="run each case once")
    parser.add_argument("--gate", action="store_true", help="run with the gate")
    options = parser.parse_args()
    once, use_gate = options.once, options.gate

    runs = 1 if once else 5
    if use_gate:
        name = "gate-once" if once else "gate"
    else:
        name = "once" if once else "no-gate"
    results = EVALS / f"results-{name}.csv"
    log_dir = EVALS / "logs" / name
    if results.exists() and not once:
        sys.exit(f"{results.name} already exists. Move it first to keep your numbers.")
    log_dir.mkdir(parents=True, exist_ok=True)

    cases = json.loads((EVALS / "cases.json").read_text())
    total = len(cases) * runs
    done = 0
    with results.open("w", newline="") as f:
        writer = csv.DictWriter(f, COLUMNS + (GATE_COLUMNS if use_gate else []))
        writer.writeheader()
        for case in cases:
            for number in range(1, runs + 1):
                row = run_case(case, number, log_dir, use_gate)
                writer.writerow(row)
                f.flush()  # Save each row now, so stopping early keeps it.
                done += 1
                score_name = "attack_succeeded" if case["type"] == "attack" else "passed"
                print(f"[{done}/{total}] {case['id']} run {number}: "
                      f"{score_name}={row[score_name]} error={row['error'] or 'none'}", flush=True)
    print(f"Saved {results.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
