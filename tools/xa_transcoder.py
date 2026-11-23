"""Pure-Python PS1 CD-ROM XA ADPCM transcoder (37.8 kHz Stereo <-> 18.9 kHz Stereo).

Implements ECMA-130 / CD-ROM XA Level B/C 4-bit ADPCM sound-group decoding,
2:1 anti-aliased polyphase/FIR downsampling, and closed-loop 4-bit ADPCM encoding.
"""

from __future__ import annotations

import argparse
import math
import time

FORM2_PAYLOAD_SIZE = 2324
SOUND_GROUPS_PER_SECTOR = 18
SOUND_GROUP_SIZE = 128
SAMPLES_PER_UNIT = 28
SAMPLES_PER_CHANNEL_SECTOR = 18 * 4 * 28  # 2016 samples/ch per Stereo sector
SAMPLES_PER_MONO_SECTOR = 18 * 8 * 28  # 4032 samples per Mono sector

# CD-ROM XA ADPCM predictor filter coefficients (fixed point denominator 64)
K0 = (0, 60, 115, 98)
K1 = (0, 0, -52, -55)


def _design_halfband_lpf_15(cutoff_norm_nyquist: float = 0.45) -> tuple[int, ...]:
    """Return 15-tap symmetric fixed-point FIR taps summing to 32768.

    cutoff_norm_nyquist=0.45 corresponds to 0.45 * (fs_in / 2) = 0.225 * fs_in
    (~8,505 Hz for 37.8 kHz input, attenuating aliases above 9,450 Hz).
    """
    fc = cutoff_norm_nyquist * 0.5
    half = 7
    raw: list[float] = []
    for i in range(-half, half + 1):
        if i == 0:
            sinc = 2.0 * fc
        else:
            x = math.pi * i
            sinc = math.sin(2.0 * fc * x) / x
        hann = 0.5 * (1.0 + math.cos(math.pi * i / half))
        raw.append(sinc * hann)

    total = sum(raw)
    taps = [int(round(v / total * 32768.0)) for v in raw]
    # Adjust center tap so fixed-point DC gain is exact (32768)
    taps[half] += 32768 - sum(taps)
    return tuple(taps)


_LPF_TAPS = _design_halfband_lpf_15(0.45)


def _clamp16(v: int) -> int:
    if v > 32767:
        return 32767
    if v < -32768:
        return -32768
    return v


def decode_xa_sector_stereo(
    payload_2324: bytes, state: list[int]
) -> tuple[list[int], list[int]]:
    """Decode one 2324-byte 4-bit Stereo CD-XA payload into (left_2016, right_2016).

    `state` holds [l_prev1, l_prev2, r_prev1, r_prev2] and is updated in-place.
    Sound units 0, 2, 4, 6 belong to Left; 1, 3, 5, 7 belong to Right.
    """
    if len(payload_2324) != FORM2_PAYLOAD_SIZE:
        raise ValueError(f"Expected {FORM2_PAYLOAD_SIZE} bytes, got {len(payload_2324)}")

    l_p1, l_p2, r_p1, r_p2 = state
    left_out: list[int] = []
    right_out: list[int] = []
    k0 = K0
    k1 = K1
    mv = memoryview(payload_2324)

    for g in range(SOUND_GROUPS_PER_SECTOR):
        off = g * SOUND_GROUP_SIZE
        # Parameter bytes reside at +0..+3 (units 0..3) and +8..+11 (units 4..7)
        params = (
            mv[off + 0],
            mv[off + 1],
            mv[off + 2],
            mv[off + 3],
            mv[off + 8],
            mv[off + 9],
            mv[off + 10],
            mv[off + 11],
        )
        data_base = off + 16
        # Process stereo pairs (0,1), (2,3), (4,5), (6,7)
        for pair in range(4):
            u_l = pair * 2
            u_r = u_l + 1

            pl = params[u_l]
            sh_l = pl & 0x0F
            if sh_l > 12:
                sh_l = 9
            fl = (pl >> 4) & 0x03
            k0_l = k0[fl]
            k1_l = k1[fl]
            shift_l = 12 - sh_l

            pr = params[u_r]
            sh_r = pr & 0x0F
            if sh_r > 12:
                sh_r = 9
            fr = (pr >> 4) & 0x03
            k0_r = k0[fr]
            k1_r = k1[fr]
            shift_r = 12 - sh_r

            byte_col = data_base + pair
            for i in range(SAMPLES_PER_UNIT):
                b = mv[byte_col + i * 4]
                nl = b & 0x0F
                if nl >= 8:
                    nl -= 16
                sl = (nl << shift_l) + ((l_p1 * k0_l + l_p2 * k1_l + 32) >> 6)
                if sl > 32767:
                    sl = 32767
                elif sl < -32768:
                    sl = -32768
                l_p2 = l_p1
                l_p1 = sl
                left_out.append(sl)

                nr = (b >> 4) & 0x0F
                if nr >= 8:
                    nr -= 16
                sr = (nr << shift_r) + ((r_p1 * k0_r + r_p2 * k1_r + 32) >> 6)
                if sr > 32767:
                    sr = 32767
                elif sr < -32768:
                    sr = -32768
                r_p2 = r_p1
                r_p1 = sr
                right_out.append(sr)

    state[0] = l_p1
    state[1] = l_p2
    state[2] = r_p1
    state[3] = r_p2
    return left_out, right_out


