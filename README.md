# warm-worktree

Bikin `git worktree` baru untuk project Rust yang `target/`-nya langsung hangat: dependency tidak di-build ulang, dan binary-nya pasti dari source worktree itu sendiri. Satu file Python, hanya library standar.

> **English summary.** A new `git worktree` of a Rust project starts with an empty `target/` and rebuilds every dependency. The usual fix, one shared `CARGO_TARGET_DIR`, silently ran the wrong worktree's code in our experiment (cargo 1.97.1, Windows), and even turned a failing test green. This script gives each worktree its own copy of `target/` instead: 0.67 s instead of 12.54 s from nothing to a finished build on the sample project. Tested on Windows only.

## Masalahnya

Setiap worktree baru mulai dengan `target/` kosong, jadi semua dependency di-compile lagi. Saran yang umum: arahkan semua worktree ke satu `CARGO_TARGET_DIR`. Saran itu saya uji dulu, dan hasilnya bikin kaget.

## Yang benar-benar terjadi kalau `target/` dipakai bersama

Dua worktree, isi `greet/src/lib.rs` berbeda, satu shared target. Tidak ada mtime yang diutak-atik:

```text
cargo run in 'one': hello from one
cargo run in 'two': hello from one     <- kode worktree lain, exit 0, tanpa warning
```

Yang lebih parah, `cargo test`:

```text
own target,    cargo test in 'broken': FAILED (exit 101)
shared target, cargo test in 'broken': ok (exit 0)
```

Test yang harusnya gagal jadi hijau, karena yang dijalankan adalah test milik worktree sebelah.

**Kenapa?** Kedua worktree memakai folder fingerprint yang sama untuk workspace member yang sama. Cargo lalu hanya membandingkan waktu file: source di worktree kedua lebih tua dari hasil build worktree pertama, jadi dianggap "fresh". Begitu file di `two` di-save ulang, `two` benar, tapi giliran `one` yang salah.

**Dua build bersamaan** (shared target, masih kosong): build kedua menunggu dengan pesan `Blocking waiting for file lock on build directory`, lalu selesai tanpa compile apa pun dan mendapat program milik worktree pertama.

Supaya adil: untuk dua build dari nol yang jalan bersamaan, shared target memang lebih cepat (13,2 detik, dibanding 34,4 detik dengan target masing-masing; satu kali pengukuran), karena dependency cukup di-compile sekali. Sayangnya hasilnya salah.

**Menyalin `target/` sendiri juga bisa kena.** Kalau source di worktree lebih tua dari build di main, atau waktu file hilang saat disalin, cargo menjalankan kode main. Jadi urutannya penting.

## Cara kerjanya

1. `git worktree add --no-checkout`: worktree dibuat, source belum ditulis.
2. `target/` disalin dengan waktu file aslinya, sambil memegang file lock milik cargo supaya tidak ada build yang mengubahnya di tengah jalan.
3. Source ditulis **paling akhir**. Semua source jadi lebih baru dari hasil build yang disalin, sehingga cargo pasti meng-compile ulang workspace member, sedangkan dependency tetap dipakai.

## Cara pakai

Butuh Python, git, dan cargo. Jalankan dari worktree yang `target/`-nya mau dipakai:

```sh
python path/to/warm_worktree.py ../feature some-branch     # branch yang sudah ada
python path/to/warm_worktree.py -b new-branch ../feature   # branch baru
```

Contoh output asli ada di [docs/demo.txt](docs/demo.txt).

Kalau ada yang tidak beres, script berhenti dengan exit 1 dan menyebut alasannya:

| Keadaan | Yang terjadi |
|---|---|
| Belum ada `target/` | Worktree tetap dibuat, dan dibilang masih dingin |
| Folder tujuan sudah ada | Ditolak, isinya tidak disentuh |
| Bukan project Rust | Ditolak |
| Build sedang jalan | Ditolak, coba lagi setelah selesai |
| `CARGO_TARGET_DIR` mengarah ke luar repo | Ditolak, karena worktree akan berbagi target lagi |
| Penyalinan gagal | Tidak ada `target/` maupun source di sana, jadi tidak bisa dikira worktree jadi. Perintah untuk membersihkannya ditampilkan |

Script ini tidak pernah menghapus apa pun.

## Angka

Waktu dari belum ada worktree sampai `cargo build` selesai. Sample: workspace dua member dengan `serde`, `serde_json`, `regex`, `clap`; `target/` 182 MB, 363 file.

| Cara | Median | Semua pengukuran (detik) | Binary benar? |
|---|---|---|---|
| Worktree biasa, `target/` kosong | 12,54 s | 12,60 / 12,54 / 9,61 | ya |
| Shared `CARGO_TARGET_DIR` | 0,37 s | 0,45 / 0,38 / 0,36 / 0,37 / 0,36 | **tidak terjamin** |
| `warm_worktree.py` | 0,67 s | 0,71 / 0,66 / 0,84 / 0,67 / 0,67 | ya |

Mesin: Intel Core i7-11370H (4 core, 8 thread), RAM 24 GB, NTFS, Windows 11 Pro 10.0.26300, cargo 1.97.1, Python 3.13.6. Crate sudah di-download sebelum waktu dihitung. Project lain akan memberi angka lain.

Ulangi sendiri (masing-masing sekitar satu menit):

```sh
python experiments/bench.py
python experiments/shared_target.py
```

## Batasnya

- **Hanya diuji di Windows** dengan Python 3.13. Di OS lain script menolak jalan.
- Setiap worktree punya salinan `target/` sendiri, jadi makan disk sebesar itu juga.
- Kalau `Cargo.lock` di branch tujuan berbeda, dependency yang berbeda tetap di-build.
- Git hook `post-checkout` tidak dijalankan untuk worktree baru.
- `build.build-dir` yang terpisah belum didukung (ditolak). Berbagi build-dir saja, dengan target masing-masing, juga memberi binary yang salah saat saya coba.

## Test

```sh
python -m unittest
```

14 test dengan git dan cargo sungguhan di project kecil. Git harus sudah punya `user.name` dan `user.email`.

## Lisensi

MIT
