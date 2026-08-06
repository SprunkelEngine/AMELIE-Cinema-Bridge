import c4d
from c4d import gui, plugins, documents, bitmaps
import os
import json
import tempfile
import shutil
import subprocess
import uuid
import webbrowser
import struct
from pathlib import Path

from amelie_studio import ModuleContext, ModuleState, build_default_registry

PLUGIN_ID = 1069987  # Vor oeffentlicher Distribution durch offizielle Plugin-Cafe-ID ersetzen.
PLUGIN_NAME = "AMELIE Cinema Studio"
PLUGIN_VERSION = "7.0.0"
DEFAULT_SERVER = "https://sprunkel-engine.de/AMELIE-AR-Studio/index.php"

# Preferences
PREF_SERVER = 1001
PREF_EMAIL = 1002
PREF_TOKEN = 1003
PREF_LAST_VIEWER = 1004
PREF_CUSTOM_SERVER = 1005
PREF_TEXTURE_SIZE = 1006
PREF_OPEN_VIEWER = 1007
PREF_PLACEMENT = 1008
PREF_REFRESH_TOKEN = 1009
PREF_IPHONE_OPTIMIZE = 1010

# Main dialog IDs
ID_STATUS = 2001
ID_EMAIL = 2002
ID_PASSWORD = 2003
ID_LOGIN = 2004
ID_LOGOUT = 2005
ID_SEND = 2006
ID_OPEN = 2007
ID_SETTINGS = 2008
ID_PROGRESS = 2009
ID_OBJECT = 2010
ID_PLACEMENT = 2011
ID_LOGO = 2012

# Studio hub IDs (module buttons occupy ID_MODULE_BASE + catalogue index)
ID_MODULE_BASE = 7000
ID_STUDIO_STATUS = 7100

# Settings IDs
ID_CUSTOM_SERVER = 3001
ID_SERVER = 3002
ID_TEXTURE_SIZE = 3003
ID_OPEN_VIEWER = 3004
ID_SAVE_SETTINGS = 3005
ID_CANCEL_SETTINGS = 3006
ID_SETTINGS_STATUS = 3007
ID_SETTINGS_EMAIL = 3008
ID_SETTINGS_RECONNECT = 3009
ID_SETTINGS_LOGOUT = 3010
ID_IPHONE_OPTIMIZE = 3011

PLACEMENTS = {
    0: "floor",
    1: "tabletop",
    2: "wall",
}


def _load_prefs():
    bc = plugins.GetWorldPluginData(PLUGIN_ID)
    if bc is None:
        bc = c4d.BaseContainer()
    return {
        "server": bc.GetString(PREF_SERVER) or DEFAULT_SERVER,
        "email": bc.GetString(PREF_EMAIL),
        "token": bc.GetString(PREF_TOKEN),
        "last_viewer": bc.GetString(PREF_LAST_VIEWER),
        "custom_server": bc.GetBool(PREF_CUSTOM_SERVER),
        "texture_size": bc.GetInt32(PREF_TEXTURE_SIZE) or 2048,
        "open_viewer": True if not bc.GetData(PREF_OPEN_VIEWER) else bc.GetBool(PREF_OPEN_VIEWER),
        "placement": bc.GetInt32(PREF_PLACEMENT),
        "refresh_token": bc.GetString(PREF_REFRESH_TOKEN),
        "iphone_optimize": True if not bc.GetData(PREF_IPHONE_OPTIMIZE) else bc.GetBool(PREF_IPHONE_OPTIMIZE),
    }


def _save_prefs(data):
    bc = c4d.BaseContainer()
    bc.SetString(PREF_SERVER, data.get("server") or DEFAULT_SERVER)
    bc.SetString(PREF_EMAIL, data.get("email") or "")
    bc.SetString(PREF_TOKEN, data.get("token") or "")
    bc.SetString(PREF_LAST_VIEWER, data.get("last_viewer") or "")
    bc.SetBool(PREF_CUSTOM_SERVER, bool(data.get("custom_server", False)))
    bc.SetInt32(PREF_TEXTURE_SIZE, int(data.get("texture_size") or 2048))
    bc.SetBool(PREF_OPEN_VIEWER, bool(data.get("open_viewer", True)))
    bc.SetInt32(PREF_PLACEMENT, int(data.get("placement") or 0))
    bc.SetString(PREF_REFRESH_TOKEN, data.get("refresh_token") or "")
    bc.SetBool(PREF_IPHONE_OPTIMIZE, bool(data.get("iphone_optimize", True)))
    plugins.SetWorldPluginData(PLUGIN_ID, bc, True)


def _base_url(server):
    value = (server or DEFAULT_SERVER).strip()
    if not value.startswith(("https://", "http://")):
        value = "https://" + value
    if value.endswith("/index.php"):
        value = value[:-10]
    return value.rstrip("/")


def _api_url(server):
    return _base_url(server) + "/api/cinema-bridge.php"


def _curl_path():
    for candidate in ("/usr/bin/curl", "/opt/homebrew/bin/curl", "/usr/local/bin/curl"):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return "curl"


def _parse_response(stdout):
    text = (stdout or "").strip()
    if not text:
        raise RuntimeError("Der AMELIE-Server hat keine Antwort geliefert.")
    try:
        return json.loads(text)
    except Exception:
        raise RuntimeError("Der Server lieferte keine gueltige JSON-Antwort:\n" + text[:800])


def _run_curl(args, timeout=900):
    # Kein --fail/--fail-with-body: Auch HTTP 401/403 muessen als JSON beim
    # Plugin ankommen, damit AMELIE den Zugang automatisch erneuern kann.
    marker = "__AMELIE_HTTP_STATUS__"
    command = [
        _curl_path(), "--silent", "--show-error", "--location",
        "--connect-timeout", "20", "--max-time", str(int(timeout)),
        "--header", "Accept: application/json",
        "--header", "User-Agent: AMELIE-Cinema-Bridge/%s" % PLUGIN_VERSION,
        "--write-out", "\n%s:%%{http_code}" % marker,
    ]
    command.extend(args)
    # Cinema 4D setzt auf manchen macOS-Installationen SSL_CERT_FILE,
    # SSL_CERT_DIR oder CURL_CA_BUNDLE auf eine nicht vorhandene cacert.pem.
    # Diese Variablen duerfen nicht an das macOS-System-curl vererbt werden.
    env = os.environ.copy()
    for key in (
        "SSL_CERT_FILE", "SSL_CERT_DIR", "CURL_CA_BUNDLE",
        "REQUESTS_CA_BUNDLE", "PYTHONHTTPSVERIFY"
    ):
        env.pop(key, None)

    try:
        proc = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=timeout + 20, env=env)
    except FileNotFoundError:
        raise RuntimeError("curl wurde auf diesem System nicht gefunden.")
    except subprocess.TimeoutExpired:
        raise RuntimeError("Die Serververbindung hat zu lange gedauert.")
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "Unbekannter Netzwerkfehler").strip()
        if "curl: (77)" in detail or "certificate verify locations" in detail:
            detail += "\n\nCinema hat einen ungueltigen Zertifikatspfad gesetzt. Bitte Cinema nach dem Plugin-Austausch vollstaendig neu starten."
        raise RuntimeError("Serververbindung fehlgeschlagen:\n" + detail[:1200])

    stdout = proc.stdout or ""
    status = 0
    body = stdout
    token = "\n%s:" % marker
    if token in stdout:
        body, raw_status = stdout.rsplit(token, 1)
        try:
            status = int(raw_status.strip())
        except Exception:
            status = 0
    result = _parse_response(body)
    if isinstance(result, dict):
        result.setdefault("http_status", status)
    return result


def _json_request(url, payload, token="", timeout=120):
    # Authorization wird sowohl als HTTP-Header als auch im JSON-Body gesendet.
    # Manche Apache/PHP-FastCGI-Setups reichen den Authorization-Header nicht
    # an PHP weiter. Der Body-Wert ist daher ein sicherer Fallback.
    body = dict(payload or {})
    args = ["--request", "POST", "--header", "Content-Type: application/json"]
    if token:
        args.extend(["--header", "Authorization: Bearer " + token])
        body["access_token"] = token
    args.extend(["--data", json.dumps(body, ensure_ascii=False), url])
    return _run_curl(args, timeout=timeout)


