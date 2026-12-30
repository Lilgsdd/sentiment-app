import json
import os
import re

BASE_DIR = os.path.join("data", "kamus")
FILE_BAWAAN = os.path.join(BASE_DIR, "kamus_bawaan.json")
FILE_TAMBAHAN = os.path.join(BASE_DIR, "kamus_tambahan.json")
FILE_NEGASI = os.path.join(BASE_DIR, "negasi.json")
FILE_SLANG = os.path.join(BASE_DIR, "slang_normalisasi.json")
FILE_RADAR = os.path.join(BASE_DIR, "radar_keluhan.json")


def _load_json(filepath, default_data):
    if not os.path.exists(filepath):
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(default_data, f, indent=2, ensure_ascii=False)
        return default_data
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_json(filepath, data):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_kamus_aktif():
    bawaan = _load_json(FILE_BAWAAN, {"baik": [], "buruk": [], "netral": []})
    tambahan = _load_json(FILE_TAMBAHAN, {"baik": [], "buruk": [], "netral": []})

    return {
        "baik": list(set(bawaan["baik"] + tambahan["baik"])),
        "buruk": list(set(bawaan["buruk"] + tambahan["buruk"])),
        "netral": list(set(bawaan["netral"] + tambahan["netral"])),
    }


def tambah_kata(kata, kategori):
    kata = kata.strip().lower()
    if not kata or kategori not in ["baik", "buruk", "netral"]:
        return False, "Kata kosong atau kategori tidak valid."

    tambahan = _load_json(FILE_TAMBAHAN, {"baik": [], "buruk": [], "netral": []})
    kamus_aktif = get_kamus_aktif()

    if kata in kamus_aktif["baik"] + kamus_aktif["buruk"] + kamus_aktif["netral"]:
        return False, f"Kata '{kata}' sudah ada di dalam kamus."

    tambahan[kategori].append(kata)
    _save_json(FILE_TAMBAHAN, tambahan)
    return True, f"Kata '{kata}' berhasil ditambahkan ke kategori {kategori.upper()}."


def reset_kamus():
    kosong = {"baik": [], "buruk": [], "netral": []}
    _save_json(FILE_TAMBAHAN, kosong)
    return True, "Kamus berhasil di-reset ke kamus bawaan asli."


def bersihkan_teks(teks):
    if not isinstance(teks, str):
        return ""
    teks = teks.lower()
    teks = re.sub(r"[^a-z0-9\s]", " ", teks)
    teks = re.sub(r"\s+", " ", teks).strip()
    return teks


def normalisasi_slang(teks_bersih, slang_dict=None):
    """Mengubah kata singkatan/typo menjadi bentuk baku sesuai slang_normalisasi.json."""
    if slang_dict is None:
        slang_dict = _load_json(FILE_SLANG, {})

    kata_list = teks_bersih.split()
    hasil = [slang_dict.get(k, k) for k in kata_list]
    return " ".join(hasil)


def analisis_sentimen(teks, kamus=None, negasi_set=None):
    """Menghitung sentimen (Baik, Buruk, Netral) dari satu kalimat ulasan."""
    teks_bersih = bersihkan_teks(teks)
    if not teks_bersih:
        return "Netral", 0

    # Normalisasi slang terlebih dahulu
    slang_dict = _load_json(FILE_SLANG, {})
    teks_bersih = normalisasi_slang(teks_bersih, slang_dict)

    if kamus is None:
        kamus = get_kamus_aktif()
    if negasi_set is None:
        negasi_list = _load_json(FILE_NEGASI, {"kata_negasi": []})["kata_negasi"]
        negasi_set = set(negasi_list)

    kata_list = teks_bersih.split()
    skor = 0

    # 1. Cek frasa (2 kata atau lebih)
    semua_frasa_baik = [k for k in kamus["baik"] if " " in k]
    semua_frasa_buruk = [k for k in kamus["buruk"] if " " in k]

    for frasa in semua_frasa_baik:
        if frasa in teks_bersih:
            skor += 1
    for frasa in semua_frasa_buruk:
        if frasa in teks_bersih:
            skor -= 1

    # 2. Cek kata tunggal + deteksi negasi (1 kata di depannya)
    set_baik = set(k for k in kamus["baik"] if " " not in k)
    set_buruk = set(k for k in kamus["buruk"] if " " not in k)

    for i, kata in enumerate(kata_list):
        ada_negasi = i > 0 and kata_list[i - 1] in negasi_set

        if kata in set_baik:
            skor += -1 if ada_negasi else 1
        elif kata in set_buruk:
            skor += 1 if ada_negasi else -1

    if skor > 0:
        return "Baik", skor
    elif skor < 0:
        return "Buruk", skor
    else:
        return "Netral", 0


def deteksi_keluhan(teks):
    """Mengelompokkan topik keluhan utama dari file radar_keluhan.json."""
    teks_bersih = bersihkan_teks(teks)
    slang_dict = _load_json(FILE_SLANG, {})
    teks_bersih = normalisasi_slang(teks_bersih, slang_dict)

    kategori_keluhan = _load_json(FILE_RADAR, {})
    for kategori, kata_kunci in kategori_keluhan.items():
        for k in kata_kunci:
            if k in teks_bersih:
                return kategori
    return "Lainnya"