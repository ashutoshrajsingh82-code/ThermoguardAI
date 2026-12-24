# Environment Setup

## Backend

Supported local runtime: Python 3.13.x, Node.js 22.x LTS, and npm 10.x. Run Python commands from the repository root using `.venv\Scripts\python.exe`; do not substitute system Python after creating the environment. Docker uses Python 3.13 and Node 22 images.

```powershell
& .\.venv\Scripts\python.exe --version
& .\.venv\Scripts\python.exe -m pip check
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

`backend/requirements.txt` is the application dependency manifest. `requirements.txt` at the repository root is a broader captured development environment and is not needed to run the API. For a clean setup, create the environment and install the backend manifest:

```powershell
py -3.13 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

`py -3.13` is only used to create the virtual environment. After creation, invoke Python and pip through `.venv\Scripts\python.exe`.

Run automated backend and cross-phase tests:

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests use Python's standard `unittest` framework and can also be collected by pytest if it is installed. Pytest is not required by the backend runtime manifest.

## Frontend

Use Node.js and npm from `frontend`:

```powershell
Set-Location frontend
npm ci
npm test
npm run build
```

Return to the repository root with `Set-Location ..`. The lockfile is used by `npm ci`; do not regenerate it as part of routine setup.