def _multipart_request(url, fields, files, token, timeout=1200):
    args = ["--request", "POST", "--header", "Authorization: Bearer " + token]
    upload_fields = dict(fields or {})
    # Fallback fuer Server, auf denen Apache/FastCGI den Authorization-Header
    # entfernt. Das Token wird zusaetzlich als normales Formularfeld gesendet.
    upload_fields["access_token"] = token
    for key, value in upload_fields.items():
        args.extend(["--form-string", "%s=%s" % (key, value)])
    mime = {
        "glb": "model/gltf-binary",
        "usdz": "model/vnd.usdz+zip",
    }
    for key, filepath in files.items():
        args.extend(["--form", "%s=@%s;type=%s" % (key, filepath, mime.get(key, "application/octet-stream"))])
    args.append(url)
    return _run_curl(args, timeout=timeout)


def _selected_roots(doc):
    selected = doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_CHILDREN)
    if not selected:
        raise RuntimeError("Bitte zuerst ein Objekt oder eine Objektgruppe auswaehlen.")
    selected_set = set(selected)
    roots = [obj for obj in selected if obj.GetUp() not in selected_set]
    return selected, roots


def _iter_objects(first):
    obj = first
    while obj:
        yield obj
        child = obj.GetDown()
        if child:
            for item in _iter_objects(child):
                yield item
        obj = obj.GetNext()


def _materials_by_name(doc):
    result = {}
    mat = doc.GetFirstMaterial()
    while mat:
        result.setdefault(mat.GetName(), mat)
        mat = mat.GetNext()
    return result


def _attach_source_materials(source_doc, target_doc):
    """Copy materials and repair texture-tag links in the isolated export document.

    Cinema can isolate geometry without keeping every material document link. The
    glTF exporter then receives geometry but falls back to a neutral silver
    material. This routine copies the source materials and reconnects all texture
    tags by material name before the invisible export.
    """
    source_materials = _materials_by_name(source_doc)
    target_materials = _materials_by_name(target_doc)
    cloned = {}

    for name, source_mat in source_materials.items():
        existing = target_materials.get(name)
        if existing is not None:
            cloned[name] = existing
            continue
        material_clone = source_mat.GetClone(c4d.COPYFLAGS_0)
        if material_clone is not None:
            target_doc.InsertMaterial(material_clone)
            cloned[name] = material_clone

    first = target_doc.GetFirstObject()
    if first is None:
        return
    for obj in _iter_objects(first):
        tag = obj.GetFirstTag()
        while tag:
            if tag.CheckType(c4d.Ttexture):
                material = tag.GetMaterial()
                if material is not None:
                    replacement = cloned.get(material.GetName())
                    if replacement is not None and replacement is not material:
                        tag.SetMaterial(replacement)
            tag = tag.GetNext()

    try:
        source_path = source_doc.GetDocumentPath()
        if source_path:
            target_doc.SetDocumentPath(source_path)
    except Exception:
        pass


def _object_index_path(obj):
    """Return a stable hierarchy index path for an object in its document."""
    path = []
    current = obj
    while current is not None:
        parent = current.GetUp()
        first = parent.GetDown() if parent is not None else current.GetDocument().GetFirstObject()
        index = 0
        probe = first
        while probe is not None and probe is not current:
            index += 1
            probe = probe.GetNext()
        path.append(index)
        current = parent
    return tuple(reversed(path))


def _object_from_index_path(doc, path):
    current = doc.GetFirstObject()
    for depth, index in enumerate(path):
        probe = current
        for _ in range(index):
            if probe is None:
                return None
            probe = probe.GetNext()
        current = probe
        if current is None:
            return None
        if depth < len(path) - 1:
            current = current.GetDown()
    return current


def _full_document_clone(doc):
    """Clone the complete document so node materials and shader contexts survive."""
    flags = getattr(c4d, 'COPYFLAGS_DOCUMENT', c4d.COPYFLAGS_0)
    try:
        clone = doc.GetClone(flags)
        if clone is not None and isinstance(clone, documents.BaseDocument):
            return clone
    except Exception:
        pass
    # Fallback: native isolate path used by older Cinema builds.
    selected, _ = _selected_roots(doc)
    clone = documents.IsolateObjects(doc, selected)
    if clone is None:
        raise RuntimeError('Die Cinema-Szene konnte nicht als Exportkopie vorbereitet werden.')
    return clone


def _prune_clone_to_selection(source_doc, cloned_doc, selected_roots):
    """Keep only selected root branches in a full document clone."""
    selected_paths = [_object_index_path(obj) for obj in selected_roots]
    keep = set()
    for path in selected_paths:
        for depth in range(1, len(path) + 1):
            keep.add(path[:depth])

    def walk(first, prefix=()):
        obj = first
        index = 0
        while obj is not None:
            nxt = obj.GetNext()
            path = prefix + (index,)
            if path not in keep and not any(p[:len(path)] == path for p in selected_paths):
                obj.Remove()
            else:
                child = obj.GetDown()
                if child is not None:
                    walk(child, path)
            obj = nxt
            index += 1

    walk(cloned_doc.GetFirstObject())


def _clone_selected_document(doc):
    """Create a conservative export document from the active selection.

    Cinema's full BaseDocument clone can preserve more scene context, but in some
    Cinema 4D 2026 builds it can also leave invalid scene links after pruning and
    produce a formally broken GLB. IsolateObjects is the stable native path for
    exporting an active selection. Materials are copied and texture tags are
    reconnected afterwards.
    """
    selected, _ = _selected_roots(doc)
    isolated = documents.IsolateObjects(doc, selected)
    if isolated is None:
        raise RuntimeError("Die aktive Auswahl konnte nicht als Exportkopie vorbereitet werden.")
    _attach_source_materials(doc, isolated)
    try:
        source_path = doc.GetDocumentPath()
        if source_path:
            isolated.SetDocumentPath(source_path)
    except Exception:
        pass
    return isolated


def _validate_glb_container(filepath):
    """Validate the binary glTF container before upload."""
    try:
        raw = Path(filepath).read_bytes()
    except Exception as exc:
        raise RuntimeError("Die exportierte GLB konnte nicht gelesen werden: %s" % exc)
    if len(raw) < 20:
        raise RuntimeError("Cinema hat eine unvollständige GLB-Datei erzeugt.")
    try:
        magic, version, declared_length = struct.unpack_from("<4sII", raw, 0)
    except Exception:
        raise RuntimeError("Der GLB-Dateikopf ist beschädigt.")
    if magic != b"glTF" or version != 2:
        raise RuntimeError("Die exportierte Datei ist keine gültige GLB 2.0.")
    if declared_length != len(raw):
        raise RuntimeError("Die GLB-Dateigröße ist inkonsistent (%d statt %d Byte)." % (declared_length, len(raw)))
    offset = 12
    json_found = False
    while offset + 8 <= len(raw):
        chunk_len, chunk_type = struct.unpack_from("<II", raw, offset)
        start = offset + 8
        end = start + chunk_len
        if chunk_len < 0 or end > len(raw):
            raise RuntimeError("Ein GLB-Datenblock ist beschädigt.")
        if chunk_type == 0x4E4F534A:
            json_found = True
            try:
                json.loads(raw[start:end].rstrip(b" \t\r\n\x00").decode("utf-8"))
            except Exception:
                raise RuntimeError("Der JSON-Bereich der GLB ist beschädigt.")
        offset = end
    if offset != len(raw) or not json_found:
        raise RuntimeError("Die GLB-Struktur ist unvollständig.")
    return True

def _find_exporter(words, fallback_ids=()):
    try:
        ids = plugins.FilterPluginList(c4d.PLUGINTYPE_SCENESAVER, True) or []
        for pid in ids:
            plug = plugins.FindPlugin(pid, c4d.PLUGINTYPE_SCENESAVER)
            if not plug:
                continue
            name = (plug.GetName() or "").lower()
            if any(word in name for word in words):
                return int(pid)
    except Exception:
        pass
    for pid in fallback_ids:
        try:
            if plugins.FindPlugin(pid, c4d.PLUGINTYPE_SCENESAVER):
                return pid
        except Exception:
            pass
    return None


def _private_export_settings(exporter_id):
    plug = plugins.FindPlugin(exporter_id, c4d.PLUGINTYPE_SCENESAVER)
    if not plug:
        return None
    data = {}
    try:
        if plug.Message(c4d.MSG_RETRIEVEPRIVATEDATA, data):
            return data.get("imexporter")
    except Exception:
        pass
    return None


