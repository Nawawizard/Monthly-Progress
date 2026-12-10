# Panduan Pengguna — Project Progress Monitor

Aplikasi desktop Windows (offline) untuk monitoring progres bulanan proyek konstruksi.
Data disimpan di file lokal `data\monitoring.db` (SQLite) di samping aplikasi. Anda tidak perlu membuka
file ini; semua dilakukan melalui aplikasi. Excel hanya dipakai untuk **impor** dan **ekspor**.

## 1. Memulai
1. Jalankan `ProjectProgressMonitor.exe`.
2. Pertama kali: klik **Impor workbook Excel…** lalu pilih workbook monitoring
   (mis. *Monitoring Progress Bulanan – Perbaikan Tangki Timbun No. 215 dan No. 217 IT Balongan.xlsx*).
   File sumber **hanya dibaca**, tidak pernah diubah.
3. Setelah impor, periode yang dimulai setelah hari ini otomatis berstatus **Forecast (Proyeksi)**.
   Ubah di **Proyek & Periode** bila perlu.
4. Lihat **Riwayat › Log impor** untuk peringatan impor (mis. tanggal di luar periode, formula Excel yang menyimpang).

## 2. Periode monitoring
- Periode = tanggal **26 bulan sebelumnya s/d 25 bulan berjalan**. Contoh: Desember 2026 = 26-11-2026 s/d 25-12-2026.
- **+ Tambah Periode** (toolbar atau menu Proyek & Periode) membuat periode berikutnya dengan status Forecast.
  Daftar pekerjaan, bobot, dan kumulatif periode lalu ikut terbawa. Tidak ada realisasi baru yang dibuat.
- **Ubah status Actual/Forecast**: saat periode proyeksi menjadi realisasi, data proyeksi periode tersebut dipindahkan
  menjadi data realisasi.
- **Kunci / buka kunci**: periode terkunci tetap bisa diubah, tetapi setiap perubahan meminta konfirmasi.

## 3. Input Progres
1. Pilih **Periode** di kanan atas. Teks oranye menandakan periode proyeksi.
2. Klik dua kali (atau langsung ketik) pada sel tahap untuk membuka **date picker**. Untuk **Prorate**, ketik
   `14/95`, `15%`, atau `0,15`.
3. Data tersimpan otomatis begitu sel ditinggalkan. Tidak ada tombol Simpan.
4. **Delete** menghapus isi sel. Untuk Prorate, sel kosong berarti nilai periode sebelumnya berlaku lagi.
   Ketik `0` untuk menghentikan Prorate.
5. Mengisi banyak sel sekaligus: pilih beberapa sel (Ctrl/Shift + klik, atau seret), lalu klik **Isi sel terpilih…**.
6. Gunakan **Cari**, filter **kelompok pekerjaan**, filter status (belum selesai, ada progres periode ini, dll.),
   dan pilihan **Kolom** (semua, Material, atau Jasa) agar tabel ringkas.
7. **Riwayat item** menampilkan semua perubahan pada item yang dipilih.

Arti warna sel:

| Warna | Arti |
|---|---|
| Kuning muda | Diinput pada periode yang sedang dibuka (= progres bulan ini) |
| Oranye muda | Data proyeksi (Forecast) |
| Abu-abu miring | Tanggal yang dilaporkan di periode sesudahnya (belum dihitung di periode ini) |
| Abu-abu polos | Sisi tanpa bobot (mis. tahap Material pada item jasa saja) |

### Aturan perhitungan (sama dengan workbook)
- Material: setiap tahap terisi menambah `Bobot Material × bobot tahap`
  (PO 10%, FAT 10%, RFS 20%, On Site 35%, Installed 20%, Comm 5%).
- Jasa: setiap tahap terisi menambah `Bobot Jasa × bobot tahap`
  (Preparation 10%, Fabrication 30%, Installed 55%, Finishing 5%), ditambah **Prorate = Bobot Jasa × fraksi**.
- Kontribusi tahap **dijumlahkan**, bukan diambil dari tahap tertinggi.
- Tanggal tahap dihitung mulai **periode tempat tanggal itu diinput**. Jika tanggal berada di luar rentang periode,
  aplikasi memberi **peringatan** yang menyebut periode seharusnya, tetapi data tetap disimpan.
- Progres bulan ini = Kumulatif bulan ini − Kumulatif bulan lalu.

### Validasi
| Kondisi | Perilaku |
|---|---|
| Tanggal di luar periode | Peringatan, tetap disimpan |
| Urutan tanggal tahap mundur (mis. FAT sebelum PO) | Peringatan |
| Prorate < 0 atau > 100%, atau total Jasa > 100% | **Diblokir** |
| Prorate pada item tanpa bobot Jasa | **Diblokir** |
| Kumulatif item turun dibanding periode lalu | Peringatan |
| Periode duplikat | Dicegah |
| Mengubah periode terkunci | Minta konfirmasi |
| Proyeksi masuk garis aktual | Dicegah (seri dipisah) |

## 4. Progress Monitoring
Rekap per periode: **Kumulatif s/d Bulan Lalu**, **Bulan Ini**, **Kumulatif s/d Bulan Ini**. Masing-masing
ditampilkan sebagai *% tiap jenis pekerjaan* dan *% terhadap kontrak*. Pilih tampilan **per item**,
**per kelompok**, atau **total proyek**. Kolom proyeksi diberi latar oranye.

## 5. Kurva S
- Abu-abu: rencana kontrak. Biru: aktual. Oranye putus-putus: proyeksi. Batang menunjukkan progres bulanan.
- Deviasi = Aktual kumulatif − Rencana kumulatif. **Leading** bila deviasi ≥ 0, **Lagging** bila < 0.
- Periode tanpa data aktual tidak digambar sebagai nol.
- Gunakan toolbar grafik untuk zoom, pan, dan menyimpan gambar.

## 6. Ekspor Excel
**Ekspor Excel…** membuat file **baru** berisi: Informasi Proyek, `Prog <Bulan>` untuk setiap periode,
Progress Monitoring, dan Kurva S (Bulanan) dengan grafik Excel asli. Sheet berisi formula Excel yang hidup,
sama dengan workbook referensi. Aplikasi menolak menimpa file sumber impor.

## 7. Backup & Restore
- Backup otomatis dibuat setiap kali aplikasi ditutup, sebelum impor, dan sebelum proyek dihapus
  (folder `data\backups`, menyimpan 15 backup terakhir).
- **Backup Database** menyimpan salinan ke lokasi pilihan Anda.
- **Restore Database…** mengganti database dengan file backup. Database lama disimpan sebagai `*.before-restore`.
- Database memakai mode WAL dan transaksi, sehingga data yang sudah tersimpan aman bila aplikasi tertutup mendadak.

## 8. Catatan workbook referensi
Lihat `docs/WORKBOOK_MAPPING.md`. Ringkasnya:
- Formula progres bulanan aktual di Kurva S Excel (`=V607-U607%`) keliru. Aplikasi memakai selisih kumulatif.
- Baris 262 memakai rumus Material yang bergeser kolom. Aplikasi memakai rumus standar
  (saat ini belum ada progres di baris itu, jadi angkanya sama).
- Sheet *Kurva S (PMC Sesuai Kontrak)* rusak (`#REF!`) dan tidak dipakai.
