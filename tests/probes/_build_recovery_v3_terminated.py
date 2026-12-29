from pathlib import Path

source = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3.py")
clone = Path(r"D:\BLACK_AI_DEV_TEAM_AGENT\tests\_repair_recovery_v3_terminated.py")

original = source.read_text(encoding="utf-8-sig")

old = '''        encoded = destination.encode("utf-16-le")
        name_offset = 20
        buf = ctypes.create_string_buffer(name_offset + len(encoded))
        ctypes.memset(buf, 0, len(buf))
        ctypes.c_void_p.from_buffer(buf, 8).value = None
        ctypes.c_uint32.from_buffer(buf, 16).value = len(encoded)
        ctypes.memmove(ctypes.addressof(buf) + name_offset,
                       encoded, len(encoded))
'''

new = '''        encoded = destination.encode("utf-16-le")
        name_offset = 20

        # Two extra zero bytes terminate the UTF-16 filename.
        # FileNameLength excludes this terminator.
        buf = ctypes.create_string_buffer(
            name_offset + len(encoded) + 2
        )

        ctypes.c_uint32.from_buffer(buf, 16).value = len(encoded)
        ctypes.memmove(
            ctypes.addressof(buf) + name_offset,
            encoded,
            len(encoded)
        )

        if bytes(buf)[name_offset + len(encoded):name_offset + len(encoded) + 2] != b"\\x00\\x00":
            raise RuntimeError("UTF16_TERMINATOR_INVALID")
'''

count = original.count(old)

print("SOURCE:", source)
print("CLONE:", clone)
print("EXACT_OLD_BLOCK_MATCHES:", count)

if count != 1:
    raise RuntimeError("EXPECTED_EXACTLY_ONE_RENAME_BLOCK")

patched = original.replace(old, new, 1)
clone.write_text(patched, encoding="utf-8")

check = clone.read_text(encoding="utf-8")
if new not in check:
    raise RuntimeError("PATCH_VERIFICATION_FAILED")

if source.read_bytes() != Path(source).read_bytes():
    raise RuntimeError("SOURCE_CHECK_FAILED")

print("CLONE_CREATED:", clone.exists())
print("PATCHED_FUNCTION_COUNT:", check.count("UTF16_TERMINATOR_INVALID"))
print("ORIGINAL_V3_MODIFIED: NO")
print("PRODUCTION_MODIFIED: NO")
