# myo-osc

myo-osc is a server to stream Myo armband data via OSC.

## Starting the server

### With uv (recommended)

```
uv run server.py
```

### With bare python (3.11)

Setup the virtual environment.

```
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

Start the server.

```
python server.py
```

## Requirements

This software was tested on Python 3.11 and requires a Bluetooth interface to connect to a Myo armband.
