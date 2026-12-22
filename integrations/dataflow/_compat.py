"""Optional DataFlow compatibility layer.

When the OpenDCAI DataFlow package is installed, the operators use its real
``OperatorABC`` / ``PipelineABC`` / ``FileStorage`` classes.  When it is not
installed, the same classes are provided by a tiny pandas-backed fallback so
the pipeline can still be run offline (DataFlow requires pandas anyway).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:  # pragma: no cover - exercised only when DataFlow is installed
    from dataflow.core import OperatorABC  # type: ignore
    from dataflow.pipeline import PipelineABC  # type: ignore
    from dataflow.utils.registry import OPERATOR_REGISTRY  # type: ignore
    from dataflow.utils.storage import DataFlowStorage, FileStorage  # type: ignore

    DATAFLOW_AVAILABLE = True
except Exception:  # ImportError or an incompatible DataFlow version
    DATAFLOW_AVAILABLE = False

    class OperatorABC:  # type: ignore[no-redef]
        pass

    class PipelineABC:  # type: ignore[no-redef]
        pass

    class DataFlowStorage:  # type: ignore[no-redef]
        pass

    class _NoopRegistry:
        def register(self):
            def decorator(cls):
                return cls

            return decorator

    OPERATOR_REGISTRY = _NoopRegistry()  # type: ignore[assignment]

    class FileStorage:  # type: ignore[no-redef]
        """Minimal pandas-backed subset of DataFlow's FileStorage API.

        Supported methods used by PlantTrace operators/pipelines:
        ``step()``, ``read("dataframe")``, ``write(dataframe)``.
        """

        def __init__(
            self,
            first_entry_file_name: str | None = None,
            cache_path: str | None = None,
            file_name_prefix: str = "dataflow_cache_step",
            cache_type: str = "jsonl",
            result_path: str | None = None,
            **kwargs: Any,
        ) -> None:
            import pandas as pd

            self._pd = pd
            self.first_entry_file_name = first_entry_file_name
            self.cache_path = Path(cache_path or "./cache_dataflow")
            self.file_name_prefix = file_name_prefix
            self.cache_type = cache_type
            self.result_path = Path(result_path) if result_path else None
            self.step_index = 0
            self._frames: dict[str, Any] = {}
            self._dataframe: Any | None = None
            if first_entry_file_name:
                self._dataframe = self._load_entry(first_entry_file_name)
                self._frames["dataframe"] = self._dataframe

        def _load_entry(self, value: str) -> Any:
            path = Path(value)
            if not path.is_absolute():
                path = Path.cwd() / path
            if not path.is_file():
                raise FileNotFoundError(f"DataFlow entry file not found: {value}")
            if path.suffix.lower() == ".jsonl":
                records = [
                    json.loads(line)
                    for line in path.read_text(encoding="utf-8").splitlines()
                    if line.strip()
                ]
            elif path.suffix.lower() == ".json":
                payload = json.loads(path.read_text(encoding="utf-8"))
                records = payload if isinstance(payload, list) else [payload]
            else:
                raise ValueError(f"fallback FileStorage only reads json/jsonl: {path}")
            return self._pd.DataFrame(records)

        def step(self) -> "FileStorage":
            self.step_index += 1
            return self

        def read(self, key: str = "dataframe") -> Any:
            if key in self._frames:
                return self._frames[key]
            if self._dataframe is not None:
                return self._dataframe
            raise KeyError(f"no dataframe available in fallback FileStorage (key={key})")

        def write(self, dataframe: Any, key: str = "dataframe") -> str:
            self._frames[key] = dataframe
            self._frames["dataframe"] = dataframe
            self._dataframe = dataframe
            self.cache_path.mkdir(parents=True, exist_ok=True)
            suffix = self.cache_type if self.cache_type in {"jsonl", "json", "csv"} else "jsonl"
            out = self.cache_path / f"{self.file_name_prefix}_{self.step_index:04d}.{suffix}"
            if suffix == "jsonl":
                dataframe.to_json(out, orient="records", lines=True, force_ascii=False)
            elif suffix == "json":
                dataframe.to_json(out, orient="records", force_ascii=False, indent=2)
            else:
                dataframe.to_csv(out, index=False, encoding="utf-8")
            return str(out)
