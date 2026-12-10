# WORKBOOK_MAPPING — Monitoring Progress Bulanan Tangki 215 & 217 IT Balongan

Sumber: `reference/Monitoring Progress Bulanan - Perbaikan Tangki Timbun No. 215 dan No. 217 IT Balongan.xlsx`
Dianalisis dengan `tools/analyze_workbook.py` (read-only) dan diverifikasi oleh
`tools/import_and_reconcile.py`: **10.803 nilai dibandingkan, selisih maksimum 1,0e-15**
(toleransi spesifikasi 1e-4).

## 1. Daftar sheet

| Sheet | Isi | Dipakai aplikasi |
|---|---|---|
| Prog Oktober 2026 … Prog Januari 2027 | Input tahap + realisasi bobot per item (kumulatif s/d periode) | Struktur, bobot, tanggal tahap, Prorate |
| Progress Monitoring | Rekap 4 blok periode (Kum. lalu / Bulan ini / Kum. ini) | Rekonsiliasi |
| Kurva S (Bulanan) | Rencana per item per bulan, baris 604–609 rencana/aktual/deviasi | Rencana bulanan (baris 604) + rekonsiliasi |
| Kurva S (PMC Sesuai Kontrak) | Jadwal mingguan; 397 formula `#REF!`, 3.306 nilai error | **Tidak dipakai** (rusak) |
| Daftar Checklist | Daftar istilah tahap Engineering / Procurement / Construction | Referensi label saja |

## 2. Sheet bulanan `Prog <Bulan> <Tahun>` (A1:AP598)

### Header
| Sel | Isi |
|---|---|
| C3 | Judul "Monitoring Bulan …" (sheet Januari 2027 masih tertulis *Desember 2026*, salah salin) |
| F5:F7 | Pekerjaan / Lokasi / Project Owner → `='Progress Monitoring'!F5..F7` |
| Q8:V8 | Bobot tahap Material: 0,10 0,10 0,20 0,35 0,20 0,05 |
| W8:AA8 | Bobot tahap Jasa: 0,10 0,30 0,55 "Manually" 0,05 |
| baris 9–10 | Judul kolom |

### Kolom per baris
| Kolom | Isi | Formula (baris r) |
|---|---|---|
| C | No (I, II… grup; A, A.1, B2… sub-judul; 1, 2.1… item/uraian) | – |
| D | Uraian | – |
| G | Spesifikasi (mis. "SNI 2610:2011") | – |
| I | Satuan | – |
| J | Bobot kontrak Material | konstanta |
| K | Bobot kontrak Jasa | konstanta |
| L | Total bobot | `=SUM(Jr:Kr)` (item) / `=SUM(L…:L…)` (grup) |
| N | Status Material (label) | `=IF($J=0,"N/A",IF(V>0,$V$10,…IF(Q>0,$Q$10,"No Progress Yet")))` |
| O | Status Jasa (label) | `=IF($K=0,"N/A",IF(AA>0,$AA$10,IF(Z>0,$Z$10,IF(Y>0,…))))` |
| Q..V | Tanggal PO, FAT, RFS, On Site, Installed, Comm | input |
| W,X,Y,AA | Tanggal Preparation, Fabrication, Installed (2), Finishing | input |
| Z | Prorate (fraksi manual, mis. `=14/95`) | input |
| AC..AH | Realisasi Material per tahap | `=IF(Qr>0,$Jr*Q$8,0)` |
| AI | Realisasi Material | `=SUM(ACr:AHr)` |
| AJ,AK,AL,AN | Realisasi Jasa per tahap | `=IF(Wr>0,$Kr*W$8,0)` |
| AM | Realisasi Prorate | `=IF(Zr>0,$Kr*$Zr,0)` |
| AO | Realisasi Jasa | `=SUM(AJr:ANr)` |
| AP | Cumm Progress | `=AIr+AOr` |