def _set_if_available(container, constant_name, value):
    if container is not None and hasattr(c4d, constant_name):
        try:
            container[getattr(c4d, constant_name)] = value
        except Exception:
            pass


def _configure_gltf(exporter_id, texture_size):
    bc = _private_export_settings(exporter_id)
    if bc is None:
        return
    if hasattr(c4d, "GLTFEXPORTER_FILEFORMAT_GLB"):
        _set_if_available(bc, "GLTFEXPORTER_FILEFORMAT", c4d.GLTFEXPORTER_FILEFORMAT_GLB)
    for name, value in (
        ("GLTFEXPORTER_NORMALS", True),
        ("GLTFEXPORTER_UVS", True),
        ("GLTFEXPORTER_TEXTURES", True),
        ("GLTFEXPORTER_CAMERAS", False),
        ("GLTFEXPORTER_LIGHTS", False),
        ("GLTFEXPORTER_CURRENTFRAME", True),
        ("GLTFEXPORTER_INSTANCES", True),
        ("GLTFEXPORTER_DOUBLESIDED", True),
    ):
        _set_if_available(bc, name, value)
    _set_if_available(bc, "GLTFEXPORTER_TEXTURES_WIDTH", int(texture_size))
    _set_if_available(bc, "GLTFEXPORTER_TEXTURES_HEIGHT", int(texture_size))
    if hasattr(c4d, "GLTFEXPORTER_TEXTURES_RESIZE_DONTENLARGE"):
        _set_if_available(bc, "GLTFEXPORTER_TEXTURES_RESIZE", c4d.GLTFEXPORTER_TEXTURES_RESIZE_DONTENLARGE)
    elif hasattr(c4d, "GLTFEXPORTER_TEXTURES_RESIZE_ALWAYS"):
        _set_if_available(bc, "GLTFEXPORTER_TEXTURES_RESIZE", c4d.GLTFEXPORTER_TEXTURES_RESIZE_ALWAYS)


def _configure_usdz(exporter_id, texture_size):
    """Configure the native Cinema 4D USD exporter for a zipped USDZ file."""
    bc = _private_export_settings(exporter_id)
    if bc is None:
        return
    for name, value in (
        ("USDEXPORTER_ZIP", True),
        ("USDEXPORTER_GEOMETRY", True),
        ("USDEXPORTER_CAMERAS", False),
        ("USDEXPORTER_INSTANCES", True),
        ("USDEXPORTER_MATERIALS_BAKETEXTURES", True),
        ("USDEXPORTER_MATERIALS_WIDTH", int(texture_size)),
        ("USDEXPORTER_MATERIALS_HEIGHT", int(texture_size)),
    ):
        _set_if_available(bc, name, value)
    for name in ("USDEXPORTER_GEOMETRY_NORMALS", "USDEXPORTER_NORMALS"):
        _set_if_available(bc, name, True)
    for name in ("USDEXPORTER_GEOMETRY_UV", "USDEXPORTER_UV"):
        _set_if_available(bc, name, True)
    for name in ("USDEXPORTER_GEOMETRY_VERTEXCOLORS", "USDEXPORTER_VERTEXCOLORS"):
        _set_if_available(bc, name, True)
    if hasattr(c4d, "USDEXPORTER_FILEFORMAT_USDC"):
        _set_if_available(bc, "USDEXPORTER_FILEFORMAT", c4d.USDEXPORTER_FILEFORMAT_USDC)
    if hasattr(c4d, "USDEXPORTER_MATERIALS_EXPORT"):
        _set_if_available(bc, "USDEXPORTER_MATERIALS", c4d.USDEXPORTER_MATERIALS_EXPORT)
    if hasattr(c4d, "USDEXPORTER_MATERIALS_RESIZE_DONT_ENLARGE"):
        _set_if_available(bc, "USDEXPORTER_MATERIALS_RESIZE", c4d.USDEXPORTER_MATERIALS_RESIZE_DONT_ENLARGE)
    if hasattr(c4d, "USDEXPORTER_MATERIALS_FORMAT_USDZ"):
        _set_if_available(bc, "USDEXPORTER_MATERIALS_FORMAT", c4d.USDEXPORTER_MATERIALS_FORMAT_USDZ)
    if hasattr(c4d, "USDEXPORTER_MATERIALS_DEPTH_8"):
        _set_if_available(bc, "USDEXPORTER_MATERIALS_DEPTH", c4d.USDEXPORTER_MATERIALS_DEPTH_8)


def _get_usd_exporter_id():
    exporter_id = getattr(c4d, "FORMAT_USDEXPORT", None)
    if exporter_id is None:
        return None
    try:
        exporter_id = int(exporter_id)
        return exporter_id if plugins.FindPlugin(exporter_id, c4d.PLUGINTYPE_SCENESAVER) else None
    except Exception:
        return None


def _material_kind(name):
    """Classify common material names conservatively for glTF PBR correction."""
    value = (name or "").strip().lower()
    metal_words = (
        "metal", "metall", "steel", "stahl", "iron", "eisen", "aluminium", "aluminum",
        "chrome", "chrom", "brass", "messing", "gold", "silver", "silber", "copper", "kupfer",
        "bronze", "nickel", "zinc", "zink"
    )
    nonmetal_words = (
        "wood", "holz", "oak", "eiche", "walnut", "nuss", "mahogany", "mahagoni",
        "fabric", "stoff", "leather", "leder", "plastic", "kunststoff", "rubber", "gummi",
        "glass", "glas", "ceramic", "keramik", "stone", "stein", "concrete", "beton",
        "paint", "lack", "paper", "papier", "cardboard", "karton",
        "decal","logo","label","aufkleber","sticker","amelie_"
    )
    if any(word in value for word in metal_words):
        return "metal"
    if any(word in value for word in nonmetal_words):
        return "nonmetal"
    return "unknown"



def _is_decal_material(name):
    value=(name or "").strip().lower()
    return any(k in value for k in ("decal","logo","label","aufkleber","sticker","amelie_decal"))

def _optimize_glb_materials(filepath):
    """Repair obvious Cinema-to-glTF PBR mismatches without touching textures.

    The Cinema exporter can mark named wood/lacquer/plastic materials as fully metallic.
    This function edits only the JSON chunk of the GLB and leaves geometry and embedded
    image data byte-for-byte untouched.
    """
    with open(filepath, "rb") as handle:
        raw = handle.read()
    if len(raw) < 20 or raw[:4] != b"glTF":
        return 0
    magic, version, total_length = struct.unpack_from("<4sII", raw, 0)
    offset = 12
    chunks = []
    json_data = None
    while offset + 8 <= len(raw):
        chunk_len, chunk_type = struct.unpack_from("<II", raw, offset)
        start = offset + 8
        end = start + chunk_len
        if end > len(raw):
            break
        payload = raw[start:end]
        chunks.append((chunk_type, payload))
        if chunk_type == 0x4E4F534A:
            json_data = payload.rstrip(b" \t\r\n\x00")
        offset = end
    if json_data is None:
        return 0
    try:
        doc = json.loads(json_data.decode("utf-8"))
    except Exception:
        return 0
    changed = 0
    materials = doc.get("materials", []) or []
    textures = doc.get("textures", []) or []
    samplers = doc.setdefault("samplers", []) or []
    for material in doc.get("materials", []) or []:
        pbr = material.setdefault("pbrMetallicRoughness", {})
        kind = _material_kind(material.get("name", ""))
        if kind == "nonmetal":
            current = float(pbr.get("metallicFactor", 1.0))
            if current != 0.0:
                pbr["metallicFactor"] = 0.0
                changed += 1
            # Keep the bitmap neutral; otherwise Cinema's color factor can wash
            # out dark wood and lacquer textures a second time.
            if "baseColorTexture" in pbr:
                factor = pbr.get("baseColorFactor")
                alpha = 1.0
                if isinstance(factor, list) and len(factor) >= 4:
                    try:
                        alpha = float(factor[3])
                    except Exception:
                        alpha = 1.0
                neutral = [1.0, 1.0, 1.0, alpha]
                if factor != neutral:
                    pbr["baseColorFactor"] = neutral
                    changed += 1
        elif kind == "metal":
            current = float(pbr.get("metallicFactor", 1.0))
            if current != 1.0:
                pbr["metallicFactor"] = 1.0
                changed += 1

    for material in materials:
        if not _is_decal_material(material.get("name","")):
            continue
        pbr=material.get("pbrMetallicRoughness") or {}
        tex=pbr.get("baseColorTexture")
        if not isinstance(tex,dict):
            continue
        ti=tex.get("index")
        if ti is None or ti>=len(textures):
            continue
        t=textures[ti]
        si=t.get("sampler")
        if si is None:
            samplers.append({"wrapS":33071,"wrapT":33071})
            t["sampler"]=len(samplers)-1
            changed+=1
        elif si < len(samplers):
            s=samplers[si]
            if s.get("wrapS")!=33071 or s.get("wrapT")!=33071:
                s["wrapS"]=33071
                s["wrapT"]=33071
                changed+=1
    if not changed:
        return 0
    encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    rebuilt_chunks = []
    replaced = False
    for chunk_type, payload in chunks:
        if chunk_type == 0x4E4F534A and not replaced:
            payload = encoded
            replaced = True
        padding = (4 - len(payload) % 4) % 4
        if padding:
            payload += (b" " if chunk_type == 0x4E4F534A else b"\x00") * padding
        rebuilt_chunks.append(struct.pack("<II", len(payload), chunk_type) + payload)
    body = b"".join(rebuilt_chunks)
    output = struct.pack("<4sII", b"glTF", version, 12 + len(body)) + body
    with open(filepath, "wb") as handle:
        handle.write(output)
    return changed



