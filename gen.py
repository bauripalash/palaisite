import argparse
from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
import subprocess
import tomllib
from typing import Any

DEFAULT_TOML_PATH = "data/experiments.toml"


# Deployment Configuration for Experiment
@dataclass
class DeploymentConfig:
    # git repository link
    repository: str
    # Where the repository will be cloned inside the working directory
    clonedir: str
    # Inside the repository, in which directory our experiment directory lives
    source: str
    # In which path the experiment will be deployed [domain]/[lab]/[destination]
    destination: str
    # The branch of the repository
    branch: str = "main"

    def __post_init__(self) -> None:
        if not self.repository.strip():
            raise ValueError("Deployment 'repository' cannot be empty")

        if not self.destination.strip():
            raise ValueError("Deployment 'destination' cannot be empty")


# Build Configuration for Experiments [Optional]
@dataclass
class BuildConfig:
    # Does this experiment has building step
    enabled: bool = False
    # build command for building the experiment
    command: list[str] = field(default_factory=list)
    # Where the build step will put the output files 
    # in respective to the source directory
    output: str | None = None

    def __post_init__(self) -> None:
        if self.enabled:
            if not self.command:
                raise ValueError(
                    "Build 'command' must be provided when building is enabled"
                )
            if not self.output or not self.output.strip():
                raise ValueError(
                    "Build 'output' must be provided when building is enabled"
                )


# Base Experiment Configuration
@dataclass
class ExperimentConfig:
    # Name of the experiment
    name: str
    # Description of the experiment
    description: str
    # Should the experiment be deployed
    enabled: bool
    # Deployment config for this experiment
    deployment: DeploymentConfig
    # Build config for this experiment
    build: BuildConfig = field(default_factory=BuildConfig)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ExperimentConfig:
        return cls(
            name=data["name"],
            description=data["description"],
            enabled=data["enabled"],
            deployment=DeploymentConfig(**data["deployment"]),
            build=BuildConfig(**data.get("build", {})),
        )


# Base Configuration
@dataclass
class LabConfig:
    # Output directory where the experiments will be deployed
    # should be same as hugo `output` directory
    output: str
    # The path for experiments [domain]/[labtree]/[experiment]
    labtree: str
    # Working directory where the repos will cloned and built
    workdir: str
    # List of experiments
    experiments: list[ExperimentConfig] = field(default_factory=list)

    def __post_init__(self) -> None:
        seen_names: set[str] = set()
        seen_dests: set[str] = set()

        for ex in self.experiments:
            if not ex.enabled:
                continue
            if ex.name in seen_names:
                raise ValueError(f"Duplicate experiment name found '{ex.name}'")
            seen_names.add(ex.name)

            dest = ex.deployment.destination
            if dest in seen_dests:
                raise ValueError(
                    f"Duplicate experiment destination found '{dest}'"
                )
            seen_dests.add(dest)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LabConfig:
        exps: list[ExperimentConfig] = []
        for e in data.get("experiments", []):
            exps.append(ExperimentConfig.from_dict(e))

        return cls(
            output=data["output"],
            labtree=data["labtree"],
            workdir=data["workdir"],
            experiments=exps,
        )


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


def check_git() -> str:
    git = shutil.which("git")
    if git is None:
        raise RuntimeError(
            "Git executable not found. Please make sure git is available"
        )
    return git


class ExpGen:
    def __init__(self, toml_path: str) -> None:
        self.toml_path: str = toml_path
        self.labconf: LabConfig
        # path of git exe
        self.git: str
        self.workdir: Path
        self.output: Path

    # Load TOML config
    def load_data(self) -> None:
        if not os.path.exists(self.toml_path):
            raise FileNotFoundError(
                f"Experiments config TOML not found at {self.toml_path}"
            )

        with open(self.toml_path, "rb") as f:
            data = tomllib.load(f)
            self.labconf = LabConfig.from_dict(data)
            self.output = Path(self.labconf.output) / self.labconf.labtree
            

    # Create the working directory
    def make_workdir(self) -> None:
        workdir = Path(self.labconf.workdir)
        try:
            workdir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise RuntimeError(
                f"Failed to create work directory '{workdir}' : {e}"
            ) from e
        self.workdir = workdir

    def get_exp_deploy_source(self, exp: ExperimentConfig) -> Path:
        repo_dir = self.workdir / exp.deployment.clonedir
        source_dir = repo_dir / exp.deployment.source

        if exp.build.enabled and exp.build.output:
            return source_dir / exp.build.output

        return source_dir

    def deploy_experiment(self, exp: ExperimentConfig) -> None:
        source = self.get_exp_deploy_source(exp)
        dest = self.output / exp.deployment.destination
        temp = dest.with_name(f"{dest.name}.tmp")

        if not source.is_dir():
            raise FileNotFoundError(
                f"Deployment source directory not found {source}"
            )

        if temp.exists():
            shutil.rmtree(temp)

        _ = shutil.copytree(source, temp)

        if dest.exists():
            shutil.rmtree(dest)

        _ = temp.rename(dest)

        print(f"\t[+] Deployed '{exp.name}' to {dest}")

    def clone_experiment(self, exp: ExperimentConfig) -> Path:

        _ = subprocess.run(
            [
                self.git,
                "clone",
                "--branch",
                exp.deployment.branch,
                "--single-branch",
                exp.deployment.repository,
                str(exp.deployment.clonedir),
            ],
            cwd=self.workdir,
            check=True,
        )

        return self.workdir / exp.deployment.clonedir

    def build_experiment(self, exp: ExperimentConfig) -> None:
        print(f"\t[*] Building '{exp.name}'")
        print(f"\t\t* Cloning repository at '{exp.deployment.destination}'")
        repo_dir = self.workdir / exp.deployment.clonedir

        if repo_dir.exists():
            shutil.rmtree(repo_dir)

        repo = self.clone_experiment(exp)

        source_dir = repo / exp.deployment.source

        if not source_dir.is_dir():
            raise FileNotFoundError(
                f"Source directory not found: '{source_dir}'"
            )

        if exp.build.enabled:
            print("\t\t[*] Running build command")
            _ = subprocess.run(exp.build.command, cwd=source_dir, check=True)
            print("\t\t[/] Finished running build command")

        print(f"\t[/] Finished Building '{exp.name}'")

    def build_all_experiments(self) -> None:
        for ex in self.labconf.experiments:
            if not ex.enabled:
                print(f"[-] Skipping disabled experiment '{ex.name}'")
                continue

            self.build_experiment(ex)

    def deploy_all_experiments(self) -> None:
        for ex in self.labconf.experiments:
            if not ex.enabled:
                continue

            self.deploy_experiment(ex)


    def setup(self) -> None:
        print("===== Starting LabGen Script =====")
        print()
        print("[+] Checking Git")
        self.git = check_git()
        print(f"\t+ Git found at '{self.git}'")
        print("[+] Loading Experiments config")
        self.load_data()
        print("[-] Finished loading Experiments config")
        self.make_workdir()
        print(f"[+] Created working directory at '{self.workdir}'")
        print(f"[+] Building Experiments [{len(self.labconf.experiments)}]")
        self.build_all_experiments()
        print(f"[-] Finished Build Experiments")
        print(f"[+] Deploying Experiments")
        self.deploy_all_experiments()
        print(f"[-] Finished Deploying Experiments")
        print()
        print("===== Finished LabGen Script =====")


def main():
    args = cli()
    x = ExpGen(args.toml_file)
    x.setup()


if __name__ == "__main__":
    main()
