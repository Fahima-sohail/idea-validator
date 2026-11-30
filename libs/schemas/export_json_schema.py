import json
from pathlib import Path
from . import models, endpoints

OUT = Path(__file__).parent / "json"
OUT.mkdir(exist_ok=True)
for module in (models, endpoints):
    for name, cls in vars(module).items():
        if isinstance(cls, type) and hasattr(cls, "model_json_schema") and cls.__module__ == module.__name__ and name not in {"SchemaModel", "EndpointModel"}:
            (OUT / f"{name}.schema.json").write_text(json.dumps(cls.model_json_schema(), indent=2) + "\n", encoding="utf-8")