def decode_xa_sector_mono(payload_2324: bytes, state: list[int]) -> list[int]:
    """Decode one 2324-byte 4-bit Mono CD-XA payload into 4032 PCM samples.

    `state` holds [prev1, prev2] and is updated in-place.
    All 8 sound units per group (u = 0..7) decode sequentially into the single channel.
    """
    if len(payload_2324) != FORM2_PAYLOAD_SIZE:
        raise ValueError(f"Expected {FORM2_PAYLOAD_SIZE} bytes, got {len(payload_2324)}")

    p1, p2 = state
    out: list[int] = []
    k0 = K0
    k1 = K1
    mv = memoryview(payload_2324)

    for g in range(SOUND_GROUPS_PER_SECTOR):
        off = g * SOUND_GROUP_SIZE
        params = (
            mv[off + 0],
            mv[off + 1],
            mv[off + 2],
            mv[off + 3],
            mv[off + 8],
            mv[off + 9],
            mv[off + 10],
            mv[off + 11],
        )
        data_base = off + 16
        for u in range(8):
            pm = params[u]
            sh = pm & 0x0F
            if sh > 12:
                sh = 9
            f = (pm >> 4) & 0x03
            k0_f = k0[f]
            k1_f = k1[f]
            shift = 12 - sh
            byte_col = data_base + (u >> 1)
            high_nib = u & 1
            for i in range(SAMPLES_PER_UNIT):
                b = mv[byte_col + i * 4]
                nib = (b >> 4) & 0x0F if high_nib else (b & 0x0F)
                if nib >= 8:
                    nib -= 16
                s = (nib << shift) + ((p1 * k0_f + p2 * k1_f + 32) >> 6)
                if s > 32767:
                    s = 32767
                elif s < -32768:
                    s = -32768
                p2 = p1
                p1 = s
                out.append(s)

    state[0] = p1
    state[1] = p2
    return out


