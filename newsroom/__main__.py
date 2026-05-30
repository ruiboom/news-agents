"""Entry point for `python -m newsroom`.

Delegates to the orchestrator CLI.
"""
from newsroom.orchestrator import cli

if __name__ == "__main__":
    cli()