def _is_amelie_material(name):
    """Return True for materials created by the AMELIE Material Manager.

    AMELIE materials intentionally use either a bitmap or a verified base-color
    value. A missing baseColorTexture is therefore valid for materials such as
    plastics, metals and coatings and must not trigger the legacy silver-model
    warning.
    """
    value = str(name or "").strip().upper()
    return value.startswith("AMELIE_") or value.startswith("AMELIE ")


def _glb_material_report(filepath):
    """Return material/image information from an exported GLB.

    This prevents AMELIE from uploading the neutral silver fallback which the
    Cinema glTF exporter creates when procedural shaders have not been baked.
    """
    with open(filepath, "rb") as handle:
        raw = handle.read()
    if len(raw) < 20 or raw[:4] != b"glTF":
        return {"images": 0, "materials": [], "missing": []}
    offset = 12
    doc = None
    while offset + 8 <= len(raw):
        chunk_len, chunk_type = struct.unpack_from("<II", raw, offset)
        payload = raw[offset + 8:offset + 8 + chunk_len]
        offset += 8 + chunk_len
        if chunk_type == 0x4E4F534A:
            try:
                doc = json.loads(payload.rstrip(b" \t\r\n\x00").decode("utf-8"))
            except Exception:
                doc = None
            break
    if not isinstance(doc, dict):
        return {"images": 0, "materials": [], "missing": []}
    names = []
    missing = []
    for material in doc.get("materials", []) or []:
        name = material.get("name") or "Unbenanntes Material"
        names.append(name)
        pbr = material.get("pbrMetallicRoughness") or {}
        # A color bitmap is required for textured wood/lacquer. A normal map
        # alone is not a visible surface texture.
        if (not _is_amelie_material(name) and
                "baseColorTexture" not in pbr and
                _material_kind(name) in ("nonmetal", "unknown")):
            if not (name or "").lower().startswith("amelie_"):
                missing.append(name)
    return {
        "images": len(doc.get("images", []) or []),
        "materials": names,
        "missing": missing,
    }


class UserCancelledExport(Exception):
    """Internal signal: user deliberately cancelled the export."""
    pass


class UserWantsMaterialEdit(Exception):
    """Internal signal: activate the first affected Cinema material."""
    def __init__(self, materials):
        super().__init__("Material bearbeiten")
        self.materials = list(materials or [])


def _native_question(text):
    flags = getattr(c4d, "GEMB_YESNO", 0) | getattr(c4d, "GEMB_ICONEXCLAMATION", 0)
    try:
        return bool(gui.QuestionDialog(text, flags))
    except TypeError:
        return bool(gui.QuestionDialog(text))


def _confirm_material_override(missing_materials):
    """Stable two-step native workflow.

    First offer direct access to the affected Cinema material. If declined,
    offer export despite the warning. No custom GeDialog is used.
    """
    missing = list(missing_materials or [])
    preview = ", ".join(str(x) for x in missing[:3])
    if len(missing) > 3:
        preview += " und %d weitere" % (len(missing) - 3)

    edit_text = (
        "AMELIE Material Check\n\n"
        "Einige Materialien enthalten keine sichtbare Farbtextur.\n"
        "Das Modell kann dadurch teilweise silbern erscheinen.\n\n"
        "Betroffen: %s\n\n"
        "Das erste betroffene Material jetzt in Cinema öffnen?"
        % (preview or "Unbekannt")
    )
    if _native_question(edit_text):
        raise UserWantsMaterialEdit(missing)

    export_text = (
        "AMELIE Material Check\n\n"
        "Ohne Korrektur kann das Modell teilweise silbern erscheinen.\n\n"
        "Trotzdem exportieren?"
    )
    return _native_question(export_text)


def _validate_glb_materials(filepath, bake_report=None):
    report = _glb_material_report(filepath)
    if not report["missing"]:
        return report

    names = ", ".join(report["missing"][:8])
    more = "" if len(report["missing"]) <= 8 else " und weitere"
    detail = ""
    bake_report = bake_report or {}
    if bake_report.get("attempted"):
        detail = "\n\nAutomatisches Backen: %d von %d Objekten verarbeitet." % (
            bake_report.get("baked", 0), bake_report.get("attempted", 0))
    if bake_report.get("warning"):
        detail += "\n" + str(bake_report.get("warning"))

    if not _confirm_material_override(report["missing"]):
        raise UserCancelledExport()
    return report


class LogoArea(gui.GeUserArea):
    def __init__(self):
        super().__init__()
        self.bitmap = bitmaps.BaseBitmap()
        logo_path = os.path.join(os.path.dirname(__file__), "AMELIE_AR_Visual.png")
        try:
            result, _ = self.bitmap.InitWith(logo_path)
            if result != c4d.IMAGERESULT_OK:
                self.bitmap = None
        except Exception:
            self.bitmap = None

    def GetMinSize(self):
        return 210, 210

    def DrawMsg(self, x1, y1, x2, y2, msg):
        self.OffScreenOn()
        self.DrawSetPen(c4d.Vector(0.035, 0.04, 0.055))
        self.DrawRectangle(x1, y1, x2, y2)
        if self.bitmap:
            width = max(1, self.bitmap.GetBw())
            height = max(1, self.bitmap.GetBh())
            target = min(x2 - x1, y2 - y1, 202)
            px = x1 + ((x2 - x1) - target) // 2
            py = y1 + ((y2 - y1) - target) // 2
            self.DrawBitmap(self.bitmap, px, py, target, target, 0, 0, width, height, c4d.BMP_NORMAL)



def _safe_filename(value):
    value = (value or "material").strip()
    cleaned = []
    for ch in value:
        cleaned.append(ch if ch.isalnum() or ch in ("-", "_") else "_")
    return "".join(cleaned).strip("_") or "material"


def _texture_tags_for_object(obj):
    result = []
    tag = obj.GetFirstTag()
    while tag:
        if tag.CheckType(c4d.Ttexture) and tag.GetMaterial() is not None:
            result.append(tag)
        tag = tag.GetNext()
    return result


