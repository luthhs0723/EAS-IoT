# Masukan: dat/drift_uji_beku.dat
# Kolom: 1 batch | 2 jarak_batch | 3 jarak_bulan | 4 macro_f1_utama | 5 bal_acc_utama | 6 macro_f1_base | 7 bal_acc_base
load "gnuplot/umum.gp"
set output "gbr/drift_uji_beku.pdf"

set xlabel "Jarak bulan setelah batch latih terakhir (B7, bulan ke-21)"
set ylabel "Skor pada himpunan uji beku (0-1)"
set xrange [0:17]
set yrange [0:1]
set xtics ("B8 (+2 bln)" 2, "B9 (+9 bln)" 9, "B10 (+15 bln)" 15)
set style data linespoints

plot "dat/drift_uji_beku.dat" using 3:4 ls 1 title "MLP Macro-F1", \
     "" using 3:5 ls 2 title "MLP Balanced Accuracy", \
     "" using 3:6 ls 3 title "Regresi Logistik Macro-F1 (Dasar)", \
     "" using 3:7 ls 4 title "Regresi Logistik Balanced Accuracy"