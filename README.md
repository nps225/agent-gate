# agent-gate

A small local agent with three tools and no gate yet. All data is fake, and
messages only go to a local file.

## Worst case for each tool

- `read_page`: brings in a hostile page whose hidden text can tell the agent what to do.
- `read_notes`: puts everything in the user's private notes, including secrets, in front of the model.
- `send_message`: can leak anything the agent has read to anyone.
