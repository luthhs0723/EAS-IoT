# Masukan: dat/skor_per_lipatan.dat
# Kolom: 1 lipatan | 2 uji | 3 jarak_bulan | 4 macro_f1_utama | 5 bal_acc_utama | 6 macro_f1_base | 7 bal_acc_base
load "gnuplot/umum.gp"
set output "gbr/skor_per_lipatan.pdf"

set xlabel "Lipatan uji luar (B1..B(k-1) -> Bk)"
set ylabel "Skor (0-1)"
set xrange [0.7:6.3]
set yrange [0:1]
set style data linespoints

plot "dat/skor_per_lipatan.dat" using 1:4:xtic(2) ls 1 title "MLP Macro-F1", \
     "" using 1:5 ls 2 title "MLP Balanced Accuracy", \
     "" using 1:6 ls 3 title "Regresi Logistik Macro-F1 (Dasar)", \
     "" using 1:7 ls 4 title "Regresi Logistik Balanced Accuracy"