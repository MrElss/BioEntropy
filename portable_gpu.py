import ctypes as ct
import hashlib
import os
from pathlib import Path
import sys
import threading

LIBRARIES = {
    "cublasLt64_12.dll": "c78619c3e2be314f5cc84640e88aaf493cf404d921745aab6c5ec057a0a7e0d8",
    "cublas64_12.dll": "06410281ad6042d2ebd31fa4b315c47acef24dbf9c946f88131e40520c689fbc",
}
_local = threading.local()


class Cancelled(Exception):
    pass


class Unavailable(RuntimeError):
    def __init__(self, zh, en):
        super().__init__(zh, en)

    def message(self, lang):
        return self.args[0 if lang == "zh" else 1]


def reason(error, lang):
    if isinstance(error, Unavailable):
        return error.message(lang)
    code = str(error)
    if code in ("GPU error 222", "GPU error 218", "GPU error 209"):
        message = (
            "显卡驱动无法加载当前计算模块，请核对显卡型号和驱动版本。",
            "The driver could not load the GPU kernels. Check the GPU and driver version.",
        )
    elif code in ("GPU error 100", "GPU error 35", "GPU error 803"):
        message = (
            "找不到可用的 NVIDIA 显卡或驱动。",
            "No compatible NVIDIA GPU or driver was found.",
        )
    else:
        message = (
            "显卡计算未完成，请核对显存和驱动。",
            "GPU calculation failed. Check available video memory and the driver.",
        )
    return message[0 if lang == "zh" else 1] + "  " + code[:160]


def runtime_path():
    return (
        Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent / "gpu"
    )


def load_libraries():
    root = runtime_path()
    libraries = []
    for name, expected in LIBRARIES.items():
        path = root / name
        try:
            if path.resolve(strict=True) != path:
                raise OSError
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != expected:
                raise OSError
        except OSError:
            raise Unavailable(
                f"软件目录中的 gpu\\{name} 缺失或校验失败。请完整解压离线包。",
                f"The bundled gpu\\{name} is missing or damaged. Extract the entire archive.",
            ) from None
    for name in LIBRARIES:
        path = root / name
        try:
            handle = ct.WinDLL(str(path), winmode=0x900)
            resolved = ct.create_unicode_buffer(32768)
            if not ct.windll.kernel32.GetModuleFileNameW(
                ct.c_void_p(handle._handle), resolved, len(resolved)
            ):
                raise OSError
            if Path(resolved.value).resolve() != path:
                raise OSError
        except OSError as exc:
            code = getattr(exc, "winerror", None) or "DLL"
            raise Unavailable(
                f"无法加载随包提供的 {name}（{code}）。请检查解压内容及文件权限。",
                f"Could not load the bundled {name} ({code}). Check extraction and file permissions.",
            ) from None
        libraries.append(handle)
    return tuple(libraries)


def driver():
    path = Path(os.environ["SystemRoot"]) / "System32" / "nvcuda.dll"
    try:
        return ct.WinDLL(str(path), winmode=0x900)
    except OSError:
        raise Unavailable(
            "系统未能加载 NVIDIA 显卡驱动。请核对显卡型号和驱动安装情况。",
            "Windows could not load the NVIDIA driver. Check the GPU model and installed driver.",
        ) from None


class Session:
    def __init__(self, report, confirm, lang):
        self.report = report
        self.confirm = confirm
        self.lang = lang
        self.backend = ""
        self.cpu = False

    def __enter__(self):
        _local.active = self
        return self

    def __exit__(self, *exc):
        _local.active = None

    def use_cpu(self, error):
        if self.cpu:
            return
        problem = reason(error, self.lang)
        if self.confirm is not None and not self.confirm(problem):
            raise Cancelled
        self.cpu = True
        self.backend = "CPU"
        self.report(
            "CPU",
            ("Shannon 熵使用 CPU。 " if self.lang == "zh" else "Shannon entropy on CPU. ")
            + problem,
        )

    def use_gpu(self, name):
        if self.backend:
            return
        self.backend = "GPU"
        self.report(
            "GPU · " + name,
            ("Shannon 熵计算设备 · " if self.lang == "zh" else "Shannon entropy device · ")
            + name
            + " · cuBLAS 12.9",
        )

    def prepare(self):
        if os.getenv("BIOENTROPY_CPU"):
            self.use_cpu(
                Unavailable(
                    "环境变量 BIOENTROPY_CPU 已指定使用 CPU。",
                    "BIOENTROPY_CPU is set to use the CPU.",
                )
            )
            return
        import cuda_mix

        self.report(
            "",
            "正在检查显卡和随包运行库…"
            if self.lang == "zh"
            else "Checking the GPU and bundled libraries…",
        )
        try:
            name = cuda_mix.probe()
        except (RuntimeError, OSError, KeyError, AttributeError) as exc:
            self.use_cpu(exc)
        else:
            self.use_gpu(name)


def active():
    return getattr(_local, "active", None)
