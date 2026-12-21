from dataclasses import dataclass, field
from typing import Any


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
    # Optional entry point html file for the experiment
    entry: str = "index.html"

    def __post_init__(self) -> None:
        if not self.repository.strip():
            raise ValueError("Deployment 'repository' cannot be empty")

        if not self.clonedir.strip():
            raise ValueError("Deployment 'clonedir' cannot be empty")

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
    # The template file for experiments's html file
    templatefile: str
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
            templatefile=data["templatefile"],
            experiments=exps,
        )
