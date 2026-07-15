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

## OSC streams

Each frame is sent as an OSC bundle so all values of a frame arrive atomically.

| Bundle | Addresses | Values | Rate |
|---|---|---|---|
| EMG | `/myo/emg/1` … `/myo/emg/8` | raw EMG per channel (int) | ~200 frames/s |
| Orientation | `/myo/orientation/w\|x\|y\|z` | quaternion (float) | 50 frames/s |
| Accelerometer | `/myo/accel/x\|y\|z` | g (float) | 50 frames/s |
| Gyroscope | `/myo/gyro/x\|y\|z` | deg/s (float) | 50 frames/s |

## Requirements

This software was tested on Python 3.11 and requires a Bluetooth interface to connect to a Myo armband.
