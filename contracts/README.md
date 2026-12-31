# HTTP contract

The FastAPI route definitions and their request and response schemas in apps/api/app produce the runtime OpenAPI contract. The versioned snapshot is [openapi.json](openapi.json). The running API serves the schema at /openapi.json and the interactive reference at /docs. Operations that return untyped database projections currently have less specific response schemas than the typed identity and transaction endpoints.

Regenerate the snapshot from the repository root after an API change. The command imports the app and writes the schema without connecting to the database.

```powershell
$env:PYTHONPATH = "apps/api"
python -c "import json; from pathlib import Path; from app.main import app; Path('contracts/openapi.json').write_bytes((json.dumps(app.openapi(), indent=2, sort_keys=True) + chr(10)).encode('utf-8'))"
```

Verify that the snapshot and runtime schema agree.

```powershell
python -c "import json; from pathlib import Path; from app.main import app; assert json.loads(Path('contracts/openapi.json').read_text(encoding='utf-8')) == app.openapi()"
```