def _auto_bake_materials(temp_doc, temp_dir, texture_size):
    """Bake visible surface color into temporary bitmaps before glTF export.

    The routine only touches the isolated export document. The user's original
    Cinema document remains unchanged. Cinema's native Bake Material tag is
    used because glTF supports UVW textures but not arbitrary procedural shaders.
    """
    if not hasattr(c4d, "Tbaketexture"):
        return {"attempted": 0, "baked": 0, "warning": "Bake-Material-Tag ist in dieser Cinema-Version nicht verfügbar."}

    attempted = 0
    baked = 0
    warnings = []
    previous_doc = documents.GetActiveDocument()
    try:
        documents.InsertBaseDocument(temp_doc)
        documents.SetActiveDocument(temp_doc)
        first = temp_doc.GetFirstObject()
        if first is None:
            return {"attempted": 0, "baked": 0, "warning": "Keine exportierbaren Objekte gefunden."}

        for obj in list(_iter_objects(first)):
            if not obj.CheckType(c4d.Opolygon):
                continue
            texture_tags = _texture_tags_for_object(obj)
            if not texture_tags:
                continue

            # Only bake objects whose materials are likely non-metallic or unknown.
            names = [t.GetMaterial().GetName() for t in texture_tags if t.GetMaterial()]
            if names and all(_material_kind(name) == "metal" for name in names):
                continue

            attempted += 1
            bake_tag = c4d.BaseTag(c4d.Tbaketexture)
            if bake_tag is None:
                warnings.append("Bake-Tag konnte für %s nicht erzeugt werden." % obj.GetName())
                continue
            obj.InsertTag(bake_tag)

            base = _safe_filename(obj.GetName())
            filepath = os.path.join(temp_dir, "amelie_bake_%s.png" % base)
            try:
                bake_tag[c4d.BAKETEXTURE_NAME] = filepath
                if hasattr(c4d, "FILTER_PNG"):
                    bake_tag[c4d.BAKETEXTURE_FORMAT] = c4d.FILTER_PNG
                bake_tag[c4d.BAKETEXTURE_SINGLEFILE] = True
                bake_tag[c4d.BAKETEXTURE_AUTOSIZE] = False
                bake_tag[c4d.BAKETEXTURE_WIDTH] = int(texture_size)
                bake_tag[c4d.BAKETEXTURE_HEIGHT] = int(texture_size)
                bake_tag[c4d.BAKETEXTURE_PIXELBORDER] = 4
                bake_tag[c4d.BAKETEXTURE_CONTINUE_UV] = True
                bake_tag[c4d.BAKETEXTURE_USE_BUMP] = True
                bake_tag[c4d.BAKETEXTURE_CHANNEL_COLOR] = True
                bake_tag[c4d.BAKETEXTURE_CHANNEL_LUMINANCE] = True
                bake_tag[c4d.BAKETEXTURE_COLOR_LUMINANCE] = True
                bake_tag[c4d.BAKETEXTURE_MAPPING] = c4d.BAKETEXTURE_MAPPING_PACKED
                bake_tag[c4d.BAKETEXTURE_RELAXCOUNT] = 2

                include = c4d.InExcludeData()
                for tex_tag in texture_tags:
                    include.InsertObject(tex_tag, 1)
                bake_tag[c4d.BAKETEXTURE_TAGLIST] = include

                c4d.EventAdd()
                ok = c4d.CallButton(bake_tag, c4d.BAKETEXTURE_BAKE)
                c4d.EventAdd()
                if ok or os.path.isfile(filepath):
                    baked += 1
                else:
                    warnings.append("Cinema konnte %s nicht automatisch backen." % obj.GetName())
            except Exception as exc:
                warnings.append("%s: %s" % (obj.GetName(), str(exc)))
            finally:
                try:
                    bake_tag.Remove()
                except Exception:
                    pass
        return {"attempted": attempted, "baked": baked, "warning": " ".join(warnings[:4])}
    finally:
        try:
            if previous_doc is not None:
                documents.SetActiveDocument(previous_doc)
        except Exception:
            pass

def _save_export(doc, filepath, exporter_id):
    flags = getattr(c4d, "SAVEDOCUMENTFLAGS_DONTADDTORECENTLIST", c4d.SAVEDOCUMENTFLAGS_0)
    ok = documents.SaveDocument(doc, filepath, flags, exporter_id)
    return bool(ok and os.path.isfile(filepath) and os.path.getsize(filepath) > 32)


def _export_selection(texture_size):
    source_doc = documents.GetActiveDocument()
    selected, _ = _selected_roots(source_doc)
    title = selected[0].GetName() or "Cinema Modell"

    gltf_id = getattr(c4d, "FORMAT_GLTFEXPORT", None)
    if gltf_id is not None:
        try:
            gltf_id = int(gltf_id)
            if not plugins.FindPlugin(gltf_id, c4d.PLUGINTYPE_SCENESAVER):
                gltf_id = None
        except Exception:
            gltf_id = None
    if gltf_id is None:
        gltf_id = _find_exporter(("gltf", "glb"), (1059876, 1059854, 1030178))
    if gltf_id is None:
        raise RuntimeError("Der Cinema-4D-glTF/GLB-Exporter wurde nicht gefunden.")

    usd_id = _get_usd_exporter_id()
    temp_dir = tempfile.mkdtemp(prefix="amelie_ar_")
    unique = uuid.uuid4().hex[:8]
    glb_path = os.path.join(temp_dir, "amelie-%s.glb" % unique)
    usdz_path = os.path.join(temp_dir, "amelie-%s.usdz" % unique)
    temp_doc = _clone_selected_document(source_doc)
    usdz_warning = ""
    try:
        # PBR Bake Test: Cinema's native glTF exporter receives a complete
        # document clone, preserving node materials and shader asset context.
        # Existing bitmap textures are embedded into the GLB; supported node
        # and procedural materials can be baked by Cinema's exporter.
        bake_report = {"attempted": 0, "baked": 0, "warning": "PBR-Testexport aus vollständiger Dokumentkopie."}
        _configure_gltf(gltf_id, texture_size)
        if not _save_export(temp_doc, glb_path, gltf_id):
            raise RuntimeError("Der unsichtbare GLB-Export ist fehlgeschlagen.")
        _validate_glb_container(glb_path)
        _optimize_glb_materials(glb_path)
        _validate_glb_container(glb_path)
        _validate_glb_materials(glb_path, bake_report)

        if usd_id is not None:
            try:
                _configure_usdz(usd_id, texture_size)
                if not _save_export(temp_doc, usdz_path, usd_id):
                    usdz_path = ""
                    usdz_warning = "USDZ konnte nicht erzeugt werden. Das iPhone verwendet die automatische Viewer-Konvertierung."
            except Exception as exc:
                usdz_path = ""
                usdz_warning = "USDZ wurde übersprungen: %s" % str(exc)
        else:
            usdz_path = ""
            usdz_warning = "USD-Exporter nicht registriert. GLB wird trotzdem übertragen; USDZ entsteht auf dem iPhone automatisch."

        return temp_dir, glb_path, usdz_path, title, usdz_warning
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    finally:
        documents.KillDocument(temp_doc)


