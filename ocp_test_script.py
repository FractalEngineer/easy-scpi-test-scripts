import easy_scpi as scpi
import time
import csv
from datetime import datetime
from pyvisa.constants import Parity, StopBits

# ============================================================================
# TEST PARAMETERS - Edit these values as needed
# ============================================================================
# Instrument connection parameters

PSU_CONNECTION = {
    'port': "COM37",
    'baud_rate': 38400,
    'data_bits': 8,
    'parity': Parity.none,
    'stop_bits': StopBits.one,
    'read_termination': '\n',
    'write_termination': '\n',
    'timeout': 5000
}

LOAD_CONNECTION = {
    'port': "COM38",
    'baud_rate': 9600,
    'data_bits': 8,
    'parity': Parity.none,
    'stop_bits': StopBits.one,
    'read_termination': '\n',
    'write_termination': '\n',
    'timeout': 5000
}

# PSU Configuration
PSU_VOLTAGE = 4.2          # PSU output voltage (V)
PSU_IDLE_CURRENT = 0.1      # Idle current while waiting for DUT (A)
PSU_TEST_CURRENT = 6.0      # Current during test (A)
PSU_MODE = "PARALLEL"       # "PARALLEL" or "SERIAL"

# Load OCP Configuration
OCP_START_CURRENT = 0.1     # Starting load current (A)
OCP_STEP_CURRENT = 0.01     # Current increment per step (A)
OCP_STOP_CURRENT = 10.0      # Maximum load current (A)
OCP_VTH = 3.0               # Voltage threshold for OCP trip (V)

# Test Configuration
VOLTAGE_THRESHOLD = 3.5     # Minimum voltage to detect DUT connection (V)
SETTLE_DELAY = 1.0          # Delay after connection before test (s)
POLL_INTERVAL = 1.0         # Voltage check interval (s)
CSV_FILENAME = "ocp_test_results.csv"

# ============================================================================
# SCPI COMMANDS - Adapt these for different instruments
# ============================================================================
# PSU Commands (adjust prefix if needed)
PSU_CMD = {
    'set_voltage': lambda v: f"VSET {v}",
    'set_current': lambda i: f"ISET {i}",
    'set_parallel': "PARALLEL ON",
    'set_serial': "SERIAL ON",
    'output_on': "OUT 1",
    'output_off': "OUT 0"
}

# Load Commands (REMOTE control via SCPI)
LOAD_CMD = {
    'remote': "REMOTE",
    'config_ocp': "TCONFIG OCP",
    'start': lambda s: f"OCP:START {s}",
    'step': lambda s: f"OCP:STEP {s}",
    'stop': lambda s: f"OCP:STOP {s}",
    'vth': lambda v: f"OCP:VTH {v}",
    'start_test': "START",
    'stop_test': "STOP",
    'check_testing': "TESTING?",
    'check_result': "NG?",
    'read_ocp': "OCP?",
    'read_voltage': "MEAS:VOLT?"
}

# ============================================================================
# MAIN SCRIPT
# ============================================================================

def build_instrument_params(config):
    """Prepare easy-scpi Instrument kwargs from a serial config dict."""
    params = dict(config)
    params.setdefault('read_termination', '\n')
    params.setdefault('write_termination', '\n')
    return params


def setup_csv():
    """Initialize CSV file with headers"""
    try:
        with open(CSV_FILENAME, 'x', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['Sample', 'Timestamp', 'Result', 'OCP_Current_A', 'Notes'])
    except FileExistsError:
        pass  # File already exists

def get_next_sample_number():
    """Get the next sample number from CSV"""
    try:
        with open(CSV_FILENAME, 'r') as f:
            return sum(1 for line in f)  # Count lines (includes header)
    except FileExistsError:
        return 1

def initialize_psu(psu):
    """Configure PSU with initial parameters"""
    print("Initializing PSU...")
    
    # Set output mode
    if PSU_MODE.upper() == "PARALLEL":
        psu.write(PSU_CMD['set_parallel'])
    else:
        psu.write(PSU_CMD['set_serial'])
    
    # Set voltage and idle current
    psu.write(PSU_CMD['set_voltage'](PSU_VOLTAGE))
    psu.write(PSU_CMD['set_current'](PSU_IDLE_CURRENT))
    psu.write(PSU_CMD['output_on'])
    
    print(f"PSU configured: {PSU_VOLTAGE}V, Idle current: {PSU_IDLE_CURRENT}A, Mode: {PSU_MODE}")

def initialize_load(load):
    """Configure electronic load for OCP testing following flowchart sequence"""
    print("Initializing electronic load...")
    
    # Follow flowchart sequence: REMOTE -> TCONFIG -> OCP params -> VTH
    load.write(LOAD_CMD['remote'])
    load.write(LOAD_CMD['config_ocp'])
    load.write(LOAD_CMD['start'](OCP_START_CURRENT))
    load.write(LOAD_CMD['step'](OCP_STEP_CURRENT))
    load.write(LOAD_CMD['stop'](OCP_STOP_CURRENT))
    load.write(LOAD_CMD['vth'](OCP_VTH))
    
    print(f"Load configured: START={OCP_START_CURRENT}A, STEP={OCP_STEP_CURRENT}A, "
          f"STOP={OCP_STOP_CURRENT}A, VTH={OCP_VTH}V")

