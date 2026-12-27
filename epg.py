import json
import os
import sys
import time
from datetime import datetime, timezone
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from xml.dom import minidom

CHANNELS_DIR = "channels"
DAYS_AHEAD = 5
SECONDS_PER_DAY = 86400
BATCH_SIZE = 25
REQUEST_TIMEOUT = 15

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

SCHEDULE_FIELDS = (
    "Pid,Title,Description,ChannelName,ChannelNumber,CallLetter,Start,End,"
    "EpgNetworkDvr,LiveChannelPid,LiveProgramPid,EpgSerieId,SeriesPid,SeriesId,"
    "SeasonPid,SeasonNumber,images.videoFrame,images.banner,LiveToVod,"
    "AgeRatingPid,forbiddenTechnology,IsSoDisabled"
)

COUNTRIES = {
    "PE": {
        "name": "Perú",
        "url": "https://contentapi-pe.cdn.telefonica.com/28/default/es-PE/schedules",
        "channelmaps": "142|null",
        "filter_availability": "false",
    },
    "AR": {
        "name": "Argentina",
        "url": "https://contentapi-ar.cdn.telefonica.com/29/default/es-AR/schedules",
        "channelmaps": None,
        "filter_availability": "false",
    },
    "CO": {
        "name": "Colombia",
        "url": "https://contentapi-co.cdn.telefonica.com/33/default/es-CO/schedules",
        "channelmaps": "166|null",
        "filter_availability": "false",
    },
    "CL": {
        "name": "Chile",
        "url": "https://contentapi-cl.cdn.telefonica.com/26/default/es-CL/schedules",
        "channelmaps": None,
        "filter_availability": "true",
    },
}


def load_channels(country_code):
    json_path = os.path.join(CHANNELS_DIR, f"{country_code}.json")
    if not os.path.exists(json_path):
        print(f"[{country_code}] Archivo no encontrado: {json_path}")
        return [], {}

    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print(f"[{country_code}] Error leyendo {json_path}: {exc}")
        return [], {}

    pids = []
    meta = {}
    for ch in data.get("userChannels", []):
        pid = ch.get("pid")
        if not pid:
            continue
        pids.append(pid)
        img = ch.get("image") or {}
        meta[pid] = {
            "name": ch.get("callLetter") or pid,
            "icon": img.get("url") if isinstance(img, dict) else None,
        }
    return pids, meta


def chunk_list(items, size):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def format_xmltv_time(timestamp):
    try:
        dt = datetime.fromtimestamp(timestamp, tz=timezone.utc)
        return dt.strftime("%Y%m%d%H%M%S +0000")
    except Exception:
        return ""


def optimize_image_url(url, width=1280, height=720):
    if not url or "spotlight.cdn.telefonica.com" in url:
        return url
    encoded = urllib.parse.quote(url, safe="")
    return (
        f"https://spotlight.cdn.telefonica.com/customer/v1/source"
        f"?image={encoded}&width={width}&height={height}&resize=CROP&format=WEBP"
    )


def optimize_logo_url(url, height=250):
    if not url or "spotlight.cdn.telefonica.com" in url:
        return url
    encoded = urllib.parse.quote(url, safe="")
    return (
        f"https://spotlight.cdn.telefonica.com/customer/v1/source"
        f"?image={encoded}&height={height}&resize=RATIO&format=WEBP"
    )


def fetch_schedules(country_code, config, pids_batch, start_ts, end_ts):
    params = {
        "ca_deviceTypes": "null|401",
        "fields": SCHEDULE_FIELDS,
        "includeRelations": "Genre",
        "orderBy": "START_TIME:a",
        "filteravailability": config["filter_availability"],
        "includeAttributes": "ca_cpvrDisable,ca_descriptors,ca_blackout_target,ca_blackout_areas",
        "starttime": start_ts,
        "endtime": end_ts,
        "livechannelpids": ",".join(pids_batch),
        "offset": 0,
        "limit": 1000,
    }
    if config.get("channelmaps"):
        params["ca_channelmaps"] = config["channelmaps"]

    url = f"{config['url']}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as response:
            if response.status == 200:
                return json.loads(response.read().decode("utf-8"))
            print(f"\n[{country_code}] HTTP inesperado: {response.status}")
    except urllib.error.HTTPError as exc:
        print(f"\n[{country_code}] HTTPError {exc.code}: {exc.reason}")
    except Exception as exc:
        print(f"\n[{country_code}] Error de red: {exc}")
    return None


