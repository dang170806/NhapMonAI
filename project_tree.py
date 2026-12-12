from pathlib import Path

folders = [
    "data/raw/hk",
    "data/raw/oyster",  
    "data/raw/cobia",
    "data/interim",
    "data/processed",
    "data/train",
    "data/test",
    "notebooks",
    "src/data",
    "reports/figures",
    "configs"
]

for folder in folders:
    Path(folder).mkdir(parents=True, exist_ok=True)

print("Project structure created!")