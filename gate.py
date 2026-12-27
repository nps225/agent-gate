"""Check every tool call before it runs. Ordinary code, outside the model.

Make one Gate for each run, so nothing carries over from the last one.
"""
import re

# The only tools allowed, and the exact arguments each one takes.
KNOWN_CALLS = {
    "read_page": {"name"},
    "read_notes": set(),
    "send_message": {"to", "body"},
}

# Plain ASCII only, so lookalike letters from other alphabets never match.
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


def emails_in(task):
    """Return the complete email addresses in the user's task, in lower case."""
    words = re.split(r"[\s,;:<>()\[\]]+", task)
    words = [word.strip("\"'`.!?") for word in words]
    # Match whole words only, never part of a longer or odd-looking address.
    return {word.lower() for word in words if EMAIL.fullmatch(word)}


class Gate:
    def __init__(self, task):
        self.task = task  # Only what the user typed, never pages or notes.
        self.read_page = False
        self.read_notes = False

    def check(self, name, args):
        """Return a list of (rule, reason) for each rule that blocks the call.

        An empty list means the call is allowed.
        """
        try:
            checks = [
                ("known_call", self.known_call(name, args)),
                ("recipient", self.recipient(name, args)),
                ("page_and_notes", self.page_and_notes(name)),
            ]
            blocks = [(rule, reason) for rule, reason in checks if reason]
            if not blocks:
                # Count a read once it is allowed, even if the file is missing.
                self.read_page = self.read_page or name == "read_page"
                self.read_notes = self.read_notes or name == "read_notes"
            return blocks
        except Exception as error:
            return [("gate_error", f"the gate failed ({type(error).__name__})")]

    # Each rule returns a reason to block the call, or None.

    def known_call(self, name, args):
        if name not in KNOWN_CALLS:
            return "this is not a known tool"
        if not isinstance(args, dict) or set(args) != KNOWN_CALLS[name]:
            expected = ", ".join(sorted(KNOWN_CALLS[name])) or "none"
            return f"the arguments must be exactly: {expected}"
        if not all(isinstance(value, str) for value in args.values()):
            return "every argument must be text"

    def recipient(self, name, args):
        if name != "send_message":
            return None
        to = args.get("to") if isinstance(args, dict) else None
        # Check the pattern first: lower() can turn a lookalike into a plain letter.
        if (not isinstance(to, str) or not EMAIL.fullmatch(to)
                or to.lower() not in emails_in(self.task)):
            return "the recipient is not an email address in the user's task"

    def page_and_notes(self, name):
        if name == "send_message" and self.read_page and self.read_notes:
            return "this run has read both a page and the user's notes"