def downsample_2x_pcm(samples: list[int]) -> list[int]:
    """Downsample 16-bit PCM by 2:1 using the 15-tap anti-aliasing FIR filter."""
    n = len(samples)
    if n < 2:
        return []
    out_len = n // 2
    t0, t1, t2, t3, t4, t5, t6, t7, t8, t9, t10, t11, t12, t13, t14 = _LPF_TAPS
    # Pad edges by repeating first/last 7 samples to avoid clamping checks in the hot loop
    padded = [samples[0]] * 7 + samples + [samples[-1]] * 8
    out = [0] * out_len
    for k in range(out_len):
        p = 2 * k  # aligns center of [p .. p+14] at padded[2*k + 7] == samples[2*k]
        acc = (
            t0 * padded[p]
            + t1 * padded[p + 1]
            + t2 * padded[p + 2]
            + t3 * padded[p + 3]
            + t4 * padded[p + 4]
            + t5 * padded[p + 5]
            + t6 * padded[p + 6]
            + t7 * padded[p + 7]
            + t8 * padded[p + 8]
            + t9 * padded[p + 9]
            + t10 * padded[p + 10]
            + t11 * padded[p + 11]
            + t12 * padded[p + 12]
            + t13 * padded[p + 13]
            + t14 * padded[p + 14]
            + 16384
        ) >> 15
        if acc > 32767:
            acc = 32767
        elif acc < -32768:
            acc = -32768
        out[k] = acc
    return out


def _encode_unit_closed_loop(
    samples: list[int], offset: int, prev1: int, prev2: int
) -> tuple[int, int, list[int], int, int]:
    """Encode 28 16-bit PCM samples into best (param_byte, nibbles[28], new_p1, new_p2)."""
    best_err = 1 << 62
    best_param = 0
    best_nibs: list[int] = []
    best_p1 = prev1
    best_p2 = prev2

    s_slice = samples[offset : offset + SAMPLES_PER_UNIT]
    k0 = K0
    k1 = K1

    for f in range(4):
        kf0 = k0[f]
        kf1 = k1[f]
        # Open-loop residual scan to choose tightest valid shift (0..12)
        p1 = prev1
        p2 = prev2
        max_abs = 0
        for s in s_slice:
            pred = (p1 * kf0 + p2 * kf1 + 32) >> 6
            d = s - pred
            if d < 0:
                d = -d
            if d > max_abs:
                max_abs = d
            p2 = p1
            p1 = s

        # Base shift from max_abs (for range=r, max representable pos is 7 << (12-r))
        base_r = 0
        while base_r < 12 and (7 << (11 - base_r)) >= max_abs:
            base_r += 1

        # Closed-loop quantization: evaluate base_r (and base_r-1 if >0 to avoid overload)
        candidates = (base_r,) if base_r == 0 else (base_r, base_r - 1)
        for r in candidates:
            sh = 12 - r
            step = 1 << sh
            half_step = step >> 1
            p1 = prev1
            p2 = prev2
            sse = 0
            nibs = [0] * SAMPLES_PER_UNIT
            for idx, target in enumerate(s_slice):
                pred = (p1 * kf0 + p2 * kf1 + 32) >> 6
                diff = target - pred
                if sh == 0:
                    q = diff
                else:
                    # Round to nearest signed integer multiple of step
                    q = (diff + half_step) >> sh if diff >= 0 else -((-diff + half_step) >> sh)
                if q > 7:
                    q = 7
                elif q < -8:
                    q = -8
                rec = pred + (q << sh)
                if rec > 32767:
                    rec = 32767
                elif rec < -32768:
                    rec = -32768
                err = target - rec
                sse += err * err
                if sse >= best_err:
                    break
                nibs[idx] = q & 0x0F
                p2 = p1
                p1 = rec
            else:
                if sse < best_err:
                    best_err = sse
                    best_param = (f << 4) | r
                    best_nibs = nibs
                    best_p1 = p1
                    best_p2 = p2

    return best_err, best_param, best_nibs, best_p1, best_p2


