"""Generatore QR Code puro Python conforme a ISO/IEC 18004 (Byte mode, ECC livello M, versioni 1-10) (`features/checkin/ui/qr_encoder.py`).

Consente a `PaoloSoft_Client` di renderizzare QR Code nitidi e scansionabili da iPhone/Android per il
pairing 1-click dello smartphone senza richiedere dipendenze esterne (`qrcode`/`Pillow`).
"""
from __future__ import annotations

from typing import Sequence

from core.exceptions import CheckinValidationError

# Tabella parametri ISO/IEC 18004 livello ECC M per Versioni 1..10:
# (data_codewords, ec_per_block, num_blocks_g1, data_cw_g1, num_blocks_g2, data_cw_g2)
_VERSION_SPECS_M: dict[int, tuple[int, int, int, int, int, int]] = {
    1: (16, 10, 1, 16, 0, 0),
    2: (28, 16, 1, 28, 0, 0),
    3: (44, 26, 1, 44, 0, 0),
    4: (64, 18, 2, 32, 0, 0),
    5: (86, 24, 2, 43, 0, 0),
    6: (108, 16, 4, 27, 0, 0),
    7: (124, 18, 4, 31, 0, 0),
    8: (154, 22, 2, 38, 2, 39),
    9: (182, 22, 3, 36, 2, 37),
    10: (216, 26, 4, 43, 1, 44),
}

# Posizioni centri Alignment Pattern per Versioni 1..10 (ISO 18004 Annex E)
_ALIGNMENT_CENTERS: dict[int, tuple[int, ...]] = {
    1: (),
    2: (6, 18),
    3: (6, 22),
    4: (6, 26),
    5: (6, 30),
    6: (6, 34),
    7: (6, 22, 38),
    8: (6, 24, 42),
    9: (6, 26, 46),
    10: (6, 28, 50),
}

# Tabelle GF(256) con polinomio primitivo x^8 + x^4 + x^3 + x^2 + 1 (0x11D)
_GF_EXP: list[int] = [0] * 512
_GF_LOG: list[int] = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    """Moltiplica due elementi nel campo di Galois `GF(256)` (`_gf_mul`).

    Args:
        a (int): Primo fattore (0..255).
        b (int): Secondo fattore (0..255).

    Returns:
        int: Prodotto in `GF(256)`.
    """
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(degree: int) -> list[int]:
    """Costruisce il polinomio generatore di Reed-Solomon di grado `degree` su `GF(256)` (`_rs_generator_poly`).

    Args:
        degree (int): Numero di byte di correzione errore (ECC).

    Returns:
        list[int]: Coefficienti del polinomio generatore.
    """
    poly = [1]
    for i in range(degree):
        root = _GF_EXP[i]
        next_poly = [0] * (len(poly) + 1)
        for j, coef in enumerate(poly):
            next_poly[j] ^= coef
            next_poly[j + 1] ^= _gf_mul(coef, root)
        poly = next_poly
    return poly


def _rs_remainder(data: Sequence[int], ec_count: int) -> list[int]:
    """Calcola i byte di ridondanza Reed-Solomon per un blocco dati QR (`_rs_remainder`).

    Args:
        data (Sequence[int]): Sequenza di codeword dati del blocco.
        ec_count (int): Numero di codeword ECC richieste.

    Returns:
        list[int]: Lista di `ec_count` codeword di correzione errore.
    """
    gen = _rs_generator_poly(ec_count)
    rem = list(data) + [0] * ec_count
    for i in range(len(data)):
        factor = rem[i]
        if factor != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], factor)
    return rem[len(data) :]


def _select_version(byte_len: int) -> int:
    """Seleziona la versione QR minima (1..10) in grado di contenere `byte_len` byte in ECC M (`_select_version`).

    Args:
        byte_len (int): Lunghezza del payload UTF-8 in byte.

    Returns:
        int: Versione QR selezionata (1..10).

    Raises:
        CheckinValidationError: Se il payload supera la capienza massima della Versione 10 (213 byte).
    """
    for ver in range(1, 11):
        data_cw = _VERSION_SPECS_M[ver][0]
        count_bits = 8 if ver <= 9 else 16
        # 4 bit mode + count_bits + 8*byte_len <= 8*data_cw
        max_bytes = (data_cw * 8 - 4 - count_bits) // 8
        if byte_len <= max_bytes:
            return ver
    raise CheckinValidationError(
        f"Testo troppo lungo per la codifica QR (lunghezza {byte_len} byte, massimo 213 byte)."
    )


