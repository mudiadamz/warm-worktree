# warm-worktree

**Mulai cabang kerja baru tanpa nunggu semuanya disiapkan dari nol.**

<p align="center">
  <a href="https://warm-worktree.admuiux.com"><img src="docs/demo.gif" width="340" alt="Video balapan: cara biasa selesai dalam 12,54 detik, dengan warm-worktree 0,67 detik"></a>
</p>

<h3 align="center"><a href="https://warm-worktree.admuiux.com">Lihat balapannya</a></h3>
<p align="center">Putaran ulang dari pengukuran asli. Programnya sendiri jalan di komputermu.</p>

## Buat siapa?

Programmer Rust yang sering pindah-pindah cabang kerja dengan `git worktree`, dan tiap kali harus menunggu semuanya dibuat ulang.

## Yang kamu dapat

- **Langsung kerja.** Di project contoh, dari 12,54 detik jadi 0,67 detik.
- **Hasilnya benar.** Cara cepat yang umum disarankan ternyata bisa diam-diam menjalankan kode dari cabang lain. Di percobaan saya, tes yang harusnya gagal malah lulus. Di sini tiap cabang punya salinannya sendiri.
- **Tidak menghapus apa pun.** Kalau ada yang tidak beres, programnya berhenti dan bilang kenapa.
- **Satu file.** Tidak ada yang perlu dipasang selain Python.

## Yang sering ditanya

**Projectku bakal secepat itu juga?** Angkanya dari satu laptop dan satu project contoh. Punyamu akan beda, dan [cara mengukurnya ada di sini](docs/guide.md#angka).

**Jalan di mana?** Baru diuji di Windows. Di sistem lain programnya menolak jalan.

**Ada harganya?** Gratis. Tiap cabang butuh ruang disk sebesar salinannya.

## Ada kerjaan lain yang diulang terus?

Menunggu dan mengulang bukan cuma masalah programmer. Rekap penjualan, salin pesanan, cek tagihan: saya bisa pasangkan yang jalan sendiri untuk usahamu.

Gratis sampai jalan: saya pasang dulu, kamu coba 3 hari dengan data sendiri. Cocok, baru bayar.

**[Lihat jasa otomatisasinya](https://admuiux.com/checkout/jasa-automation)**

---

## Cara pakai

Butuh Python, git, dan cargo. Jalankan dari worktree yang `target/`-nya mau dipakai:

```sh
git clone https://github.com/mudiadamz/warm-worktree.git
python path/to/warm_worktree.py ../feature some-branch     # branch yang sudah ada
python path/to/warm_worktree.py -b new-branch ../feature   # branch baru
```

[Panduan lengkapnya](docs/guide.md) menjelaskan kenapa `target/` bersama itu berbahaya, cara kerja script ini, angka pengukurannya, dan batasnya. Catatan pengerjaannya di [NOTES.md](NOTES.md).

Lisensi MIT.

## English summary

A new `git worktree` of a Rust project starts with an empty `target/` and rebuilds every dependency. The usual fix, one shared `CARGO_TARGET_DIR`, silently ran the wrong worktree's code in our experiment (cargo 1.97.1, Windows), and even turned a failing test green. This script gives each worktree its own copy of `target/` instead: 0.67 s instead of 12.54 s from nothing to a finished build on the sample project. Tested on Windows only. [Watch the race](https://warm-worktree.admuiux.com), replayed from the measured times.
