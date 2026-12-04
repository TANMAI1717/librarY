        received = bytearray()
        deadline = time.monotonic() + max(15.0, size / 2500.0)

        while len(received) < size:
            chunk = self.connection.read(
                min(4096, size - len(received))
            )

            if chunk:
                received.extend(chunk)
            elif time.monotonic() > deadline:
                raise TimeoutError(
                    f"Timed out receiving {filename}: "
                    f"{len(received)}/{size} bytes."
                )

        return bytes(received)


def validate_daily_csv(data: bytes, filename: str) -> None:
    """Validate downloaded CSV data while accepting old identity headers."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"{filename} is not valid UTF-8 CSV data."
        ) from exc

    try:
        reader = csv.DictReader(text.splitlines())

        if not reader.fieldnames:
            raise ValueError("CSV is empty or has no header row.")

        header_map = _csv_header_map(reader.fieldnames)
        missing = [
            field for field in CSV_FIELDS
            if field not in header_map
        ]

        if missing:
            raise ValueError(
                f"{filename} is missing required CSV column(s): "
                f"{', '.join(missing)}"
            )

        for line_number, row in enumerate(reader, start=2):
            identity = (
                row.get(header_map["roll no/usn no"]) or ""
            ).strip()

            if not identity:
                raise ValueError(
                    f"{filename}: roll no/USN is empty "
                    f"on CSV line {line_number}."
                )

    except csv.Error as exc:
        raise ValueError(
            f"{filename} contains malformed CSV data: {exc}"
        ) from exc


def sync_remote_csvs(
    protocol: DeviceProtocol,
) -> tuple[int, int, int]:
    """
    Download missing historic CSVs and refresh the latest three files.

    Returns:
        (downloaded_count, refreshed_count, unchanged_count)
    """
    remote_files = protocol.list_files()

    if not remote_files:
        raise ValueError(
            "The ESP32 did not report any daily CSV files."
        )

    sorted_remote = sorted(
        remote_files,
        key=lambda item: parse_daily_filename(item[0]) or date.min,
    )

    newest_three = {
        name for name, _ in sorted_remote[-3:]
    }

    downloaded = 0
    unchanged = 0
    refreshed = 0

    for filename, size in sorted_remote:
        destination = RAW_DIR / filename

        must_check = (
            not destination.exists()
            or filename in newest_three
        )

        if not must_check:
            unchanged += 1
            continue

        data = protocol.download_file(filename, size)
        validate_daily_csv(data, filename)

        if (
            destination.exists()
            and destination.read_bytes() == data
        ):
            unchanged += 1
            continue

        was_existing = destination.exists()
        temporary = destination.with_suffix(".part")
        temporary.write_bytes(data)
        temporary.replace(destination)

        if was_existing:
            refreshed += 1
        else:
            downloaded += 1

    return downloaded, refreshed, unchanged
