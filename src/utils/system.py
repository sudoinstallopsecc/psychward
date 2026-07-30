import shutil
import subprocess


def find_binary(name: str) -> str | None:
    return shutil.which(name)


def binary_installed(name: str) -> bool:
    return find_binary(name) is not None


def check_dependencies() -> dict[str, bool]:
    return {
        'tor': binary_installed('tor'),
        'dnscrypt-proxy': binary_installed('dnscrypt-proxy'),
    }


def run_cmd(cmd: list[str], timeout: int = 10) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
