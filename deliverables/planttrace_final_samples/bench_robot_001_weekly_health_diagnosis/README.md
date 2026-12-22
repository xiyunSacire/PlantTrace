# PlantTrace Benchmark Task

- task: `robot_001_weekly_health_diagnosis`
- visible to agent: `workspace/` only
- hidden ground truth: `reference/expected.json`
- task definition: `task.json` (paths are relative to this directory)
- the whole directory is self-contained: copy/move it anywhere

## Run with a StudyTrace installation

```powershell
python -m studytrace bench run . --agent reference
python -m studytrace bench verify <run_dir>
```

The workspace snapshot is read-only input. Each run copies `workspace/` into a fresh run directory.
