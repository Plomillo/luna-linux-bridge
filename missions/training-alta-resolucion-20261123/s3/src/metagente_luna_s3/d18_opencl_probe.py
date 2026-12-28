"""Real OpenCL GPU vector probe for source-bound C05 INF-0853.

No device or compute result is synthesized. The module compiles and executes a
small OpenCL kernel on an enumerated GPU device and records measured timings.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import struct
import time


CL_SUCCESS = 0
CL_DEVICE_TYPE_GPU = 1 << 2
CL_DEVICE_NAME = 0x102B
CL_PLATFORM_NAME = 0x0902
CL_DEVICE_TYPE = 0x1000
CL_DEVICE_VENDOR_ID = 0x1001
CL_DEVICE_AVAILABLE = 0x1027
CL_DEVICE_COMPILER_AVAILABLE = 0x1028
CL_DEVICE_PCI_BUS_INFO_KHR = 0x410F
CL_DEVICE_TYPE_CUSTOM = 1 << 4
CL_DEVICE_TYPE_ALL = 0xFFFFFFFF
CL_QUEUE_PROFILING_ENABLE = 1 << 1
CL_MEM_READ_ONLY = 1 << 2
CL_MEM_WRITE_ONLY = 1 << 1
CL_TRUE = 1
CL_PROGRAM_BUILD_LOG = 0x1183
CL_PROFILING_COMMAND_START = 0x1282
CL_PROFILING_COMMAND_END = 0x1283


def _check(code: int, operation: str) -> None:
    if code != CL_SUCCESS:
        raise RuntimeError(f"OPENCL_{operation}_FAILED:{code}")


def _platform_string(lib, platform, key: int) -> str:
    size = ctypes.c_size_t()
    _check(lib.clGetPlatformInfo(platform, key, 0, None, ctypes.byref(size)), "PLATFORM_INFO_SIZE")
    buf = ctypes.create_string_buffer(size.value)
    _check(lib.clGetPlatformInfo(platform, key, size.value, buf, None), "PLATFORM_INFO")
    return buf.value.decode("utf-8", "replace")


def _device_scalar(lib, device, key: int, scalar_type):
    value = scalar_type()
    _check(lib.clGetDeviceInfo(device, key, ctypes.sizeof(value), ctypes.byref(value), None), "DEVICE_SCALAR")
    return value.value


def _is_physical_gpu(lib, device, name: str) -> tuple[bool, str, dict | None]:
    device_type = _device_scalar(lib, device, CL_DEVICE_TYPE, ctypes.c_ulong)
    vendor_id = _device_scalar(lib, device, CL_DEVICE_VENDOR_ID, ctypes.c_uint)
    available = _device_scalar(lib, device, CL_DEVICE_AVAILABLE, ctypes.c_uint)
    compiler = _device_scalar(lib, device, CL_DEVICE_COMPILER_AVAILABLE, ctypes.c_uint)
    if not available or not compiler:
        return False, "DEVICE_OR_COMPILER_UNAVAILABLE", None
    if device_type & CL_DEVICE_TYPE_GPU:
        return True, "GPU", None
    # Mesa Rusticl reports the AMD Vega 8 as CL_DEVICE_TYPE_CUSTOM. Accept it
    # only when the vendor/name and KHR PCI identity prove a physical AMD GPU.
    if device_type & CL_DEVICE_TYPE_CUSTOM and vendor_id == 0x1002 and "radeon" in name.lower():
        pci = (ctypes.c_uint * 4)()
        rc = lib.clGetDeviceInfo(
            device, CL_DEVICE_PCI_BUS_INFO_KHR, ctypes.sizeof(pci),
            ctypes.cast(pci, ctypes.c_void_p), None,
        )
        if rc == CL_SUCCESS and (pci[1] or pci[2] or pci[3]):
            return True, "CUSTOM_PCI_GPU", {
                "domain": int(pci[0]), "bus": int(pci[1]),
                "device": int(pci[2]), "function": int(pci[3]),
            }
    return False, "NON_GPU_OPENCL_DEVICE", None


def _device_string(lib, device, key: int) -> str:
    size = ctypes.c_size_t()
    _check(lib.clGetDeviceInfo(device, key, 0, None, ctypes.byref(size)), "DEVICE_INFO_SIZE")
    buf = ctypes.create_string_buffer(size.value)
    _check(lib.clGetDeviceInfo(device, key, size.value, buf, None), "DEVICE_INFO")
    return buf.value.decode("utf-8", "replace")


def _profile_ns(lib, event) -> int:
    value = ctypes.c_ulonglong()
    _check(
        lib.clGetEventProfilingInfo(
            event, CL_PROFILING_COMMAND_END - 1, ctypes.sizeof(value),
            ctypes.byref(value), None
        ),
        "EVENT_START",
    )
    start = value.value
    _check(
        lib.clGetEventProfilingInfo(
            event, CL_PROFILING_COMMAND_END, ctypes.sizeof(value),
            ctypes.byref(value), None
        ),
        "EVENT_END",
    )
    return max(0, value.value - start)


def execute_scale(values: list[float]) -> dict:
    if not isinstance(values, list) or not values or any(
        isinstance(x, bool) or not isinstance(x, (int, float)) for x in values
    ):
        raise ValueError("OPENCL_INPUT_VECTOR_INVALID")
    names = [ctypes.util.find_library("OpenCL"), "libOpenCL.so.1"]
    lib = None
    for name in names:
        if not name:
            continue
        try:
            lib = ctypes.CDLL(name)
            break
        except OSError:
            pass
    if lib is None:
        raise RuntimeError("OPENCL_ICD_LOADER_NOT_FOUND")

    ptr = ctypes.c_void_p
    uint = ctypes.c_uint
    size = ctypes.c_size_t
    intptr = ctypes.c_ssize_t

    lib.clGetPlatformIDs.argtypes = [uint, ctypes.POINTER(ptr), ctypes.POINTER(uint)]
    lib.clGetPlatformIDs.restype = ctypes.c_int
    lib.clGetPlatformInfo.argtypes = [ptr, uint, size, ptr, ctypes.POINTER(size)]
    lib.clGetPlatformInfo.restype = ctypes.c_int
    lib.clGetDeviceIDs.argtypes = [ptr, ctypes.c_ulong, uint, ctypes.POINTER(ptr), ctypes.POINTER(uint)]
    lib.clGetDeviceIDs.restype = ctypes.c_int
    lib.clGetDeviceInfo.argtypes = [ptr, uint, size, ptr, ctypes.POINTER(size)]
    lib.clGetDeviceInfo.restype = ctypes.c_int
    lib.clCreateContext.argtypes = [ctypes.POINTER(intptr), uint, ctypes.POINTER(ptr), ptr, ptr, ctypes.POINTER(ctypes.c_int)]
    lib.clCreateContext.restype = ptr
    lib.clCreateCommandQueue.argtypes = [ptr, ptr, ctypes.c_ulong, ctypes.POINTER(ctypes.c_int)]
    lib.clCreateCommandQueue.restype = ptr
    lib.clCreateProgramWithSource.argtypes = [ptr, uint, ctypes.POINTER(ctypes.c_char_p), ctypes.POINTER(size), ctypes.POINTER(ctypes.c_int)]
    lib.clCreateProgramWithSource.restype = ptr
    lib.clBuildProgram.argtypes = [ptr, uint, ctypes.POINTER(ptr), ctypes.c_char_p, ptr, ptr]
    lib.clBuildProgram.restype = ctypes.c_int
    lib.clGetProgramBuildInfo.argtypes = [ptr, ptr, uint, size, ptr, ctypes.POINTER(size)]
    lib.clGetProgramBuildInfo.restype = ctypes.c_int
    lib.clCreateKernel.argtypes = [ptr, ctypes.c_char_p, ctypes.POINTER(ctypes.c_int)]
    lib.clCreateKernel.restype = ptr
    lib.clCreateBuffer.argtypes = [ptr, ctypes.c_ulong, size, ptr, ctypes.POINTER(ctypes.c_int)]
    lib.clCreateBuffer.restype = ptr
    lib.clEnqueueWriteBuffer.argtypes = [ptr, ptr, uint, size, size, ptr, uint, ptr, ctypes.POINTER(ptr)]
    lib.clEnqueueWriteBuffer.restype = ctypes.c_int
    lib.clSetKernelArg.argtypes = [ptr, uint, size, ptr]
    lib.clSetKernelArg.restype = ctypes.c_int
    lib.clEnqueueNDRangeKernel.argtypes = [ptr, ptr, uint, ptr, ctypes.POINTER(size), ptr, uint, ptr, ctypes.POINTER(ptr)]
    lib.clEnqueueNDRangeKernel.restype = ctypes.c_int
    lib.clEnqueueReadBuffer.argtypes = [ptr, ptr, uint, size, size, ptr, uint, ptr, ctypes.POINTER(ptr)]
    lib.clEnqueueReadBuffer.restype = ctypes.c_int
    lib.clWaitForEvents.argtypes = [uint, ctypes.POINTER(ptr)]
    lib.clWaitForEvents.restype = ctypes.c_int
    lib.clGetEventProfilingInfo.argtypes = [ptr, uint, size, ptr, ctypes.POINTER(size)]
    lib.clGetEventProfilingInfo.restype = ctypes.c_int
    lib.clFinish.argtypes = [ptr]
    lib.clFinish.restype = ctypes.c_int
    # Pointer release APIs must declare pointer-width arguments. ctypes'
    # default c_int conversion truncates 64-bit OpenCL handles.
    for release_name in ("clReleaseEvent", "clReleaseMemObject", "clReleaseKernel",
                         "clReleaseProgram", "clReleaseCommandQueue", "clReleaseContext"):
        release_fn = getattr(lib, release_name)
        release_fn.argtypes = [ptr]
        release_fn.restype = ctypes.c_int

    platform_count = uint()
    _check(lib.clGetPlatformIDs(0, None, ctypes.byref(platform_count)), "PLATFORM_ENUMERATION")
    if not platform_count.value:
        raise RuntimeError("OPENCL_NO_PLATFORMS")
    platforms = (ptr * platform_count.value)()
    _check(lib.clGetPlatformIDs(platform_count.value, platforms, None), "PLATFORM_ENUMERATION")

    src = (
        "__kernel void scale2(__global const float *src, __global float *dst) {"
        " size_t i=get_global_id(0); dst[i]=src[i]*2.0f; }"
    ).encode()
    input_data = [float(x) for x in values]
    packed_in = (ctypes.c_float * len(input_data))(*input_data)
    nbytes = ctypes.sizeof(packed_in)
    errors = []
    platform_order = sorted(
        list(platforms),
        key=lambda item: 0 if "rusticl" in _platform_string(lib, item, CL_PLATFORM_NAME).lower() else 1,
    )

    rusticl_available = any(
        "rusticl" in _platform_string(lib, platform, CL_PLATFORM_NAME).lower()
        for platform in platform_order
    )
    for platform in platform_order:
        platform_name = _platform_string(lib, platform, CL_PLATFORM_NAME)
        if rusticl_available and "rusticl" not in platform_name.lower():
            continue
        count = uint()
        rc = lib.clGetDeviceIDs(platform, CL_DEVICE_TYPE_ALL, 0, None, ctypes.byref(count))
        if rc != CL_SUCCESS or not count.value:
            errors.append(f"{platform_name}:OPENCL_DEVICE_ENUMERATION:{rc}:{count.value}")
            continue
        devices = (ptr * count.value)()
        _check(lib.clGetDeviceIDs(platform, CL_DEVICE_TYPE_ALL, count.value, devices, None), "GPU_ENUMERATION")
        for device in devices:
            context = queue = program = kernel = inbuf = outbuf = None
            events = []
            try:
                device_name = _device_string(lib, device, CL_DEVICE_NAME)
                is_gpu, device_class, pci_info = _is_physical_gpu(lib, device, device_name)
                if not is_gpu:
                    errors.append(f"{platform_name}:{device_name}:{device_class}")
                    continue
                device_arg = ptr(device)
                err = ctypes.c_int()
                context = lib.clCreateContext(None, 1, ctypes.byref(device_arg), None, None, ctypes.byref(err))
                _check(err.value, "CREATE_CONTEXT")
                queue = lib.clCreateCommandQueue(context, device, CL_QUEUE_PROFILING_ENABLE, ctypes.byref(err))
                _check(err.value, "CREATE_QUEUE")
                src_arr = (ctypes.c_char_p * 1)(ctypes.c_char_p(src))
                src_len = (size * 1)(len(src))
                program = lib.clCreateProgramWithSource(context, 1, src_arr, src_len, ctypes.byref(err))
                _check(err.value, "CREATE_PROGRAM")
                rc = lib.clBuildProgram(program, 1, ctypes.byref(device_arg), None, None, None)
                if rc != CL_SUCCESS:
                    log_size = size()
                    lib.clGetProgramBuildInfo(program, device, CL_PROGRAM_BUILD_LOG, 0, None, ctypes.byref(log_size))
                    log = ctypes.create_string_buffer(log_size.value or 1)
                    lib.clGetProgramBuildInfo(program, device, CL_PROGRAM_BUILD_LOG, log_size.value, log, None)
                    raise RuntimeError(f"OPENCL_BUILD_FAILED:{rc}:{log.value.decode('utf-8','replace')[:1200]}")
                kernel = lib.clCreateKernel(program, b"scale2", ctypes.byref(err))
                _check(err.value, "CREATE_KERNEL")
                inbuf = lib.clCreateBuffer(context, CL_MEM_READ_ONLY, nbytes, None, ctypes.byref(err))
                _check(err.value, "CREATE_INPUT_BUFFER")
                outbuf = lib.clCreateBuffer(context, CL_MEM_WRITE_ONLY, nbytes, None, ctypes.byref(err))
                _check(err.value, "CREATE_OUTPUT_BUFFER")
                write_event = ptr()
                host_start = time.perf_counter_ns()
                _check(
                    lib.clEnqueueWriteBuffer(queue, inbuf, CL_TRUE, 0, nbytes,
                                             ctypes.cast(packed_in, ptr), 0, None,
                                             ctypes.byref(write_event)),
                    "WRITE_INPUT",
                )
                write_host_ns = time.perf_counter_ns() - host_start
                events.append(write_event)
                inbuf_arg = ptr(inbuf)
                outbuf_arg = ptr(outbuf)
                _check(lib.clSetKernelArg(kernel, 0, ctypes.sizeof(inbuf_arg), ctypes.byref(inbuf_arg)), "SET_ARG0")
                _check(lib.clSetKernelArg(kernel, 1, ctypes.sizeof(outbuf_arg), ctypes.byref(outbuf_arg)), "SET_ARG1")
                global_size = size(len(input_data))
                kernel_event = ptr()
                _check(
                    lib.clEnqueueNDRangeKernel(queue, kernel, 1, None,
                                               ctypes.byref(global_size), None, 0, None,
                                               ctypes.byref(kernel_event)),
                    "ENQUEUE_KERNEL",
                )
                events.append(kernel_event)
                output_data = (ctypes.c_float * len(input_data))()
                read_event = ptr()
                read_host_start = time.perf_counter_ns()
                _check(
                    lib.clEnqueueReadBuffer(queue, outbuf, CL_TRUE, 0, nbytes,
                                             ctypes.cast(output_data, ptr), 0, None,
                                             ctypes.byref(read_event)),
                    "READ_OUTPUT",
                )
                read_host_ns = time.perf_counter_ns() - read_host_start
                events.append(read_event)
                _check(lib.clFinish(queue), "FINISH")
                outputs = [float(x) for x in output_data]
                expected = [x * 2.0 for x in input_data]
                differences = [abs(a - b) for a, b in zip(outputs, expected)]
                return {
                    "rejected": False,
                    "backend": "OPENCL_GPU",
                    "platform_name": platform_name,
                    "device_name": device_name,
                    "device_class": device_class,
                    "pci_bus_info": pci_info,
                    "gpu_execution_performed": True,
                    "numeric_equivalence": all(d <= 1e-6 for d in differences),
                    "input_values": input_data,
                    "gpu_results": outputs,
                    "expected_results": expected,
                    "max_absolute_error": max(differences, default=0.0),
                    "transfer_and_execution_cost_measured": True,
                    "transfer_in_host_ns_write": write_host_ns,
                    "transfer_in_device_ns": _profile_ns(lib, write_event),
                    "kernel_execution_ns": _profile_ns(lib, kernel_event),
                    "transfer_out_host_ns_read": read_host_ns,
                    "transfer_out_device_ns": _profile_ns(lib, read_event),
                    "opencl_platform_count": platform_count.value,
                    "device_count_on_platform": count.value,
                }
            except Exception as exc:
                errors.append(f"{_device_string(lib, device, CL_DEVICE_NAME)}:{type(exc).__name__}:{exc}")
            finally:
                for event in events:
                    if event:
                        try: lib.clReleaseEvent(event)
                        except Exception: pass
                for obj, name in ((outbuf, "clReleaseMemObject"), (inbuf, "clReleaseMemObject"),
                                  (kernel, "clReleaseKernel"), (program, "clReleaseProgram"),
                                  (queue, "clReleaseCommandQueue"), (context, "clReleaseContext")):
                    if obj:
                        try: getattr(lib, name)(obj)
                        except Exception: pass
    raise RuntimeError("OPENCL_GPU_EXECUTION_FAILED:" + " | ".join(errors[:4]))


def main() -> None:
    import json
    import sys
    request = json.load(sys.stdin)
    result = execute_scale(request.get("values", [1, 2, 3]))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