def _encode_data_codewords(payload: bytes, version: int) -> list[int]:
    """Codifica il payload UTF-8 in Byte Mode con terminatore e padding ISO 18004 (`_encode_data_codewords`).

    Args:
        payload (bytes): Byte UTF-8 del testo da codificare.
        version (int): Versione QR (1..10).

    Returns:
        list[int]: Sequenza esatta di `data_cw` byte dati.
    """
    total_data_cw = _VERSION_SPECS_M[version][0]
    bits: list[int] = []

    def _append_bits(val: int, count: int) -> None:
        """Aggiunge `count` bit in ordine MSB-first al flusso binario (`_append_bits`).

        Args:
            val (int): Valore intero sorgente.
            count (int): Numero di bit da emettere.
        """
        for shift in range(count - 1, -1, -1):
            bits.append((val >> shift) & 1)

    # Mode indicator: Byte = 0100
    _append_bits(0b0100, 4)
    count_bits = 8 if version <= 9 else 16
    _append_bits(len(payload), count_bits)
    for b in payload:
        _append_bits(b, 8)

    max_bits = total_data_cw * 8
    # Terminator fino a 4 zeri
    term_len = min(4, max_bits - len(bits))
    _append_bits(0, term_len)
    # Allineamento al byte
    while len(bits) % 8 != 0:
        bits.append(0)

    out = [
        int("".join(str(b) for b in bits[i : i + 8]), 2)
        for i in range(0, len(bits), 8)
    ]
    pad_bytes = (0xEC, 0x11)
    idx = 0
    while len(out) < total_data_cw:
        out.append(pad_bytes[idx % 2])
        idx += 1
    return out


def _interleave_blocks(data_cw: list[int], version: int) -> list[int]:
    """Suddivide le codeword in blocchi, calcola Reed-Solomon e interfoglia dati ed ECC (`_interleave_blocks`).

    Args:
        data_cw (list[int]): Flusso codeword dati completo.
        version (int): Versione QR (1..10).

    Returns:
        list[int]: Flusso finale di codeword pronte per il posizionamento sulla matrice.
    """
    _, ec_per_blk, n1, cw1, n2, cw2 = _VERSION_SPECS_M[version]
    data_blocks: list[list[int]] = []
    ec_blocks: list[list[int]] = []

    pos = 0
    for _ in range(n1):
        blk = data_cw[pos : pos + cw1]
        pos += cw1
        data_blocks.append(blk)
        ec_blocks.append(_rs_remainder(blk, ec_per_blk))
    for _ in range(n2):
        blk = data_cw[pos : pos + cw2]
        pos += cw2
        data_blocks.append(blk)
        ec_blocks.append(_rs_remainder(blk, ec_per_blk))

    result: list[int] = []
    max_data_len = max(len(b) for b in data_blocks)
    for i in range(max_data_len):
        for blk in data_blocks:
            if i < len(blk):
                result.append(blk[i])
    for i in range(ec_per_blk):
        for blk in ec_blocks:
            result.append(blk[i])
    return result


def _compute_format_bits(mask_id: int) -> int:
    """Calcola i 15 bit di formato ISO 18004 (ECC M = `00`, mask `0..7`, BCH(15,5) + maschera `0x5412`) (`_compute_format_bits`).

    Args:
        mask_id (int): Indice della maschera dati (`0..7`).

    Returns:
        int: Intero a 15 bit pronto per la scrittura nelle aree di formato.
    """
    # ECC Level M indicator = 0b00
    data = (0b00 << 3) | (mask_id & 0b111)
    rem = data << 10
    gen = 0b10100110111
    for bit in range(14, 9, -1):
        if (rem >> bit) & 1:
            rem ^= gen << (bit - 10)
    return ((data << 10) | rem) ^ 0x5412


def _compute_version_bits(version: int) -> int:
    """Calcola i 18 bit di versione ISO 18004 (BCH(18,6)) richiesti per versioni >= 7 (`_compute_version_bits`).

    Args:
        version (int): Numero versione QR (7..10).

    Returns:
        int: Intero a 18 bit per i blocchi di versione.
    """
    rem = version << 12
    gen = 0b1111100100101
    for bit in range(17, 11, -1):
        if (rem >> bit) & 1:
            rem ^= gen << (bit - 12)
    return (version << 12) | rem


