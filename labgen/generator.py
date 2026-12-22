import os
import html
import sys
import tomllib
import shutil
import subprocess
from pathlib import Path
from .config import LabConfig, ExperimentConfig
from .utils import check_git, safepath


class ExpGen:
    def __init__(self, toml_path: str) -> None:
        self.toml_path: str = toml_path
        self.labconf: LabConfig
        # path of git exe
        self.git: str
        self.workdir: Path
        self.output: Path
        self.template: Path
        self.rawtmpl: str

    # Load TOML config
    def load_data(self) -> None:
        if not os.path.exists(self.toml_path):
            raise FileNotFoundError(
                f"Experiments config TOML not found at {self.toml_path}"
            )

        with open(self.toml_path, "rb") as f:
            data = tomllib.load(f)
            self.labconf = LabConfig.from_dict(data)
            output_root = Path(self.labconf.output).resolve()
            self.output = safepath(output_root, self.labconf.labtree)
            self.template = safepath(output_root, self.labconf.templatefile)

    def load_template(self) -> None:
        with open(self.template, "r") as f:
            self.rawtmpl = f.read()

    # Create the working directory
    def make_workdir(self) -> None:
        workdir = Path(self.labconf.workdir).resolve()
        try:
            workdir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise RuntimeError(
                f"Failed to create work directory '{workdir}' : {e}"
            ) from e
        self.workdir = workdir

    def get_exp_deploy_source(self, exp: ExperimentConfig) -> Path:
        repo_dir = safepath(self.workdir, exp.deployment.clonedir)
        source_dir = safepath(repo_dir, exp.deployment.source)

        if exp.build.enabled and exp.build.output:
            return safepath(source_dir, exp.build.output)

        return source_dir

    def extract_content(self, raw : str) -> str:
        if os.environ.get("ISLOCAL") is not None:
            return raw

        start_marker = "<!-- LABGEN:START -->"
        end_marker = "<!-- LABGEN:END -->"

        start = raw.find(start_marker)
        if start == -1:
            raise ValueError("Labgen experiment entry start marker not found")

        end = raw.find(end_marker, start + len(start_marker))

        if end == -1:
            raise ValueError("Labgen experiment entry end marker not found")
        start += len(start_marker)
        return raw[start:end].strip()


    def build_html_entry(self, exp: ExperimentConfig, ct: str) -> str:
        replacements = {
            "META_TITLE": html.escape(exp.name, quote=True),
            "META_DESCRIPTION": html.escape(exp.description, quote=True),
            "RAW_CONTENT": self.extract_content(ct),
        }

        tmpl = self.rawtmpl

        for marker, val in replacements.items():
            token = "{{" + marker + "}}"

            if token not in tmpl:
                raise ValueError(f"Missing template marker : '{token}'")

            tmpl = tmpl.replace(token, val)

        return tmpl

    def deploy_experiment(self, exp: ExperimentConfig) -> None:
        source = self.get_exp_deploy_source(exp)
        dest = safepath(self.output, exp.deployment.destination)
        temp = safepath(self.output, f"{exp.deployment.destination}.tmp")
        entry = safepath(source, exp.deployment.entry)

        if not source.is_dir():
            raise FileNotFoundError(
                f"Deployment source directory not found {source}"
            )

        if not entry.is_file(follow_symlinks=False):
            raise FileNotFoundError(f"Deployment entry file not found {entry}")

        if temp.exists():
            shutil.rmtree(temp)

        _ = shutil.copytree(source, temp)

        with open(entry, "r") as f:
            with open(temp / exp.deployment.entry, "w") as o:
                _ = o.write(self.build_html_entry(exp, f.read()))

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
                str(safepath(self.workdir, exp.deployment.clonedir)),
            ],
            cwd=self.workdir,
            check=True,
        )

        return self.workdir / exp.deployment.clonedir

    def build_experiment(self, exp: ExperimentConfig) -> None:
        print(f"\t[*] Building '{exp.name}'")
        print(f"\t\t* Cloning repository at '{exp.deployment.destination}'")
        repo_dir = safepath(self.workdir, exp.deployment.clonedir)

        if repo_dir.exists():
            shutil.rmtree(repo_dir)

        repo = self.clone_experiment(exp)

        source_dir = safepath(repo, exp.deployment.source)

        if not source_dir.is_dir():
            raise FileNotFoundError(
                f"Source directory not found: '{source_dir}'"
            )

        if exp.build.enabled:
            print("\t\t[*] Running build command")
            _ = subprocess.run(exp.build.command, cwd=source_dir, check=True)

            assert exp.build.output is not None

            output = safepath(source_dir, exp.build.output)

            if not output.is_dir():
                raise FileNotFoundError(
                    f"Build output directory not found {output}"
                )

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
        self.load_template()
        print(f"[+] Created working directory at '{self.workdir}'")
        print(f"[+] Building Experiments [{len(self.labconf.experiments)}]")
        self.build_all_experiments()
        print(f"[-] Finished Build Experiments")
        print(f"[+] Deploying Experiments")
        self.deploy_all_experiments()
        print(f"[-] Finished Deploying Experiments")
        print()
        print("===== Finished LabGen Script =====")