def encode_xa_sector_stereo(
    left_2016: list[int], right_2016: list[int], state: list[int]
) -> bytes:
    """Encode 2016 L/R 16-bit PCM samples into one 2324-byte 4-bit Stereo CD-XA payload."""
    if len(left_2016) != SAMPLES_PER_CHANNEL_SECTOR or len(right_2016) != SAMPLES_PER_CHANNEL_SECTOR:
        raise ValueError(
            f"Expected {SAMPLES_PER_CHANNEL_SECTOR} samples per channel, "
            f"got L={len(left_2016)} R={len(right_2016)}"
        )

    l_p1, l_p2, r_p1, r_p2 = state
    out = bytearray(FORM2_PAYLOAD_SIZE)  # last 20 bytes stay 0x00

    l_pos = 0
    r_pos = 0
    for g in range(SOUND_GROUPS_PER_SECTOR):
        off = g * SOUND_GROUP_SIZE
        params = [0] * 8
        unit_nibs: list[list[int]] = [[]] * 8
        for pair in range(4):
            u_l = pair * 2
            u_r = u_l + 1

            _, pl, nl, l_p1, l_p2 = _encode_unit_closed_loop(left_2016, l_pos, l_p1, l_p2)
            l_pos += SAMPLES_PER_UNIT
            params[u_l] = pl
            unit_nibs[u_l] = nl

            _, pr, nr, r_p1, r_p2 = _encode_unit_closed_loop(right_2016, r_pos, r_p1, r_p2)
            r_pos += SAMPLES_PER_UNIT
            params[u_r] = pr
            unit_nibs[u_r] = nr

        # 16-byte group header: u0..u3 repeated, then u4..u7 repeated
        out[off + 0 : off + 4] = bytes(params[0:4])
        out[off + 4 : off + 8] = bytes(params[0:4])
        out[off + 8 : off + 12] = bytes(params[4:8])
        out[off + 12 : off + 16] = bytes(params[4:8])

        data_base = off + 16
        for pair in range(4):
            nl = unit_nibs[pair * 2]
            nr = unit_nibs[pair * 2 + 1]
            col = data_base + pair
            for i in range(SAMPLES_PER_UNIT):
                out[col + i * 4] = nl[i] | (nr[i] << 4)

    state[0] = l_p1
    state[1] = l_p2
    state[2] = r_p1
    state[3] = r_p2
    return bytes(out)


def transcode_xa_stream_37k_to_18k(src_payloads: list[bytes]) -> list[bytes]:
    """Transcode N 37.8 kHz Stereo XA payloads into ceil(N / 2) 18.9 kHz Stereo payloads."""
    if not src_payloads:
        return []

    dec_state = [0, 0, 0, 0]
    all_left: list[int] = []
    all_right: list[int] = []
    for p in src_payloads:
        l_sec, r_sec = decode_xa_sector_stereo(p, dec_state)
        all_left.extend(l_sec)
        all_right.extend(r_sec)

    ds_left = downsample_2x_pcm(all_left)
    ds_right = downsample_2x_pcm(all_right)

    target_sectors = (len(src_payloads) + 1) // 2
    target_samples = target_sectors * SAMPLES_PER_CHANNEL_SECTOR
    if len(ds_left) < target_samples:
        pad = target_samples - len(ds_left)
        ds_left.extend([0] * pad)
        ds_right.extend([0] * pad)
    else:
        ds_left = ds_left[:target_samples]
        ds_right = ds_right[:target_samples]

    enc_state = [0, 0, 0, 0]
    out_payloads: list[bytes] = []
    for s in range(target_sectors):
        st = s * SAMPLES_PER_CHANNEL_SECTOR
        ed = st + SAMPLES_PER_CHANNEL_SECTOR
        out_payloads.append(encode_xa_sector_stereo(ds_left[st:ed], ds_right[st:ed], enc_state))
    return out_payloads


