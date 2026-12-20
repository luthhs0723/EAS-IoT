load "dok/gnuplot/umum.gp"
set output "dok/gbr/latensi_cdf.pdf"

set title "CDF Latensi Inferensi INT8 pada ESP32-S3 (240 MHz, N=1000)"
set xlabel "Latensi Inferensi (mikrodetik)"
set ylabel "Persentase Kumulatif (%)"
set yrange [0:104]
set xrange [328:366]
set key bottom right reverse Left samplen 2 spacing 1.2

set arrow from 336,0 to 336,50 nohead ls 9
set arrow from 340,0 to 340,95 nohead ls 2
set label "Median: 336 us" at 336.5,24 font ",8"
set label "P95: 340 us" at 340.5,82 font ",8"

plot "dok/dat/latensi_cdf.dat" using 1:2 with steps ls 1 title "CDF Empiris (N=1000)"