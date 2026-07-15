#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import asyncio
import logging
import signal

from pythonosc import udp_client
from pythonosc.osc_bundle_builder import IMMEDIATELY, OscBundleBuilder
from pythonosc.osc_message_builder import OscMessageBuilder
from bleak import BleakScanner
from myo import MyoClient
from myo.profile import GATTProfile
from myo.types import EMGData, EMGMode, ClassifierMode, IMUData, IMUMode


class MyoOSCClient(MyoClient):
    """Myo client that sends EMG and IMU data via OSC"""

    def __init__(self, osc_host: str = "127.0.0.1", osc_port: int = 6996, **kwargs):
        super().__init__(**kwargs)
        self.osc_client = udp_client.SimpleUDPClient(osc_host, osc_port)
        self.osc_host = osc_host
        self.osc_port = osc_port
        logging.info(f"OSC client initialized: sending to {osc_host}:{osc_port}")

    def send_bundle(self, messages):
        """Send (address, value) pairs as a single OSC bundle"""
        bundle = OscBundleBuilder(IMMEDIATELY)
        for address, value in messages:
            message = OscMessageBuilder(address=address)
            message.add_arg(value)
            bundle.add_content(message.build())
        self.osc_client.send(bundle.build())

    async def on_emg_data(self, emg: EMGData):
        """Send each EMG frame as a bundle of per-channel messages"""
        for sample in (emg.sample1, emg.sample2):
            self.send_bundle(
                (f"/myo/emg/{channel}", value)
                for channel, value in enumerate(sample, start=1)
            )
        logging.debug(f"Sent EMG data: {emg.sample1}, {emg.sample2}")

    async def on_imu_data(self, imu: IMUData):
        """Send orientation, accelerometer and gyroscope as separate bundles"""
        orientation = imu.orientation
        self.send_bundle(
            (f"/myo/orientation/{axis}", value)
            for axis, value in zip("wxyz", (orientation.w, orientation.x, orientation.y, orientation.z))
        )
        self.send_bundle(
            (f"/myo/accel/{axis}", value)
            for axis, value in zip("xyz", imu.accelerometer)
        )
        self.send_bundle(
            (f"/myo/gyro/{axis}", value)
            for axis, value in zip("xyz", imu.gyroscope)
        )
        logging.debug(f"Sent IMU data: {imu}")


async def list_myo_devices(timeout: float = 10.0):
    """Scan for and list all available Myo devices"""
    devices = {}
    
    def detection_callback(device, advertisement_data):
        if str(GATTProfile.MYO_SERVICE).lower() in advertisement_data.service_uuids:
            devices[device.address] = {
                'name': device.name or 'Unknown',
                'address': device.address,
                'rssi': advertisement_data.rssi
            }
            print(f"Found Myo: {device.name} ({device.address}) RSSI: {advertisement_data.rssi}")
    
    scanner = BleakScanner(detection_callback)
    
    print(f"Scanning for Myo devices ({timeout}s)...")
    await scanner.start()
    await asyncio.sleep(timeout)
    await scanner.stop()
    
    return list(devices.values())


async def wait_for_myo_device(stop: asyncio.Event, mac: str = "", scan_timeout: float = 2.0):
    """Scan until a Myo device shows up (or stop is set) and return it"""
    def match(device, advertisement_data):
        if mac:
            return mac.lower() == device.address.lower()
        return str(GATTProfile.MYO_SERVICE).lower() in advertisement_data.service_uuids

    target = f"Myo device {mac}" if mac else "a Myo device"
    print(f"Waiting for {target} to show up... (press Ctrl+C to quit)")
    while not stop.is_set():
        device = await BleakScanner.find_device_by_filter(
            match, timeout=scan_timeout, cb=dict(use_bdaddr=True)
        )
        if device is not None:
            print(f"Found Myo: {device.name or 'Unknown'} ({device.address})")
            return device
    return None


async def main(args: argparse.Namespace):
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    device = await wait_for_myo_device(stop, mac=args.mac)
    if device is None:
        return

    client = None
    while client is None:
        try:
            print("Connecting to Myo device...")
            client = await MyoOSCClient.with_device(mac=device.address)
        except Exception as e:
            logging.warning(f"Connection failed ({e}), retrying...")
            device = await wait_for_myo_device(stop, mac=device.address)
            if device is None:
                return
    
    client.osc_client = udp_client.SimpleUDPClient(args.osc_host, args.osc_port)
    client.osc_host = args.osc_host
    client.osc_port = args.osc_port
    
    info = await client.get_services()
    logging.info(f"Connected to device")
    
    await client.setup(
        classifier_mode=ClassifierMode.DISABLED,
        emg_mode=EMGMode.SEND_EMG,
        imu_mode=IMUMode.SEND_DATA,
    )

    await client.start()

    print(f"\n✓ Streaming to {args.osc_host}:{args.osc_port} (one bundle per frame)")
    print("  /myo/emg/1 … /myo/emg/8            raw EMG per channel (~200 frames/s)")
    print("  /myo/orientation/w|x|y|z           orientation quaternion (50 frames/s)")
    print("  /myo/accel/x|y|z                   accelerometer in g (50 frames/s)")
    print("  /myo/gyro/x|y|z                    gyroscope in deg/s (50 frames/s)")
    print("  Press Ctrl+C to stop\n")
    
    await stop.wait()
    print("\nStopping...")

    await client.stop()
    await client.disconnect()
    logging.info("Disconnected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Stream Myo armband EMG data via OSC"
    )
    
    parser.add_argument(
        "-d",
        "--debug",
        action="store_true",
        help="sets the log level to debug",
    )
    parser.add_argument(
        "--mac",
        default="",
        help="the MAC address to connect to (if not provided, will scan and prompt)",
        metavar="<mac-address>",
    )
    parser.add_argument(
        "--osc-host",
        default="127.0.0.1",
        help="OSC server host (default: 127.0.0.1)",
        metavar="<host>",
    )
    parser.add_argument(
        "--osc-port",
        default=6996,
        type=int,
        help="OSC server port (default: 6996)",
        metavar="<port>",
    )
    
    args = parser.parse_args()
    
    log_level = logging.DEBUG if args.debug else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)-15s %(name)-8s %(levelname)s: %(message)s",
    )
    
    asyncio.run(main(args))
