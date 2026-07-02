import argparse
import os
import pathlib
import subprocess
import time

import pyvisa


IGNORED_SERIAL_FRAGMENTS = (
    "debug-console",
    "wlan-debug",
    "Bluetooth-Incoming-Port",
)


def usb_serial_driver_hint():
    try:
        result = subprocess.run(
            ["system_profiler", "SPUSBDataType"],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""

    usb_info = result.stdout
    if "Prolific Technology" in usb_info and "USB-Serial Controller" in usb_info:
        return (
            "\n\nmacOS sees a Prolific USB-Serial Controller on USB, but no "
            "/dev/cu.usbserial port exists. Reinstall/approve the Prolific "
            "PL2303 driver in System Settings > Privacy & Security, then "
            "unplug/replug the adapter."
        )

    return ""


def print_available_resources(resource_manager):
    resources = resource_manager.list_resources()
    print("Available VISA resources:")
    for resource in resources:
        print(f"  {resource}")

    usable_serial = [
        resource
        for resource in resources
        if resource.startswith("ASRL")
        and not any(fragment in resource for fragment in IGNORED_SERIAL_FRAGMENTS)
    ]
    if usable_serial:
        return

    print(
        "\nNo usable serial SourceMeter port was found. The listed ASRL ports "
        "are macOS internal/debug ports, not the Keithley."
        f"{usb_serial_driver_hint()}"
    )


def upload_script(instrument, script_path, script_name):
    instrument.write(f"script.delete('{script_name}')")
    instrument.write(f"loadscript {script_name}")

    for line in script_path.read_text().splitlines():
        instrument.write(line)

    instrument.write("endscript")


def main():
    parser = argparse.ArgumentParser(
        description="Upload and run a TSP file on a Keithley SourceMeter."
    )
    parser.add_argument("script", nargs="?", default="blink.tsp")
    parser.add_argument(
        "address",
        nargs="?",
        default=os.environ.get("KEITHLEY_SMU_ADDRESS") or os.environ.get("KEITHLEY_ADDRESS"),
        help="VISA address, or set KEITHLEY_SMU_ADDRESS/KEITHLEY_ADDRESS.",
    )
    parser.add_argument("--baud-rate", type=int, default=None)
    args = parser.parse_args()

    script_path = pathlib.Path(args.script)
    if not script_path.exists():
        raise FileNotFoundError(script_path)

    rm = pyvisa.ResourceManager()
    try:
        if not args.address:
            print_available_resources(rm)
            raise SystemExit(
                "Pass the SourceMeter VISA address as an argument, "
                "or set KEITHLEY_SMU_ADDRESS."
            )

        open_kwargs = {
            "read_termination": "\n",
            "write_termination": "\n",
        }
        if args.baud_rate is not None:
            open_kwargs["baud_rate"] = args.baud_rate

        instrument = rm.open_resource(args.address, **open_kwargs)
        instrument.timeout = 30000

        script_name = script_path.stem.replace("-", "_")
        print(f"Connected to {args.address}")
        print(f"Uploading {script_path} as TSP script '{script_name}'")

        upload_script(instrument, script_path, script_name)
        time.sleep(0.2)

        print("Running script...")
        instrument.query(f"{script_name}.run(); print('done')")
        print("Done.")
    finally:
        if "instrument" in locals():
            instrument.close()
        rm.close()


if __name__ == "__main__":
    main()
