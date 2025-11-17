import requests
import time
import json
import signal
import sys

# ANSI Color Codes
GREEN = "\033[92m"
YELLOW = "\033[93m"import requests
import time
import json
import signal
import sys
import tkinter as tk
from tkinter import scrolledtext, messagebox, ttk
import threading

# ANSI Color Codes (Kept for log formatting, but the GUI handles the actual color)
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
RESET = "\033[0m"
# NEW CONSTANT FOR STATUS/PROGRESS COLOR
DARK_BLUE = "\033[34m"


class BitaxeBenchmarkApp(tk.Frame):
    def __init__(self, master):
        super().__init__(master)
        self.master = master
        master.title("Bitaxe Overclocking Benchmark GUI")

        # --- Configuration ---
        # IP is no longer hardcoded; it's set via the GUI
        self.bitaxe_ip = "" 
        self.default_ip_placeholder = "http://192.168.2.118"
        
        self.core_voltages = [1150, 1155, 1160, 1170, 1175, 1180, 1185, 1190, 1195, 1200]
        self.frequencies = [550, 575, 600, 605, 610, 620, 625, 630, 640, 645, 650, 655, 660, 665, 670, 675, 680, 685,
                            690, 700, 710, 715, 725]
        self.cool_down_voltage = 1050
        self.cool_down_frequency = 575
        self.cool_down_time = 300
        self.benchmark_time = 750
        self.sample_interval = 150
        self.max_temp = 66
        self.max_allowed_voltage = 1250
        self.max_allowed_frequency = 750

        # --- Progress/State Variables ---
        self.total_combinations = len(self.core_voltages) * len(self.frequencies)
        self.current_test_count = 0
        self.sample_max = self.benchmark_time // self.sample_interval
        self.results = []
        self.default_voltage = None
        self.default_frequency = None
        self.is_running = threading.Event()
        self.system_reset_done = False
        self.benchmark_thread = None
        self.start_time = None  # To track overall benchmark start time
        
        # Total expected time for a rough initial estimate (sec)
        self.total_expected_time = self.total_combinations * (self.benchmark_time + self.cool_down_time)


        # --- Setup ---
        self._validate_config()
        self._setup_widgets()
        master.protocol("WM_DELETE_WINDOW", self.on_closing)
        signal.signal(signal.SIGINT, self._handle_sigint)

    def _validate_config(self):
        if any(v > self.max_allowed_voltage for v in self.core_voltages):
            raise ValueError(f"Error: Voltage exceeds max allowed {self.max_allowed_voltage}mV.")
        if any(f > self.max_allowed_frequency for f in self.frequencies):
            raise ValueError(f"Error: Frequency exceeds max allowed {self.max_allowed_frequency}Mhz.")

    def _setup_ip_input(self):
        """Sets up the input field for the Bitaxe IP address."""
        ip_frame = tk.Frame(self)
        ip_frame.pack(fill='x', pady=(0, 10))

        tk.Label(ip_frame, text="Bitaxe IP/URL:", font=('Arial', 10, 'bold')).pack(side=tk.LEFT, padx=(0, 5))
        
        self.ip_entry_var = tk.StringVar(value=self.default_ip_placeholder)
        self.ip_entry = tk.Entry(ip_frame, textvariable=self.ip_entry_var, width=35)
        self.ip_entry.pack(side=tk.LEFT, padx=5)

        self.ip_set_button = tk.Button(ip_frame, text="Set IP", command=self.set_bitaxe_ip)
        self.ip_set_button.pack(side=tk.LEFT, padx=10)

        # Status indicator for IP
        self.ip_status_var = tk.StringVar(value="IP Not Set")
        self.ip_status_label = tk.Label(ip_frame, textvariable=self.ip_status_var, fg="red", font=('Arial', 10, 'italic'))
        self.ip_status_label.pack(side=tk.LEFT, padx=5)

    def set_bitaxe_ip(self):
        """Reads the IP from the entry field, validates it, and updates internal state."""
        ip = self.ip_entry_var.get().strip()
        
        if not ip:
            self.ip_status_var.set("Error: IP cannot be empty.")
            self.ip_status_label.config(fg="red")
            self.start_button.config(state=tk.DISABLED)
            return

        # Simple check for protocol presence and prefixing if missing
        if not (ip.startswith("http://") or ip.startswith("https://")):
            ip = "http://" + ip

        self.bitaxe_ip = ip
        self.ip_status_var.set(f"IP Set: {ip}")
        self.ip_status_label.config(fg="green")
        self.log(f"Bitaxe IP set to: {self.bitaxe_ip}", DARK_BLUE)
        self.start_button.config(state=tk.NORMAL) # Enable start button after successful setting


    def _setup_widgets(self):
        self.pack(padx=10, pady=10)

        # Setup IP Configuration
        self._setup_ip_input()

        # Status/Progress Display
        self.status_var = tk.StringVar(value="Status: Ready. Please enter and set the Bitaxe IP.")
        self.status_label = tk.Label(self, textvariable=self.status_var, font=('Arial', 10, 'bold'), anchor='w')
        self.status_label.pack(fill='x', pady=5)

        # --- Overall Progress Timer (NEW) ---
        initial_time_format = self._format_time(self.total_expected_time)
        self.overall_timer_var = tk.StringVar(value=f"Estimated Overall Time Left: {initial_time_format}")
        self.overall_timer_label = tk.Label(self, textvariable=self.overall_timer_var, font=('Arial', 14, 'bold'), 
                                            fg='#990000', anchor='center') # Use a distinct color for overall
        self.overall_timer_label.pack(fill='x', pady=5)
        # ------------------------------------

        # --- Current Test Timer (RENAMED) ---
        self.current_timer_var = tk.StringVar(value="Current Test Time Left: 00d 00h 00m 00s")
        self.current_timer_label = tk.Label(self, textvariable=self.current_timer_var, font=('Arial', 12, 'bold'), 
                                            fg='#004d99', anchor='center')
        self.current_timer_label.pack(fill='x', pady=(0, 10))
        # ------------------------------------

        # --- Overall Progress Bar ---
        self.overall_progress_var = tk.DoubleVar(value=0)
        self.overall_progress_label = tk.Label(self, text=f"Overall Progress (0/{self.total_combinations} Tests)",
                                               anchor='w')
        self.overall_progress_label.pack(fill='x', pady=(5, 0))
        self.overall_progress_bar = ttk.Progressbar(self, orient="horizontal", mode="determinate",
                                                    maximum=self.total_combinations, variable=self.overall_progress_var)
        self.overall_progress_bar.pack(fill='x', padx=10)

        # --- Current Test Progress Bar ---
        self.current_progress_var = tk.DoubleVar(value=0)
        self.current_progress_label = tk.Label(self, text=f"Current Test Progress (0/{self.sample_max} Samples)",
                                               anchor='w')
        self.current_progress_label.pack(fill='x', pady=(5, 0))
        self.current_progress_bar = ttk.Progressbar(self, orient="horizontal", mode="determinate",
                                                    maximum=self.sample_max, variable=self.current_progress_var)
        self.current_progress_bar.pack(fill='x', padx=10)

        # Logging Area (ScrolledText)
        self.log_area = scrolledtext.ScrolledText(self, width=100, height=25, wrap=tk.WORD, font=('Courier', 9))
        self.log_area.pack(pady=5)

        # Tag configuration
        self.log_area.tag_config("green", foreground="green")
        self.log_area.tag_config("blue", foreground="dark blue")  # Dark Blue for progress/status messages
        self.log_area.tag_config("red", foreground="red")

        # Buttons
        self.start_button = tk.Button(self, text="Start Benchmark", command=self.start_benchmark_thread,
                                      font=('Arial', 10, 'bold'))
        self.start_button.pack(side=tk.LEFT, padx=10, pady=10)
        self.start_button.config(state=tk.DISABLED) # Start disabled until IP is set

        self.stop_button = tk.Button(self, text="Stop & Reset", command=self.stop_benchmark, font=('Arial', 10, 'bold'))
        self.stop_button.pack(side=tk.LEFT, padx=10, pady=10)
        self.stop_button.config(state=tk.DISABLED)

    # --- Time Utility Functions ---
    def _format_time(self, total_seconds):
        """Converts total seconds into Days, Hours, Minutes, and Seconds string format (DDd HHh MMm SSs)."""
        seconds = int(total_seconds)
        
        days = seconds // (3600 * 24)
        seconds %= (3600 * 24)
        
        hours = seconds // 3600
        seconds %= 3600
        
        minutes = seconds // 60
        seconds %= 60
        
        secs = seconds

        # Format with Dd Hh Mm Ss headers
        return f"{days:02d}d {hours:02d}h {minutes:02d}m {secs:02d}s"

    def _update_timer(self, seconds_remaining, var_to_update, prefix="Time Left: "):
        """Updates a specified timer label safely from the background thread."""
        formatted_time = self._format_time(max(0, seconds_remaining))
        self.master.after(0, lambda: var_to_update.set(f"{prefix}{formatted_time}"))

    def _update_overall_timer(self):
        """Calculates and updates the Estimated Time Remaining (ETR) for the whole benchmark."""
        if not self.start_time or not self.is_running.is_set():
            return
        
        elapsed_time = time.time() - self.start_time
        
        # Estimate based on completed tests
        if self.current_test_count > 0:
            # Time spent per test cycle (including cooldown/setup) so far
            time_per_test = elapsed_time / self.current_test_count
            
            remaining_tests = self.total_combinations - self.current_test_count
            time_remaining = remaining_tests * time_per_test
        else:
            # Use the initial static estimate before the first test is complete
            time_remaining = self.total_expected_time
        
        self._update_timer(time_remaining, self.overall_timer_var, prefix="Estimated Overall Time Left: ")
        
    # ------------------------------------

    # --- Thread-Safe Output ---

    def log(self, message, color=RESET):
        """Replaces print() and safely writes to the GUI log from any thread."""
        color_map = {
            GREEN: "green", YELLOW: "blue", RED: "red", DARK_BLUE: "blue", RESET: "default"
        }
        tag = color_map.get(color, "default")
        self.master.after(0, lambda: self._update_log_widget(message, tag))

    def _update_log_widget(self, message, tag):
        self.log_area.insert(tk.END, message.strip() + "\n", tag)
        self.log_area.see(tk.END)

    def update_status(self, status):
        """Updates the status bar."""
        self.master.after(0, lambda: self.status_var.set(f"Status: {status}"))

    # --- Threading and Control ---

    def start_benchmark_thread(self):
        # Prevent starting if IP is not set
        if not self.bitaxe_ip:
            messagebox.showerror("Configuration Error", "Please enter and set the Bitaxe IP address first.")
            return

        if not self.is_running.is_set():
            self.is_running.set()
            self.start_button.config(state=tk.DISABLED)
            self.stop_button.config(state=tk.NORMAL)
            self.update_status("Starting benchmarking process...")
            # Initialize both timers
            self._update_timer(self.benchmark_time, self.current_timer_var, prefix="Current Test Time Left: ")
            self._update_overall_timer()

            self.benchmark_thread = threading.Thread(target=self._run_benchmark_logic, daemon=True)
            self.benchmark_thread.start()

    def stop_benchmark(self):
        if self.is_running.is_set():
            self.log("Benchmarking interrupted by user. Initiating graceful shutdown...", RED)
            self.is_running.clear()
            self.stop_button.config(state=tk.DISABLED)
            self.update_status("Stopping and Resetting Bitaxe...")

    def on_closing(self):
        """Handles the window being closed."""
        if self.is_running.is_set():
            if messagebox.askyesno("Exit Confirmation",
                                   "Benchmark is running. Do you want to stop and reset the miner before exiting?"):
                self.stop_benchmark()
                if self.benchmark_thread and self.benchmark_thread.is_alive():
                    # Attempt to wait for the thread to finish its cleanup
                    self.benchmark_thread.join(timeout=5)
        self.master.destroy()

    def _handle_sigint(self, signum, frame):
        """Handle CTRL+C interrupt."""
        if self.is_running.is_set():
            self.log("Benchmarking interrupted via CTRL+C.", RED)
            self.is_running.clear()
            sys.exit(0)

    # --- Core API and System Logic (Refactored) ---

    def fetch_default_settings(self):
        try:
            response = requests.get(f"{self.bitaxe_ip}/api/system/info", timeout=10)
            response.raise_for_status()
            system_info = response.json()
            self.default_voltage = system_info.get("coreVoltage", 1050)
            self.default_frequency = system_info.get("frequency", 550)
            self.log(
                f"Default settings determined:\n  Core Voltage: {self.default_voltage}mV\n  Frequency: {self.default_frequency}MHz",
                GREEN)
        except requests.exceptions.RequestException as e:
            self.log(f"Error fetching default system settings: {e}. Using fallback defaults.", RED)
            self.default_voltage = 1200
            self.default_frequency = 550

    def set_system_settings(self, core_voltage, frequency):
        settings = {"coreVoltage": core_voltage, "frequency": frequency}
        try:
            response = requests.patch(f"{self.bitaxe_ip}/api/system", json=settings, timeout=10)
            response.raise_for_status()
            self.log(f"Applying settings: V={core_voltage}mV, F={frequency}MHz", DARK_BLUE)
            time.sleep(2)
            self.restart_system()
        except requests.exceptions.RequestException as e:
            self.log(f"Error setting system settings: {e}", RED)

    def restart_system(self):
        try:
            self.log("Restarting Bitaxe system...", DARK_BLUE)
            response = requests.post(f"{self.bitaxe_ip}/api/system/restart", timeout=10)
            response.raise_for_status()

            # Wait for system to become responsive
            for _ in range(120 // 5):
                if not self.is_running.is_set(): return
                time.sleep(5)
        except requests.exceptions.RequestException as e:
            self.log(f"Error restarting the system: {e}", RED)

    def get_system_info(self):
        retries = 3
        for attempt in range(retries):
            try:
                response = requests.get(f"{self.bitaxe_ip}/api/system/info", timeout=10)
                response.raise_for_status()
                return response.json()
            except requests.exceptions.RequestException as e:
                time.sleep(5)
        return None

    def benchmark_iteration(self, core_voltage, frequency):
        self.log(f"\n--- Testing V:{core_voltage}mV, F:{frequency}MHz ---", GREEN)
        hash_rates, temperatures, power_consumptions = [], [], []
        total_samples = self.benchmark_time // self.sample_interval

        self.current_progress_var.set(0)  # Reset progress bar
        samples_taken_count = 0

        # Loop for the total benchmark time in seconds, updating the timer every second.
        for elapsed_time in range(1, self.benchmark_time + 1):
            if not self.is_running.is_set():
                self._update_timer(0, self.current_timer_var, prefix="Current Test Time Left: ")
                return None, None, None

            time_remaining = self.benchmark_time - elapsed_time
            
            # Update current test timer countdown
            self._update_timer(time_remaining, self.current_timer_var, prefix="Current Test Time Left: ")
            
            # Update overall timer based on total elapsed time
            self._update_overall_timer()

            # Check for sample point: if elapsed_time is a multiple of sample_interval
            if elapsed_time % self.sample_interval == 0:
                samples_taken_count += 1

                info = self.get_system_info()
                if info is None: continue

                temp = info.get("temp")
                if temp is None: continue

                if temp >= self.max_temp:
                    self.log(f"Temperature exceeded {self.max_temp}°C! Test aborted.", RED)
                    self._update_timer(0, self.current_timer_var, prefix="Current Test Time Left: ")
                    return None, None, None

                hash_rate = info.get("hashRate")
                power_consumption = info.get("power")

                if hash_rate is None or power_consumption is None: continue

                hash_rates.append(hash_rate)
                temperatures.append(temp)
                power_consumptions.append(power_consumption)

                # --- PROGRESS BAR UPDATE ---
                self.master.after(0, self.current_progress_var.set, samples_taken_count)
                self.master.after(0, self.current_progress_label.config, {
                    'text': f"Current Test Progress (V:{core_voltage} F:{frequency} - {samples_taken_count}/{total_samples} Samples)"})
                # ---------------------------

                self.log(f"Sample {samples_taken_count}/{total_samples}: Hash={hash_rate} GH/s, Temp={temp}°C",
                         DARK_BLUE)

            # Wait for 1 second before the next tick
            time.sleep(1)

        # Ensure the current test timer is zeroed out at the end
        self._update_timer(0, self.current_timer_var, prefix="Current Test Time Left: ")

        # Calculate results
        if hash_rates:
            avg_hashrate = sum(hash_rates) / len(hash_rates)
            avg_temp = sum(temperatures) / len(temperatures)
            avg_power = sum(power_consumptions) / len(power_consumptions)
            efficiency_jth = avg_power / (avg_hashrate / 1_000)

            self.log(
                f"Avg Hashrate: {avg_hashrate:.2f} GH/s, Avg Temp: {avg_temp:.1f}°C, Efficiency: {efficiency_jth:.2f} J/TH",
                GREEN)

            return avg_hashrate, avg_temp, efficiency_jth
        return None, None, None

    def cool_down(self):
        self.log("Cooling down...", YELLOW)
        self.set_system_settings(self.cool_down_voltage, self.cool_down_frequency)

        cool_down_seconds = self.cool_down_time  # 300 seconds

        # Loop for cool-down period, updating the timer every second
        for t in range(cool_down_seconds, -1, -1):
            if not self.is_running.is_set():
                self._update_timer(0, self.current_timer_var, prefix="Cool Down: ")
                return

            # Update Current Test/Cool Down Timer
            self._update_timer(t, self.current_timer_var, prefix="Cool Down: ")
            
            # Update Overall Timer
            self._update_overall_timer()


            # Update status message for cool-down progress
            self.update_status(f"Cooling Down... {self._format_time(t)} remaining.")

            if t > 0:
                time.sleep(1)

        self.restart_system()
        self.update_status("Cool down complete. Starting next test.")

    def save_results(self):
        try:
            with open("bitaxe_benchmark_results.json", "w") as f:
                json.dump(self.results, f, indent=4)
            self.log("Results saved to bitaxe_benchmark_results.json", GREEN)
        except IOError as e:
            self.log(f"Error saving results to file: {e}", RED)

    def reset_to_best_setting(self):
        self.log("Initiating final system reset...", YELLOW)
        if not self.results:
            self.log("No valid results found. Applying fallback defaults.", YELLOW)
            self.set_system_settings(self.default_voltage, self.default_frequency)
        else:
            best_result = sorted(self.results, key=lambda x: x["averageHashRate"], reverse=True)[0]
            best_voltage = best_result["coreVoltage"]
            best_frequency = best_result["frequency"]

            self.log(f"Applying best settings found (V:{best_voltage}mV, F:{best_frequency}MHz)", GREEN)
            self.set_system_settings(best_voltage, best_frequency)

        self.log("System reset complete.", GREEN)

    # --- Main Logic Thread ---

    def _run_benchmark_logic(self):
        """The main loop that runs in a separate thread."""
        self.start_time = time.time()
        
        try:
            self.fetch_default_settings()

            self.current_test_count = 0
            for voltage in self.core_voltages:
                for freq in self.frequencies:
                    if not self.is_running.is_set(): return

                    # --- OVERALL PROGRESS UPDATE ---
                    self.current_test_count += 1
                    self.master.after(0, self.overall_progress_var.set, self.current_test_count)
                    self.master.after(0, self.overall_progress_label.config, {
                        'text': f"Overall Progress ({self.current_test_count}/{self.total_combinations} Tests)"})
                    # -----------------------------

                    self.set_system_settings(voltage, freq)
                    avg_hashrate, avg_temp, efficiency_jth = self.benchmark_iteration(voltage, freq)

                    if avg_hashrate is not None:
                        self.results.append({
                            "coreVoltage": voltage,
                            "frequency": freq,
                            "averageHashRate": avg_hashrate,
                            "averageTemperature": avg_temp,
                            "efficiencyJTH": efficiency_jth
                        })
                    else:
                        # Only cool down if the test was aborted due to temp or interruption
                        if self.is_running.is_set():  # Only cool down if not fully stopped
                            self.cool_down()

                    self.save_results()
                    self._update_overall_timer() # Update ETR after a full cycle

        except Exception as e:
            self.log(f"An unexpected error occurred: {e}", RED)

        finally:
            self.finalize_cleanup()

    def finalize_cleanup(self):
        """Cleanup operations guaranteed to run after benchmarking or interruption."""
        if not self.system_reset_done:
            self.reset_to_best_setting()
            self.system_reset_done = True

        top_5_results = sorted(self.results, key=lambda x: x["averageHashRate"], reverse=True)[:5]
        self.log("\n--- Benchmarking Completed ---", GREEN)

        if top_5_results:
            self.log("Top 5 Performing Settings:", GREEN)
            for i, result in enumerate(top_5_results, 1):
                self.log(
                    f"Rank {i}: V:{result['coreVoltage']}mV, F:{result['frequency']}MHz, Hashrate:{result['averageHashRate']:.2f} GH/s, Eff:{result['efficiencyJTH']:.2f} J/TH",
                    GREEN)
        else:
            self.log("No valid results were found during benchmarking.", RED)

        self.is_running.clear()
        # Final reset of both timer displays
        self._update_timer(0, self.current_timer_var, prefix="Current Test Time Left: ")
        self._update_timer(0, self.overall_timer_var, prefix="Estimated Overall Time Left: ")
        
        self.master.after(0, self.start_button.config, {'state': tk.NORMAL})
        self.master.after(0, self.stop_button.config, {'state': tk.DISABLED})
        self.master.after(0, self.current_progress_var.set, 0)
        self.update_status("Finished.")


# --- Main Application Execution ---
if __name__ == "__main__":
    # To prevent potential threading/GUI issues with requests
    # Set a default Bitaxe IP for testing/initial run
    if len(sys.argv) > 1:
        # Note: This logic for setting the IP via command line arguments is now redundant 
        # but kept for backward compatibility if the user chooses to use it.
        # The GUI method is now the primary way to set the IP.
        BitaxeBenchmarkApp.bitaxe_ip = sys.argv[1]

    root = tk.Tk()
    app = BitaxeBenchmarkApp(root)
    root.mainloop()
RED = "\033[91m"
RESET = "\033[0m"

# Configuration
bitaxe_ip = "http://192.168.2.118"
core_voltages = [1150, 1175, 1200]
frequencies = [550, 575, 600]
cool_down_voltage = 1166
cool_down_frequency = 400
cool_down_time = 300  # set x time in seconds
benchmark_time = 9000  # set x time in seconds
sample_interval = 150  # set x time in seconds
max_temp = 66
max_allowed_voltage = 1250
max_allowed_frequency = 700

# Validate core voltages
if any(voltage > max_allowed_voltage for voltage in core_voltages):
    raise ValueError(RED + f"Error: One or more core voltage values exceed the maximum allowed value of {max_allowed_voltage}mV. Please check the input and try again." + RESET)

# Validate frequency
if any(frequency > max_allowed_frequency for frequency in frequencies):
    raise ValueError(RED + f"Error: One or more frequency values exceed the maximum allowed value of {max_allowed_frequency}Mhz. Please check the input and try again." + RESET)

# Results storage
results = []

# Dynamically determined default settings
default_voltage = None
default_frequency = None

def fetch_default_settings():
    global default_voltage, default_frequency
    try:
        response = requests.get(f"{bitaxe_ip}/api/system/info", timeout=10)
        response.raise_for_status()
        system_info = response.json()
        default_voltage = system_info.get("coreVoltage", 1050)  # Fallback to 1250 if not found
        default_frequency = system_info.get("frequency", 550)  # Fallback to 550 if not found
        print(GREEN + f"Default settings determined:\n"
                      f"  Core Voltage: {default_voltage}mV\n"
                      f"  Frequency: {default_frequency}MHz" + RESET)
    except requests.exceptions.RequestException as e:
        print(RED + f"Error fetching default system settings: {e}. Using fallback defaults." + RESET)
        default_voltage = 1200
        default_frequency = 550

# Add a global flag to track whether the system has already been reset
system_reset_done = False

def handle_sigint(signum, frame):
    global system_reset_done
    if not system_reset_done:
        print(RED + "Benchmarking interrupted by user." + RESET)
        if results:
            reset_to_best_setting()
            save_results()
            print(GREEN + "Bitaxe reset to best or default settings and results saved." + RESET)
        else:
            print(YELLOW + "No valid benchmarking results found. Applying predefined default settings." + RESET)
            set_system_settings(default_voltage, default_frequency)
            restart_system()
        system_reset_done = True
    sys.exit(0)

# Register the signal handler
signal.signal(signal.SIGINT, handle_sigint)

def get_system_info():
    retries = 3
    for attempt in range(retries):
        try:
            response = requests.get(f"{bitaxe_ip}/api/system/info", timeout=10)
            response.raise_for_status()  # Raise an exception for HTTP errors
            return response.json()
        except requests.exceptions.Timeout:
            print(YELLOW + f"Timeout while fetching system info. Attempt {attempt + 1} of {retries}." + RESET)
        except requests.exceptions.ConnectionError:
            print(RED + f"Connection error while fetching system info. Attempt {attempt + 1} of {retries}." + RESET)
        except requests.exceptions.RequestException as e:
            print(RED + f"Error fetching system info: {e}" + RESET)
            break
        time.sleep(5)  # Wait before retrying
    return None

def set_system_settings(core_voltage, frequency):
    settings = {
        "coreVoltage": core_voltage,
        "frequency": frequency
    }
    try:
        response = requests.patch(f"{bitaxe_ip}/api/system", json=settings, timeout=10)
        response.raise_for_status()  # Raise an exception for HTTP errors
        print(YELLOW + f"Applying settings: Voltage = {core_voltage}mV, Frequency = {frequency}MHz" + RESET)
        time.sleep(2)
        restart_system()
    except requests.exceptions.RequestException as e:
        print(RED + f"Error setting system settings: {e}" + RESET)

def restart_system():
    try:
        print(YELLOW + "Restarting Bitaxe system to apply new settings..." + RESET)
        response = requests.post(f"{bitaxe_ip}/api/system/restart", timeout=10)
        response.raise_for_status()  # Raise an exception for HTTP errors
        time.sleep(120)  # Allow time for the system to restart
    except requests.exceptions.RequestException as e:
        print(RED + f"Error restarting the system: {e}" + RESET)

def benchmark_iteration(core_voltage, frequency):
    print(GREEN + f"Starting benchmark for Core Voltage: {core_voltage}mV, Frequency: {frequency}MHz" + RESET)
    hash_rates = []
    temperatures = []
    power_consumptions = []
    total_samples = benchmark_time // sample_interval
    
    for sample in range(total_samples):
        info = get_system_info()
        if info is None:
            print(YELLOW + "Skipping this iteration due to failure in fetching system info." + RESET)
            return None, None
        
        temp = info.get("temp")
        if temp is None:
            print(YELLOW + "Temperature data not available." + RESET)
            return None, None, None
        
        if temp >= max_temp:
            print(RED + f"Temperature exceeded {max_temp}°C! Stopping current benchmark." + RESET)
            return None, None, None
        
        hash_rate = info.get("hashRate")
        power_consumption = info.get("power")
        
        if hash_rate is None or power_consumption is None:
            print(YELLOW + "Hashrate or Watts data not available." + RESET)
            return None, None, None
        
        hash_rates.append(hash_rate)
        temperatures.append(temp)
        power_consumptions.append(power_consumption)
        
        # Calculate percentage progress
        percentage_progress = ((sample + 1) / total_samples) * 100
        print(YELLOW + f"Sample {sample + 1}/{total_samples} ({percentage_progress:.2f}% complete) "
                       f"for Core Voltage: {core_voltage}mV, Frequency: {frequency}MHz: "
                       f"Hashrate = {hash_rate} GH/s, Temperature = {temp}°C" + RESET)
        
        time.sleep(sample_interval)
    
    if hash_rates and temperatures and power_consumptions:
        average_hashrate = sum(hash_rates) / len(hash_rates)
        average_temperature = sum(temperatures) / len(temperatures)
        average_power = sum(power_consumptions) / len(power_consumptions)
        efficiency_jth = average_power / (average_hashrate / 1_000) # Convert Gh/s to TH/s
        
        print(GREEN + f"Average Hashrate for Core Voltage: {core_voltage}mV, Frequency: {frequency}MHz = {average_hashrate} GH/s" + RESET)
        print(GREEN + f"Average Temperature for Core Voltage: {core_voltage}mV, Frequency: {frequency}MHz = {average_temperature}°C" + RESET)
        print(GREEN + f"Efficiency: {efficiency_jth:.2f} J/TH" + RESET)
        
        return average_hashrate, average_temperature, efficiency_jth
    else:
        print(YELLOW + "No Hashrate or Temperature or Watts data collected." + RESET)
        return None, None, None

def cool_down():
    print(GREEN + f"Cooling down with Core Voltage: {cool_down_voltage}mV, Frequency: {cool_down_frequency}MHz for 5 minutes..." + RESET)
    set_system_settings(cool_down_voltage, cool_down_frequency)
    time.sleep(cool_down_time)
    restart_system()

def save_results():
    try:
        with open("bitaxe_benchmark_results.json", "w") as f:
            json.dump(results, f, indent=4)
        print(GREEN + "Results saved to bitaxe_benchmark_results.json" + RESET)
    except IOError as e:
        print(RED + f"Error saving results to file: {e}" + RESET)

def reset_to_best_setting():
    if not results:
        print(YELLOW + "No valid benchmarking results found. Applying predefined default settings." + RESET)
        set_system_settings(default_voltage, default_frequency)
    else:
        best_result = sorted(results, key=lambda x: x["averageHashRate"], reverse=True)[0]
        best_voltage = best_result["coreVoltage"]
        best_frequency = best_result["frequency"]

        print(GREEN + f"Applying the best settings from benchmarking:\n"
                      f"  Core Voltage: {best_voltage}mV\n"
                      f"  Frequency: {best_frequency}MHz" + RESET)
        set_system_settings(best_voltage, best_frequency)
    
    restart_system()

# Main benchmarking process
try:
    fetch_default_settings()  # Fetch the default settings dynamically at the start
    for voltage in core_voltages:
        for freq in frequencies:
            set_system_settings(voltage, freq)
            avg_hashrate, avg_temp, efficiency_jth = benchmark_iteration(voltage, freq)
            if avg_hashrate is not None and avg_temp is not None and efficiency_jth is not None:
                results.append({
                    "coreVoltage": voltage,
                    "frequency": freq,
                    "averageHashRate": avg_hashrate,
                    "averageTemperature": avg_temp,
                    "efficiencyJTH": efficiency_jth
                })
            else:
                cool_down()
            save_results()
except Exception as e:
    print(RED + f"An unexpected error occurred: {e}" + RESET)
    if results:
        reset_to_best_setting()
        save_results()
    else:
        print(YELLOW + "No valid benchmarking results found. Applying predefined default settings." + RESET)
        set_system_settings(default_voltage, default_frequency)
        restart_system()
finally:
    if not system_reset_done:
        if results:
            reset_to_best_setting()
            save_results()
            print(GREEN + "Bitaxe reset to best or default settings and results saved." + RESET)
        else:
            print(YELLOW + "No valid benchmarking results found. Applying predefined default settings." + RESET)
            set_system_settings(default_voltage, default_frequency)
            restart_system()

    # Sort results by averageHashRate in descending order and get the top 5
    top_5_results = sorted(results, key=lambda x: x["averageHashRate"], reverse=True)[:5]

    print(GREEN + "Benchmarking completed and Bitaxe reset to best or default settings." + RESET)
    if top_5_results:
        print(GREEN + "\nTop 5 Performing Settings:" + RESET)
        for i, result in enumerate(top_5_results, 1):
            print(GREEN + f"\nRank {i}:" + RESET)
            print(GREEN + f"  Core Voltage: {result['coreVoltage']}mV" + RESET)
            print(GREEN + f"  Frequency: {result['frequency']}MHz" + RESET)
            print(GREEN + f"  Average Hashrate: {result['averageHashRate']} GH/s" + RESET)
            print(GREEN + f"  Average Temperature: {result['averageTemperature']}°C" + RESET)
            print(GREEN + f"  Efficiency: {result['efficiencyJTH']:.2f} J/TH" + RESET)
    else:
        print(RED + "No valid results were found during benchmarking." + RESET)