**Logika kunci (terverifikasi):**
- Kontribusi tahap **aditif**: setiap tahap yang terisi menambah `bobot × bobot_tahap`. Bukan "tahap tertinggi".
- Uji "terisi" adalah `cell > 0`: tanggal apa pun dihitung, **tanggal tidak dibandingkan dengan periode**.
- Prorate = `K × Z`, dijumlahkan bersama tahap Jasa lain. Di workbook, Prorate dipakai untuk item lump-sum
  (Mobilisasi, Project Management, Temporary Facilities, tirai air, scaffolding, pembersihan lahan:
  hari berjalan / durasi, mis. 5/95 → 10/95 → 14/95; 5/41 → 9/41) dan item 51 (0,3 → 0,6).
- Kolom N/O hanya label; tidak dipakai dalam perhitungan.
- Setiap sheet bulanan berisi **status kumulatif** s/d periode tersebut (tanggal periode lalu tetap ada).

### Struktur baris
- 9 grup (I–IX), baris jumlah: 12, 50, 71, 193, 352, 476, 508, 561, 591; Total di baris 596
  `=SUM(L12,L50,L71,L193,L352,L476,L508,L561,L591)`.
- 384 item berbobot (baris dengan `L = SUM(J:K)`): 46 material saja, 106 jasa saja, 231 campuran, 1 berbobot 0
  (baris 372 "B1 Pipa Riser for Shell Sprinkler").
- Baris tanpa bobot = sub-judul (A, A.1, B2 …) atau uraian rinci (2.1, 2.3.1 …).
- Total bobot: Material 0,266716647694 + Jasa 0,733283352306 = **1,000000000000**.

### Data tahap per sheet
| Sheet | Isi |
|---|---|
| Okt 2026 | Z13,Z14,Z30,Z37 = 5/95; W40 05-10-2026; X40 23-10-2026; Q216,Q219,Q221,Q226 23-10-2026 |
| Nov 2026 | + Z = 10/95, Z35,Z36 = 5/41; **Y40 = 26-11-2026** (di luar periode Nov); Z51 = 0,3; W61 19-11; W69 20-11 |
| Des 2026 | + Z = 14/95, Z35,Z36 = 9/41; Z51 = 0,6; X61 23-12-2026 |
| Jan 2027 (proyeksi) | sama seperti Des, kecuali **Z51 dihapus, Y51 = 25-01-2027**; Y61 = 25-01-2027 |

## 3. Progress Monitoring (A1:AN597)
- Baris item = baris sheet bulanan **+ 1** (item baris 13 → PM baris 14). Total di baris 597.
- Baris 8: nomor urut periode (S8=1, Z8=2, AG8=3, AN8=4), dipakai Kurva S lewat `MATCH`.
- Per periode 7 kolom (N..S Okt, U..Z Nov, AB..AG Des, AI..AN Jan):

| Kolom (Okt) | Arti | Formula |
|---|---|---|
| N / O | Kumulatif s/d bulan lalu (% jenis / thd kontrak) | 0 untuk periode pertama; periode berikutnya `=R`/`=S` blok sebelumnya |
| P / Q | Bulan ini | `=R-N` / `=S-O` |
| R | Kumulatif % tiap jenis pekerjaan | `=S/$L` |
| S | Kumulatif thd kontrak | `='Prog Oktober 2026'!AP(r-1)` |

Baris grup menjumlahkan kolom "thd kontrak" saja (O,Q,S,…); kolom % tidak dijumlahkan.

## 4. Kurva S (Bulanan) (A1:AI643)
- F5 periode laporan, F6 nama proyek, F7 "No. 3950527210", F8 "700 Hari Kalender".
- Baris 10: bulan kalender H=Sep 2025 … AE=Agu 2027; U9..AE9 = 1..11 (nomor periode → `MATCH` ke PM baris 8).
- Baris item: rencana bobot per item per bulan (diisi manual/rumus pembagian rata, mis. `=($G15-SUM($I15:$T15))/11`).
- Baris 604 `Progess Rencana Bulanan` = jumlah grup; 605 kumulatif rencana (Okt 2026 3,25% … Agu 2027 100%).
- Baris 607 `Kumulatif Pelaksanaan` = `INDEX('Progress Monitoring'!N597:XFD597, MATCH(U9, PM!N8:XFD8, 0))`
  (array formula). MATCH mengarah ke S8/Z8/AG8/AN8 = kolom "Kumulatif thd kontrak" tiap blok, sehingga hasilnya
  kumulatif periode tsb. Terverifikasi: 0,04167; 0,10779; 0,15044; 0,21444 (Jan = proyeksi).
