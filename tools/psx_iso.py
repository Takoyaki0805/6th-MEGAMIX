"""Clean-room PS1 Mode 2 (2352-byte/sector) ISO9660 & CD-ROM XA reader."""

from __future__ import annotations

import os
import struct
from collections import Counter
from dataclasses import dataclass
from typing import BinaryIO, Optional

RAW_SECTOR_SIZE = 2352
SYNC_BYTES = b"\x00\xff\xff\xff\xff\xff\xff\xff\xff\xff\xff\x00"
SUBHEADER_OFFSET = 16
DATA_OFFSET = 24
FORM1_DATA_SIZE = 2048
FORM2_DATA_SIZE = 2324

SUBMODE_EOR = 0x01
SUBMODE_VIDEO = 0x02
SUBMODE_AUDIO = 0x04
SUBMODE_DATA = 0x08
SUBMODE_TRIGGER = 0x10
SUBMODE_FORM2 = 0x20
SUBMODE_REALTIME = 0x40
SUBMODE_EOF = 0x80


@dataclass(frozen=True)
class IsoFileEntry:
    path: str
    name: str
    lba: int
    size: int
    is_dir: bool
    flags: int
    xa_attr: Optional[int] = None
    xa_filenum: Optional[int] = None

    @property
    def sector_count(self) -> int:
        if self.is_dir:
            return (self.size + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
        return (self.size + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE


@dataclass
class SectorModeSummary:
    total_sectors: int
    non_mode2_sectors: int
    form1_sectors: int
    form2_sectors: int
    video_sectors: int
    audio_sectors: int
    data_sectors: int
    empty_submode_sectors: int
    eof_sectors: int
    eor_sectors: int
    stream_combos: Counter  # (file_num, channel, submode & 0x2E, coding_info) -> count


class PsxBinImage:
    """Reader for raw 2352-byte/sector Mode 2 PS1 .bin disc images."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.file_size = os.path.getsize(path)
        if self.file_size % RAW_SECTOR_SIZE != 0:
            raise ValueError(
                f"{path}: size {self.file_size} is not a multiple of {RAW_SECTOR_SIZE}"
            )
        self.total_sectors = self.file_size // RAW_SECTOR_SIZE
        self._fp: Optional[BinaryIO] = None

    def __enter__(self) -> "PsxBinImage":
        self._fp = open(self.path, "rb")
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._fp is not None:
            self._fp.close()
            self._fp = None

    @property
    def fp(self) -> BinaryIO:
        if self._fp is None:
            raise RuntimeError("PsxBinImage must be opened via 'with PsxBinImage(...) as img:'")
        return self._fp

    def read_raw_sector(self, lba: int) -> bytes:
        if lba < 0 or lba >= self.total_sectors:
            raise IndexError(f"LBA {lba} out of range [0, {self.total_sectors})")
        self.fp.seek(lba * RAW_SECTOR_SIZE)
        return self.fp.read(RAW_SECTOR_SIZE)

    def read_subheader(self, lba: int) -> tuple[int, int, int, int]:
        raw = self.read_raw_sector(lba)
        return raw[16], raw[17], raw[18], raw[19]

    def read_form1_sector(self, lba: int) -> bytes:
        raw = self.read_raw_sector(lba)
        return raw[DATA_OFFSET : DATA_OFFSET + FORM1_DATA_SIZE]

    def read_form2_sector(self, lba: int) -> bytes:
        raw = self.read_raw_sector(lba)
        return raw[DATA_OFFSET : DATA_OFFSET + FORM2_DATA_SIZE]

    def read_pvd(self) -> bytes:
        pvd = self.read_form1_sector(16)
        if pvd[0:6] != b"\x01CD001":
            raise ValueError(f"{self.path}: invalid ISO9660 PVD at LBA 16: {pvd[0:8]!r}")
        return pvd

    def volume_id(self) -> str:
        pvd = self.read_pvd()
        return pvd[40:72].decode("ascii", errors="replace").strip()

    def list_files(self, include_dirs: bool = False) -> list[IsoFileEntry]:
        pvd = self.read_pvd()
        root_lba = struct.unpack_from("<I", pvd, 156 + 2)[0]
        root_size = struct.unpack_from("<I", pvd, 156 + 10)[0]
        entries = self._parse_directory(root_lba, root_size, prefix="")
        if include_dirs:
            return entries
        return [e for e in entries if not e.is_dir]

    def _parse_directory(self, lba: int, size: int, prefix: str) -> list[IsoFileEntry]:
        entries: list[IsoFileEntry] = []
        n_sectors = (size + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
        chunks = [self.read_form1_sector(lba + i) for i in range(n_sectors)]
        data = b"".join(chunks)

        pos = 0
        while pos < size:
            rec_len = data[pos]
            if rec_len == 0:
                pos = ((pos // FORM1_DATA_SIZE) + 1) * FORM1_DATA_SIZE
                continue

            ext_lba = struct.unpack_from("<I", data, pos + 2)[0]
            ext_size = struct.unpack_from("<I", data, pos + 10)[0]
            flags = data[pos + 25]
            name_len = data[pos + 32]
            name_raw = data[pos + 33 : pos + 33 + name_len]

            xa_attr: Optional[int] = None
            xa_filenum: Optional[int] = None
            su_off = pos + 33 + name_len + (1 if (33 + name_len) % 2 else 0)
            if su_off + 14 <= pos + rec_len and data[su_off + 6 : su_off + 8] == b"XA":
                xa_attr = struct.unpack_from(">H", data, su_off + 4)[0]
                xa_filenum = data[su_off + 8]

            if name_raw not in (b"\x00", b"\x01"):
                name = name_raw.decode("ascii", errors="replace").split(";")[0]
                full_path = f"{prefix}/{name}" if prefix else name
                is_dir = bool(flags & 0x02)
                entries.append(
                    IsoFileEntry(
                        path=full_path,
                        name=name,
                        lba=ext_lba,
                        size=ext_size,
                        is_dir=is_dir,
                        flags=flags,
                        xa_attr=xa_attr,
                        xa_filenum=xa_filenum,
                    )
                )
                if is_dir:
                    entries.extend(self._parse_directory(ext_lba, ext_size, full_path))

            pos += rec_len

        return entries

    def read_file_form1(self, entry: IsoFileEntry) -> bytes:
        """Read a Form 1 file using its ISO9660 byte size."""
        n_sectors = (entry.size + FORM1_DATA_SIZE - 1) // FORM1_DATA_SIZE
        out = bytearray()
        self.fp.seek(entry.lba * RAW_SECTOR_SIZE)
        chunk_sectors = 2048
        remaining = n_sectors
        while remaining > 0:
            take = min(remaining, chunk_sectors)
            buf = self.fp.read(take * RAW_SECTOR_SIZE)
            if len(buf) != take * RAW_SECTOR_SIZE:
                raise EOFError(f"Unexpected EOF reading {entry.path}")
            for i in range(take):
                base = i * RAW_SECTOR_SIZE + DATA_OFFSET
                out.extend(buf[base : base + FORM1_DATA_SIZE])
            remaining -= take
        return bytes(out[: entry.size])

    def inspect_sector_modes(self, start_lba: int, count: int) -> SectorModeSummary:
        """Fast scan of Mode 2 subheaders across `count` sectors starting at `start_lba`."""
        if start_lba < 0 or start_lba + count > self.total_sectors:
            raise IndexError(
                f"Range [{start_lba}, {start_lba + count}) out of range [0, {self.total_sectors})"
            )

        non_mode2 = 0
        form1 = 0
        form2 = 0
        video = 0
        audio = 0
        data_cnt = 0
        empty_submode = 0
        eof_cnt = 0
        eor_cnt = 0
        combos: Counter = Counter()

        self.fp.seek(start_lba * RAW_SECTOR_SIZE)
        chunk_sectors = 4096
        remaining = count
        while remaining > 0:
            take = min(remaining, chunk_sectors)
            buf = self.fp.read(take * RAW_SECTOR_SIZE)
            if len(buf) != take * RAW_SECTOR_SIZE:
                raise EOFError("Unexpected EOF while scanning sectors")
            mv = memoryview(buf)
            for off in range(0, take * RAW_SECTOR_SIZE, RAW_SECTOR_SIZE):
                mode = mv[off + 15]
                if mode != 2:
                    non_mode2 += 1
                    continue
                fnum = mv[off + 16]
                chan = mv[off + 17]
                submode = mv[off + 18]
                coding = mv[off + 19]

                if submode & SUBMODE_FORM2:
                    form2 += 1
                else:
                    form1 += 1
                if submode & SUBMODE_VIDEO:
                    video += 1
                if submode & SUBMODE_AUDIO:
                    audio += 1
                if submode & SUBMODE_DATA:
                    data_cnt += 1
                if (submode & (SUBMODE_VIDEO | SUBMODE_AUDIO | SUBMODE_DATA)) == 0:
                    empty_submode += 1
                if submode & SUBMODE_EOF:
                    eof_cnt += 1
                if submode & SUBMODE_EOR:
                    eor_cnt += 1

                # Group by (file_num, channel, type_bits, coding_info)
                type_bits = submode & (SUBMODE_FORM2 | SUBMODE_VIDEO | SUBMODE_AUDIO | SUBMODE_DATA)
                combos[(fnum, chan, type_bits, coding)] += 1

            remaining -= take

        return SectorModeSummary(
            total_sectors=count,
            non_mode2_sectors=non_mode2,
            form1_sectors=form1,
            form2_sectors=form2,
            video_sectors=video,
            audio_sectors=audio,
            data_sectors=data_cnt,
            empty_submode_sectors=empty_submode,
            eof_sectors=eof_cnt,
            eor_sectors=eor_cnt,
            stream_combos=combos,
        )


def decode_xa_coding(coding: int) -> str:
    """Decode CD-ROM XA coding_info byte for audio sectors."""
    channels = "Stereo" if (coding & 0x01) else "Mono"
    rate = "18.9kHz" if (coding & 0x04) else "37.8kHz"
    bits = "8-bit" if (coding & 0x10) else "4-bit"
    emphasis = "+Emphasis" if (coding & 0x40) else ""
    return f"{channels} {rate} {bits}{emphasis}"
