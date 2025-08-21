import os
import platform
import time
import json
import threading
import requests
import subprocess

def get_disk_encryption_status():
    system = platform.system()
    if system == "Windows":
        try:
            result = subprocess.check_output(
                ["powershell", "Get-BitLockerVolume | Select-Object -ExpandProperty VolumeStatus"],
                universal_newlines=True
            )
            return "FullyEncrypted" in result
        except Exception:
            return False
    elif system == "Darwin":
        try:
            result = subprocess.check_output(["fdesetup", "status"], universal_newlines=True)
            return "FileVault is On" in result
        except Exception:
            return False
    elif system == "Linux":
        # Check for LUKS/dm-crypt
        try:
            result = subprocess.check_output(["lsblk", "-o", "NAME,TYPE,MOUNTPOINT"], universal_newlines=True)
            return "crypt" in result
        except Exception:
            return False
    return False

def get_os_update_status():
    system = platform.system()
    if system == "Windows":
        # Windows Update status (simplified)
        return "Check manually or use Windows Update API"
    elif system == "Darwin":
        try:
            result = subprocess.check_output(["softwareupdate", "-l"], universal_newlines=True)
            return "No new software available." in result
        except Exception:
            return False
    elif system == "Linux":
        try:
            result = subprocess.check_output(["apt", "list", "--upgradable"], universal_newlines=True)
            return "upgradable" not in result
        except Exception:
            return False
    return False

def get_antivirus_status():
    system = platform.system()
    if system == "Windows":
        try:
            result = subprocess.check_output(
                ["powershell", "Get-MpComputerStatus | Select-Object -ExpandProperty AMServiceEnabled"],
                universal_newlines=True
            )
            return "True" in result
        except Exception:
            return False
    elif system == "Darwin" or system == "Linux":
        # Check for common AV processes
        av_processes = ["clamd", "sophos", "avast", "avg"]
        for proc in av_processes:
            if subprocess.call(["pgrep", proc]) == 0:
                return True
        return False
    return False

def get_sleep_settings():
    system = platform.system()
    if system == "Windows":
        try:
            result = subprocess.check_output(
                ["powershell", "(Get-ItemProperty -Path 'HKLM\\SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Power').IdleTimeout"],
                universal_newlines=True
            )
            return int(result.strip()) <= 600
        except Exception:
            return False
    elif system == "Darwin":
        try:
            result = subprocess.check_output(["pmset", "-g", "custom"], universal_newlines=True)
            return "sleep" in result and "10" in result
        except Exception:
            return False
    elif system == "Linux":
      
        return "Check manually"
    return False

def collect_system_state():
    return {
        "disk_encryption": get_disk_encryption_status(),
        "os_update": get_os_update_status(),
        "antivirus": get_antivirus_status(),
        "sleep_settings": get_sleep_settings(),
    }

def send_update(data):
    url = "https://webhook.site/your-unique-url"  
    try:
        response = requests.post(url, json=data)
        return response.status_code == 200
    except Exception:
        return False

def daemon(interval=1800):
    last_state = None
    while True:
        state = collect_system_state()
        if state != last_state:
            send_update(state)
            last_state = state
        time.sleep(interval)

def start_daemon():
    t = threading.Thread(target=daemon, daemon=True)
    t.start()

if __name__ == "__main__":
    start_daemon()
    print("System Utility Daemon started. Press Ctrl+C to exit.")
    while True:
        time.sleep(60)
