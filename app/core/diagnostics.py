"""Diagnostics — collect system information."""

from __future__ import annotations

import logging
import platform
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict

logger = logging.getLogger(__name__)


def get_cpu_info() -> Dict[str, Any]:
    """Collect CPU information."""
    result: Dict[str, Any] = {
        "name": "",
        "cores": 0,
        "threads": 0,
        "frequency_mhz": 0,
    }

    try:
        import psutil
    except ImportError:
        logger.debug("psutil not available for CPU info")
        return result

    try:
        # Try platform-specific methods
        if sys.platform == "win32":
            try:
                out = subprocess.run(
                    ["wmic", "cpu", "get", "name,count", "/format:list"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if out.returncode == 0:
                    for line in out.stdout.split("\n"):
                        if line.startswith("Name:"):
                            result["name"] = line.split(":", 1)[1].strip()
                        elif line.startswith("NumberOfCores:"):
                            result["cores"] = int(line.split(":", 1)[1].strip())
                        elif line.startswith("NumberOfLogicalProcessors:"):
                            result["threads"] = int(line.split(":", 1)[1].strip())
            except (FileNotFoundError, subprocess.TimeoutExpired):
                pass
        elif sys.platform == "darwin":
            try:
                out = subprocess.run(
                    ["sysctl", "-n", "machdep.cpu.brand_string"],
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if out.returncode == 0:
                    result["name"] = out.stdout.strip()
            except (FileNotFoundError, subprocess.TimeoutExpired):
                pass
        else:  # Linux
            try:
                with open("/proc/cpuinfo") as f:
                    for line in f:
                        if line.startswith("model name"):
                            result["name"] = line.split(":", 1)[1].strip()
                            break
                        elif line.startswith("processor"):
                            result["threads"] = int(line.split(":")[1].strip()) + 1
            except (FileNotFoundError, IOError):
                pass

        # Fallback to platform if name not found
        if not result["name"]:
            result["name"] = platform.processor() or platform.machine()

        # Get cores and threads
        if result["cores"] == 0:
            result["cores"] = psutil.cpu_count(logical=False) or 0
        if result["threads"] == 0:
            result["threads"] = psutil.cpu_count(logical=True) or 0

        # Get frequency
        try:
            freq = psutil.cpu_freq()
            if freq and freq.current:
                result["frequency_mhz"] = round(freq.current, 1)
        except (AttributeError, psutil.Error):
            pass

    except Exception as exc:
        logger.debug("CPU info collection failed: %s", exc)

    return result


def get_python_info() -> Dict[str, Any]:
    """Collect Python environment information."""
    return {
        "version": platform.python_version(),
        "implementation": platform.python_implementation(),
        "executable": sys.executable,
        "prefix": sys.prefix,
        "platform": sys.platform,
        "arch": platform.machine(),
        "path": [p for p in sys.path if "site-packages" in p][:5],
    }


def get_ollama_info() -> Dict[str, Any]:
    """Check Ollama status and available models."""
    result: Dict[str, Any] = {
        "status": "unknown",
        "message": "",
        "models": [],
        "model_count": 0,
        "target_model": "qwen2.5-coder:7b",
    }

    try:
        import requests
        from requests.exceptions import ConnectionError, Timeout

        try:
            resp = requests.get("http://localhost:11434/api/tags", timeout=3)
            if resp.status_code == 200:
                data = resp.json()
                models = data.get("models", [])
                result["status"] = "online"
                result["models"] = [m.get("name", "unknown") for m in models]
                result["model_count"] = len(models)
                # Check if target model is available
                target = result["target_model"]
                result["target_available"] = any(target in m.get("name", "") for m in models)
            else:
                result["status"] = "error"
                result["message"] = f"HTTP {resp.status_code}"
        except ConnectionError:
            result["status"] = "offline"
            result["message"] = "Ollama is not running"
        except Timeout:
            result["status"] = "timeout"
            result["message"] = "Ollama API timed out"
        except Exception as e:
            result["status"] = "error"
            result["message"] = str(e)
    except ImportError:
        result["status"] = "no_requests"
        result["message"] = "requests library not installed"

    return result


def get_gpu_info() -> Dict[str, Any]:
    """Detect GPU information."""
    result: Dict[str, Any] = {
        "detected": False,
        "name": "",
        "vram": "",
        "cuda_available": False,
        "mps_available": False,
        "details": [],
    }

    # Check for NVIDIA GPU via nvidia-smi
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if out.returncode == 0:
            result["detected"] = True
            result["name"] = "NVIDIA GPU"
            lines = out.stdout.strip().split("\n")
            result["details"] = lines[:3]
            for line in lines:
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 2:
                    result["name"] = parts[0]
                    result["vram"] = parts[1]
                    break
            result["cuda_available"] = True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # Check for Apple MPS (Metal Performance Shaders)
    try:
        import torch

        result["mps_available"] = torch.backends.mps.is_available()
    except (ImportError, AttributeError):
        pass

    # Check PyTorch CUDA
    try:
        import torch

        result["cuda_available"] = torch.cuda.is_available()
        if result["cuda_available"] and not result["detected"]:
            result["detected"] = True
            result["name"] = torch.cuda.get_device_name(0)
            result["vram"] = f"{torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f} GB"
    except ImportError:
        pass

    return result


def get_memory_info() -> Dict[str, Any]:
    """Collect RAM information."""
    result: Dict[str, Any] = {}

    try:
        import psutil

        vm = psutil.virtual_memory()
        result["total_gb"] = round(vm.total / (1024**3), 1)
        result["available_gb"] = round(vm.available / (1024**3), 1)
        result["used_percent"] = vm.percent
        result["status"] = "ok"
    except ImportError:
        # Fallback: try /proc/meminfo on Linux
        try:
            with open("/proc/meminfo") as f:
                lines = f.readlines()
            meminfo = {}
            for line in lines:
                parts = line.split(":")
                if len(parts) == 2:
                    meminfo[parts[0].strip()] = parts[1].strip()
            total_kb = int(meminfo.get("MemTotal", "0").split()[0])
            avail_kb = int(meminfo.get("MemAvailable", "0").split()[0])
            result["total_gb"] = round(total_kb / 1024 / 1024, 1)
            result["available_gb"] = round(avail_kb / 1024 / 1024, 1)
            result["used_percent"] = round((1 - avail_kb / total_kb) * 100, 1)
            result["status"] = "ok"
        except Exception as exc:
            logger.debug("Memory info collection failed: %s", exc)
            result["status"] = "unavailable"
            result["message"] = "Could not read memory info"

    return result


def get_disk_info() -> Dict[str, Any]:
    """Collect disk space information."""
    result: Dict[str, Any] = {
        "workspace": "",
        "workspace_size_gb": 0,
        "workspace_free_gb": 0,
        "projects_size_gb": 0,
        "projects_free_gb": 0,
    }

    try:
        import shutil

        workspace = Path(__file__).resolve().parent.parent.parent
        total, used, free = shutil.disk_usage(workspace)
        result["workspace"] = str(workspace)
        result["workspace_size_gb"] = round(total / (1024**3), 1)
        result["workspace_free_gb"] = round(free / (1024**3), 1)

        projects = workspace / "projects"
        if projects.exists():
            size = _dir_size(projects)
            _, _, proj_free = shutil.disk_usage(projects)
            result["projects_size_gb"] = round(size / (1024**3), 2)
            result["projects_free_gb"] = round(proj_free / (1024**3), 1)
    except Exception as exc:
        logger.debug("Disk info collection failed: %s", exc)
        result["status"] = "unavailable"

    return result


def _dir_size(path: Path) -> int:
    """Calculate directory size in bytes."""
    total = 0
    for entry in path.iterdir():
        if entry.is_file():
            total += entry.stat().st_size
        elif entry.is_dir():
            total += _dir_size(entry)
    return total


def get_network_info() -> Dict[str, Any]:
    """Check network connectivity."""
    result: Dict[str, Any] = {
        "hostname": "",
        "connected": False,
        "internet": False,
        "ollama_accessible": False,
    }

    try:
        result["hostname"] = socket.gethostname()
    except Exception as exc:
        logger.debug("Hostname resolution failed: %s", exc)

    # Check local network
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2)
        sock.connect(("127.0.0.1", 11434))
        sock.close()
        result["ollama_accessible"] = True
        result["connected"] = True
    except Exception as exc:
        logger.debug("Ollama connectivity check failed: %s", exc)

    # Check internet
    try:
        import ssl
        import urllib.request

        ssl_context = ssl.create_default_context()
        urllib.request.urlopen("https://www.google.com", timeout=3, context=ssl_context)
        result["internet"] = True
    except Exception as exc:
        logger.debug("Internet connectivity check failed: %s", exc)

    return result


def get_power_mode() -> Dict[str, Any]:
    """Collect power/battery mode information."""
    result: Dict[str, Any] = {
        "is_on_battery": False,
        "power_status": "unknown",
        "percentage": 0,
        "time_remaining": "unknown",
    }

    try:
        import psutil
    except ImportError:
        logger.debug("psutil not available for power mode")
        return result

    try:
        battery = psutil.sensors_battery()
        if battery is not None:
            result["is_on_battery"] = not battery.power_plugged
            result["percentage"] = battery.percent
            if battery.secsleft == psutil.POWER_TIME_UNLIMITED:
                result["time_remaining"] = "∞"
            elif battery.secsleft == psutil.POWER_TIME_UNKNOWN:
                result["time_remaining"] = "unknown"
            else:
                hours = battery.secsleft // 3600
                mins = (battery.secsleft % 3600) // 60
                result["time_remaining"] = f"{hours}h {mins}m"
            result["power_status"] = "AC" if battery.power_plugged else "Battery"
        else:
            # Desktop or server - always plugged in
            result["power_status"] = "AC (Desktop)"
            result["is_on_battery"] = False
    except AttributeError:
        # sensors_battery not available on this platform
        result["power_status"] = "N/A"
    except Exception as exc:
        logger.debug("Power mode collection failed: %s", exc)
        result["power_status"] = "error"

    return result


def collect_all() -> Dict[str, Any]:
    """Collect all diagnostics information."""
    return {
        "python": get_python_info(),
        "ollama": get_ollama_info(),
        "gpu": get_gpu_info(),
        "memory": get_memory_info(),
        "cpu": get_cpu_info(),
        "power": get_power_mode(),
        "disk": get_disk_info(),
        "network": get_network_info(),
        "timestamp": platform.node(),
    }