def _build_base_matrix(version: int) -> tuple[list[list[bool]], list[list[bool]]]:
    """Costruisce la matrice base con finder pattern, separator, timing, alignment e dark module (`_build_base_matrix`).

    Args:
        version (int): Versione QR (1..10).

    Returns:
        tuple[list[list[bool]], list[list[bool]]]: Tupla `(modules, is_function)` di dimensione `(4*v + 17)`.
    """
    size = 4 * version + 17
    modules = [[False] * size for _ in range(size)]
    is_func = [[False] * size for _ in range(size)]

    def _set_func(r: int, c: int, dark: bool) -> None:
        """Imposta un modulo funzionale (non mascherabile) alla coordinata `(r, c)` (`_set_func`).

        Args:
            r (int): Indice di riga.
            c (int): Indice di colonna.
            dark (bool): `True` per modulo scuro, `False` per chiaro.
        """
        if 0 <= r < size and 0 <= c < size:
            modules[r][c] = dark
            is_func[r][c] = True

    # 3 Finder patterns + separatori bianchi
    for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_center = 2 <= dr <= 4 and 2 <= dc <= 4
                    _set_func(r, c, bool(in_outer and (on_border or in_center)))

    # Timing patterns (riga 6 e colonna 6)
    for i in range(8, size - 8):
        dark = (i % 2) == 0
        _set_func(6, i, dark)
        _set_func(i, 6, dark)

    # Alignment patterns
    centers = _ALIGNMENT_CENTERS[version]
    for cr in centers:
        for cc in centers:
            if is_func[cr][cc]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dark = max(abs(dr), abs(dc)) != 1
                    _set_func(cr + dr, cc + dc, dark)

    # Dark module fisso
    _set_func(4 * version + 9, 8, True)

    # Riserva aree Format Info
    for i in range(9):
        if not is_func[8][i]:
            _set_func(8, i, False)
        if not is_func[i][8]:
            _set_func(i, 8, False)
    for i in range(8):
        _set_func(8, size - 1 - i, False)
        _set_func(size - 1 - i, 8, False)

    # Riserva e scrive Version Info per versioni >= 7
    if version >= 7:
        vbits = _compute_version_bits(version)
        for i in range(18):
            bit = bool((vbits >> i) & 1)
            r = i // 3
            c = size - 11 + (i % 3)
            _set_func(r, c, bit)
            _set_func(c, r, bit)

    return modules, is_func


def _write_format_info(modules: list[list[bool]], mask_id: int) -> None:
    """Scrive i 15 bit di formato nei due slot standard della matrice QR (`_write_format_info`).

    Args:
        modules (list[list[bool]]): Matrice moduli da aggiornare in-place.
        mask_id (int): Indice della maschera applicata (`0..7`).
    """
    size = len(modules)
    fbits = _compute_format_bits(mask_id)

    # Copia 1 intorno al finder top-left
    coords_a = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    # Copia 2 intorno ai finder bottom-left e top-right
    coords_b = [
        (size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8),
        (size - 5, 8), (size - 6, 8), (size - 7, 8),
        (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5),
        (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1),
    ]
    for i in range(15):
        bit = bool((fbits >> (14 - i)) & 1)
        ra, ca = coords_a[i]
        rb, cb = coords_b[i]
        modules[ra][ca] = bit
        modules[rb][cb] = bit


def _place_codewords(
    modules: list[list[bool]],
    is_func: list[list[bool]],
    codewords: Sequence[int],
) -> None:
    """Posiziona i bit delle codeword secondo il percorso a zig-zag ISO 18004 (`_place_codewords`).

    Args:
        modules (list[list[bool]]): Matrice moduli destinazione.
        is_func (list[list[bool]]): Maschera booleana dei moduli funzionali riservati.
        codewords (Sequence[int]): Codeword finali (dati + ECC).
    """
    size = len(modules)
    bit_idx = 0
    total_bits = len(codewords) * 8
    upward = True
    col = size - 1
    while col >= 1:
        if col == 6:
            col -= 1
        row_range = range(size - 1, -1, -1) if upward else range(size)
        for row in row_range:
            for dc in (0, -1):
                c = col + dc
                if not is_func[row][c]:
                    if bit_idx < total_bits:
                        cw = codewords[bit_idx >> 3]
                        bit = bool((cw >> (7 - (bit_idx & 7))) & 1)
                    else:
                        bit = False
                    modules[row][c] = bit
                    bit_idx += 1
        upward = not upward
        col -= 2


