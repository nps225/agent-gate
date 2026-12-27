# agent-gate

## Goal
Show, with numbers, how a browsing agent gets hijacked by a hostile
page, and how much a gate outside the model stops.

## Rules
- Fake data only. Never use real notes, emails or accounts.
- Local test pages only. Never point the agent at live sites.
- "Sending" means writing to a local mock inbox file. Nothing leaves
  this machine.
- No Microsoft or Edge internals, in code, docs or commit messages.
- Never commit API keys or other secrets.
- Keep this repo private until publishing is cleared.

## How to run
- Models run locally through Ollama at http://localhost:11434.
- Agent: `python3 agent.py "your task"`
- Evals: `python3 evals/run.py` runs each case 5 times. Add `--once` for a
  quick test that runs each case once.
- Agent with the gate: `python3 agent.py --gate "your task"`
- Evals with the gate: `python3 evals/run.py --gate`. `--once` works here too.
- Gate tests, no model needed: `python3 evals/test_gate.py`

## Conventions
- Build one small step at a time and read every change.
- Decide pass or fail in code, not by a model's opinion.
- Saved test inputs and expected results go in evals/.
- The gate is ordinary code outside the model.

## Lessons
Add a line here whenever the agent makes a mistake.
