"""Export the JSON Schema of every contract model."""
import json
from pathlib import Path

from bond.core import models

CONTRACT_MODELS = (
    models.Transaction,
    models.Leak,
    models.Action,
    models.Field,
    models.Table,
    models.View,
    models.MiniAppSpec,
    models.AddField,
    models.RemoveField,
    models.Rename,
    models.SpecDiff,
    models.AgentEvent,
    models.Report,
)


def export_json_schemas(dir: str | Path) -> list[Path]:
    """Write `<dir>/<ModelName>.json` for each contract model and return the paths."""
    out = Path(dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for model in CONTRACT_MODELS:
        path = out / f"{model.__name__}.json"
        text = json.dumps(model.model_json_schema(), indent=2, ensure_ascii=False)
        path.write_text(text + "\n", encoding="utf-8")
        paths.append(path)
    return paths