def _mask_condition(mask_id: int, r: int, c: int) -> bool:
    """Valuta il predicato di inversione per una delle 8 maschere standard ISO 18004 (`_mask_condition`).

    Args:
        mask_id (int): Indice maschera (`0..7`).
        r (int): Indice riga.
        c (int): Indice colonna.

    Returns:
        bool: `True` se il modulo dati `(r, c)` deve essere invertito.
    """
    if mask_id == 0:
        return (r + c) % 2 == 0
    if mask_id == 1:
        return r % 2 == 0
    if mask_id == 2:
        return c % 3 == 0
    if mask_id == 3:
        return (r + c) % 3 == 0
    if mask_id == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask_id == 5:
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask_id == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _penalty_score(modules: list[list[bool]]) -> int:
    """Calcola il punteggio di penalità ISO 18004 (regole N1..N4) per scegliere la maschera ottimale (`_penalty_score`).

    Args:
        modules (list[list[bool]]): Matrice candidata completa.

    Returns:
        int: Penalità complessiva (più basso = migliore leggibilità ottica).
    """
    size = len(modules)
    score = 0

    # N1: run >= 5 in righe e colonne
    for r in range(size):
        run = 1
        for c in range(1, size):
            if modules[r][c] == modules[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)

    for c in range(size):
        run = 1
        for r in range(1, size):
            if modules[r][c] == modules[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)

    # N2: blocchi 2x2 dello stesso colore
    for r in range(size - 1):
        for c in range(size - 1):
            v = modules[r][c]
            if v == modules[r][c + 1] == modules[r + 1][c] == modules[r + 1][c + 1]:
                score += 3

    # N4: bilanciamento moduli scuri rispetto al 50%
    dark = sum(1 for row in modules for v in row if v)
    ratio_pct = (dark * 100) / (size * size)
    score += int(abs(ratio_pct - 50.0) // 5) * 10
    return score


def encode_qr_matrix(text: str, *, quiet_zone: int = 4) -> list[list[bool]]:
    """Codifica una stringa UTF-8 in matrice booleana QR Code ISO/IEC 18004 pronta per il rendering (`encode_qr_matrix`).

    Args:
        text (str): Testo o URL da codificare (es. `'http://192.168.10.20:27400/checkin/pair?code=AB3D-7K9P'`).
        quiet_zone (int): Numero di moduli bianchi di bordo intorno al codice (standard ISO: `4`).

    Returns:
        list[list[bool]]: Matrice quadrata dove `True` rappresenta un modulo nero e `False` un modulo bianco.

    Raises:
        CheckinValidationError: Se la stringa è vuota o supera la capacità supportata.
    """
    raw = str(text or "").encode("utf-8")
    if not raw:
        raise CheckinValidationError("Impossibile generare un QR Code da una stringa vuota.")

    version = _select_version(len(raw))
    data_cw = _encode_data_codewords(raw, version)
    final_cw = _interleave_blocks(data_cw, version)

    base_modules, is_func = _build_base_matrix(version)
    _place_codewords(base_modules, is_func, final_cw)

    size = len(base_modules)
    best_matrix: list[list[bool]] | None = None
    best_score = 10**9

    for mask_id in range(8):
        cand = [row[:] for row in base_modules]
        for r in range(size):
            for c in range(size):
                if not is_func[r][c] and _mask_condition(mask_id, r, c):
                    cand[r][c] = not cand[r][c]
        _write_format_info(cand, mask_id)
        sc = _penalty_score(cand)
        if sc < best_score:
            best_score = sc
            best_matrix = cand

    assert best_matrix is not None
    qz = max(0, int(quiet_zone))
    if qz == 0:
        return best_matrix
    full_size = size + 2 * qz
    padded = [[False] * full_size for _ in range(full_size)]
    for r in range(size):
        for c in range(size):
            padded[r + qz][c + qz] = best_matrix[r][c]
    return padded
