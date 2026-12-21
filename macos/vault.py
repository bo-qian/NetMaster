"""Generic password items in the current user's macOS keychain."""
import ctypes as C
import re

SERVICE = b"io.github.bo-qian.NetMaster.profile"


def item(key, *, add=None, delete=False):
    if not isinstance(key, str) or not re.fullmatch("[a-f0-9]{32}", key):
        raise ValueError("钥匙串引用无效")
    api = C.CDLL("/System/Library/Frameworks/Security.framework/Security")
    args = (None, len(SERVICE), SERVICE, len(key), key.encode())
    if add is not None:
        status = api.SecKeychainAddGenericPassword(*args, len(add), add, None)
        if status:
            raise ValueError(f"钥匙串写入失败 ({status})")
        return
    size, data, ref = C.c_uint32(), C.c_void_p(), C.c_void_p()
    status = api.SecKeychainFindGenericPassword(
        *args, None if delete else C.byref(size), None if delete else C.byref(data), C.byref(ref))
    if status == -25300 and delete:
        return
    if status:
        raise ValueError(f"无法读取钥匙串 ({status})，请解锁或重新配置")
    try:
        if delete:
            if api.SecKeychainItemDelete(ref):
                raise ValueError("无法移除钥匙串项目")
        else:
            return C.string_at(data, size.value)
    finally:
        if data:
            api.SecKeychainItemFreeContent(None, data)
        C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation").CFRelease(ref)