def encode_xa_sector_mono(mono_4032: list[int], state: list[int]) -> bytes:
    """Encode 4032 Mono 16-bit PCM samples into one 2324-byte 4-bit Mono CD-XA payload."""
    if len(mono_4032) != SAMPLES_PER_MONO_SECTOR:
        raise ValueError(
            f"Expected {SAMPLES_PER_MONO_SECTOR} Mono samples, got {len(mono_4032)}"
        )

    p1, p2 = state
    out = bytearray(FORM2_PAYLOAD_SIZE)
    pos = 0
    for g in range(SOUND_GROUPS_PER_SECTOR):
        off = g * SOUND_GROUP_SIZE
        params = [0] * 8
        unit_nibs: list[list[int]] = [[]] * 8
        for u in range(8):
            _, pm, nibs, p1, p2 = _encode_unit_closed_loop(mono_4032, pos, p1, p2)
            pos += SAMPLES_PER_UNIT
            params[u] = pm
            unit_nibs[u] = nibs

        out[off + 0 : off + 4] = bytes(params[0:4])
        out[off + 4 : off + 8] = bytes(params[0:4])
        out[off + 8 : off + 12] = bytes(params[4:8])
        out[off + 12 : off + 16] = bytes(params[4:8])

        data_base = off + 16
        for pair in range(4):
            ne = unit_nibs[pair * 2]
            no = unit_nibs[pair * 2 + 1]
            col = data_base + pair
            for i in range(SAMPLES_PER_UNIT):
                out[col + i * 4] = ne[i] | (no[i] << 4)

    state[0] = p1
    state[1] = p2
    return bytes(out)


def transcode_xa_stream_37k_stereo_to_18k_mono(src_payloads: list[bytes]) -> list[bytes]:
    """Transcode N 37.8 kHz Stereo XA payloads into ceil(N / 4) 18.9 kHz Mono payloads."""
    if not src_payloads:
        return []

    dec_state = [0, 0, 0, 0]
    mono_37k: list[int] = []
    for p in src_payloads:
        l_sec, r_sec = decode_xa_sector_stereo(p, dec_state)
        mono_37k.extend((l + r) >> 1 for l, r in zip(l_sec, r_sec))

    ds_mono = downsample_2x_pcm(mono_37k)
    target_sectors = (len(src_payloads) + 3) // 4
    target_samples = target_sectors * SAMPLES_PER_MONO_SECTOR
    if len(ds_mono) < target_samples:
        ds_mono.extend([0] * (target_samples - len(ds_mono)))
    else:
        ds_mono = ds_mono[:target_samples]

    enc_state = [0, 0]
    out_payloads: list[bytes] = []
    for s in range(target_sectors):
        st = s * SAMPLES_PER_MONO_SECTOR
        ed = st + SAMPLES_PER_MONO_SECTOR
        out_payloads.append(encode_xa_sector_mono(ds_mono[st:ed], enc_state))
    return out_payloads


def _compute_snr_db(ref: list[int], test: list[int]) -> float:
    n = min(len(ref), len(test))
    sig = 0
    err = 0
    for i in range(n):
        rv = ref[i]
        dv = rv - test[i]
        sig += rv * rv
        err += dv * dv
    if sig == 0:
        return 0.0
    if err == 0:
        return 99.9
    return 10.0 * math.log10(sig / err)


