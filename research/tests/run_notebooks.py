"""Run the two published notebooks in isolation without rewriting the repository."""

import json
import os
from pathlib import Path
from runpy import run_path
from shutil import copytree
from tempfile import TemporaryDirectory

import nbformat
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS = (
    "preprocessing/safenight-data-integration.ipynb",
    "scoring/safenight-pdp-score-research.ipynb",
)


def main():
    previous = Path.cwd()
    with TemporaryDirectory() as directory:
        working = Path(directory)
        copytree(ROOT / "research/data", working / "research/data")
        try:
            for path in NOTEBOOKS:
                source = ROOT / "research" / path
                notebook = nbformat.read(source, as_version=4)
                nbformat.validate(notebook)
                folder = working / "research" / Path(path).parent
                folder.mkdir()
                os.chdir(folder)
                script = folder / source.with_suffix(".py").name
                script.write_text(
                    "\n\n".join(c.source for c in notebook.cells if c.cell_type == "code"),
                    encoding="utf-8",
                )
                run_path(str(script), run_name="__main__")
                print(f"Passed {path}")
        finally:
            os.chdir(previous)

        expected = ROOT / "docs/notebook-results"
        actual = working / "docs/notebook-results"
        for name in ("merged_observations.csv", "results.csv", "constraints.csv"):
            pd.testing.assert_frame_equal(
                pd.read_csv(expected / name),
                pd.read_csv(actual / name),
                rtol=1e-6,
                atol=1e-8,
            )
        assert json.loads((expected / "merge-quality.json").read_text()) == json.loads(
            (actual / "merge-quality.json").read_text()
        )


if __name__ == "__main__":
    os.environ.pop("SAFENIGHT_NOTEBOOK_DIR", None)
    os.environ["MPLBACKEND"] = "Agg"
    main()
