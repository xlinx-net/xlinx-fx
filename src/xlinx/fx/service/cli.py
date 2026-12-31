from __future__ import annotations

from typing import Final

import click

from xlinx.fx.logging import install

"""Shared Click helpers for services.

This keeps Click usage centralized so individual services can expose
nested subcommands (run, discover, emulate, etc.) without each one
having to reimplement the same boilerplate.

Typical usage in a service (e.g. ``barcode2mqtt``)::

    from xlinx.fx.service.cli import create_service_cli

    cli = create_service_cli("barcode2mqtt")

    @cli.command()
    def run() -> None:
        ...  # existing main() logic

    @cli.command()
    def emulate() -> None:
        ...  # testing / emulation entrypoint

    def main() -> None:
        cli()  # console_script should point here

Services can access the bound structlog logger via ``ctx.obj["logger"]``
using Click's ``@click.pass_obj`` mechanism.
"""

_LOG_LEVEL_CHOICES: Final[tuple[str, ...]] = ("DEBUG", "INFO", "WARNING", "ERROR")


def create_service_cli(
    service_name: str,
    *,
    default_log_level: str = "INFO",
    default_command: str | None = "run",
) -> click.Group:
    """Create a reusable Click command group for a service.

    Parameters
    ----------
    service_name:
        Logical name of the service (e.g. ``"barcode2mqtt"``). Used to
        tag logs via :func:`xlinx.fx.logging.install`.
    default_log_level:
        Default log level if neither ``--log-level`` nor ``LOG_LEVEL``
        are provided. Case-insensitive.
    default_command:
        Name of the subcommand to invoke when no explicit command is
        given (e.g. ``"run"``). Set to ``None`` to require an explicit
        subcommand.

    Returns
    -------
    click.Group
        A configured Click command group. Services should define
        subcommands on this group and then call it from their
        ``main()`` entrypoint.
    """

    normalized_default = default_log_level.upper()
    if normalized_default not in _LOG_LEVEL_CHOICES:
        msg = f"Unsupported default_log_level: {default_log_level!r}"
        raise ValueError(msg)

    level_choices = tuple(level.lower() for level in _LOG_LEVEL_CHOICES)

    @click.group(
        context_settings={"help_option_names": ["-h", "--help"]},
        invoke_without_command=default_command is not None,
    )
    @click.option(
        "--log-level",
        type=click.Choice(level_choices, case_sensitive=False),
        default=normalized_default.lower(),
        show_default=True,
        envvar="LOG_LEVEL",
        help=(
            "Logging level for the service. Can also be set via LOG_LEVEL "
            "environment variable."
        ),
    )
    @click.pass_context
    def cli(ctx: click.Context, log_level: str) -> None:
        # Initialize structlog + stdlib logging once per process.
        logger = install(service=service_name, level=log_level.upper())
        ctx.obj = {
            "logger": logger,
            "service_name": service_name,
        }

        # If invoked without an explicit subcommand, dispatch to the
        # default command (typically "run") when configured.
        if ctx.invoked_subcommand is None and default_command is not None:
            cmd = cli.get_command(ctx, default_command)
            if cmd is None:
                raise click.UsageError(
                    f"Default command {default_command!r} is not defined "
                    f"for service {service_name!r}"
                )
            ctx.invoke(cmd)

    return cli