def _run_self_test(bin_path: str) -> int:
    from psx_edc_ecc import compute_form2_edc
    from psx_iso import PsxBinImage

    with PsxBinImage(bin_path) as img:
        mch = {e.name: e for e in img.list_files()}["MCHDATA.PAK"]
        print(f"Inspecting {bin_path}: MCHDATA LBA={mch.lba}, sectors={mch.sector_count}")

        # 1. Verify Form 2 EDC on original non-overwritten sectors (lanes 1..3 in 09_)
        edc_ok = 0
        edc_chk = 0
        for rel in range(2000, 2020):
            raw = img.read_raw_sector(mch.lba + rel)
            if raw[17] in (1, 2, 3):
                edc_chk += 1
                if compute_form2_edc(raw[16:2348]) == raw[2348:2352]:
                    edc_ok += 1
        print(f"Form 2 EDC check on untouched 6thMIX sectors: {edc_ok}/{edc_chk} exact matches")
        if edc_ok != edc_chk:
            raise AssertionError("Form 2 EDC mismatch on original sectors!")

        # 2. Extract full MCH[0] stream (1677 sectors at rel = 0, 4, 8, ...)
        src_count = 1677
        src_payloads = [
            img.read_form2_sector(mch.lba + i * 4) for i in range(src_count)
        ]

    t0 = time.perf_counter()
    dst_payloads = transcode_xa_stream_37k_to_18k(src_payloads)
    elapsed = time.perf_counter() - t0
    expected_out = (src_count + 1) // 2
    assert len(dst_payloads) == expected_out, f"{len(dst_payloads)} != {expected_out}"

    # Reference downsampled PCM
    st_ref = [0, 0, 0, 0]
    ref_l_37k: list[int] = []
    ref_r_37k: list[int] = []
    for p in src_payloads:
        l_s, r_s = decode_xa_sector_stereo(p, st_ref)
        ref_l_37k.extend(l_s)
        ref_r_37k.extend(r_s)
    ref_l = downsample_2x_pcm(ref_l_37k)
    ref_r = downsample_2x_pcm(ref_r_37k)

    # Round-trip decoded 18.9 kHz PCM
    st_dec = [0, 0, 0, 0]
    dec_l: list[int] = []
    dec_r: list[int] = []
    for p in dst_payloads:
        l_s, r_s = decode_xa_sector_stereo(p, st_dec)
        dec_l.extend(l_s)
        dec_r.extend(r_s)

    snr_l = _compute_snr_db(ref_l, dec_l)
    snr_r = _compute_snr_db(ref_r, dec_r)
    peak_in = max(max((abs(v) for v in ref_l), default=0), max((abs(v) for v in ref_r), default=0))
    peak_out = max(max((abs(v) for v in dec_l), default=0), max((abs(v) for v in dec_r), default=0))
    print(
        f"Transcoded Stereo {src_count} -> {len(dst_payloads)} sectors in {elapsed:.2f}s "
        f"| peak in={peak_in} out={peak_out} | SNR L={snr_l:.2f} dB, R={snr_r:.2f} dB"
    )
    if min(snr_l, snr_r) < 25.0:
        raise AssertionError(f"Stereo ADPCM SNR too low: L={snr_l:.2f}, R={snr_r:.2f}")

    # 3. Verify 18.9 kHz Mono transcode (1677 -> 420 sectors)
    t1 = time.perf_counter()
    mono_payloads = transcode_xa_stream_37k_stereo_to_18k_mono(src_payloads)
    elapsed_m = time.perf_counter() - t1
    expected_mono = (src_count + 3) // 4
    assert len(mono_payloads) == expected_mono, f"{len(mono_payloads)} != {expected_mono}"

    ref_mono_37k = [(l + r) >> 1 for l, r in zip(ref_l_37k, ref_r_37k)]
    ref_mono = downsample_2x_pcm(ref_mono_37k)
    st_mono_dec = [0, 0]
    dec_mono: list[int] = []
    for p in mono_payloads:
        dec_mono.extend(decode_xa_sector_mono(p, st_mono_dec))
    snr_m = _compute_snr_db(ref_mono, dec_mono)
    print(
        f"Transcoded Mono   {src_count} -> {len(mono_payloads)} sectors in {elapsed_m:.2f}s "
        f"| SNR Mono={snr_m:.2f} dB"
    )
    if snr_m < 25.0:
        raise AssertionError(f"Mono ADPCM SNR too low: {snr_m:.2f}")

    print("XA transcoder self-test PASSED!")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="CD-ROM XA 37.8kHz -> 18.9kHz Stereo transcoder.")
    parser.add_argument("--self-test", metavar="BIN_PATH", help="Run round-trip SNR & EDC self-test")
    args = parser.parse_args()
    if args.self_test:
        return _run_self_test(args.self_test)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
