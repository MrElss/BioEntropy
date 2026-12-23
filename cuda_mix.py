import ctypes as ct
import portable_gpu as runtime
from pathlib import Path
import threading
import numpy as np

P = ct.c_void_p
D = ct.c_double
I = ct.c_int
U = ct.c_size_t
ref = ct.byref


def ok(status):
    if status:
        raise RuntimeError("GPU error %d" % status)


class Device:
    def __init__(self):
        cu = self.driver = runtime.driver()
        ok(cu.cuInit(0))
        count = I()
        ok(cu.cuDeviceGetCount(ref(count)))
        if not count.value:
            raise runtime.Unavailable("没有发现可用的 NVIDIA 显卡。", "No NVIDIA GPU is available.")
        self.lt, self.blas = runtime.load_libraries()
        ptx = Path(__file__).with_name("mix.ptx").read_bytes()
        for index in range(count.value):
            ordinal = I()
            self.ctx, self.mod, self.handle = P(), P(), P()
            try:
                ok(cu.cuDeviceGet(ref(ordinal), index))
                ok(cu.cuDevicePrimaryCtxRetain(ref(self.ctx), ordinal))
                ok(cu.cuCtxSetCurrent(self.ctx))
                ok(cu.cuModuleLoadData(ref(self.mod), ct.c_char_p(ptx)))
                self.stage, self.reduce = P(), P()
                ok(cu.cuModuleGetFunction(ref(self.stage), self.mod, b"densities"))
                ok(cu.cuModuleGetFunction(ref(self.reduce), self.mod, b"finish"))
                ok(self.blas.cublasCreate_v2(ref(self.handle)))
                buf = ct.create_string_buffer(256)
                ok(cu.cuDeviceGetName(buf, len(buf), ordinal))
                self.name = buf.value.decode("utf8", "replace")
                break
            except (OSError, RuntimeError, AttributeError):
                if self.handle:
                    self.blas.cublasDestroy_v2(self.handle)
                if self.mod:
                    cu.cuModuleUnload(self.mod)
                if self.ctx:
                    cu.cuDevicePrimaryCtxRelease_v2(ordinal)
                if index == count.value - 1:
                    raise

    def calculate(self, x, h, u, a, b, uniform):
        cu = self.driver
        ok(cu.cuCtxSetCurrent(self.ctx))
        ptrs = []

        def new(size, arr=None):
            p = P()
            ok(cu.cuMemAlloc_v2(ref(p), U(size)))
            ptrs.append(p)
            if arr is not None:
                ok(cu.cuMemcpyHtoD_v2(p, P(arr.ctypes.data), U(size)))
            return p

        def upload(arr):
            z = np.ascontiguousarray(arr, dtype=float)
            return new(z.nbytes, z)

        def launch(func, gx, gy, bx, by, *args):
            params = (P * len(args))(*[ct.addressof(p) for p in args])
            ok(cu.cuLaunchKernel(func, gx, gy, 1, bx, by, 1, 0, P(), params, P()))

        n, d = x.shape
        q = len(u)
        if a is None:
            try:
                step = max(1, 32768 // q)
                data = upload(x)
                noise = upload(u)
                K = new(step * q * n * 8)
                total = new(step * q * 8)
                lp = np.empty((n, q))
                for j in range(0, n, step):
                    m = min(step, n - j)
                    launch(
                        self.stage,
                        m * q,
                        1,
                        128,
                        1,
                        data,
                        noise,
                        K,
                        total,
                        I(n),
                        I(d),
                        I(q),
                        I(j),
                        D(h),
                    )
                    ok(cu.cuMemcpyDtoH_v2(P(lp[j:].ctypes.data), total, U(m * q * 8)))
                np.log(lp, out=lp)
                return np.column_stack(
                    [lp[:, : (q // 4 if q == 65536 else q // 2)].mean(1), lp.mean(1)]
                )
            finally:
                for p in reversed(ptrs):
                    cu.cuMemFree_v2(p)
        r = a.shape[1]
        step = max(1, 8192 // q)
        cols = r if uniform else 2 * r
        size = step * q
        try:
            data = upload(x)
            noise = upload(u)
            sign = upload(b - a)
            wt = upload(a > 0 if uniform else np.hstack((a, b)))
            inv = upload(np.log(np.r_[a.max(axis=0), b.max(axis=0)]))
            K = new(size * n * 8)
            total = new(size * 8)
            y = new(size * cols * 8)
            out = new(step * 2 * r * 8)
            result = np.zeros((2, r))
            for j in range(0, n, step):
                m = min(n - j, step)
                launch(
                    self.stage,
                    m * q,
                    1,
                    128,
                    1,
                    data,
                    noise,
                    K,
                    total,
                    I(n),
                    I(d),
                    I(q),
                    I(j),
                    D(h),
                )
                ok(
                    self.blas.cublasDgemm_v2(
                        self.handle,
                        0,
                        0,
                        cols,
                        m * q,
                        n,
                        ref(D(1)),
                        wt,
                        cols,
                        K,
                        n,
                        ref(D(0)),
                        y,
                        cols,
                    )
                )
                launch(
                    self.reduce,
                    (r + 31) // 32,
                    m,
                    32,
                    16,
                    y,
                    total,
                    sign,
                    inv,
                    out,
                    I(j),
                    I(q),
                    I(r),
                    I(int(uniform)),
                )
                z = np.empty((m, 2, r))
                ok(cu.cuMemcpyDtoH_v2(P(z.ctypes.data), out, U(z.nbytes)))
                result += z.sum(0)
            return result
        finally:
            for p in reversed(ptrs):
                cu.cuMemFree_v2(p)


device = None
failure = None
lock = threading.Lock()


def probe():
    global device, failure
    from dual_entropy import cpu, nodes

    with lock:
        failure = None
        if device is None:
            device = Device()
        x = np.arange(24, dtype=float).reshape(8, 3) / 20
        u = nodes(3, 11)
        groups = (np.arange(8)[:, None] + np.arange(70)) % 3 == 0
        for uniform in (True, False):
            w = np.ones((8, 1)) if uniform else np.arange(1.0, 9.0)[:, None]
            a, b = [w * s / (w * s).sum(0) for s in (groups, ~groups)]
            result = device.calculate(x, 1.0, u, a, b, uniform)
            expected = cpu(x, 1.0, u, a, b, uniform)
            if not np.allclose(result, expected, rtol=0.0, atol=1.0e-8):
                raise runtime.Unavailable(
                    "显卡自检数值与 CPU 参考值不符。", "GPU results failed the CPU reference check."
                )
        return device.name


def _accelerated(*args):
    global device, failure
    with lock:
        if failure:
            return None
        try:
            if device is None:
                device = Device()
            x, h, u, a, b, uniform = args
            batch = max(128, (48000000 if len(u) == 65536 else 16000000) // len(u))
            if a is not None and a.shape[1] > batch:
                ans = np.hstack(
                    [
                        device.calculate(x, h, u, a[:, i : i + batch], b[:, i : i + batch], uniform)
                        for i in range(0, a.shape[1], batch)
                    ]
                )
            else:
                ans = device.calculate(*args)
            if not np.isfinite(ans).all() and args[-1] and a.shape[1] <= batch:
                ans = device.calculate(*args[:-1], False)
            if np.isfinite(ans).all():
                return ans
        except (OSError, KeyError, RuntimeError, AttributeError) as exc:
            failure = exc.with_traceback(None)
        return None


def accelerated(*args):
    session = runtime.active()
    if session and session.cpu:
        return None
    value = _accelerated(*args)
    if session:
        if value is None:
            session.use_cpu(
                failure
                or runtime.Unavailable(
                    "本批显卡结果含无效数值，需在 CPU 上重新计算本批。",
                    "A GPU result was not finite. This batch needs to be recomputed on the CPU.",
                )
            )
        else:
            session.use_gpu(device.name)
    return value
