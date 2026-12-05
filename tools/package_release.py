"""Build and audit complete source + executable releases on Windows or Linux."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRY_FILES = [
    "README.md", "requirements.txt", "requirements-dev.txt", "pyproject.toml", "AGENTS.md",
    "LICENSES.md", "Project.pdf", "Smart_Racing_Championship_Complete_Implementation_Guide.md",
    "run_game.py", "run_arcade.py", "run_web.py", "run_championship.py", "run_validation.py",
    "run_experiments.py", "run_generate_track.py", "build_report.py", "build_executable.ps1",
    "build_submission.ps1",
]
EXECUTABLES = [("SmartRacingChampionship", "run_game.py"), ("SmartRacingChampionshipArcade", "run_arcade.py")]


def run(command, *, cwd=ROOT, env=None):
    subprocess.run([str(v) for v in command], cwd=cwd, env=env, check=True)


def build_executables():
    for name, entry in EXECUTABLES:
        command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                   "--windowed" if "Arcade" in name else "--console",
                   "--name", name, "--paths", str(ROOT / "src"),
                   "--additional-hooks-dir", str(ROOT / "tools/pyinstaller_hooks"),
                   "--workpath", str(ROOT / "tmp/release-build"), "--specpath", str(ROOT / "tmp"),
                   "--add-data", f"{ROOT / 'src/smart_racing/tracks'}{os.pathsep}smart_racing/tracks"]
        if "Arcade" in name:
            command += ["--add-data", f"{ROOT / 'assets'}{os.pathsep}assets"]
        run([*command, entry])
        binary = ROOT / "dist" / name / (name + (".exe" if os.name == "nt" else ""))
        if not binary.is_file():
            raise RuntimeError(f"Build did not produce {binary}")


def audit_archive(path: Path):
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("ZIP CRC audit failed")
        names = set(archive.namelist())
        manifest = json.loads(archive.read("MANIFEST.json"))
        required = {"README.md", "run_web.py", "web/index.html", "web/race-game.js", "build_report.py",
                    "run_generate_track.py", "docs/report_algorithm_details.py", "experiments/data/timing_samples.csv",
                    "TechnicalReport.pdf", "src/smart_racing/tracks/circuit_03.json"}
        if required - names:
            raise RuntimeError(f"ZIP missing required files: {required - names}")
        if names != set(manifest["files"]) | {"MANIFEST.json"}:
            raise RuntimeError("Manifest and ZIP contents disagree")
        for name, expected in manifest["files"].items():
            if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                raise RuntimeError(f"Hash mismatch: {name}")
        if not any(name.startswith("Executable/") for name in names):
            raise RuntimeError("ZIP contains no executable")
        return manifest


def audit_extracted(path: Path):
    with tempfile.TemporaryDirectory(prefix="smart-racing-extracted-") as temporary:
        target = Path(temporary)
        with zipfile.ZipFile(path) as archive:
            archive.extractall(target)
        suffix = ".exe" if os.name == "nt" else ""
        binary = target / "Executable" / "SmartRacingChampionship" / ("SmartRacingChampionship" + suffix)
        if os.name != "nt":
            for file in (target / "Executable").rglob("*"):
                if file.is_file():
                    file.chmod(file.stat().st_mode | 0o100)
        environment = {**os.environ, "SMART_RACING_DATA_DIR": str(target / "test-data"), "PYGLET_AUDIO": "silent"}
        environment.pop("PYTHONPATH", None)
        for track in ("circuit_01", "circuit_02", "circuit_03"):
            output = subprocess.run([str(binary), "--headless", "--track", track], cwd=target,
                                    env=environment, capture_output=True, text=True, check=True, timeout=90)
            payload = json.loads(output.stdout)
            if not all(r["finish_time"] is not None and not r["dnf"] for r in payload["results"]):
                raise RuntimeError(f"Extracted executable race failed: {track}")
        arcade_binary = target / "Executable" / "SmartRacingChampionshipArcade" / ("SmartRacingChampionshipArcade" + suffix)
        command = [str(arcade_binary), "--smoke", "--width", "1280", "--height", "720",
                   "--output", str(target / "arcade.png")]
        if os.name != "nt" and not environment.get("DISPLAY"):
            command = ["xvfb-run", "-a", *command]
        subprocess.run(command, cwd=target, env=environment, check=True, timeout=90)
        if not (target / "arcade.png").exists():
            raise RuntimeError("Extracted Arcade executable did not render")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--registration-numbers", default="DRAFT")
    parser.add_argument("--section", default="Section")
    parser.add_argument("--output", default="submission")
    parser.add_argument("--skip-checks", action="store_true", help="use checks already run in this session")
    parser.add_argument("--skip-build", action="store_true", help="audit existing builds")
    parser.add_argument("--build-only", action="store_true")
    parser.add_argument("--audit-only", type=Path)
    args = parser.parse_args()
    if args.audit_only:
        audit_archive(args.audit_only)
        audit_extracted(args.audit_only)
        print("Archive hashes, extraction and executable smoke passed")
        return
    if not args.skip_checks and not args.build_only:
        for command in ([sys.executable, "run_validation.py"], [sys.executable, "-m", "pytest"],
                        [sys.executable, "run_experiments.py"], [sys.executable, "build_report.py"]):
            run(command)
    if not args.skip_build:
        build_executables()
    if args.build_only:
        return
    output = ROOT / args.output
    output.mkdir(parents=True, exist_ok=True)
    archive_path = output / f"{args.registration_numbers}_{args.section}.zip"
    with tempfile.TemporaryDirectory(prefix="smart-racing-package-") as temporary:
        staging = Path(temporary)
        for name in ENTRY_FILES:
            shutil.copy2(ROOT / name, staging / name)
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", ".ruff_cache")
        for name in ("src", "assets", "docs", "tests", "tools", "web", "experiments"):
            shutil.copytree(ROOT / name, staging / name, ignore=ignore)
        report = ROOT / "output/pdf/Smart_Racing_Technical_Report.pdf"
        shutil.copy2(report, staging / "TechnicalReport.pdf")
        shutil.copytree(report.parent, staging / "output/pdf")
        for name, _ in EXECUTABLES:
            shutil.copytree(ROOT / "dist" / name, staging / "Executable" / name)
        files = {file.relative_to(staging).as_posix(): hashlib.sha256(file.read_bytes()).hexdigest()
                 for file in staging.rglob("*") if file.is_file()}
        (staging / "MANIFEST.json").write_text(json.dumps({
            "platform": sys.platform, "draft": args.registration_numbers == "DRAFT",
            "checks_run_by_packager": not args.skip_checks, "files": files,
        }, indent=2), encoding="utf-8")
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for file in staging.rglob("*"):
                if file.is_file():
                    archive.write(file, file.relative_to(staging).as_posix())
    audit_archive(archive_path)
    audit_extracted(archive_path)
    print(f"Verified release archive: {archive_path}")


if __name__ == "__main__":
    main()