def wait_for_dut_connection(load):
    """Poll voltage from load until DUT is connected"""
    print(f"\nWaiting for DUT connection (threshold: {VOLTAGE_THRESHOLD}V)...")
    
    while True:
        voltage = float(load.query(LOAD_CMD['read_voltage']))
        
        if voltage >= VOLTAGE_THRESHOLD:
            print(f"DUT detected! Voltage: {voltage:.3f}V")
            return True
        
        time.sleep(POLL_INTERVAL)

def run_ocp_test(psu, load):
    """Execute OCP test sequence"""
    print("\nStarting OCP test sequence...")
    
    # Increase PSU current to test level
    psu.write(PSU_CMD['set_current'](PSU_TEST_CURRENT))
    print(f"PSU current set to {PSU_TEST_CURRENT}A")
    
    # Wait for stable connection
    time.sleep(SETTLE_DELAY)
    
    # Start OCP test
    load.write(LOAD_CMD['start_test'])
    print("OCP test started...")
    
    # Wait for test completion
    max_wait_time = 60  # Maximum 60 seconds for test
    start_time = time.time()
    while True:
        testing_response = load.query(LOAD_CMD['check_testing']).strip()
        print(f"DEBUG: TESTING? response: '{testing_response}'")
        
        if testing_response.upper() == 'ERROR':
            raise ValueError(f"Load returned error when checking TESTING? status")
        
        try:
            testing = int(testing_response)
        except ValueError:
            raise ValueError(f"Unexpected response from TESTING?: '{testing_response}'")
        
        if testing == 0:  # Test complete
            break
        
        if time.time() - start_time > max_wait_time:
            raise TimeoutError("Test did not complete within timeout period")
        
        time.sleep(0.5)
    
    # Read results
    result_response = load.query(LOAD_CMD['check_result']).strip()
    print(f"DEBUG: NG? response: '{result_response}'")
    
    if result_response.upper() == 'ERROR':
        raise ValueError(f"Load returned error when checking NG? result")
    
    try:
        result = int(result_response)
    except ValueError:
        raise ValueError(f"Unexpected response from NG?: '{result_response}'")
    
    ocp_response = load.query(LOAD_CMD['read_ocp']).strip()
    print(f"DEBUG: OCP? response: '{ocp_response}'")
    
    if ocp_response.upper() == 'ERROR':
        raise ValueError(f"Load returned error when reading OCP? value")
    
    try:
        ocp_current = float(ocp_response)
    except ValueError:
        raise ValueError(f"Unexpected response from OCP?: '{ocp_response}'")
    
    result_str = "PASS" if result == 0 else "FAIL"
    print(f"\nTest complete: {result_str}")
    print(f"OCP trip current: {ocp_current:.4f}A")
    
    # Stop test
    load.write(LOAD_CMD['stop_test'])
    
    return result_str, ocp_current

def log_results(sample_num, result, ocp_current, notes=""):
    """Log test results to CSV"""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    with open(CSV_FILENAME, 'a', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([sample_num, timestamp, result, f"{ocp_current:.4f}", notes])
    
    print(f"Results logged to {CSV_FILENAME}")

def main():
    """Main test loop"""
    print("=" * 60)
    print("OCP Testing Automation Script")
    print("=" * 60)
    
    # Initialize CSV
    setup_csv()
    
    # Connect to instruments
    print("\nConnecting to instruments...")
    try:
        psu = scpi.Instrument(**build_instrument_params(PSU_CONNECTION))
        psu.connect()
        psu_idn = psu.query('*IDN?')
        print(f"PSU connected: {psu_idn.strip()}")
        
        load = scpi.Instrument(**build_instrument_params(LOAD_CONNECTION))
        load.connect()
        load_idn = load.query('*IDN?')
        print(f"Load connected: {load_idn.strip()}")
        
        print("Connected successfully!")
    except Exception as e:
        print(f"Error connecting to instruments: {e}")
        return
    
    # Initialize instruments
    try:
        initialize_psu(psu)
        initialize_load(load)
    except Exception as e:
        print(f"Error initializing instruments: {e}")
        return
    
    print("\n" + "=" * 60)
    print("Setup complete. Starting test loop...")
    print("Press Ctrl+C to stop")
    print("=" * 60)
    
    # Main test loop
    sample_num = get_next_sample_number()
    
    try:
        while True:
            # Wait for DUT connection
            wait_for_dut_connection(load)
            
            # Run test
            try:
                result, ocp_current = run_ocp_test(psu, load)
                log_results(sample_num, result, ocp_current)
                sample_num += 1
            except Exception as e:
                print(f"Error during test: {e}")
                log_results(sample_num, "ERROR", 0, str(e))
                sample_num += 1
            
            # Return to idle state
            print("\nReturning to idle state...")
            psu.write(PSU_CMD['set_current'](PSU_IDLE_CURRENT))
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\n\nTest loop stopped by user")
    finally:
        # Cleanup
        print("Shutting down...")
        try:
            psu.write(PSU_CMD['set_current'](PSU_IDLE_CURRENT))
            psu.write(PSU_CMD['output_off'])
            print("PSU returned to idle state and output turned off")
            psu.disconnect()
            load.disconnect()
        except:
            pass
        print("Test session complete")

if __name__ == "__main__":
    main()