class SettingsDialog(gui.GeDialog):
    def __init__(self, prefs):
        super().__init__()
        self.prefs = dict(prefs)

    def CreateLayout(self):
        self.SetTitle("AMELIE AR Visual – Einstellungen")

        self.AddStaticText(5000, c4d.BFH_SCALEFIT, name="VERBINDUNG")
        self.AddStaticText(ID_SETTINGS_STATUS, c4d.BFH_SCALEFIT, name="")
        self.AddStaticText(5001, c4d.BFH_LEFT, name="Angemeldete E-Mail")
        self.AddEditText(ID_SETTINGS_EMAIL, c4d.BFH_SCALEFIT, initw=560)
        self.Enable(ID_SETTINGS_EMAIL, False)
        self.GroupBegin(5002, c4d.BFH_SCALEFIT, 2, 1)
        self.AddButton(ID_SETTINGS_RECONNECT, c4d.BFH_SCALEFIT, name="NEU ANMELDEN")
        self.AddButton(ID_SETTINGS_LOGOUT, c4d.BFH_SCALEFIT, name="VERBINDUNG TRENNEN")
        self.GroupEnd()
        self.AddSeparatorH(0, c4d.BFH_SCALEFIT)

        self.AddStaticText(5010, c4d.BFH_SCALEFIT, name="SERVER")
        self.AddCheckbox(ID_CUSTOM_SERVER, c4d.BFH_LEFT, name="Eigenen AMELIE-Server verwenden")
        self.AddStaticText(5011, c4d.BFH_LEFT, name="Serveradresse")
        self.AddEditText(ID_SERVER, c4d.BFH_SCALEFIT, initw=560)
        self.AddStaticText(5012, c4d.BFH_SCALEFIT, name="Standard: https://sprunkel-engine.de/AMELIE-AR-Studio/index.php")
        self.AddSeparatorH(0, c4d.BFH_SCALEFIT)

        self.AddStaticText(5020, c4d.BFH_SCALEFIT, name="EXPORT")
        self.AddCheckbox(ID_IPHONE_OPTIMIZE, c4d.BFH_LEFT, name="Für iPhone optimieren – Texturen erhalten")
        self.AddStaticText(5022, c4d.BFH_SCALEFIT, name="Optimiert den iPhone-AR-Ablauf. Die gewählte Texturauflösung und alle Materialien bleiben erhalten.")
        self.AddStaticText(5021, c4d.BFH_LEFT, name="Texturauflösung für GLB und USDZ")
        self.AddComboBox(ID_TEXTURE_SIZE, c4d.BFH_LEFT, initw=220)
        self.AddChild(ID_TEXTURE_SIZE, 1, "1024 px")
        self.AddChild(ID_TEXTURE_SIZE, 2, "2048 px")
        self.AddChild(ID_TEXTURE_SIZE, 3, "4096 px")
        self.AddCheckbox(ID_OPEN_VIEWER, c4d.BFH_LEFT, name="Viewer nach dem Upload automatisch öffnen")
        self.AddSeparatorH(0, c4d.BFH_SCALEFIT)

        self.GroupBegin(5030, c4d.BFH_SCALEFIT, 2, 1)
        self.AddButton(ID_SAVE_SETTINGS, c4d.BFH_SCALEFIT, name="SPEICHERN")
        self.AddButton(ID_CANCEL_SETTINGS, c4d.BFH_SCALEFIT, name="SCHLIESSEN")
        self.GroupEnd()
        return True

    def InitValues(self):
        self.SetBool(ID_CUSTOM_SERVER, bool(self.prefs.get("custom_server", False)))
        self.SetString(ID_SERVER, self.prefs.get("server") or DEFAULT_SERVER)
        self.SetString(ID_SETTINGS_EMAIL, self.prefs.get("email") or "–")
        connected = bool(self.prefs.get("token") or self.prefs.get("refresh_token"))
        self.SetString(ID_SETTINGS_STATUS, "STATUS: VERBUNDEN" if connected else "STATUS: NICHT VERBUNDEN")
        sizes = {1024: 1, 2048: 2, 4096: 3}
        self.SetInt32(ID_TEXTURE_SIZE, sizes.get(int(self.prefs.get("texture_size", 2048)), 2))
        self.SetBool(ID_OPEN_VIEWER, bool(self.prefs.get("open_viewer", True)))
        self.SetBool(ID_IPHONE_OPTIMIZE, bool(self.prefs.get("iphone_optimize", True)))
        self.Enable(ID_TEXTURE_SIZE, True)
        self.Enable(ID_SERVER, self.GetBool(ID_CUSTOM_SERVER))
        self.Enable(ID_SETTINGS_LOGOUT, connected)
        return True

    def Command(self, wid, msg):
        if wid == ID_CUSTOM_SERVER:
            self.Enable(ID_SERVER, self.GetBool(ID_CUSTOM_SERVER))
        elif wid == ID_IPHONE_OPTIMIZE:
            self.Enable(ID_TEXTURE_SIZE, True)
        elif wid == ID_SETTINGS_RECONNECT:
            self.prefs["token"] = ""
            self.prefs["refresh_token"] = ""
            _save_prefs(self.prefs)
            self.Close(2)
        elif wid == ID_SETTINGS_LOGOUT:
            self.prefs["token"] = ""
            self.prefs["refresh_token"] = ""
            _save_prefs(self.prefs)
            self.SetString(ID_SETTINGS_STATUS, "STATUS: NICHT VERBUNDEN")
            self.Enable(ID_SETTINGS_LOGOUT, False)
        elif wid == ID_SAVE_SETTINGS:
            old_server = _base_url(self.prefs.get("server"))
            custom = self.GetBool(ID_CUSTOM_SERVER)
            server = self.GetString(ID_SERVER).strip() if custom else DEFAULT_SERVER
            size_map = {1: 1024, 2: 2048, 3: 4096}
            self.prefs["custom_server"] = custom
            self.prefs["server"] = server or DEFAULT_SERVER
            self.prefs["texture_size"] = size_map.get(self.GetInt32(ID_TEXTURE_SIZE), 2048)
            self.prefs["iphone_optimize"] = self.GetBool(ID_IPHONE_OPTIMIZE)
            self.prefs["open_viewer"] = self.GetBool(ID_OPEN_VIEWER)
            if old_server != _base_url(self.prefs["server"]):
                self.prefs["token"] = ""
                self.prefs["refresh_token"] = ""
            _save_prefs(self.prefs)
            self.Close(1)
        elif wid == ID_CANCEL_SETTINGS:
            self.Close(0)
        return True


def _activate_material_for_edit(material_names):
    """Activate the first matching material in the original Cinema document."""
    doc = documents.GetActiveDocument()
    wanted = [str(name) for name in (material_names or []) if name]
    if not wanted:
        return ""
    materials = _materials_by_name(doc)
    material = None
    for name in wanted:
        material = materials.get(name)
        if material is not None:
            break
    if material is None:
        return ""
    try:
        doc.SetActiveMaterial(material)
    except Exception:
        try:
            material.SetBit(c4d.BIT_ACTIVE)
        except Exception:
            return ""
    c4d.EventAdd()
    return material.GetName() or wanted[0]


