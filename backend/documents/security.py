"""Upload validation: extension allowlist, size, magic bytes, zip-bomb limits, optional ClamAV scan."""
import io, os, re, socket, struct, zipfile
from constants import DOC_EXTENSIONS
from errors import ApiError

MAX_ZIP_ENTRIES, MAX_UNCOMPRESSED, MAX_RATIO = 3000, 150 * 1024 * 1024, 300
_ZIP_MEMBER = {"docx": "word/document.xml", "xlsx": "xl/workbook.xml", "pptx": "ppt/presentation.xml"}
_IMG = {"png": b"\x89PNG", "jpg": b"\xff\xd8\xff", "jpeg": b"\xff\xd8\xff", "webp": b"RIFF", "bmp": b"BM", "tiff": None}

def safe_filename(name):
    base = os.path.basename((name or "").replace("\\", "/"))
    base = re.sub(r"[\x00-\x1f\x7f]", "", base).strip().strip(".")
    return (base or "document")[:150]

def validate_upload(filename, data, s):
    name = safe_filename(filename)
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in DOC_EXTENSIONS: raise ApiError("file_type_unsupported", "Unsupported file type. Allowed: " + ", ".join(sorted(set(DOC_EXTENSIONS))) + ".", 415)
    if not data: raise ApiError("file_empty", "The file is empty.", 400)
    if len(data) > s.doc_max_bytes: raise ApiError("file_too_large", f"Files can be at most {s.doc_max_bytes // (1024 * 1024)} MB.", 413)
    bad = ApiError("file_content_mismatch", "The file content does not match its extension.", 415)
    if ext == "pdf":
        if not data[:1024].lstrip(b"\x00\t\r\n ").startswith(b"%PDF-"): raise bad
    elif ext in _ZIP_MEMBER:
        if not data.startswith(b"PK"): raise bad
        try:
            z = zipfile.ZipFile(io.BytesIO(data)); infos = z.infolist()
        except zipfile.BadZipFile: raise bad
        total = sum(i.file_size for i in infos)
        comp = max(1, sum(i.compress_size for i in infos))
        if len(infos) > MAX_ZIP_ENTRIES or total > MAX_UNCOMPRESSED or total / comp > MAX_RATIO:
            raise ApiError("file_unsafe", "This file looks unsafe (too large when unpacked).", 400)
        if any(i.filename.startswith(("/", "..")) or ".." in i.filename.split("/") for i in infos): raise ApiError("file_unsafe", "This file looks unsafe.", 400)
        if _ZIP_MEMBER[ext] not in z.namelist(): raise bad
    elif ext in _IMG:
        sig = _IMG[ext]
        if sig and not data.startswith(sig): raise bad
        if ext == "tiff" and data[:4] not in (b"II*\x00", b"MM\x00*"): raise bad
    else:  # text-like
        if b"\x00" in data[:4096]: raise bad
    return name, ext

def scan_clamav(data, host, port):
    """Returns 'skipped' | 'clean'. Raises if infected or if a configured scanner is unreachable (fail closed)."""
    if not host: return "skipped"
    try:
        with socket.create_connection((host, port), timeout=10) as sk:
            sk.sendall(b"zINSTREAM\0")
            for i in range(0, len(data), 8192):
                chunk = data[i:i + 8192]; sk.sendall(struct.pack("!I", len(chunk)) + chunk)
            sk.sendall(struct.pack("!I", 0)); resp = sk.recv(4096).decode(errors="ignore")
    except OSError:
        raise ApiError("scanner_unavailable", "File scanning is temporarily unavailable. Please try again later.", 503)
    if "FOUND" in resp: raise ApiError("file_infected", "This file was blocked by the virus scanner.", 422)
    if "OK" not in resp: raise ApiError("scanner_unavailable", "File scanning failed. Please try again later.", 503)
    return "clean"
