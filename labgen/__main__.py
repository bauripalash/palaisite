from .cli import cli
from .generator import ExpGen


def main():
    args = cli()
    x = ExpGen(args.toml_file)
    x.setup()


if __name__ == "__main__":
    main()
