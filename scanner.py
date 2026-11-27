import socket
import threading
from concurrent.futures import ThreadPoolExecutor

class NetworkScanner:
    @staticmethod
    def scan_for_cams(ports=[4747, 8080], timeout=0.3, max_workers=50):
        """Scans local subnet for devices responding on DroidCam (4747) or IP Webcam (8080) ports."""
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(('8.8.8.8', 80))
            local_ip = s.getsockname()[0]
        except Exception:
            local_ip = '127.0.0.1'
        finally:
            s.close()

        if local_ip == '127.0.0.1':
            return []

        parts = local_ip.split('.')
        subnet_prefix = f"{parts[0]}.{parts[1]}.{parts[2]}."

        found_devices = []

        def check_host(ip, port):
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(timeout)
                res = sock.connect_ex((ip, port))
                sock.close()
                if res == 0:
                    device_type = "DroidCam" if port == 4747 else "IP Webcam"
                    found_devices.append({"ip": ip, "port": port, "type": device_type})
            except Exception:
                pass

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            for i in range(1, 255):
                ip = f"{subnet_prefix}{i}"
                for port in ports:
                    executor.submit(check_host, ip, port)

        return found_devices