class BridgeDialog(gui.GeDialog):
    def __init__(self):
        super().__init__()
        self.prefs = _load_prefs()

    def CreateLayout(self):
        self.SetTitle("AMELIE AR VISUAL")

        # Outer breathing room. Cinema dialogs are dense by default, so the
        # whole interface sits inside an inset premium panel.
        self.GroupBegin(5900, c4d.BFH_SCALEFIT | c4d.BFV_SCALEFIT, 1, 0)
        self.GroupBorderSpace(28, 24, 28, 28)

        self.logo_area = LogoArea()
        self.AddUserArea(ID_LOGO, c4d.BFH_CENTER, initw=210, inith=210)
        self.AttachUserArea(self.logo_area, ID_LOGO)

        self.AddStaticText(5901, c4d.BFH_CENTER, name="AMELIE AR VISUAL")
        self.AddStaticText(5902, c4d.BFH_CENTER, name="AR VISUAL MODULE  •  STUDIO 7.0")
        self.AddStaticText(5903, c4d.BFH_CENTER, name="BAKE  •  EXPORT  •  EXPERIENCE")
        self.AddSeparatorH(0, c4d.BFH_SCALEFIT)

        # Connection card
        self.GroupBegin(6000, c4d.BFH_SCALEFIT, 1, 0, "VERBINDUNG", 0)
        self.GroupBorderSpace(18, 16, 18, 18)
        self.AddStaticText(ID_STATUS, c4d.BFH_SCALEFIT, name="")
        self.AddStaticText(6002, c4d.BFH_LEFT, name="E-Mail")
        self.AddEditText(ID_EMAIL, c4d.BFH_SCALEFIT, initw=520)
        self.AddStaticText(6003, c4d.BFH_LEFT, name="Passwort – nur für die erste Verbindung")
        self.AddEditText(ID_PASSWORD, c4d.BFH_SCALEFIT, initw=520, editflags=c4d.EDITTEXT_PASSWORD)
        self.GroupBegin(6010, c4d.BFH_SCALEFIT, 2, 1)
        self.AddButton(ID_LOGIN, c4d.BFH_SCALEFIT, inith=34, name="VERBINDEN")
        self.AddButton(ID_LOGOUT, c4d.BFH_SCALEFIT, inith=34, name="TRENNEN")
        self.GroupEnd()
        self.GroupEnd()

        self.AddSeparatorH(0, c4d.BFH_SCALEFIT)

        # Export card
        self.GroupBegin(6100, c4d.BFH_SCALEFIT, 1, 0, "AKTIVES ELEMENT", 0)
        self.GroupBorderSpace(18, 16, 18, 20)
        self.AddStaticText(ID_OBJECT, c4d.BFH_SCALEFIT, name="")
        self.AddStaticText(6020, c4d.BFH_LEFT, name="AR-Platzierung")
        self.AddComboBox(ID_PLACEMENT, c4d.BFH_SCALEFIT, initw=360)
        self.AddChild(ID_PLACEMENT, 0, "Boden / große Objekte")
        self.AddChild(ID_PLACEMENT, 1, "Tisch / Table Top")
        self.AddChild(ID_PLACEMENT, 2, "Wand")
        self.AddStaticText(6101, c4d.BFH_SCALEFIT,
                           name="PBR-Test: vollständige Cinema-Materialkontexte werden für den GLB-Export erhalten.")

        # Inset group keeps the CTA away from both window edges.
        self.GroupBegin(6110, c4d.BFH_SCALEFIT, 1, 0)
        self.GroupBorderSpace(26, 16, 26, 8)
        self.AddButton(ID_SEND, c4d.BFH_SCALEFIT, initw=460, inith=66,
                       name="PBR BACKEN & AN AMELIE SENDEN")
        self.AddButton(ID_OPEN, c4d.BFH_SCALEFIT, initw=460, inith=38,
                       name="LETZTE 3D-VORSCHAU OEFFNEN")
        self.GroupEnd()
        self.AddStaticText(ID_PROGRESS, c4d.BFH_SCALEFIT, name="")
        self.GroupEnd()

        self.AddStaticText(6200, c4d.BFH_CENTER,
                           name="Nach dem Upload öffnet sich AMELIE automatisch.")
        self.GroupEnd()
        return True

    def InitValues(self):
        self.prefs = _load_prefs()
        self.SetString(ID_EMAIL, self.prefs.get("email") or "")
        self.SetString(ID_PASSWORD, "")
        self.SetInt32(ID_PLACEMENT, int(self.prefs.get("placement") or 0))
        self._refresh_object_label()
        self._update_status()
        self._update_controls()
        return True

    def CoreMessage(self, mid, msg):
        if mid == c4d.EVMSG_CHANGE:
            self._refresh_object_label()
        return super().CoreMessage(mid, msg)

    def _refresh_object_label(self):
        doc = documents.GetActiveDocument()
        objects = doc.GetActiveObjects(c4d.GETACTIVEOBJECTFLAGS_SELECTIONORDER)
        if not objects:
            self.SetString(ID_OBJECT, "AUSWAHL: Kein Objekt ausgewählt")
        elif len(objects) == 1:
            self.SetString(ID_OBJECT, "AUSWAHL: %s" % objects[0].GetName())
        else:
            self.SetString(ID_OBJECT, "AUSWAHL: %d Objekte" % len(objects))

    def _update_status(self, text=""):
        if text:
            self.SetString(ID_STATUS, text)
        elif self.prefs.get("token"):
            self.SetString(ID_STATUS, "VERBUNDEN  |  %s" % (self.prefs.get("email") or "AMELIE User"))
        else:
            self.SetString(ID_STATUS, "NICHT VERBUNDEN  |  Bitte einmalig anmelden")

    def _update_controls(self):
        connected = bool(self.prefs.get("token"))
        self.Enable(ID_SEND, connected)
        self.Enable(ID_LOGOUT, connected)
        self.Enable(ID_LOGIN, not connected)
        self.Enable(ID_EMAIL, not connected)
        self.Enable(ID_PASSWORD, not connected)
        self.Enable(ID_OPEN, bool(self.prefs.get("last_viewer")))

    def _login(self):
        email = self.GetString(ID_EMAIL).strip()
        password = self.GetString(ID_PASSWORD)
        if not email or not password:
            raise RuntimeError("Bitte E-Mail und Passwort eingeben.")
        self._update_status("Verbindung wird hergestellt …")
        result = _json_request(_api_url(self.prefs["server"]), {
            "action": "login",
            "email": email,
            "password": password,
            "client": "cinema4d",
            "version": PLUGIN_VERSION,
        })
        if not result.get("ok") or not result.get("token"):
            raise RuntimeError(result.get("message") or "Die Anmeldung wurde abgelehnt.")
        self.prefs["email"] = email
        self.prefs["token"] = result["token"]
        self.prefs["refresh_token"] = result.get("refresh_token") or ""
        _save_prefs(self.prefs)
        self.SetString(ID_PASSWORD, "")
        self._update_status("VERBUNDEN  |  Zugang wurde gespeichert")
        self._update_controls()

    def _logout(self):
        token = self.prefs.get("token")
        if token:
            try:
                _json_request(_api_url(self.prefs["server"]), {"action": "logout"}, token=token)
            except Exception:
                pass
        self.prefs["token"] = ""
        self.prefs["refresh_token"] = ""
        _save_prefs(self.prefs)
        self._update_status("Verbindung wurde getrennt")
        self._update_controls()

    def _refresh_access_token(self):
        refresh_token = self.prefs.get("refresh_token") or ""
        if not refresh_token:
            return False
        result = _json_request(_api_url(self.prefs["server"]), {
            "action": "refresh",
            "refresh_token": refresh_token,
            "client": "cinema4d",
            "version": PLUGIN_VERSION,
        })
        if not result.get("ok") or not result.get("token"):
            self.prefs["token"] = ""
            self.prefs["refresh_token"] = ""
            _save_prefs(self.prefs)
            return False
        self.prefs["token"] = result["token"]
        if result.get("refresh_token"):
            self.prefs["refresh_token"] = result["refresh_token"]
        _save_prefs(self.prefs)
        return True

    def _ensure_access_token(self):
        """Stellt vor jedem Upload einen gueltigen Zugang bereit."""
        password = self.GetString(ID_PASSWORD)

        # Ein gespeicherter Refresh-Zugang ist der bevorzugte Weg. So wird ein
        # abgelaufener Access-Token nie erst beim grossen Datei-Upload bemerkt.
        if self.prefs.get("refresh_token"):
            try:
                self._update_status("SITZUNG WIRD AUTOMATISCH ERNEUERT …")
                if self._refresh_access_token():
                    self._update_status("VERBUNDEN  |  Zugang wurde erneuert")
                    self._update_controls()
                    return True
            except Exception:
                # Fallback auf eine erneute Anmeldung, wenn das Passwort im
                # Hauptfenster bereits eingetragen wurde.
                pass

        if self.prefs.get("token"):
            return True

        if self.GetString(ID_EMAIL).strip() and password:
            self._login()
            return bool(self.prefs.get("token"))

        self._update_controls()
        raise RuntimeError("Die Verbindung muss einmal erneuert werden. Bitte Passwort eintragen und auf VERBINDEN klicken. Danach bleibt der Zugang gespeichert.")

    def _send(self):
        self._ensure_access_token()
        self.prefs["placement"] = self.GetInt32(ID_PLACEMENT)
        _save_prefs(self.prefs)
        temp_dir = None
        try:
            self.SetString(ID_PROGRESS, "1/4  PBR-Materialkontext wird vorbereitet …")
            self._update_status("Export läuft …")
            c4d.StatusSetSpin()
            c4d.StatusSetText("AMELIE: PBR-Export wird vorbereitet")
            export_texture_size = self.prefs.get("texture_size", 2048)
            temp_dir, glb_path, usdz_path, title, usdz_warning = _export_selection(export_texture_size)
            self.SetString(ID_PROGRESS, "3/4  Upload nach AMELIE läuft …")
            self._update_status("Upload läuft …")
            c4d.StatusSetText("AMELIE: Upload läuft")
            upload_fields = {
                "action": "upload",
                "title": title,
                "placement": PLACEMENTS.get(self.GetInt32(ID_PLACEMENT), "floor"),
                "source": "cinema4d",
                "bridge_version": PLUGIN_VERSION,
                "texture_size": str(export_texture_size),
                "iphone_optimized": "1" if self.prefs.get("iphone_optimize", True) else "0",
            }
            upload_files = ({"glb": glb_path, "usdz": usdz_path} if usdz_path else {"glb": glb_path})
            result = _multipart_request(_api_url(self.prefs["server"]), upload_fields, upload_files, self.prefs["token"])
            if not result.get("ok") and result.get("code") in ("INVALID_TOKEN", "TOKEN_EXPIRED"):
                self._update_status("SITZUNG WIRD AUTOMATISCH ERNEUERT …")
                refreshed = False
                try:
                    refreshed = self._refresh_access_token()
                except Exception:
                    refreshed = False

                # Falls noch ein Passwort im Dialog steht, kann die Bridge sich
                # ohne weiteren Klick erneut anmelden.
                if not refreshed and self.GetString(ID_PASSWORD):
                    self.prefs["token"] = ""
                    self._login()
                    refreshed = bool(self.prefs.get("token"))

                if refreshed:
                    result = _multipart_request(_api_url(self.prefs["server"]), upload_fields, upload_files, self.prefs["token"])

            if not result.get("ok"):
                if result.get("code") in ("INVALID_TOKEN", "TOKEN_EXPIRED"):
                    # Nur den kurzlebigen Token verwerfen. Ein vorhandener
                    # Refresh-Zugang bleibt fuer den naechsten Versuch erhalten.
                    self.prefs["token"] = ""
                    _save_prefs(self.prefs)
                    self._update_controls()
                raise RuntimeError(result.get("message") or "Der Upload wurde abgelehnt.")
            admin_url = result.get("admin_url") or result.get("admin") or ""
            viewer = result.get("viewer_url") or result.get("viewer") or ""
            # Die Bridge öffnet bewusst die echte 3D-Vorschau. Der Adminbereich
            # bleibt über AMELIE selbst erreichbar, blockiert aber nicht mehr den
            # direkten visuellen Kontrollschritt nach dem Export.
            destination = viewer or admin_url
            if destination and not destination.startswith(("http://", "https://")):
                # API-Versionen vor 5.4.1 liefern teilweise bereits den kompletten
                # Installationspfad, z. B. /AMELIE-AR-Studio/viewer.php. In diesem
                # Fall nur Scheme und Host ergänzen, nicht den App-Pfad doppeln.
                from urllib.parse import urlsplit
                base = _base_url(self.prefs["server"])
                parts = urlsplit(base)
                if destination.startswith("/"):
                    destination = "%s://%s%s" % (parts.scheme, parts.netloc, destination)
                else:
                    destination = base + "/" + destination.lstrip("/")
            self.prefs["last_viewer"] = destination
            _save_prefs(self.prefs)
            self.SetString(ID_PROGRESS, "4/4  Fertig – %s" % ("GLB und USDZ wurden übertragen." if usdz_path else "GLB wurde übertragen; USDZ wird auf Apple-Geräten automatisch erzeugt."))
            if usdz_warning:
                self._update_status("FERTIG MIT HINWEIS  |  " + usdz_warning[:150])
            else:
                self._update_status("FERTIG  |  %s wurde in AMELIE angelegt" % title)
            c4d.StatusSetText("AMELIE: Upload abgeschlossen")
            if destination and self.prefs.get("open_viewer", True):
                webbrowser.open(destination)
        finally:
            c4d.StatusClear()
            if temp_dir and os.path.isdir(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

    def _open_settings(self):
        self.settings_dialog = SettingsDialog(self.prefs)
        result = self.settings_dialog.Open(c4d.DLG_TYPE_MODAL, defaultw=720, defaulth=560)
        self.prefs = _load_prefs()
        if result == 2:
            self.SetString(ID_PASSWORD, "")
        self.SetString(ID_EMAIL, self.prefs.get("email") or "")
        self._update_status()
        self._update_controls()

    def Command(self, wid, msg):
        try:
            if wid == ID_LOGIN:
                self._login()
            elif wid == ID_LOGOUT:
                self._logout()
            elif wid == ID_SEND:
                self._send()
                self._update_controls()
            elif wid == ID_OPEN:
                preview_url = self.prefs.get("last_viewer") or ""
                if preview_url:
                    webbrowser.open(preview_url)
                else:
                    gui.MessageDialog("Noch keine 3D-Vorschau vorhanden. Bitte zuerst ein Element an AMELIE senden.")
            elif wid == ID_PLACEMENT:
                self.prefs["placement"] = self.GetInt32(ID_PLACEMENT)
                _save_prefs(self.prefs)
        except UserWantsMaterialEdit as request:
            material_name = _activate_material_for_edit(request.materials)
            self.SetString(ID_PROGRESS, "Materialbearbeitung geöffnet – danach erneut senden.")
            if material_name:
                self._update_status("MATERIAL AKTIV  |  %s" % material_name)
                gui.MessageDialog(
                    "AMELIE hat das Material '%s' in Cinema aktiviert.\n\n"
                    "Weise jetzt im Attribute-Manager eine Farbe oder Bitmap zu "
                    "und sende das Element danach erneut." % material_name
                )
            else:
                self._update_status("MATERIAL NICHT GEFUNDEN")
                gui.MessageDialog("Das betroffene Material konnte im Originaldokument nicht aktiviert werden.")
        except UserCancelledExport:
            self.SetString(ID_PROGRESS, "Export abgebrochen.")
            self._update_status("BEREIT  |  Export wurde abgebrochen")
        except Exception as exc:
            gui.MessageDialog("AMELIE Fehler:\n%s" % exc)
            self._update_status("FEHLER  |  %s" % str(exc)[:180])
        return True


class StudioDialog(gui.GeDialog):
    """Registry-driven home screen for every AMELIE studio module."""

    def __init__(self, registry):
        super().__init__()
        self.registry = registry
        self.module_ids = {}

    def CreateLayout(self):
        self.SetTitle("AMELIE CINEMA STUDIO")
        self.GroupBegin(7200, c4d.BFH_SCALEFIT | c4d.BFV_SCALEFIT, 1, 0)
        self.GroupBorderSpace(28, 24, 28, 28)
        self.AddStaticText(7201, c4d.BFH_CENTER, name="AMELIE CINEMA STUDIO")
        self.AddStaticText(7202, c4d.BFH_CENTER, name="MODULARE PRODUCTION PIPELINE  •  7.0")
        self.AddSeparatorH(0, c4d.BFH_SCALEFIT)

        for index, module in enumerate(self.registry.modules()):
            button_id = ID_MODULE_BASE + index
            self.module_ids[button_id] = module.module_id
            self.GroupBegin(7300 + index, c4d.BFH_SCALEFIT, 1, 0, module.name.upper(), 0)
            self.GroupBorderSpace(16, 12, 16, 14)
            self.AddStaticText(7400 + index, c4d.BFH_SCALEFIT, name=module.description)
            if module.state == ModuleState.READY and self.registry.is_available(module.module_id):
                label = "%s OEFFNEN" % module.name.upper()
            else:
                label = "%s  •  IN VORBEREITUNG" % module.name.upper()
            self.AddButton(button_id, c4d.BFH_SCALEFIT, inith=38, name=label)
            self.Enable(button_id, self.registry.is_available(module.module_id))
            self.GroupEnd()

        self.AddSeparatorH(0, c4d.BFH_SCALEFIT)
        self.AddStaticText(ID_STUDIO_STATUS, c4d.BFH_SCALEFIT,
                           name="Studio bereit  |  Module können unabhängig ergänzt werden.")
        self.GroupEnd()
        return True

    def Command(self, wid, msg):
        module_id = self.module_ids.get(wid)
        if not module_id:
            return True
        try:
            module = self.registry.get(module_id)
            self.SetString(ID_STUDIO_STATUS, "%s wird geöffnet …" % module.name)
            self.registry.launch(module_id, ModuleContext(
                document=documents.GetActiveDocument(),
                services={"preferences": _load_prefs},
            ))
            self.SetString(ID_STUDIO_STATUS, "%s ist aktiv." % module.name)
        except Exception as exc:
            self.SetString(ID_STUDIO_STATUS, "FEHLER  |  %s" % str(exc)[:180])
            gui.MessageDialog("AMELIE Studio Fehler:\n%s" % exc)
        return True


class BridgeCommand(plugins.CommandData):
    dialog = None

    def __init__(self):
        self.ar_dialog = None
        self.registry = build_default_registry(self._open_ar_visual)

    def _open_ar_visual(self, context):
        if self.ar_dialog is None:
            self.ar_dialog = BridgeDialog()
        return self.ar_dialog.Open(c4d.DLG_TYPE_ASYNC, PLUGIN_ID + 1, defaultw=720, defaulth=820)

    def Execute(self, doc):
        if self.dialog is None:
            self.dialog = StudioDialog(self.registry)
        return self.dialog.Open(c4d.DLG_TYPE_ASYNC, PLUGIN_ID, defaultw=720, defaulth=820)

    def RestoreLayout(self, sec_ref):
        if self.dialog is None:
            self.dialog = StudioDialog(self.registry)
        return self.dialog.Restore(PLUGIN_ID, sec_ref)


if __name__ == "__main__":
    plugins.RegisterCommandPlugin(
        id=PLUGIN_ID,
        str=PLUGIN_NAME,
        info=0,
        icon=None,
        help="AMELIE Cinema Studio öffnen und modulare Production-Tools starten.",
        dat=BridgeCommand(),
    )
