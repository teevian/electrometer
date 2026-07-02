import os
import re
import subprocess
import pyvisa
import time
import csv
from datetime import datetime


def _usb_serial_driver_hint():
    try:
        result = subprocess.run(
            ['system_profiler', 'SPUSBDataType'],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""

    usb_info = result.stdout
    if 'Prolific Technology' in usb_info and 'USB-Serial Controller' in usb_info:
        return (
            " macOS sees a Prolific USB-Serial Controller on USB, but no /dev/cu.usbserial "
            "port exists. Reinstall/approve the Prolific PL2303 driver in System Settings > "
            "Privacy & Security, then unplug/replug the adapter."
        )

    return ""


def _select_instrument_address(resource_manager):
    available_resources = resource_manager.list_resources()
    ignored_fragments = (
        'debug-console',
        'wlan-debug',
        'Bluetooth-Incoming-Port',
    )

    preferred_patterns = [
        r'ASRL/dev/cu\.(usb|tty)',
        r'ASRL/dev/tty\.(usb|acm)',
        r'ASRL/dev/cu\.usbmodem',
        r'ASRL/dev/tty\.usbmodem',
    ]

    for resource in available_resources:
        if not resource.startswith('ASRL'):
            continue
        if any(fragment in resource for fragment in ignored_fragments):
            continue
        for pattern in preferred_patterns:
            if re.search(pattern, resource):
                return resource

    serial_resources = [
        res for res in available_resources
        if res.startswith('ASRL') and not any(fragment in res for fragment in ignored_fragments)
    ]
    if serial_resources:
        return serial_resources[0]

    raise RuntimeError(
        f"No suitable instrument serial port found. Available resources: {available_resources}. "
        "Do not use ASRL7::INSTR on macOS unless VISA lists it. Use an address like "
        "'ASRL/dev/cu.usbserial-XXXX::INSTR' after the USB-serial driver creates that port."
        f"{_usb_serial_driver_hint()}"
    )


def run_timed_measurement():
    rm = pyvisa.ResourceManager('@py')
    instrument_address = os.environ.get('KEITHLEY_ADDRESS')
    csv_filename = "timed_diode_data.csv"
    
    # --- Timing Parameters ---
    total_duration = 10.0  # Run for exactly 30 seconds
    interval = 0.5         # Measure every 0.5 seconds
    
    try:
        if instrument_address:
            available_resources = rm.list_resources()
            if instrument_address not in available_resources:
                raise RuntimeError(
                    f"Requested address '{instrument_address}' was not found. "
                    f"Available resources: {available_resources}"
                )
        else:
            instrument_address = _select_instrument_address(rm)

        print(f"Opening instrument at: {instrument_address}")
        keithley = rm.open_resource(
            instrument_address,
            baud_rate=9600,
            data_bits=8,
            read_termination='\r',
            write_termination='\r'
        )
        keithley.timeout = 5000 
        
        # Configure Electrometer
        keithley.write('*RST')
        time.sleep(0.5)
        keithley.write(':CONF:CURR:DC')
        keithley.write(':SENS:CURR:DC:RANG:AUTO ON')
        
        # NPLC 1 takes exactly 20ms on a 50Hz European power grid, 
        # which fits perfectly inside your 500ms (0.5s) interval.
        keithley.write(':SENS:CURR:DC:NPLC 1') 
        keithley.write(':FORM:ELEM READ')

        with open(csv_filename, mode='w', newline='') as file:
            writer = csv.writer(file)
            writer.writerow(["Timestamp", "Time_Elapsed_s", "Current_A"])

            print(f"\nStarting {total_duration}-second measurement at {interval}s intervals...")
            print(f"Logging data to {csv_filename}. Please wait.")
            print("-" * 50)

            # Start the clock
            start_time = time.time()
            next_sample_time = start_time

            while True:
                current_time = time.time()
                elapsed_time = current_time - start_time

                # Stop the loop if we have reached or exceeded 30 seconds
                if elapsed_time > total_duration:
                    break

                # 1. Take the measurement
                reading = keithley.query(':READ?')
                current_amps = float(reading)
                
                # 2. Log the data
                timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3] # Includes milliseconds
                
                print(f"Time: {elapsed_time:05.2f}s | Current: {current_amps:.6e} A")
                writer.writerow([timestamp, round(elapsed_time, 2), current_amps])
                
                # 3. Calculate sleep time to prevent drift
                next_sample_time += interval
                sleep_duration = next_sample_time - time.time()
                
                # Only sleep if we haven't already passed the target time
                if sleep_duration > 0:
                    time.sleep(sleep_duration)

            print("-" * 50)
            print(f"Measurement complete! Total time: {time.time() - start_time:.2f} seconds.")

    except KeyboardInterrupt:
        print("\nMeasurement manually aborted.")
    except Exception as e:
        print(f"\nHardware Error: {e}")
    finally:
        if 'keithley' in locals():
            keithley.close()
        rm.close()
        print("System secured.")

if __name__ == "__main__":
    run_timed_measurement()
