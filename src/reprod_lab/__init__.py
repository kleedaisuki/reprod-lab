"""Estimate subscription productivity from verified jobs and metered usage."""


def main() -> None:
    from .cli import main as cli

    cli()
