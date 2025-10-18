#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import asyncio
import logging

from pythonosc import udp_client
from bleak import BleakScanner
from myo import MyoClient
from myo.profile import GATTProfile
from myo.types import EMGData, EMGMode, ClassifierMode, IMUMode


class MyoOSCClient(MyoClient):
    """Myo client that sends EMG data via OSC"""
    
    def __init__(self, osc_host: str = "127.0.0.1", osc_port: int = 8000, **kwargs):
        super().__init__(**kwargs)
        self.osc_client = udp_client.SimpleUDPClient(osc_host, osc_port)
        self.osc_host = osc_host
        self.osc_port = osc_port
        logging.info(f"OSC client initialized: sending to {osc_host}:{osc_port}")
    
    async def on_emg_data(self, emg: EMGData):
        """Send EMG data via OSC when received"""
        self.osc_client.send_message("/myo/emg", emg.sample1)
        self.osc_client.send_message("/myo/emg", emg.sample2)
        logging.debug(f"Sent EMG data: {emg.sample1}, {emg.sample2}")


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


async def main(args: argparse.Namespace):
    print("Connecting to Myo device...")
    client = await MyoOSCClient.with_device(mac=args.mac)
    
    client.osc_client = udp_client.SimpleUDPClient(args.osc_host, args.osc_port)
    client.osc_host = args.osc_host
    client.osc_port = args.osc_port
    
    info = await client.get_services()
    logging.info(f"Connected to device")
    
    await client.setup(
        classifier_mode=ClassifierMode.DISABLED,
        emg_mode=EMGMode.SEND_EMG,
        imu_mode=IMUMode.NONE,
    )
    
    await client.start()
    
    print(f"\n✓ Streaming EMG data to {args.osc_host}:{args.osc_port} on address /myo/emg")
    print(f"  EMG data format: 8 integer values (one per sensor)")
    print("  Press Ctrl+C to stop\n")
    
    try:
        await asyncio.Event().wait()
    except KeyboardInterrupt:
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
        default=8000,
        type=int,
        help="OSC server port (default: 8000)",
        metavar="<port>",
    )
    
    args = parser.parse_args()
    
    log_level = logging.DEBUG if args.debug else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)-15s %(name)-8s %(levelname)s: %(message)s",
    )
    
    asyncio.run(main(args))
