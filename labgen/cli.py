import argparse

DEFAULT_TOML_PATH = "data/experiments.toml"


class CliArgs(argparse.Namespace):
    toml_file: str = DEFAULT_TOML_PATH
    pass


def cli() -> CliArgs:
    parser = argparse.ArgumentParser()

    _ = parser.add_argument(
        "-t",
        "--toml-file",
        type=str,
        default=DEFAULT_TOML_PATH,
        help="Path to experiments TOML data",
    )
    return parser.parse_args(namespace=CliArgs())