- Baris 608 Deviasi `=Aktual−Rencana`; 609 `=IF(Aktual>Rencana,"Leading","Lagging")`.
- Rencana bulan dipetakan ke periode bulan yang sama (Okt 2026 ↔ periode 26 Sep–25 Okt 2026).

## 5. Masalah / anomali yang ditemukan

| # | Lokasi | Masalah | Penanganan aplikasi |
|---|---|---|---|
| 1 | Kurva S (Bulanan)!I606:X606 | `=V607-U607%` — `%` membagi kumulatif lalu dengan 100; progres bulanan aktual salah (mis. Nov 0,10737 seharusnya 0,06612) | Progres bulanan = Kumulatif ini − Kumulatif lalu |
| 2 | Prog *!AC262:AH262 | Material baris 262 memakai `$K262*P$8…U$8` (bobot Jasa, bobot tahap bergeser 1 kolom) | Rumus standar kolom (`$J × bobot tahap`). Saat ini tidak ada progres di baris tsb → tidak ada selisih |
| 3 | Prog November 2026!Y40 | Tanggal 26-11-2026 (periode Desember) sudah dihitung di November | Disimpan dengan *periode laporan* November + peringatan; angka sama dengan Excel |
| 4 | Prog Januari 2027!Z51 | Prorate 0,6 dihapus dan diganti Installed 55% → kumulatif item turun (0,6K → 0,55K) | Disimpan sebagai entri Forecast; aplikasi memberi peringatan "kumulatif turun" |
| 5 | Prog Januari 2027!C3 | Judul masih "Monitoring Bulan Desember 2026" | Judul dibuat otomatis dari periode |
| 6 | Kurva S (PMC Sesuai Kontrak) | 397 formula `#REF!`, F5:F8 `#REF!` | Tidak dijadikan sumber |
| 7 | Defined name `sumi` | `#REF!` | Diabaikan |
| 8 | Kurva S baris 609 | Leading hanya bila Aktual **>** Rencana | Mengikuti spesifikasi: Leading bila deviasi **≥ 0** |
| 9 | Kurva S (Bulanan)!AH (157 sel) | Kolom "Checking" tanpa nilai cache | Tidak dipakai |
| 10 | Baris 372 | Item berbobot 0 | Diimpor; input tetap bisa tapi tidak menambah realisasi |

## 6. Pemetaan ke aplikasi

| Workbook | Database / modul |
|---|---|
| Baris grup/sub-judul/item/uraian | `work_items.kind` = group/header/item/note, `parent_id`, `group_id`, `source_row` |
| J, K | `work_items.material_weight`, `service_weight` |
| Q..V, W, X, Y, AA | `stage_entries` (stage_code PO, FAT, RFS, ONSITE, MAT_INSTALLED, COMM, PREP, FAB, SVC_INSTALLED, FINISH) |
| Sheet tempat tanggal pertama muncul | `stage_entries.report_period_id` (periode laporan) |
| Z | `prorate_entries` per periode (+ `expression` mis. "14/95"), carry-forward |
| Sheet Januari 2027 | Periode berstatus `forecast`; entri berbeda dari aktual disimpan `data_type='forecast'` |
| AC..AP | `engine.item_progress` |
| Progress Monitoring | `engine.Calculator.monitoring_rows` |
| Kurva S baris 604 | `monthly_plans` |
| Kurva S baris 605–609 | `engine.s_curve` |

### Aturan periode laporan
Sebuah tanggal tahap dihitung mulai **periode tempat tanggal itu diinput** (bukan semata tanggal kejadiannya).
Ini identik dengan workbook (Y40) dan dengan aturan spesifikasi "tanggal di luar periode → peringatan, tetap
disimpan". Tanggal kejadian tetap disimpan apa adanya sebagai histori. Default input baru = periode yang sedang
dibuka; aplikasi menyebut periode yang seharusnya bila tanggal di luar rentang.
