import subprocess
import os
import shutil

class ADBHelper:
    def __init__(self, custom_adb_path=None):
        self.adb_path = self._find_adb(custom_adb_path)

    def _find_adb(self, custom_path=None):
        if custom_path and os.path.isfile(custom_path):
            return custom_path
            
        # Check PATH
        path_in_env = shutil.which("adb")
        if path_in_env:
            return path_in_env
            
        # Common Android SDK paths on Windows
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            "C:\\Program Files\\O+Connect\\daemon\\bin\\adb.exe",
            os.path.join(local_app_data, "Android", "Sdk", "platform-tools", "adb.exe"),
            os.path.join(os.environ.get("PROGRAMFILES", "C:\\Program Files"), "Android", "platform-tools", "adb.exe"),
            "C:\\platform-tools\\adb.exe",
        ]
        for c in candidates:
            if os.path.isfile(c):
                return c
        return "adb"

    def is_available(self):
        try:
            res = subprocess.run([self.adb_path, "version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=2)
            return res.returncode == 0
        except Exception:
            return False

    def list_devices(self):
        if not self.is_available():
            return []
        try:
            res = subprocess.run([self.adb_path, "devices"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=3)
            lines = res.stdout.strip().splitlines()
            devices = []
            for line in lines[1:]:
                parts = line.strip().split()
                if len(parts) >= 2 and parts[1] == "device":
                    devices.append(parts[0])
            return devices
        except Exception:
            return []

    def setup_port_forward(self, local_port=4747, remote_port=4747, device=None):
        if not self.is_available():
            return False, "ADB not found"
        cmd = [self.adb_path]
        if device:
            cmd.extend(["-s", device])
        cmd.extend(["forward", f"tcp:{local_port}", f"tcp:{remote_port}"])
        try:
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=3)
            if res.returncode == 0:
                return True, f"Forwarded 127.0.0.1:{local_port} -> Phone:{remote_port}"
            return False, res.stderr.strip()
        except Exception as e:
            return False, str(e)

    def setup_reverse_forward(self, remote_port=8080, local_port=8080, device=None):
        if not self.is_available():
            return False, "ADB not found"
        cmd = [self.adb_path]
        if device:
            cmd.extend(["-s", device])
        cmd.extend(["reverse", f"tcp:{remote_port}", f"tcp:{local_port}"])
        try:
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=3)
            # Also forward HTTP fallback port 8088
            try:
                cmd_http = [self.adb_path]
                if device: cmd_http.extend(["-s", device])
                cmd_http.extend(["reverse", "tcp:8088", "tcp:8088"])
                subprocess.run(cmd_http, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=2)
            except Exception:
                pass

            if res.returncode == 0:
                return True, f"Reversed Phone:{remote_port} & 8088 -> PC:{local_port}"
            return False, res.stderr.strip()
        except Exception as e:
            return False, str(e)