def generate_country_epg(country_code, config, now_ts):
    pids, channel_meta = load_channels(country_code)
    if not pids:
        print(f"[{country_code}] Sin canales para procesar.")
        return False

    root = ET.Element(
        "tv",
        {
            "generator-info-name": "mtv-epg",
            "generator-info-url": "https://github.com/deyvvi/mtv-epg",
        },
    )

    added_channels = set()
    added_programs = set()
    batches = list(chunk_list(pids, BATCH_SIZE))
    total_steps = len(batches) * DAYS_AHEAD
    current_step = 0

    print(f"[{country_code}] {config['name']}: {len(pids)} canales, {len(batches)} lotes")

    for batch in batches:
        for day_idx in range(DAYS_AHEAD):
            start_ts = now_ts + (day_idx * SECONDS_PER_DAY)
            end_ts = start_ts + SECONDS_PER_DAY

            api_data = fetch_schedules(country_code, config, batch, start_ts, end_ts)
            if api_data and "Content" in api_data:
                for item in api_data["Content"]:
                    channel_id = item.get("LiveChannelPid")
                    program_pid = item.get("Pid")
                    if not channel_id or not program_pid:
                        continue
                    if program_pid in added_programs:
                        continue

                    if channel_id not in added_channels:
                        ch_elem = ET.SubElement(root, "channel", id=channel_id)
                        fallback = channel_meta.get(channel_id, {})
                        display_name = (
                            item.get("ChannelName")
                            or item.get("CallLetter")
                            or fallback.get("name")
                            or channel_id
                        )
                        name_elem = ET.SubElement(ch_elem, "display-name", lang="es")
                        name_elem.text = display_name
                        if fallback.get("icon"):
                            ET.SubElement(ch_elem, "icon", src=optimize_logo_url(fallback["icon"]))
                        added_channels.add(channel_id)

                    start_fmt = format_xmltv_time(item.get("Start"))
                    end_fmt = format_xmltv_time(item.get("End"))
                    if not start_fmt or not end_fmt:
                        continue

                    prog_elem = ET.SubElement(
                        root,
                        "programme",
                        {
                            "start": start_fmt,
                            "stop": end_fmt,
                            "channel": channel_id,
                        },
                    )
                    title_elem = ET.SubElement(prog_elem, "title", lang="es")
                    title_elem.text = item.get("Title") or "Sin título"

                    desc_text = item.get("Description")
                    if desc_text:
                        desc_elem = ET.SubElement(prog_elem, "desc", lang="es")
                        desc_elem.text = desc_text

                    images = item.get("Images") or {}
                    video_frame = images.get("VideoFrame") or []
                    if video_frame and isinstance(video_frame, list):
                        img_url = video_frame[0].get("Url")
                        if img_url:
                            ET.SubElement(prog_elem, "icon", src=optimize_image_url(img_url))

                    added_programs.add(program_pid)

            current_step += 1
            pct = (current_step / total_steps) * 100
            print(f"\r[{country_code}] Progreso: {pct:.1f}%", end="", flush=True)

    print()

    if not added_programs:
        print(f"[{country_code}] No se obtuvieron programas; se omite sobrescritura.")
        return False

    xml_str = ET.tostring(root, encoding="utf-8")
    parsed_xml = minidom.parseString(xml_str)
    pretty_bytes = parsed_xml.toprettyxml(indent="  ", encoding="utf-8")

    output_file = f"{country_code}.xml"
    with open(output_file, "wb") as f:
        f.write(pretty_bytes)

    print(
        f"[{country_code}] Guardado {output_file} "
        f"({len(added_channels)} canales, {len(added_programs)} programas)"
    )
    return True


def main():
    requested = [arg.upper() for arg in sys.argv[1:]]
    targets = requested if requested else list(COUNTRIES.keys())
    now_ts = int(time.time())

    for code in targets:
        config = COUNTRIES.get(code)
        if not config:
            print(f"País no soportado: {code}. Disponibles: {', '.join(COUNTRIES.keys())}")
            continue
        generate_country_epg(code, config, now_ts)


if __name__ == "__main__":
    main()
